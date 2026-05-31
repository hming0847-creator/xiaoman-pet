# -*- coding: utf-8 -*-
"""集成工具 — 邮件/日历/通知"""

from tools.base import BaseTool


class SendNotification(BaseTool):
    name = "send_notification"
    description = "发送 Windows Toast 桌面通知"
    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "通知标题"},
            "body": {"type": "string", "description": "通知正文"},
        },
        "required": ["title", "body"],
    }

    def execute(self, title: str = "", body: str = "") -> str:
        if not title:
            return '{"error": "缺少 title 参数"}'
        from integrations import send_toast
        ok = send_toast(title, body or "")
        return f"通知已发送: {title}" if ok else '{"error": "通知发送失败"}'


class RemindLater(BaseTool):
    name = "remind_later"
    description = "设置延迟提醒，N分钟后弹出桌面通知"
    parameters = {
        "type": "object",
        "properties": {
            "minutes": {"type": "number", "description": "延迟分钟数"},
            "title": {"type": "string", "description": "提醒标题"},
            "body": {"type": "string", "description": "提醒内容"},
        },
        "required": ["minutes", "title"],
    }

    def execute(self, minutes: int = 5, title: str = "", body: str = "") -> str:
        if not title:
            return '{"error": "缺少 title 参数"}'
        try:
            minutes = int(minutes)
        except (ValueError, TypeError):
            minutes = 5
        from integrations import get_notifier
        get_notifier().remind_in(minutes, title, body or "")
        return f"已设置 {minutes} 分钟后提醒: {title}"


class GetCalendar(BaseTool):
    name = "get_calendar"
    description = "获取Outlook日历日程，可指定查看天数"
    parameters = {
        "type": "object",
        "properties": {
            "days": {"type": "number", "description": "查看未来几天，默认7天"},
        },
    }

    def execute(self, days: int = 7) -> str:
        try:
            days = int(days) if days else 7
        except (ValueError, TypeError):
            days = 7
        from integrations import get_calendar_reader
        reader = get_calendar_reader()
        if not reader.available:
            return '{"error": "Outlook 不可用或未安装"}'
        events = reader.get_events(days)
        if not events:
            return "未来几天没有日程安排"
        summary = reader.get_summary()
        return summary


class ReadEmail(BaseTool):
    name = "read_email"
    description = "读取未读邮件（需要配置邮箱账号）"
    parameters = {
        "type": "object",
        "properties": {
            "count": {"type": "number", "description": "读取数量，默认5封"},
        },
    }

    def execute(self, count: int = 5) -> str:
        try:
            count = int(count) if count else 5
        except (ValueError, TypeError):
            count = 5
        from integrations.email import get_email_reader
        reader = get_email_reader()
        if not reader.available:
            return '{"error": "请先在 config.json 中配置 integrations.email 信息"}'
        emails = reader.get_unread(count)
        if not emails:
            return "没有未读邮件"
        lines = [f"共 {len(emails)} 封未读邮件:"]
        for i, em in enumerate(emails, 1):
            lines.append(f"{i}. [{em['date']}] {em['subject']} — {em['from']}")
        return "\n".join(lines)
