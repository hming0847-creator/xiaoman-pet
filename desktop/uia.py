# -*- coding: utf-8 -*-
"""Windows UI Automation 引擎 — 基于 uiautomation 库"""

import subprocess
import time

import uiautomation as auto


class UIAEngine:
    """封装 Windows UIA 常用操作，所有方法都有超时保护和错误处理"""

    SEARCH_TIMEOUT = 5  # 默认搜索超时(秒)

    @staticmethod
    def get_active_window():
        """获取当前活动窗口"""
        return auto.GetForegroundControl()

    @staticmethod
    def get_active_window_title() -> str:
        win = auto.GetForegroundControl()
        return win.Name if win else ""

    @staticmethod
    def find_window(title: str = None, class_name: str = None,
                    search_depth: int = 2, timeout: float = SEARCH_TIMEOUT) -> auto.Control | None:
        """按标题/类名查找顶层窗口"""
        try:
            if title:
                win = auto.WindowControl(searchDepth=search_depth, Name=title)
            elif class_name:
                win = auto.WindowControl(searchDepth=search_depth, ClassName=class_name)
            else:
                return None
            if win.Exists(timeout):
                return win
            return None
        except Exception as e:
            return None

    @staticmethod
    def find_control(parent, name: str = None, automation_id: str = None,
                     control_type: str = None, timeout: float = SEARCH_TIMEOUT) -> auto.Control | None:
        """在父控件下查找子控件"""
        try:
            condition = {}
            if name:
                condition["Name"] = name
            if automation_id:
                condition["AutomationId"] = automation_id
            if control_type:
                condition["ControlType"] = getattr(auto, f"{control_type}Control", None)
            if not condition:
                return None

            ctrl = parent.Control(**condition)
            if ctrl.Exists(timeout):
                return ctrl
            return None
        except Exception:
            return None

    @staticmethod
    def click_button(parent, button_text: str, timeout: float = SEARCH_TIMEOUT) -> str:
        """在窗口中查找并点击按钮"""
        try:
            btn = parent.ButtonControl(Name=button_text)
            if btn.Exists(timeout):
                btn.Click()
                return f"已点击按钮: {button_text}"
            # 模糊匹配
            for ctrl in parent.GetChildren():
                if ctrl.ControlTypeName in ("ButtonControl",) and button_text in (ctrl.Name or ""):
                    ctrl.Click()
                    return f"已点击按钮: {ctrl.Name}"
            return f'{{"error": "未找到按钮: {button_text}"}}'
        except Exception as e:
            return f'{{"error": "点击按钮失败: {e}"}}'

    @staticmethod
    def type_text(target, text: str, clear_first: bool = True,
                  timeout: float = SEARCH_TIMEOUT) -> str:
        """向控件输入文本"""
        try:
            if target is None or isinstance(target, str):
                ctrl = auto.GetFocusedControl()
                if not ctrl or not ctrl.Exists(0.1):
                    return f'{{"error": "当前没有焦点控件"}}'
            else:
                ctrl = target

            ctrl.SetFocus()
            time.sleep(0.1)
            if clear_first:
                ctrl.SendKeys("{Ctrl}a")
                time.sleep(0.05)
            ctrl.SendKeys(text)
            return f"已输入文本: {text[:50]}"
        except Exception as e:
            return f'{{"error": "输入文本失败: {e}"}}'

    @staticmethod
    def get_control_text(ctrl) -> str:
        """获取控件文本内容"""
        try:
            return ctrl.Name or ctrl.GetValuePattern().Value or ""
        except Exception:
            return ctrl.Name or ""

    @staticmethod
    def list_windows(max_results: int = 20) -> list[dict]:
        """列出所有顶层可见窗口"""
        windows = []
        try:
            desktop = auto.GetRootControl()
            for child in desktop.GetChildren():
                if not child.Name or not child.IsTopLevel():
                    continue
                if child.ClassName in ("Progman", "Shell_TrayWnd", "Button"):
                    continue
                windows.append({
                    "title": child.Name,
                    "class": child.ClassName,
                    "visible": child.IsOffscreen is False,
                })
                if len(windows) >= max_results:
                    break
        except Exception:
            pass
        return windows

    @staticmethod
    def wait_for_control(parent, name: str, timeout: float = 10) -> auto.Control | None:
        """等待控件出现"""
        try:
            ctrl = parent.Control(Name=name)
            if ctrl.Exists(timeout):
                return ctrl
            return None
        except Exception:
            return None

    @staticmethod
    def launch_app(path: str, args: str = "") -> str:
        """启动应用程序"""
        try:
            cmd = f'"{path}" {args}'.strip()
            subprocess.Popen(cmd, shell=True)
            return f"已启动: {path}"
        except Exception as e:
            return f'{{"error": "启动失败: {e}"}}'

    @staticmethod
    def close_window(title: str, timeout: float = SEARCH_TIMEOUT) -> str:
        """关闭匹配标题的窗口"""
        try:
            win = auto.WindowControl(searchDepth=2, Name=title)
            if win.Exists(timeout):
                win.Close()
                return f"已关闭窗口: {title}"
            # 模糊搜索
            desktop = auto.GetRootControl()
            for child in desktop.GetChildren():
                if title in (child.Name or ""):
                    child.Close()
                    return f"已关闭窗口: {child.Name}"
            return f'{{"error": "未找到窗口: {title}"}}'
        except Exception as e:
            return f'{{"error": "关闭窗口失败: {e}"}}'

    @staticmethod
    def minimize_window(title: str, timeout: float = SEARCH_TIMEOUT) -> str:
        try:
            win = auto.WindowControl(searchDepth=2, Name=title)
            if win.Exists(timeout):
                win.Minimize()
                return f"已最小化: {title}"
            return f'{{"error": "未找到窗口: {title}"}}'
        except Exception as e:
            return f'{{"error": "最小化失败: {e}"}}'

    @staticmethod
    def maximize_window(title: str, timeout: float = SEARCH_TIMEOUT) -> str:
        try:
            win = auto.WindowControl(searchDepth=2, Name=title)
            if win.Exists(timeout):
                win.Maximize()
                return f"已最大化: {title}"
            return f'{{"error": "未找到窗口: {title}"}}'
        except Exception as e:
            return f'{{"error": "最大化失败: {e}"}}'

    @staticmethod
    def get_desktop_summary() -> str:
        """获取桌面摘要: 活动窗口 + 最近打开的窗口"""
        active = auto.GetForegroundControl()
        lines = [f"当前活动窗口: {active.Name}" if active else "当前活动窗口: 未知"]

        windows = UIAEngine.list_windows(15)
        if windows:
            lines.append("\n打开的窗口:")
            for w in windows[:10]:
                lines.append(f"  - {w['title']}")
        return "\n".join(lines)


# 模块级便捷函数
def get_active_window_title() -> str:
    return UIAEngine.get_active_window_title()


def find_window(title: str = None, class_name: str = None) -> auto.Control | None:
    return UIAEngine.find_window(title, class_name)


def find_control(parent, name: str = None, automation_id: str = None,
                 control_type: str = None) -> auto.Control | None:
    return UIAEngine.find_control(parent, name, automation_id, control_type)


def click_button(parent, button_text: str) -> str:
    return UIAEngine.click_button(parent, button_text)


def type_text(target, text: str) -> str:
    return UIAEngine.type_text(target, text)


def get_control_text(ctrl) -> str:
    return UIAEngine.get_control_text(ctrl)


def list_windows() -> list[dict]:
    return UIAEngine.list_windows()


def wait_for_control(parent, name: str, timeout: float = 10) -> auto.Control | None:
    return UIAEngine.wait_for_control(parent, name, timeout)


def launch_app(path: str) -> str:
    return UIAEngine.launch_app(path)


def close_window(title: str) -> str:
    return UIAEngine.close_window(title)


def minimize_window(title: str) -> str:
    return UIAEngine.minimize_window(title)


def maximize_window(title: str) -> str:
    return UIAEngine.maximize_window(title)
