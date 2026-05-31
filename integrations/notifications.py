# -*- coding: utf-8 -*-
"""Windows Toast 通知 — 使用 PowerShell 原生通知（零额外依赖）"""

import subprocess
import threading
import xml.sax.saxutils as saxutils


def send_toast(title: str, body: str, duration: str = "short") -> bool:
    """发送 Windows 10/11 Toast 通知"""
    safe_title = saxutils.escape(title or "", {'"': "&quot;"})
    safe_body = saxutils.escape(body or "", {'"': "&quot;"})
    template = f'''
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] | Out-Null

$template = @"
<toast duration="{duration}">
    <visual>
        <binding template="ToastText02">
            <text id="1">{safe_title}</text>
            <text id="2">{safe_body}</text>
        </binding>
    </visual>
</toast>
"@

$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($template)
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
$appId = "{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe"
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("XiaoManPet").Show($toast)
'''
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", template],
            capture_output=True, timeout=10,
        )
        return True
    except Exception:
        return False


class Notifier:
    """通知管理器 — 支持即时通知 + 定时提醒"""

    def __init__(self):
        self._enabled = True
        self._timers: list[threading.Timer] = []

    def notify(self, title: str, body: str) -> bool:
        if not self._enabled:
            return False
        return send_toast(title, body)

    def remind_in(self, minutes: float, title: str, body: str):
        """延迟提醒"""
        t = threading.Timer(minutes * 60, lambda: self.notify(title, body))
        t.daemon = True
        t.start()
        self._timers.append(t)

    def alert(self, title: str, body: str):
        """重要提醒 (长时间显示)"""
        if not self._enabled:
            return False
        return send_toast(title, body, duration="long")

    def enable(self):
        self._enabled = True

    def disable(self):
        self._enabled = False

    @property
    def available(self) -> bool:
        import os
        return os.name == "nt"


_notifier = None


def get_notifier() -> Notifier:
    global _notifier
    if _notifier is None:
        _notifier = Notifier()
    return _notifier
