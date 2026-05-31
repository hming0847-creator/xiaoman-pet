# -*- coding: utf-8 -*-
"""系统类工具: 时间、状态、Shell"""

import json
import platform
import subprocess
from datetime import datetime

import psutil

from .base import BaseTool


SHELL_WHITELIST = {
    "dir", "echo", "type", "find", "where", "ipconfig", "ping",
    "systeminfo", "whoami", "hostname", "ver", "date", "time",
    "tasklist", "netstat", "nslookup", "tracert", "pathping",
    "getmac", "arp", "route", "chcp", "set", "title",
}


class GetCurrentTime(BaseTool):
    name = "get_current_time"
    description = "获取当前日期时间、星期几。当用户问'几点了''今天几号''星期几'时调用。"
    parameters = {"type": "object", "properties": {}, "required": []}

    def execute(self, **kwargs) -> str:
        now = datetime.now()
        weekday_cn = ["一", "二", "三", "四", "五", "六", "日"]
        return json.dumps({
            "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
            "weekday": f"星期{weekday_cn[now.weekday()]}",
            "timestamp": int(now.timestamp()),
        }, ensure_ascii=False)


class GetSystemStatus(BaseTool):
    name = "get_system_status"
    description = "获取电脑系统状态：CPU使用率、内存使用量、磁盘剩余空间。当用户问'内存够不够''电脑卡不卡''还有多少空间'时调用。"
    parameters = {"type": "object", "properties": {}, "required": []}

    def execute(self, **kwargs) -> str:
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")
        return json.dumps({
            "cpu_percent": cpu,
            "memory_total_gb": round(mem.total / (1024**3), 1),
            "memory_used_gb": round(mem.used / (1024**3), 1),
            "memory_percent": mem.percent,
            "disk_total_gb": round(disk.total / (1024**3), 1),
            "disk_used_gb": round(disk.used / (1024**3), 1),
            "disk_percent": disk.percent,
        }, ensure_ascii=False)


class RunShell(BaseTool):
    name = "run_shell"
    description = "在 Windows 终端执行安全的白名单命令（dir/echo/ipconfig/ping/systeminfo/tasklist/netstat 等）。用户说'查看IP''ping某地址''查看目录'时调用。"
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的命令（仅白名单命令可用）",
            },
        },
        "required": ["command"],
    }

    def execute(self, command: str = "", **kwargs) -> str:
        cmd = command.strip().split()[0].lower()
        if cmd not in SHELL_WHITELIST:
            return json.dumps({"error": f"命令 '{cmd}' 不在白名单中"}, ensure_ascii=False)
        try:
            result = subprocess.run(command, shell=True, capture_output=True, text=True,
                                    timeout=15, encoding="gbk", errors="replace")
            return json.dumps({
                "stdout": result.stdout[-4000:] if result.stdout else "",
                "stderr": result.stderr[-1000:] if result.stderr else "",
                "returncode": result.returncode,
            }, ensure_ascii=False)
        except subprocess.TimeoutExpired:
            return json.dumps({"error": "命令执行超时"}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)


class SystemOperation(BaseTool):
    name = "system_operation"
    description = "执行系统操作：锁屏(logout)、关机(shutdown)、重启(restart)、休眠(sleep)。仅白名单操作。"
    parameters = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["logout", "shutdown", "restart", "sleep"],
            },
        },
        "required": ["operation"],
    }

    def execute(self, operation: str = "", **kwargs) -> str:
        import ctypes
        ops = {
            "logout": lambda: subprocess.Popen("rundll32.exe user32.dll,LockWorkStation"),
            "shutdown": lambda: subprocess.Popen("shutdown /s /t 30"),
            "restart": lambda: subprocess.Popen("shutdown /r /t 30"),
            "sleep": lambda: ctypes.windll.powrprof.SetSuspendState(0, 1, 0),
        }
        if operation not in ops:
            return json.dumps({"error": f"不支持的操作: {operation}"}, ensure_ascii=False)
        ops[operation]()
        return json.dumps({"status": "ok", "operation": operation, "message": f"{operation} 已触发"}, ensure_ascii=False)
