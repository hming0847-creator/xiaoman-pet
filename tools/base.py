# -*- coding: utf-8 -*-
"""工具插件基类 — 所有工具继承此 ABC"""

from abc import ABC, abstractmethod
from typing import Any, Callable


class BaseTool(ABC):
    """工具插件抽象基类"""
    name: str = ""
    description: str = ""
    parameters: dict = {"type": "object", "properties": {}, "required": []}
    portable: bool = True

    def to_spec(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    @abstractmethod
    def execute(self, **kwargs) -> str:
        ...
