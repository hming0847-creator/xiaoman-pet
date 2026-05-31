# -*- coding: utf-8 -*-
"""WebSocket 消息路由 — 处理手机端 WebSocket 连接和消息"""

import asyncio
import json
import threading
from pathlib import Path

from fastapi import WebSocket, WebSocketDisconnect

from logger import get_logger
from server.rate_limit import RateLimiter
from shared_keywords import needs_agent
from stream import WebSocketBridge

log = get_logger()

_chat_limiter = RateLimiter(max_requests=3, window_seconds=5)
_voice_limiter = RateLimiter(max_requests=1, window_seconds=10)

ALLOWED_TYPES = {"ping", "chat", "mode", "reset", "status", "voice"}
MAX_TEXT_LEN = 2000
MAX_AUDIO_BYTES = 500 * 1024


class WSHandler:
    """WebSocket 连接处理器"""

    def __init__(self, core, session_manager, storage_dir: Path):
        self._core = core
        self._sessions = session_manager
        self._storage_dir = storage_dir

    async def handle(self, websocket: WebSocket):
        await websocket.accept()

        if not self._sessions.connect():
            await websocket.send_json({"type": "error", "data": "已有客户端连接，请断开后再试"})
            await websocket.close(code=4002)
            return
        bridge = WebSocketBridge(websocket)
        consumer_task = asyncio.create_task(bridge.run_consumer())

        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "error", "data": "消息格式错误"})
                    continue

                msg_type = msg.get("type", "")
                text = msg.get("text", "").strip()

                if msg_type not in ALLOWED_TYPES:
                    await websocket.send_json({
                        "type": "error",
                        "data": f"未知消息类型: {msg_type}",
                    })
                    continue

                if len(text) > MAX_TEXT_LEN:
                    await websocket.send_json({
                        "type": "error",
                        "data": f"消息过长，最多 {MAX_TEXT_LEN} 字符",
                    })
                    continue

                if msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

                elif msg_type == "chat" and text:
                    if not _chat_limiter.allow("default"):
                        await websocket.send_json({
                            "type": "error", "data": "发送太快，请稍后再试",
                        })
                        continue
                    self._sessions.session.add_message("user", text)
                    loop = asyncio.get_running_loop()
                    is_agent = needs_agent(text)
                    await loop.run_in_executor(
                        None, self._core.chat_stream, text, bridge, is_agent,
                    )

                elif msg_type == "mode" and text:
                    result = self._core.change_mode(text)
                    await websocket.send_json({"type": "mode_changed", "data": result})

                elif msg_type == "reset":
                    self._core.reset()
                    self._sessions.session.reset()
                    await websocket.send_json({"type": "reset", "data": "对话已重置"})

                elif msg_type == "status":
                    await websocket.send_json({
                        "type": "status",
                        "data": self._sessions.get_status(),
                    })

                elif msg_type == "voice":
                    b64_audio = msg.get("audio", "")
                    if b64_audio:
                        if not _voice_limiter.allow("default"):
                            await websocket.send_json({
                                "type": "error", "data": "语音请求太频繁，请稍后再试",
                            })
                            continue
                        # 先校验 base64 格式并检查解码后大小
                        import base64
                        try:
                            decoded = base64.b64decode(b64_audio)
                            if len(decoded) > MAX_AUDIO_BYTES:
                                await websocket.send_json({
                                    "type": "error", "data": "音频数据过大，最大500KB",
                                })
                                continue
                        except Exception:
                            await websocket.send_json({
                                "type": "error", "data": "音频数据格式错误",
                            })
                            continue
                        await self._handle_voice(websocket, decoded)

        except WebSocketDisconnect:
            pass
        except Exception as e:
            try:
                await websocket.send_json({"type": "error", "data": f"服务异常: {e}"})
            except Exception:
                log.debug("无法发送错误消息给客户端")
        finally:
            bridge.signal_stop()
            try:
                await consumer_task
            except asyncio.CancelledError:
                pass
            self._sessions.disconnect()

    async def _handle_voice(self, websocket: WebSocket, audio_bytes: bytes):
        """服务端语音转写 — 使用 faster-whisper 作为降级方案"""
        try:
            loop = asyncio.get_running_loop()
            text = await loop.run_in_executor(None, _transcribe_sync, audio_bytes)
            if text:
                await websocket.send_json({"type": "transcript", "data": text})
        except Exception as e:
            await websocket.send_json({"type": "error", "data": f"语音识别失败: {e}"})



_whisper_model = None
_whisper_lock = threading.Lock()


def _get_whisper_model():
    global _whisper_model
    if _whisper_model is not None:
        return _whisper_model
    with _whisper_lock:
        if _whisper_model is not None:
            return _whisper_model
        try:
            from faster_whisper import WhisperModel
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
            return _whisper_model
        except Exception:
            log.exception("Whisper 模型加载失败")
            return None


def _transcribe_sync(audio_bytes: bytes) -> str:
    """同步语音转写 — 在 run_in_executor 中调用"""
    import os
    import tempfile
    import wave

    tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
    tmp.close()
    try:
        wf = wave.open(tmp.name, 'wb')
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(audio_bytes)
        wf.close()

        model = _get_whisper_model()
        if model is None:
            return ""
        segments, _ = model.transcribe(
            tmp.name, language='zh', beam_size=5, best_of=1,
            vad_filter=True,
            vad_parameters=dict(threshold=0.5, min_speech_duration_ms=250,
                                min_silence_duration_ms=300),
        )
        return ' '.join([seg.text for seg in segments]).strip()
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            log.debug("临时音频文件清理失败")
