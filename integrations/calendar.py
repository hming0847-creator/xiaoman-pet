# -*- coding: utf-8 -*-
"""日历集成 — Outlook COM（Windows 原生，零额外依赖）"""

from datetime import datetime, timedelta


class CalendarReader:
    """读取 Outlook 日历事件"""

    def __init__(self):
        self._outlook = None
        self._available = None

    @property
    def available(self) -> bool:
        if self._available is None:
            try:
                import win32com.client
                self._outlook = win32com.client.Dispatch("Outlook.Application")
                self._available = True
            except Exception:
                self._available = False
        return self._available

    def get_events(self, days: int = 7) -> list[dict]:
        """获取未来 N 天的日历事件"""
        if not self.available:
            return []
        try:
            namespace = self._outlook.GetNamespace("MAPI")
            calendar = namespace.GetDefaultFolder(9)  # olFolderCalendar
            items = calendar.Items
            items.IncludeRecurrences = True
            items.Sort("[Start]")

            start = datetime.now()
            end = start + timedelta(days=days)

            filter_str = f"[Start] >= '{start.strftime('%Y-%m-%d')}' AND [Start] <= '{end.strftime('%Y-%m-%d')}'"
            filtered = items.Restrict(filter_str)

            events = []
            for item in filtered:
                try:
                    events.append({
                        "subject": item.Subject,
                        "start": str(item.Start)[:19] if item.Start else "",
                        "end": str(item.End)[:19] if item.End else "",
                        "location": item.Location or "",
                        "duration_min": round(item.Duration, 1) if item.Duration else 0,
                        "all_day": item.AllDayEvent if hasattr(item, "AllDayEvent") else False,
                    })
                except Exception:
                    continue
                if len(events) >= 50:
                    break
            return events
        except Exception as e:
            return []

    def get_today(self) -> list[dict]:
        """获取今天的日程"""
        return self.get_events(days=1)

    def get_current_event(self) -> dict | None:
        """获取当前正在进行的日程"""
        events = self.get_today()
        now = datetime.now().isoformat()
        for e in events:
            if e["start"] <= now <= e["end"]:
                return e
        return None

    def get_summary(self) -> str:
        """获取可读的日程摘要"""
        events = self.get_events(days=7)
        if not events:
            return "未来一周没有日程安排"

        today = datetime.now().date()
        lines = ["## 未来一周日程"]

        by_date = {}
        for e in events:
            try:
                d = e["start"][:10]
                by_date.setdefault(d, []).append(e)
            except Exception:
                continue

        for d in sorted(by_date.keys()):
            date_obj = datetime.strptime(d, "%Y-%m-%d").date()
            diff = (date_obj - today).days
            if diff == 0:
                label = "今天"
            elif diff == 1:
                label = "明天"
            elif diff == 2:
                label = "后天"
            else:
                weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
                label = f"{d} {weekdays[date_obj.weekday()]}"

            lines.append(f"\n### {label}")
            for e in by_date[d]:
                time_str = e["start"][11:16] if e["start"] else "全天"
                lines.append(f"- [{time_str}] {e['subject']}"
                             f"{' @ ' + e['location'] if e['location'] else ''}")
        return "\n".join(lines)


_reader = None


def get_calendar_reader() -> CalendarReader:
    global _reader
    if _reader is None:
        _reader = CalendarReader()
    return _reader
