# -*- coding: utf-8 -*-
"""主动行为引擎 — 空闲/时间/应用/剪贴板监听 + 日常模式学习 → 主动触发建议"""

import ctypes
import json
import os
import threading
import time
from ctypes import wintypes
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from config import load_config
from logger import get_logger

log = get_logger()

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def get_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if user32.GetLastInputInfo(ctypes.byref(lii)):
        return (kernel32.GetTickCount() - lii.dwTime) / 1000.0
    return 0.0


def get_active_app_name() -> str:
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)
        from desktop.uia import UIAEngine
        return UIAEngine.get_active_window_title()
    except Exception:
        return ""


def get_clipboard_text() -> str:
    try:
        import subprocess
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=2,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except Exception:
        return ""


# ═══════════════════════════════════════
# 日常模式追踪器 — 学习用户作息
# ═══════════════════════════════════════

class RoutineTracker:
    """追踪用户在一天中各时段的活动模式，建立基准线"""

    def __init__(self, storage_dir: Path):
        self._dir = storage_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._file = self._dir / "routine.json"
        # 每小时存储: {weekday: {hour: avg_active_seconds}}
        self._hourly_active: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        self._hourly_samples: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        self._load()

    def _load(self):
        try:
            if self._file.exists():
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                # 恢复 defaultdict 结构
                for wk_str, hours in data.get("hourly_active", {}).items():
                    wk = int(wk_str)
                    for hr_str, val in hours.items():
                        self._hourly_active[wk][int(hr_str)] = val
                for wk_str, hours in data.get("hourly_samples", {}).items():
                    wk = int(wk_str)
                    for hr_str, val in hours.items():
                        self._hourly_samples[wk][int(hr_str)] = val
        except Exception:
            log.exception("加载日常数据失败")

    def _save(self):
        try:
            data = {
                "hourly_active": {str(k): dict(v) for k, v in self._hourly_active.items()},
                "hourly_samples": {str(k): dict(v) for k, v in self._hourly_samples.items()},
                "updated_at": datetime.now().isoformat(),
            }
            tmp = str(self._file) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, str(self._file))
        except Exception:
            log.exception("保存日常数据失败")

    def record_activity(self):
        """每5分钟调用一次，记录当前活动状态"""
        now = datetime.now()
        weekday = now.weekday()
        hour = now.hour
        idle = get_idle_seconds()
        # 最近5分钟内的活跃秒数 = max(0, 300 - idle)
        active_sec = max(0, 300 - min(idle, 300))

        old_avg = self._hourly_active[weekday][hour]
        old_n = self._hourly_samples[weekday][hour]
        new_n = old_n + 1
        # 增量更新均值
        self._hourly_active[weekday][hour] = old_avg + (active_sec - old_avg) / new_n
        self._hourly_samples[weekday][hour] = new_n

        # 每6小时保存一次
        if new_n % 72 == 1:
            self._save()

    def is_typical_idle_time(self) -> bool:
        """判断当前时段用户通常是否空闲"""
        now = datetime.now()
        weekday = now.weekday()
        hour = now.hour
        avg_active = self._hourly_active.get(weekday, {}).get(hour)
        if avg_active is None or self._hourly_samples.get(weekday, {}).get(hour, 0) < 5:
            return False  # 数据不足，不判断
        return avg_active < 120  # 平均活跃 < 2分钟/5分钟 → 通常是休息时间

    def get_typical_active_level(self) -> str:
        """返回当前时段典型活跃度: high/medium/low/unknown"""
        now = datetime.now()
        weekday = now.weekday()
        hour = now.hour
        avg_active = self._hourly_active.get(weekday, {}).get(hour)
        samples = self._hourly_samples.get(weekday, {}).get(hour, 0)
        if samples < 5:
            return "unknown"
        if avg_active > 240:
            return "high"
        if avg_active > 100:
            return "medium"
        return "low"


# ═══════════════════════════════════════
# 触发器
# ═══════════════════════════════════════

class Trigger:
    """单个触发规则 — 支持自适应冷却"""

    def __init__(self, name: str, check_fn, cooldown: float = 300,
                 min_cooldown: float = 60, max_cooldown: float = 3600):
        self.name = name
        self._check = check_fn
        self.cooldown = cooldown
        self._min_cooldown = min_cooldown
        self._max_cooldown = max_cooldown
        self._last_fired: float = 0.0
        self._state: dict = {}

    def should_fire(self) -> bool:
        now = time.time()
        if now - self._last_fired < self.cooldown:
            return False
        if self._check(self._state):
            self._last_fired = now
            return True
        return False

    def adapt_cooldown(self, user_engaged: bool):
        """根据用户是否响应来调整冷却时间"""
        if user_engaged:
            self.cooldown = max(self._min_cooldown, self.cooldown * 0.7)
        else:
            self.cooldown = min(self._max_cooldown, self.cooldown * 1.3)

    def reset(self):
        self._state.clear()


# ═══════════════════════════════════════
# 主动行为引擎 (增强版)
# ═══════════════════════════════════════

class ProactiveEngine:
    """主动行为引擎 — 多触发器后台监控 + 日常模式学习"""

    def __init__(self, config: dict = None, storage_dir: Path = None):
        cfg = config or load_config().get("proactive", {})
        self._triggers: list[Trigger] = []
        self._running = False
        self._thread = None
        self._on_trigger = None

        self._routine = None
        if storage_dir:
            self._routine = RoutineTracker(storage_dir)

        self._build_triggers(cfg)

    def _build_triggers(self, cfg: dict):
        idle_cfg = cfg.get("idle", {})
        if idle_cfg.get("enabled", True):
            self._idle_threshold = idle_cfg.get("idle_seconds", 300)
            self._triggers.append(Trigger(
                "idle", self._check_idle,
                cooldown=idle_cfg.get("cooldown_seconds", 600),
                min_cooldown=300, max_cooldown=1800,
            ))

        time_cfg = cfg.get("time_triggers", {})
        if time_cfg.get("enabled", True):
            self._time_events = time_cfg.get("events", [])
            self._triggers.append(Trigger(
                "time_event", self._check_time,
                cooldown=time_cfg.get("cooldown_seconds", 1800),
                min_cooldown=600, max_cooldown=3600,
            ))

        app_cfg = cfg.get("app_context", {})
        if app_cfg.get("enabled", True):
            self._app_rules = app_cfg.get("rules", [])
            self._triggers.append(Trigger(
                "app_context", self._check_app_context,
                cooldown=app_cfg.get("cooldown_seconds", 900),
                min_cooldown=300, max_cooldown=3600,
            ))

        clip_cfg = cfg.get("clipboard", {})
        if clip_cfg.get("enabled", True):
            self._clip_patterns = clip_cfg.get("patterns", [])
            self._last_clip = ""
            self._triggers.append(Trigger(
                "clipboard", self._check_clipboard,
                cooldown=clip_cfg.get("cooldown_seconds", 60),
                min_cooldown=30, max_cooldown=300,
            ))

    def _check_idle(self, state: dict) -> bool:
        idle = get_idle_seconds()
        # 动态阈值: 典型休息时段降低阈值
        threshold = self._idle_threshold
        if self._routine and self._routine.is_typical_idle_time():
            threshold = threshold * 0.7

        if idle < threshold:
            state["consecutive"] = 0
            return False
        state["consecutive"] = state.get("consecutive", 0) + 1
        if state["consecutive"] == 1:
            state["detected_idle"] = idle
        return state["consecutive"] == 1

    def _check_time(self, state: dict) -> bool:
        now = datetime.now()
        current_minutes = now.hour * 60 + now.minute
        for event in self._time_events:
            target = event.get("time", "")
            try:
                parts = target.split(":")
                target_minutes = int(parts[0]) * 60 + int(parts[1])
                if abs(current_minutes - target_minutes) <= 2:
                    key = f"fired_{target}"
                    if not state.get(key):
                        state[key] = True
                        state["last_event"] = event
                        return True
            except (ValueError, IndexError):
                continue
        # 每小时清理标记以便第二天重新触发
        if now.minute < 5:
            state.clear()
        return False

    def _check_app_context(self, state: dict) -> bool:
        app = get_active_app_name()
        if not app:
            return False
        for rule in self._app_rules:
            keyword = rule.get("keyword", "")
            if keyword and keyword.lower() in app.lower():
                key = f"app_{keyword}"
                now = time.time()
                if key not in state:
                    state[key] = {"start": now, "fired": False}
                elapsed = now - state[key]["start"]
                threshold = rule.get("minutes", 30) * 60
                if elapsed >= threshold and not state[key]["fired"]:
                    state[key]["fired"] = True
                    state["last_rule"] = rule
                    return True
        return False

    def _check_clipboard(self, state: dict) -> bool:
        clip = get_clipboard_text()
        if not clip or clip == self._last_clip:
            return False
        self._last_clip = clip
        if not self._clip_patterns:
            return False
        for pattern in self._clip_patterns:
            if pattern in clip.lower():
                state["clip_text"] = clip[:500]
                return True
        return False

    def set_callback(self, callback):
        self._on_trigger = callback

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        n = len(self._triggers)
        has_routine = "有日常追踪" if self._routine else "无日常追踪"
        log.info(f"[Proactive] 主动行为引擎启动 ({n} 个触发器, {has_routine})")

    def stop(self):
        self._running = False
        if self._routine:
            self._routine._save()

    def _loop(self):
        tick = 0
        while self._running:
            try:
                # 每5分钟记录一次活动（tick=60 即每60次循环，每次sleep 5s）
                if tick % 60 == 0 and self._routine:
                    self._routine.record_activity()
                for trigger in self._triggers:
                    if trigger.should_fire():
                        self._dispatch(trigger)
            except Exception as e:
                log.error(f"[Proactive] 检查异常: {e}")
            time.sleep(5)
            tick += 1

    def _dispatch(self, trigger: Trigger):
        log.info(f"[Proactive] 触发: {trigger.name}")
        if self._on_trigger:
            try:
                context = self._build_context(trigger)
                self._on_trigger(trigger.name, context)
            except Exception as e:
                log.error(f"[Proactive] 回调异常: {e}")

    def _build_context(self, trigger: Trigger) -> dict:
        now = datetime.now()
        ctx = {"trigger": trigger.name, "time": now.isoformat(), "hour": now.hour}

        if trigger.name == "idle":
            idle_sec = get_idle_seconds()
            ctx["idle_minutes"] = round(idle_sec / 60, 1)
            activity_level = "typical_rest" if (self._routine and self._routine.is_typical_idle_time()) else "unusual"
            ctx["activity_context"] = activity_level
            ctx["message"] = f"用户已空闲 {ctx['idle_minutes']} 分钟"

        elif trigger.name == "time_event":
            event = trigger._state.get("last_event", {})
            ctx["event_name"] = event.get("name", "")
            ctx["event_action"] = event.get("action", "")
            # 附加上下文信息
            activity = self._routine.get_typical_active_level() if self._routine else "unknown"
            ctx["typical_activity"] = activity

        elif trigger.name == "app_context":
            rule = trigger._state.get("last_rule", {})
            ctx["app"] = get_active_app_name()
            ctx["action"] = rule.get("action", "")

        elif trigger.name == "clipboard":
            ctx["clip_text"] = trigger._state.get("clip_text", "")

        return ctx

    def get_status(self) -> dict:
        status = {
            "running": self._running,
            "triggers": len(self._triggers),
            "current_idle": round(get_idle_seconds(), 1),
            "active_app": get_active_app_name(),
        }
        if self._routine:
            status["typical_activity"] = self._routine.get_typical_active_level()
        return status

    def notify_user_engaged(self, trigger_name: str):
        """用户响应了主动消息 → 缩短对应冷却"""
        for t in self._triggers:
            if t.name == trigger_name:
                t.adapt_cooldown(user_engaged=True)
                break
