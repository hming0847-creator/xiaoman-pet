# -*- coding: utf-8 -*-
"""流式响应桥接 — 协议无关的流式推送抽象层

支持两种传输方式:
- PyWebViewBridge: evaluate_js 推送到桌面端 JS
- WebSocketBridge: 异步推送到 WebSocket 客户端 (手机版)
"""

import asyncio
import json
import queue

from logger import get_logger

log = get_logger()


class StreamBridge:
    """协议无关的流式推送基类 — 子类实现具体传输"""

    def token(self, text: str):
        raise NotImplementedError

    def audio_chunk(self, b64_data: str):
        raise NotImplementedError

    def done(self, reply: str, emotion: str, emoji: str, has_risk: bool = False,
             music_url: str = "", music_title: str = "", tool_calls: int = 0):
        raise NotImplementedError

    def error(self, message: str):
        raise NotImplementedError


class PyWebViewBridge(StreamBridge):
    """pywebview evaluate_js 推送 — 桌面版使用"""

    def __init__(self, window):
        self._window = window

    def _push(self, js_code: str):
        try:
            self._window.evaluate_js(js_code)
        except Exception:
            log.debug("JS推送失败 (窗口可能已关闭)", exc_info=True)

    def token(self, text: str):
        safe = _escape_js(text)
        self._push(f"window._streamHandler&&window._streamHandler.onToken('{safe}')")

    def audio_chunk(self, b64_data: str):
        self._push(f"window._streamHandler&&window._streamHandler.onAudioChunk('{b64_data}')")

    def done(self, reply: str, emotion: str, emoji: str, has_risk: bool = False,
             music_url: str = "", music_title: str = "", tool_calls: int = 0):
        payload = json.dumps({
            "reply": reply,
            "emotion": emotion,
            "emoji": emoji,
            "has_risk": has_risk,
            "music_url": music_url,
            "music_title": music_title,
            "tool_calls": tool_calls,
        })
        self._push(f"window._streamHandler&&window._streamHandler.onDone({payload})")

    def error(self, message: str):
        safe = _escape_js(message)
        self._push(f"window._streamHandler&&window._streamHandler.onError('{safe}')")


class WebSocketBridge(StreamBridge):
    """WebSocket 推送 — 手机版使用

    同步方法 (token/audio_chunk/done/error) 可在任意线程调用。
    使用 queue.Queue (线程安全) + run_in_executor 桥接到事件循环，
    避免 asyncio.Queue 跨线程使用的竞态条件。
    """

    _SENTINEL = object()

    def __init__(self, websocket):
        self._ws = websocket
        self._queue: queue.Queue = queue.Queue()

    def token(self, text: str):
        self._queue.put({"type": "token", "data": text})

    def audio_chunk(self, b64_data: str):
        self._queue.put({"type": "audio", "data": b64_data})

    def done(self, reply: str, emotion: str, emoji: str, has_risk: bool = False,
             music_url: str = "", music_title: str = "", tool_calls: int = 0):
        self._queue.put({
            "type": "done",
            "reply": reply,
            "emotion": emotion,
            "emoji": emoji,
            "has_risk": has_risk,
            "music_url": music_url,
            "music_title": music_title,
            "tool_calls": tool_calls,
        })

    def error(self, message: str):
        self._queue.put({"type": "error", "data": message})

    def signal_stop(self):
        """发送停止信号 — 在队列中放入 sentinel，consumer 收到后退出"""
        self._queue.put(self._SENTINEL)

    async def run_consumer(self):
        """在事件循环中运行，消费队列并发送 WebSocket 消息"""
        loop = asyncio.get_running_loop()
        try:
            while True:
                msg = await loop.run_in_executor(None, self._queue.get)
                if msg is self._SENTINEL:
                    break
                try:
                    await self._ws.send_json(msg)
                except Exception:
                    break
        except asyncio.CancelledError:
            pass


def _escape_js(text: str) -> str:
    if not text:
        return ""
    return (text
            .replace('\\', '\\\\')
            .replace("'", "\\'")
            .replace('\n', '\\n')
            .replace('\r', '')
            .replace('\t', '\\t'))
