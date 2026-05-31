# -*- coding: utf-8 -*-
"""外部服务集成"""

from integrations.notifications import send_toast, Notifier, get_notifier
from integrations.email import EmailReader, get_email_reader
from integrations.calendar import CalendarReader, get_calendar_reader
