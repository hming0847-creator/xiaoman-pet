# -*- coding: utf-8 -*-
"""会话管理 — 单用户会话，内存中保持对话上下文"""

import json
import threading
import time
from pathlib import Path
from typing import Optional


class ChatSession:
    """单个聊天会话，管理对话历史和在线状态"""

    def __init__(self, storage_dir: Path):
        self._dir = storage_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._history: list[dict] = []
        self._last_active: float = time.time()
        self._lock = threading.Lock()

    @property
    def history(self) -> list[dict]:
        with self._lock:
            return list(self._history)

    @property
    def last_active(self) -> float:
        return self._last_active

    def add_message(self, role: str, content: str):
        with self._lock:
            self._history.append({"role": role, "content": content})
            self._last_active = time.time()
            # 保留最近 100 条
            if len(self._history) > 100:
                self._history = self._history[-80:]

    def reset(self):
        with self._lock:
            self._history = []

    def touch(self):
        self._last_active = time.time()

    def idle_seconds(self) -> float:
        return time.time() - self._last_active


class SessionManager:
    """单用户会话管理器"""

    def __init__(self, storage_dir: Path):
        self._dir = storage_dir
        self._session = ChatSession(storage_dir)
        self._connected: bool = False
        self._connect_time: Optional[float] = None
        self._lock = threading.Lock()

    @property
    def session(self) -> ChatSession:
        return self._session

    @property
    def connected(self) -> bool:
        return self._connected

    def connect(self) -> bool:
        with self._lock:
            if self._connected:
                return False
            self._connected = True
            self._connect_time = time.time()
            self._session.touch()
            return True

    def disconnect(self):
        with self._lock:
            self._connected = False
            self._connect_time = None

    def get_status(self) -> dict:
        return {
            "connected": self._connected,
            "connect_time": self._connect_time,
            "idle_seconds": round(self._session.idle_seconds(), 1),
            "history_count": len(self._session.history),
            "server_uptime": round(time.time() - (self._connect_time or time.time()), 1),
        }
