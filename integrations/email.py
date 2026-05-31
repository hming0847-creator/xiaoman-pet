# -*- coding: utf-8 -*-
"""邮件集成 — IMAP 读取（标准库，零额外依赖）"""

import email as em
import email.mime.text
import imaplib
import smtplib

from config import load_config


class EmailReader:
    """IMAP 邮件读取器"""

    def __init__(self):
        self._config = None
        self._available = None

    def _load_config(self) -> dict:
        if self._config is None:
            cfg = load_config().get("integrations", {}).get("email", {})
            self._config = cfg
        return self._config

    @property
    def available(self) -> bool:
        if self._available is None:
            cfg = self._load_config()
            self._available = bool(cfg.get("imap_server") and cfg.get("email") and cfg.get("password"))
        return self._available

    def _connect(self):
        cfg = self._load_config()
        mail = imaplib.IMAP4_SSL(cfg["imap_server"], cfg.get("imap_port", 993))
        mail.login(cfg["email"], cfg["password"])
        return mail

    def get_unread(self, count: int = 5) -> list[dict]:
        if not self.available:
            return []
        try:
            mail = self._connect()
            mail.select("INBOX")
            _, data = mail.search(None, "UNSEEN")
            ids = data[0].split() if data[0] else []
            ids = ids[-count:]

            emails = []
            for msg_id in reversed(ids):
                _, msg_data = mail.fetch(msg_id, "(RFC822)")
                raw = msg_data[0][1]
                msg = em.message_from_bytes(raw)

                subject = msg.get("Subject", "(无主题)")
                if isinstance(subject, bytes):
                    subject = subject.decode("utf-8", errors="replace")

                date_str = msg.get("Date", "")
                try:
                    parsed_date = em.utils.parsedate_to_datetime(date_str)
                    date_str = parsed_date.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass

                sender = msg.get("From", "未知")
                body = self._extract_body(msg)

                emails.append({
                    "subject": subject[:200],
                    "from": sender,
                    "date": date_str,
                    "body": body[:1000],
                })

            mail.logout()
            return emails
        except Exception as e:
            return []

    def get_recent(self, count: int = 10) -> list[dict]:
        if not self.available:
            return []
        try:
            mail = self._connect()
            mail.select("INBOX")
            _, data = mail.search(None, "ALL")
            ids = data[0].split() if data[0] else []
            ids = ids[-count:]

            emails = []
            for msg_id in reversed(ids):
                _, msg_data = mail.fetch(msg_id, "(RFC822)")
                raw = msg_data[0][1]
                msg = em.message_from_bytes(raw)

                subject = msg.get("Subject", "(无主题)")
                if isinstance(subject, bytes):
                    subject = subject.decode("utf-8", errors="replace")
                sender = msg.get("From", "未知")

                date_str = msg.get("Date", "")
                try:
                    parsed_date = em.utils.parsedate_to_datetime(date_str)
                    date_str = parsed_date.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass

                emails.append({
                    "subject": subject[:200],
                    "from": sender,
                    "date": date_str,
                })

            mail.logout()
            return emails
        except Exception:
            return []

    @staticmethod
    def _extract_body(msg) -> str:
        """提取邮件正文"""
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                if content_type == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        try:
                            body += payload.decode("utf-8", errors="replace")
                        except Exception:
                            pass
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                try:
                    body = payload.decode("utf-8", errors="replace")
                except Exception:
                    body = ""
        return body[:2000]

    def send(self, to: str, subject: str, body: str) -> bool:
        """发送邮件（需要 SMTP 配置）"""
        cfg = self._load_config()
        smtp_server = cfg.get("smtp_server", "")
        if not smtp_server:
            return False
        try:
            msg = email.mime.text.MIMEText(body, "plain", "utf-8")
            msg["From"] = cfg["email"]
            msg["To"] = to
            msg["Subject"] = subject
            msg["Date"] = em.utils.formatdate()

            server = smtplib.SMTP_SSL(smtp_server, cfg.get("smtp_port", 465))
            server.login(cfg["email"], cfg["password"])
            server.sendmail(cfg["email"], [to], msg.as_string())
            server.quit()
            return True
        except Exception:
            return False


_reader = None


def get_email_reader() -> EmailReader:
    global _reader
    if _reader is None:
        _reader = EmailReader()
    return _reader
