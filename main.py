# -*- coding: utf-8 -*-
"""小满桌宠 - 桌面壳 (pywebview 窗口 + pystray 系统托盘 + API 桥接)"""

import atexit
import json
import os
import signal
import sys
import socket
import threading
from pathlib import Path

import webview
from PIL import Image, ImageDraw
import pystray
import speech_recognition as sr

from core import XiaoManCore, PERSONA_MODES
from config import get_screen_monitor_config
from keyword_engine import KeywordEngine
from logger import get_logger
from screen_monitor import ScreenMonitor
from proactive import ProactiveEngine
from shared_keywords import needs_agent
from stream import PyWebViewBridge

log = get_logger()

# ═══════════════════════════════════════
# 配置
# ═══════════════════════════════════════

APP_NAME = "小满桌宠"
APP_DIR = Path(os.environ.get("APPDATA", os.path.expanduser("~"))) / "XiaoManPet"
WINDOW_WIDTH = 340
WINDOW_HEIGHT = 470

# ═══════════════════════════════════════
# 窗口位置持久化
# ═══════════════════════════════════════

def load_window_geometry():
    """加载保存的窗口位置"""
    try:
        cfg = APP_DIR / "config.json"
        if cfg.exists():
            with open(cfg, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("x"), data.get("y")
    except Exception:
        pass
    return None, None


def save_window_geometry(x, y):
    """保存窗口位置"""
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with open(APP_DIR / "config.json", "w", encoding="utf-8") as f:
            json.dump({"x": x, "y": y}, f)
    except Exception:
        pass


# ═══════════════════════════════════════
# 优雅退出机制
# ═══════════════════════════════════════

_shutdown_hooks = []


def register_shutdown(fn, *args):
    """注册退出时需执行的清理函数"""
    _shutdown_hooks.append((fn, args))


def shutdown(exit_code: int = 0):
    """统一退出流程：依次执行所有清理钩子"""
    log.info(f"[Shutdown] 正在关闭 ({len(_shutdown_hooks)} 个清理步骤)...")
    for fn, args in reversed(_shutdown_hooks):
        try:
            fn(*args)
        except Exception as e:
            log.error(f"[Shutdown] 清理失败: {e}")
    log.info("[Shutdown] 再见~")
    sys.exit(exit_code)


def _signal_handler(signum, frame):
    log.info(f"[Shutdown] 收到信号 {signum}")
    shutdown(0)


signal.signal(signal.SIGINT, _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)
atexit.register(lambda: log.info("[Shutdown] 进程退出"))


def _apply_color_key(timeout: float = 30.0):
    """Win32 色键抠图：让窗口背景色 #010101 变为透明"""
    import time
    import ctypes
    from ctypes import wintypes

    COLOR_KEY = 0x010101

    user32 = ctypes.windll.user32

    WS_EX_LAYERED = 0x00080000
    GWL_EXSTYLE = -20
    LWA_COLORKEY = 0x1

    deadline = time.time() + timeout
    found_hwnd = None

    # EnumWindows 回调
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    titles = []

    def _enum(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if title and "小满" in title:
                nonlocal found_hwnd
                found_hwnd = hwnd
                return False  # 停止枚举
        return True

    callback = WNDENUMPROC(_enum)

    while time.time() < deadline:
        user32.EnumWindows(callback, 0)
        if found_hwnd:
            break
        time.sleep(0.5)

    if not found_hwnd:
        log.warning("[ColorKey] 未找到窗口句柄")
        return

    user32.SetWindowLongW(found_hwnd, GWL_EXSTYLE,
                          user32.GetWindowLongW(found_hwnd, GWL_EXSTYLE) | WS_EX_LAYERED)
    user32.SetLayeredWindowAttributes(found_hwnd, COLOR_KEY, 0, LWA_COLORKEY)
    log.info(f"[ColorKey] 色键抠图已启用 (hwnd={found_hwnd})")


# ═══════════════════════════════════════
# 本地 HTTP 文件服务器 (用于 JS 加载 VRM 大文件)
# ═══════════════════════════════════════

def find_free_port():
    """找到空闲端口"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def start_file_server(directory: str, port: int):
    """启动本地文件服务器，绑定 127.0.0.1，用于给 JS 提供本地文件访问"""
    import http.server
    import functools

    class CORSHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def end_headers(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-cache')
            super().end_headers()

        def guess_type(self, path):
            base, ext = os.path.splitext(path)
            if ext.lower() == '.vrm':
                return 'model/gltf-binary'
            return super().guess_type(path)

        def log_message(self, format, *args):
            pass  # 静默日志

    server = http.server.HTTPServer(('127.0.0.1', port), CORSHandler)
    print(f"[FileServer] 本地文件服务器启动 http://127.0.0.1:{port}")
    server.serve_forever()


# ═══════════════════════════════════════
# 系统托盘图标 (用 Pillow 绘制)
# ═══════════════════════════════════════

def create_tray_icon():
    """绘制 64x64 托盘图标 (粉色爱心+小满)"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 圆形背景
    draw.ellipse([4, 4, 60, 60], fill=(245, 169, 134, 255), outline=(232, 132, 92, 255), width=2)

    # 简化的笑脸
    # 眼睛
    draw.ellipse([20, 24, 26, 30], fill=(255, 255, 255, 255))
    draw.ellipse([38, 24, 44, 30], fill=(255, 255, 255, 255))
    # 嘴
    draw.arc([22, 32, 42, 48], 0, 180, fill=(255, 255, 255, 255), width=2)

    return img


# ═══════════════════════════════════════
# PyWebview API 桥接 (通过 js_api 参数在窗口创建时注入)
# ═══════════════════════════════════════

class PetApi:
    """JS 可通过 window.pywebview.api.send_message(text) 调用"""

    CONFIRM_KEYWORDS = [
        "可以", "确认", "执行", "好", "是的", "yes", "ok", "y",
        "行", "没问题", "干吧", "继续", "来吧", "批准", "同意",
        "搞吧", "做吧", "允许", "好的", "好吧", "嗯", "对",
        "搞", "干", "弄", "放",
    ]
    REJECT_KEYWORDS = [
        "取消", "不要", "不", "算了", "no", "n", "别", "停",
        "不要执行", "放弃", "等等", "先别", "不了",
    ]

    def __init__(self, core, voice_listener=None):
        self._core = core
        self._last_error: str = ""
        self._voice_listener = voice_listener

    @staticmethod
    def _match_keyword(text_lower: str, keywords: list) -> bool:
        """单字关键词精确匹配，多字词子串匹配"""
        for w in keywords:
            wl = w.lower()
            if len(w) >= 2:
                if wl in text_lower:
                    return True
            elif wl == text_lower:
                return True
        return False

    def log_error(self, msg: str):
        """JS 端日志转发到 Python 控制台"""
        print(f"[Browser] {msg}")

    def send_message(self, text: str) -> dict:
        if not text:
            return {"reply": "", "emotion": "平静中性", "emoji": "🌸", "audio": "", "has_risk": False}
        print(f"[API] send_message called with: {text[:50]}...")
        text = text.strip()
        tl = text.lower()
        try:
            # 检测危险操作确认/取消关键词 (多字词用子串匹配，单字词用精确匹配)
            if self._match_keyword(tl, self.CONFIRM_KEYWORDS):
                from tools import approve_dangerous_ops
                approve_dangerous_ops()
                print("[API] 用户确认危险操作")
                text = "请继续执行刚才待确认的操作"
            elif self._match_keyword(tl, self.REJECT_KEYWORDS):
                from tools import reject_dangerous_ops
                reject_dangerous_ops()
                print("[API] 用户取消了危险操作")
                text = "用户取消了待确认的操作，请告知用户已取消"

            if needs_agent(text):
                print("[API] → Agent 模式")
                result = self._core.chat_agent(text)
            else:
                print("[API] → 聊天模式")
                result = self._core.chat(text)
            print(f"[API] result: reply={result['reply'][:30]}..., audio={'YES' if result.get('audio') else 'NO'}")
            return {
                "reply": result["reply"],
                "emotion": result["emotion"],
                "emoji": result["emoji"],
                "has_risk": result["has_risk"],
                "audio": result.get("audio") or "",
                "tool_calls": result.get("tool_calls", 0),
                "music_url": result.get("music_url") or "",
                "music_title": result.get("music_title") or "",
            }
        except Exception as e:
            import traceback
            self._last_error = traceback.format_exc()
            print(f"[API ERROR] send_message: {e}")
            print(self._last_error)
            return {
                "reply": "唔...信号不太好，能再说一遍吗？",
                "emotion": "平静中性", "emoji": "🌸", "has_risk": False, "audio": "", "tool_calls": 0,
                "error": True,
            }

    def get_last_error(self) -> str:
        """返回最近一次错误的完整 traceback"""
        err = self._last_error
        self._last_error = ""
        return err

    def send_message_stream(self, text: str):
        """流式发送消息 — 在后台线程处理，通过 StreamBridge 推送事件到 JS"""
        if not text or not text.strip():
            return
        text = text.strip()
        tl = text.lower()

        if self._match_keyword(tl, self.CONFIRM_KEYWORDS):
            from tools import approve_dangerous_ops
            approve_dangerous_ops()
            text = "请继续执行刚才待确认的操作"
        elif self._match_keyword(tl, self.REJECT_KEYWORDS):
            from tools import reject_dangerous_ops
            reject_dangerous_ops()
            text = "用户取消了待确认的操作，请告知用户已取消"

        is_agent = needs_agent(text)
        bridge = PyWebViewBridge(self._window)

        def _run():
            try:
                if is_agent:
                    print(f"[API Stream] → Agent 模式")
                    self._core.chat_stream(text, bridge, is_agent=True)
                else:
                    print(f"[API Stream] → 聊天模式")
                    self._core.chat_stream(text, bridge, is_agent=False)
            except Exception as e:
                import traceback
                self._last_error = traceback.format_exc()
                print(f"[API Stream ERROR] {e}")
                bridge.error(f"唔...信号不太好: {e}")

        t = threading.Thread(target=_run, daemon=True)
        t.start()

    def take_screenshot(self) -> str:
        """截取屏幕并返回 base64 data URI"""
        try:
            from vision import VisionEngine
            v = VisionEngine()
            img = v.capture_screen()
            return v.image_to_base64(img, quality=40)
        except Exception as e:
            return f"error: {e}"

    def change_mode(self, mode: str) -> dict:
        try:
            return self._core.change_mode(mode)
        except Exception as e:
            print(f"[API ERROR] change_mode: {e}")
            return {}

    def reset_conversation(self):
        self._core.reset()

    def start_voice_listen(self):
        """启动 Python 端持续语音监听（现在自动启动，此方法保留兼容）"""
        print("[API] start_voice_listen 被调用")
        if self._voice_listener:
            self._voice_listener.start()
        else:
            print("[API] voice_listener 为 None!")

    def stop_voice_listen(self):
        """停止 Python 端语音监听（静音）"""
        print("[API] stop_voice_listen 被调用")
        if self._voice_listener:
            self._voice_listener.stop()

    def set_command_mode(self):
        """前端通知：进入指令监听模式"""
        if self._voice_listener:
            self._voice_listener.set_command_mode()

    def pause_voice_listen(self):
        """暂停识别（处理指令时），不释放模型"""
        print("[API] pause_voice_listen 被调用")
        if self._voice_listener:
            self._voice_listener.pause()

    def resume_voice_listen(self):
        """恢复识别（指令处理完毕）"""
        print("[API] resume_voice_listen 被调用")
        if self._voice_listener:
            self._voice_listener.resume()

    def learn_correction(self, recognized: str, actual: str):
        """学习纠错：记录 whisper 误识别 → 正确文本"""
        if self._voice_listener:
            self._voice_listener._keyword_engine.learn_correction(recognized, actual)

    def add_hotword(self, word: str, category: str = "常用指令"):
        """添加热词到关键词库"""
        if self._voice_listener:
            self._voice_listener._keyword_engine.add_hotword(word, category)

    def get_keyword_stats(self) -> dict:
        """获取关键词库统计"""
        if self._voice_listener:
            return self._voice_listener._keyword_engine.get_stats()
        return {}


# ═══════════════════════════════════════
# 后台语音监听器 (faster-whisper 本地识别)
# ═══════════════════════════════════════

class VoiceListener:
    """单模型常驻语音监听 — tiny 模型自启动，免按钮唤醒。
    自动检测"小满"唤醒词，唤醒后高精度识别指令。"""

    # 状态
    WAKE = 'wake'       # 等待唤醒词
    COMMAND = 'command'  # 收指令中
    PROCESSING = 'processing'  # 处理中

    def __init__(self, window: webview.Window):
        self._window = window
        self._running = False
        self._paused = False
        self._resume_cooldown = 0
        self._thread = None
        self._model = None
        self._mode = self.WAKE
        self._keyword_engine = KeywordEngine()
        self._keyword_prompt = self._keyword_engine.get_prompt()
        self._wake_cooldown = 0
        self._cmd_mode_deadline = 0
        print(f"[VoiceListener] 关键词库已加载 ({len(self._keyword_prompt)} 字符提示词)")

    # ── 公开接口 ──

    def start(self):
        if self._running:
            return
        if not self._ensure_model():
            return
        self._running = True
        self._paused = False
        self._mode = self.WAKE
        self._resume_cooldown = 0
        self._wake_cooldown = 0
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._listen_loop, daemon=True)
            self._thread.start()
        print("[VoiceListener] 免按钮唤醒监听已启动")

    def pause(self):
        self._paused = True
        self._resume_cooldown = 0
        self._mode = self.PROCESSING

    def resume(self):
        import time
        self._paused = False
        self._mode = self.WAKE
        self._resume_cooldown = time.time() + 1.5

    def stop(self):
        self._running = False
        self._paused = False
        self._mode = self.WAKE

    def is_running(self) -> bool:
        return self._running

    def set_command_mode(self):
        self._mode = self.COMMAND
        import time
        self._cmd_mode_deadline = time.time() + 8.0

    # ── 模型加载 ──

    def _ensure_model(self):
        if self._model is not None:
            return True
        try:
            from faster_whisper import WhisperModel
            print("[VoiceListener] 正在加载 faster-whisper tiny 模型 (~75MB)...")
            self._model = WhisperModel("tiny", device="cpu", compute_type="int8")
            print("[VoiceListener] 模型就绪")
            return True
        except Exception as e:
            print(f"[VoiceListener] 模型加载失败: {e}")
            self._notify_error(f"模型加载失败: {e}")
            return False

    # ── 主动唤醒词检测 ──

    def _contains_wake_word(self, text: str) -> bool:
        """检查文本是否包含唤醒词 '小满' 或其常见变体"""
        import re
        text_lower = text.lower()
        # 精确匹配
        if '小满' in text:
            return True
        # 模糊匹配常见误识别
        wake_variants = ['小曼', '小蛮', '小明', '肖曼', 'xiao man', 'xiao man']
        for v in wake_variants:
            if v in text_lower:
                return True
        # 正则：小 + 满/曼/蛮/慢
        if re.search(r'小[满曼蛮慢]', text):
            return True
        return False

    # ── 主循环 ──

    def _listen_loop(self):
        import pyaudio
        import wave
        import tempfile
        import os
        import struct
        import math
        import time

        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = 16000
        CHUNK = 1024
        SILENCE_TIMEOUT = 1.2
        SPEECH_THRESHOLD = 300
        MAX_UTTERANCE = 6.0
        WAKE_COOLDOWN = 5.0  # 唤醒后 5 秒内不重复触发

        try:
            p = pyaudio.PyAudio()
            stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE,
                          input=True, frames_per_buffer=CHUNK)
            print("[VoiceListener] 麦克风就绪，免按钮唤醒中...")
            self._push_wake_status('listening')
        except Exception as e:
            print(f"[VoiceListener] 麦克风打开失败: {e}")
            self._running = False
            self._notify_error(f"麦克风: {e}")
            return

        speech_buffer = []
        speech_start_time = None
        last_speech_time = None
        was_speech = False

        try:
            while self._running:
                try:
                    data = stream.read(CHUNK, exception_on_overflow=False)
                except Exception:
                    break

                if not self._running:
                    break

                shorts = struct.unpack("%dh" % (len(data) // 2), data)
                rms = math.sqrt(sum(s * s for s in shorts) / max(len(shorts), 1))
                now = time.time()
                is_speech = rms > SPEECH_THRESHOLD
                is_paused = self._paused or (self._resume_cooldown > 0 and now < self._resume_cooldown)

                if is_paused:
                    if speech_buffer:
                        speech_buffer.clear()
                        speech_start_time = None
                        last_speech_time = None
                    continue

                if is_speech and not was_speech:
                    if speech_start_time is None:
                        speech_start_time = now
                    last_speech_time = now

                if is_speech:
                    last_speech_time = now
                    speech_buffer.append(data)

                if not is_speech and was_speech:
                    speech_buffer.append(data)

                was_speech = is_speech

                if speech_buffer and last_speech_time is not None:
                    utterance_dur = now - speech_start_time if speech_start_time else 0
                    silence_dur = now - last_speech_time
                    timeout_hit = silence_dur >= SILENCE_TIMEOUT
                    too_long = utterance_dur >= MAX_UTTERANCE

                    if timeout_hit or too_long:
                        audio_bytes = b''.join(speech_buffer)
                        dur_secs = len(audio_bytes) / 2 / RATE
                        speech_buffer.clear()
                        speech_start_time = None
                        last_speech_time = None

                        if dur_secs < 0.4 or self._paused:
                            continue

                        sampwidth = p.get_sample_size(FORMAT)

                        if self._mode == self.WAKE:
                            # 唤醒模式：检测"小满"
                            print(f"[VoiceListener] 语音段 {dur_secs:.1f}s, 检测唤醒词...")
                            wake_text = self._transcribe(audio_bytes, sampwidth, RATE, CHANNELS, prompt="小满")
                            if wake_text:
                                print(f"[VoiceListener] 识别: {wake_text}")
                                if self._contains_wake_word(wake_text) and (now - self._wake_cooldown) > WAKE_COOLDOWN:
                                    self._wake_cooldown = now
                                    print("[VoiceListener] ★ 唤醒词！")
                                    self._push_wake_word(wake_text)
                                    self._mode = self.COMMAND
                                    self._cmd_mode_deadline = now + 8.0

                        elif self._mode == self.COMMAND:
                            # 超时回到唤醒模式
                            if hasattr(self, '_cmd_mode_deadline') and now > self._cmd_mode_deadline:
                                print("[VoiceListener] 指令模式超时，回到唤醒模式")
                                self._mode = self.WAKE
                                continue
                            # 指令模式：高精度识别
                            print(f"[VoiceListener] 语音段 {dur_secs:.1f}s, 识别指令...")
                            cmd_text = self._transcribe(audio_bytes, sampwidth, RATE, CHANNELS)
                            if cmd_text:
                                print(f"[VoiceListener] 指令: {cmd_text}")
                                corrected, was_corrected = self._keyword_engine.correct(cmd_text)
                                if was_corrected:
                                    print(f"[VoiceListener] 纠错: {corrected}")
                                self._keyword_engine.record_utterance()
                                self._push_transcript(corrected)
                                self._mode = self.PROCESSING

        finally:
            stream.stop_stream()
            stream.close()
            p.terminate()
            print("[VoiceListener] 线程退出")

    def _transcribe(self, audio_bytes, sampwidth, rate, channels, prompt: str = None) -> str:
        """转写音频。prompt 为可选的短初始提示词，仅用于唤醒模式。"""
        import wave
        import tempfile
        import os
        import time

        if self._model is None:
            return ""

        tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        tmp.close()
        try:
            wf = wave.open(tmp.name, 'wb')
            wf.setnchannels(channels)
            wf.setsampwidth(sampwidth)
            wf.setframerate(rate)
            wf.writeframes(audio_bytes)
            wf.close()

            transcribe_kwargs = dict(
                language='zh',
                beam_size=5, best_of=1,
                vad_filter=True,
                vad_parameters=dict(
                    threshold=0.5,
                    min_speech_duration_ms=250,
                    min_silence_duration_ms=300,
                ),
            )
            if prompt:
                transcribe_kwargs['initial_prompt'] = prompt

            segments, _ = self._model.transcribe(tmp.name, **transcribe_kwargs)
            text = ' '.join([seg.text for seg in segments]).strip()
            return text
        except Exception as e:
            print(f"[VoiceListener] 转写出错: {e}")
            return ""
        finally:
            try:
                os.unlink(tmp.name)
            except Exception:
                pass

    def _safe_js(self, text: str) -> str:
        return json.dumps(text, ensure_ascii=False)

    def _push_interim(self, text: str):
        try:
            js = f"ContinuousVoice.onInterim({self._safe_js(text)})"
            self._window.evaluate_js(js)
        except Exception:
            pass

    # ── 前端通信 ──

    def _push_transcript(self, text: str):
        try:
            js = f"ContinuousVoice.onTranscript({self._safe_js(text)}, true)"
            self._window.evaluate_js(js)
        except Exception as e:
            log.error(f"[VoiceListener] 推送 JS 失败: {e}")

    def _push_wake_word(self, text: str):
        try:
            js = f"ContinuousVoice.onWakeWord({self._safe_js(text)})"
            self._window.evaluate_js(js)
        except Exception as e:
            log.error(f"[VoiceListener] 推送唤醒词失败: {e}")

    def _push_wake_status(self, status: str):
        try:
            js = f"ContinuousVoice.onWakeStatus({self._safe_js(status)})"
            self._window.evaluate_js(js)
        except Exception:
            pass

    def _notify_error(self, msg: str):
        try:
            js = f"ContinuousVoice.onError({self._safe_js(msg)})"
            self._window.evaluate_js(js)
        except Exception:
            pass


# ═══════════════════════════════════════
# 系统托盘
# ═══════════════════════════════════════

class TrayManager:
    def __init__(self, pet_window: webview.Window, core: XiaoManCore):
        self.pet_window = pet_window
        self.core = core
        self.icon = None
        self._mode_menu_items = {}

    def create(self):
        icon_image = create_tray_icon()

        # 模式子菜单
        def make_mode_handler(mode):
            def handler():
                self.core.change_mode(mode)
                try:
                    self.pet_window.evaluate_js(f"Character.updateMode('{mode}');")
                except Exception as e:
                    log.error(f"模式切换 JS 推送失败: {e}")
            return handler

        mode_items = []
        for m in PERSONA_MODES.keys():
            mode_items.append(pystray.MenuItem(m, make_mode_handler(m), checked=lambda item, mode=m: self.core.mode == mode, radio=True))

        menu = pystray.Menu(
            pystray.MenuItem("显示/隐藏", self.toggle_visibility, default=True),
            pystray.MenuItem("切换模式", pystray.Menu(*mode_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("新对话", self.reset_conversation),
            pystray.MenuItem("退出", self.quit_app),
        )

        self.icon = pystray.Icon(APP_NAME, icon_image, "小满 - 桌宠", menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    def toggle_visibility(self):
        try:
            if self.pet_window.is_visible:
                self.pet_window.hide()
            else:
                self.pet_window.show()
        except Exception:
            pass

    def reset_conversation(self):
        self.core.reset()
        try:
            self.pet_window.evaluate_js("ChatBubble.show('对话已重置，我们重新开始吧~');")
        except Exception as e:
            log.error(f"重置对话 JS 推送失败: {e}")

    def quit_app(self):
        save_window_geometry(*get_current_position(self.pet_window))
        try:
            self.pet_window.destroy()
        except Exception:
            pass
        shutdown(0)


def get_current_position(window):
    """获取窗口当前位置"""
    try:
        return window.x, window.y
    except Exception:
        return None, None


# ═══════════════════════════════════════
# 主入口
# ═══════════════════════════════════════

def main():
    print(f"[{APP_NAME}] 正在启动...")

    # 读取 pet.html
    html_path = Path(__file__).parent / "pet.html"
    # PyInstaller 打包后路径
    if not html_path.exists() and hasattr(sys, "_MEIPASS"):
        html_path = Path(sys._MEIPASS) / "pet.html"

    if not html_path.exists():
        print(f"错误: 找不到 pet.html ({html_path})")
        sys.exit(1)

    with open(html_path, "r", encoding="utf-8") as f:
        pet_html = f.read()

    # 注入项目目录供 JS 使用 (VRM 模型等本地文件需要绝对路径)
    project_dir = str(html_path.parent).replace('\\', '/')
    pet_html = pet_html.replace('</head>', f'<script>window.PROJECT_DIR = "{project_dir}";</script>\n</head>')

    # 启动本地 HTTP 文件服务器 (用于加载 VRM 大文件，绕过 pywebview 桥字符串限制)
    vrm_port = find_free_port()
    server_thread = threading.Thread(target=start_file_server, args=(str(html_path.parent), vrm_port), daemon=True)
    server_thread.start()
    pet_html = pet_html.replace('</head>', f'<script>window.VRM_SERVER = "http://127.0.0.1:{vrm_port}";</script>\n</head>')

    print(f"[{APP_NAME}] HTML 加载完成 ({len(pet_html)} 字符)")

    # 创建后端
    core = XiaoManCore()

    # 创建 API 桥接对象 (先不传 voice_listener)
    api = PetApi(core, voice_listener=None)

    # 加载窗口位置
    saved_x, saved_y = load_window_geometry()

    # 创建 pywebview 窗口
    window = webview.create_window(
        title="小满",
        html=pet_html,
        js_api=api,
        width=WINDOW_WIDTH,
        height=WINDOW_HEIGHT,
        x=saved_x, y=saved_y,
        frameless=True,
        on_top=True,
        easy_drag=True,
        transparent=False,
        background_color="#010101",
        text_select=False,
        resizable=False,
    )

    # 注入 window 引用到 PetApi (用于流式推送)
    api._window = window

    # 色键抠图：后台线程轮询窗口句柄，将背景色设为透明
    threading.Thread(target=_apply_color_key, daemon=True).start()

    # 语音监听器 (需要已创建的 window 来 push JS) — 自动启动，无需按钮
    voice_listener = VoiceListener(window)
    api._voice_listener = voice_listener
    voice_listener.start()  # 免按钮：启动即开始监听

    # 屏幕监控 — 定时截屏 + 变化检测 + 视觉分析
    screen_monitor = None
    sm_cfg = get_screen_monitor_config()
    if sm_cfg.get("enabled", True):
        screen_monitor = ScreenMonitor(
            interval=sm_cfg.get("interval_seconds", 15),
        )
        screen_monitor.on_observation = lambda obs: core.memory_manager.add_memory(
            f"[屏幕 {obs['time'][11:19]}] {obs['description']}",
            "screen_observation",
            3,
        )
        screen_monitor.start()

    # 主动行为引擎 — 空闲/时间/应用/剪贴板监听
    proactive = None
    from config import load_config
    p_cfg = load_config().get("proactive", {})
    if p_cfg:
        proactive = ProactiveEngine(p_cfg, storage_dir=APP_DIR)

        def on_proactive_trigger(trigger_name: str, context: dict):
            # 个性化消息模板
            activity_hint = ""
            if context.get("activity_context") == "typical_rest":
                activity_hint = "这个时间你通常会休息，"
            elif context.get("activity_context") == "unusual":
                activity_hint = "你平时这时候正忙呢，怎么停下来啦，"

            msg_map = {
                "idle": f"{activity_hint}你已经空闲 {context.get('idle_minutes', '?')} 分钟了，要不要聊聊天？",
                "time_event": f"已经{context.get('hour', '')}点了~",
                "app_context": f"你在 {context.get('app', '某个应用')} 上忙了一阵了，累不累？",
                "clipboard": f"你复制了一些内容，需要我帮忙看看吗？",
            }
            msg = msg_map.get(trigger_name, f"小满注意到: {trigger_name}")
            core.memory_manager.add_memory(
                f"[主动触发 {trigger_name}] {msg}",
                "proactive_trigger", 2,
            )
            # 推送通知到 UI
            try:
                import json as _json
                safe_msg = _json.dumps({"type": "proactive", "trigger": trigger_name, "text": msg})
                window.evaluate_js(f"if(window.onProactive)window.onProactive({safe_msg})")
            except Exception:
                pass

        proactive.set_callback(on_proactive_trigger)
        proactive.start()

    # 系统托盘
    try:
        tray = TrayManager(window, core)
        tray.create()
        print(f"[{APP_NAME}] 系统托盘已创建")
    except Exception as e:
        print(f"[{APP_NAME}] 系统托盘创建失败: {e}")
        import traceback
        traceback.print_exc()
        tray = None

    # 窗口关闭时保存位置并退出
    def on_closed():
        save_window_geometry(*get_current_position(window))
        shutdown(0)

    window.events.closed += on_closed

    # 注册清理钩子（逆序执行）
    register_shutdown(lambda: tray.icon.stop() if tray and tray.icon else None)
    register_shutdown(lambda: voice_listener.stop() if voice_listener else None)
    register_shutdown(lambda: screen_monitor.stop() if screen_monitor else None)
    register_shutdown(lambda: proactive.stop() if proactive else None)
    register_shutdown(lambda: core._save_memory() if core else None)

    print(f"[{APP_NAME}] 桌宠已就绪！点击角色开始聊天")
    print(f"[{APP_NAME}] 系统托盘: 右键图标查看菜单")

    webview.start()


if __name__ == "__main__":
    main()
