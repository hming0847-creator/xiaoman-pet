# -*- coding: utf-8 -*-
"""UIA 桌面操控工具 — Agent 可调用"""

from tools.base import BaseTool
from desktop.uia import UIAEngine


_engine = UIAEngine()


class UIAClickButton(BaseTool):
    name = "uia_click_button"
    description = "点击当前活动窗口中的指定按钮（按按钮文字匹配）"
    parameters = {
        "type": "object",
        "properties": {
            "button_text": {
                "type": "string",
                "description": "要点击的按钮文字，如'确定'、'取消'、'保存'",
            },
        },
        "required": ["button_text"],
    }

    def execute(self, button_text: str = "") -> str:
        if not button_text:
            return '{"error": "缺少 button_text 参数"}'
        active = _engine.get_active_window()
        if not active:
            return '{"error": "无法获取当前活动窗口"}'
        return _engine.click_button(active, button_text)


class UIATypeText(BaseTool):
    name = "uia_type_text"
    description = "在当前焦点控件中输入文本"
    parameters = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "要输入的文字内容",
            },
        },
        "required": ["text"],
    }

    def execute(self, text: str = "") -> str:
        if not text:
            return '{"error": "缺少 text 参数"}'
        return _engine.type_text(None, text)


class UIAGetActiveWindow(BaseTool):
    name = "uia_get_active_window"
    description = "获取当前活动窗口的标题和类型"
    parameters = {
        "type": "object",
        "properties": {},
    }

    def execute(self) -> str:
        active = _engine.get_active_window()
        if not active:
            return "当前没有活动窗口"
        try:
            title = active.Name
            cls = active.ClassName
            rect = active.BoundingRectangle
            text = _engine.get_control_text(active)
            return f"活动窗口: {title}\n类名: {cls}\n尺寸: {rect.right - rect.left}x{rect.bottom - rect.top}\n内容: {text[:200]}"
        except Exception as e:
            return f"活动窗口信息获取失败: {e}"


class UIAListWindows(BaseTool):
    name = "uia_list_windows"
    description = "列出当前桌面所有打开的可见窗口"
    parameters = {
        "type": "object",
        "properties": {},
    }

    def execute(self) -> str:
        windows = _engine.list_windows()
        if not windows:
            return "未发现打开的窗口"
        lines = [f"桌面共 {len(windows)} 个可见窗口:"]
        for i, w in enumerate(windows, 1):
            lines.append(f"{i}. {w['title']}")
        return "\n".join(lines)


class UIALaunchApp(BaseTool):
    name = "uia_launch_app"
    description = "启动一个应用程序（通过可执行文件路径）"
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "应用程序的完整路径，如 C:\\Windows\\notepad.exe",
            },
        },
        "required": ["path"],
    }

    def execute(self, path: str = "") -> str:
        if not path:
            return '{"error": "缺少 path 参数"}'
        return _engine.launch_app(path)


class UIACloseWindow(BaseTool):
    name = "uia_close_window"
    description = "关闭指定标题的窗口"
    parameters = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "要关闭的窗口标题（支持部分匹配）",
            },
        },
        "required": ["title"],
    }

    def execute(self, title: str = "") -> str:
        if not title:
            return '{"error": "缺少 title 参数"}'
        return _engine.close_window(title)


class UIAMinimizeWindow(BaseTool):
    name = "uia_minimize_window"
    description = "最小化指定标题的窗口"
    parameters = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "要最小化的窗口标题",
            },
        },
        "required": ["title"],
    }

    def execute(self, title: str = "") -> str:
        if not title:
            return '{"error": "缺少 title 参数"}'
        return _engine.minimize_window(title)


class UIADesktopSummary(BaseTool):
    name = "uia_desktop_summary"
    description = "获取桌面概览，包括当前活动窗口和打开的应用程序列表"
    parameters = {
        "type": "object",
        "properties": {},
    }

    def execute(self) -> str:
        return _engine.get_desktop_summary()
