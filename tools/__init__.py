# -*- coding: utf-8 -*-
"""工具插件注册表 — 自动发现 + 热插拔 + 兼容旧 tools.py"""

import importlib
import pkgutil
from pathlib import Path

from .base import BaseTool


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool):
        if not tool.name:
            raise ValueError(f"Tool {tool} has no name")
        self._tools[tool.name] = tool

    def discover(self):
        """自动扫描 tools/ 目录下所有 .py 文件并注册 BaseTool 子类"""
        pkg_path = Path(__file__).parent
        for finder, module_name, is_pkg in pkgutil.iter_modules([str(pkg_path)]):
            if module_name in ("base", "__init__"):
                continue
            if is_pkg:
                continue
            mod = importlib.import_module(f".{module_name}", package=__package__)
            for attr_name in dir(mod):
                obj = getattr(mod, attr_name)
                if (isinstance(obj, type) and issubclass(obj, BaseTool)
                        and obj is not BaseTool):
                    self.register(obj())

    def get_specs(self) -> list[dict]:
        return [t.to_spec() for t in self._tools.values()]

    def get_map(self) -> dict[str, BaseTool]:
        return dict(self._tools)

    def execute(self, name: str, arguments: dict) -> str:
        tool = self._tools.get(name)
        if not tool:
            return f'{{"error": "Unknown tool: {name}"}}'
        try:
            return tool.execute(**arguments)
        except Exception as e:
            return f'{{"error": "Tool {name} failed: {e}"}}'

    def __len__(self):
        return len(self._tools)


# 全局单例
registry = ToolRegistry()

# ═══════════════════════════════════════
# 从旧 tools/_legacy.py 继承所有符号
# ═══════════════════════════════════════

from ._legacy import *

# ═══════════════════════════════════════
# 插件系统集成 — 合并插件工具到 TOOL_MAP
# ═══════════════════════════════════════

_plugin_map: dict = {}

try:
    registry.discover()
    _plugin_map = registry.get_map()
    if len(_plugin_map) > 0:
        TOOL_MAP.update(_plugin_map)
        print(f"[Tools] 插件系统就绪 ({len(_plugin_map)} 个新工具)")
except Exception as e:
    print(f"[Tools] 插件系统未加载: {e}")


# 更新 get_tool_specs 以包含插件工具
_original_get_tool_specs = get_tool_specs


def get_tool_specs():
    specs = _original_get_tool_specs()
    seen = {s["function"]["name"] for s in specs}
    for s in registry.get_specs():
        if s["function"]["name"] not in seen:
            specs.append(s)
            seen.add(s["function"]["name"])
    return specs


_original_execute_tool = execute_tool


# ═══════════════════════════════════════
# 可移植性标记 — 手机版不支持的 Windows 专属工具
# ═══════════════════════════════════════

NON_PORTABLE_TOOLS = {
    "launch_application", "list_windows", "focus_window", "control_window",
    "system_operation", "volume_control", "mouse_click", "mouse_scroll",
    "mouse_move", "mouse_drag", "type_text", "press_keys", "clipboard_control",
    "get_system_status",
}

PORTABLE_FALLBACK = "这个功能需要电脑端小满才能使用哦，等你回到电脑前再说吧~"


def is_tool_portable(name: str) -> bool:
    """检查工具是否在手机版可用"""
    if name in NON_PORTABLE_TOOLS:
        return False
    plugin_tool = _plugin_map.get(name)
    if plugin_tool is not None:
        return getattr(plugin_tool, "portable", True)
    return True


_server_mode = False


def set_server_mode(enabled: bool = True):
    """设置服务端模式 — 调用非便携工具时返回友好降级消息"""
    global _server_mode
    _server_mode = enabled


def execute_tool(name: str, arguments: dict) -> str:
    if name in _plugin_map:
        return registry.execute(name, arguments)
    if _server_mode and name in NON_PORTABLE_TOOLS:
        return PORTABLE_FALLBACK
    return _original_execute_tool(name, arguments)
