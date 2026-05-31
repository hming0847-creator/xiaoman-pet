# -*- coding: utf-8 -*-
"""屏幕监控 — 定时截屏 + 变化检测 + 窗口元数据收集"""

import hashlib
import io
import threading
import time
from datetime import datetime

import psutil
import pygetwindow as gw
from PIL import Image, ImageGrab


class ScreenMonitor:
    """定时截屏、检测桌面变化、收集窗口元数据"""

    def __init__(self, interval: int = 15):
        self._interval = interval
        self._last_hash = None
        self._observations: list[dict] = []
        self._running = False
        self._thread = None
        self.on_observation = None  # callback(obs_dict)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print(f"[ScreenMonitor] 屏幕监控已启动 (间隔 {self._interval}s)")

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            time.sleep(self._interval)
            if not self._running:
                break
            try:
                self._tick()
            except Exception as e:
                print(f"[ScreenMonitor] 检测异常: {e}")

    def _tick(self):
        screenshot = ImageGrab.grab()

        if not self._has_changed(screenshot):
            return

        win_info = self._get_active_window_info()
        if not win_info:
            return

        desc = f"{win_info['title']} ({win_info['process']})"
        obs = {
            "time": datetime.now().isoformat(),
            "description": desc,
            "window_title": win_info["title"],
            "process": win_info["process"],
        }
        self._observations.append(obs)
        if len(self._observations) > 20:
            self._observations = self._observations[-20:]

        if self.on_observation:
            try:
                self.on_observation(obs)
            except Exception:
                pass

    def _has_changed(self, image: Image.Image) -> bool:
        thumb = image.resize((160, 90), Image.LANCZOS).convert("L")
        buf = io.BytesIO()
        thumb.save(buf, format="JPEG", quality=30)
        h = hashlib.md5(buf.getvalue()).hexdigest()

        changed = self._last_hash is not None and h != self._last_hash
        self._last_hash = h
        return changed

    @staticmethod
    def _get_active_window_info() -> dict | None:
        try:
            win = gw.getActiveWindow()
            if not win or not win.title.strip():
                return None
            pid = None
            process_name = "unknown"
            if hasattr(win, '_hWnd'):
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.windll.user32
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(win._hWnd, ctypes.byref(pid))
                pid = pid.value
            if pid:
                try:
                    process_name = psutil.Process(pid).name()
                except Exception:
                    pass
            return {"title": win.title, "process": process_name}
        except Exception:
            return None

    def get_recent(self, n: int = 5) -> list[dict]:
        return self._observations[-n:]

    def get_context(self) -> str:
        if not self._observations:
            return ""
        lines = ["## 屏幕活动记录"]
        for obs in self._observations[-5:]:
            lines.append(f"- [{obs['time'][11:19]}] {obs['description']}")

        window_summary = self._summarize_window_pattern()
        if window_summary:
            lines.append(f"\n{window_summary}")
        return "\n".join(lines)

    def _summarize_window_pattern(self) -> str:
        if len(self._observations) < 3:
            return ""
        recent = self._observations[-10:]
        titles = [o.get("window_title", "") for o in recent]
        procs = [o.get("process", "") for o in recent]

        proc_counts = {}
        for p in procs:
            if p != "unknown":
                proc_counts[p] = proc_counts.get(p, 0) + 1

        if not proc_counts:
            return ""

        top = sorted(proc_counts.items(), key=lambda x: x[1], reverse=True)
        lines = ["### 最近主要应用"]
        for name, count in top[:3]:
            lines.append(f"- {name} (活跃 {count} 次)")
        return "\n".join(lines)
