"""Alert delivery: console, log file and (optionally) e-mail via SMTP.

E-mail is disabled by default.  To enable it set ``alerts.email.enabled: true``
in config.yaml and provide the account through environment variables
``ALERT_EMAIL_USER`` / ``ALERT_EMAIL_PASSWORD`` (for Gmail use an app password)
and ``alerts.email.to``.  The phone notification of the proposal is provided by
the dashboard (live alert banner) and can be bridged to any MQTT phone app
(e.g. IoT MQTT Panel) by subscribing to ``wifi_hb/<room>/alerts``.
"""
from __future__ import annotations

import logging
import os
import smtplib
import threading
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from common.config import PROJECT_ROOT

log = logging.getLogger("notifier")


class Notifier:
    def __init__(self, cfg: dict):
        a = cfg["alerts"]
        self.log_path = PROJECT_ROOT / a["log_file"]
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        e = a.get("email", {})
        self.email_enabled = bool(e.get("enabled"))
        self.smtp_host, self.smtp_port = e.get("smtp_host"), int(e.get("smtp_port", 587))
        self.user = os.environ.get("ALERT_EMAIL_USER", e.get("username", ""))
        self.password = os.environ.get("ALERT_EMAIL_PASSWORD", e.get("password", ""))
        self.to = e.get("to", "")
        self.room = cfg["room_id"]

    def notify(self, event: dict):
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = (f"{stamp}  room={self.room}  {event['state']:<8} {event['type']:<12} "
                f"[{event['severity']}] {event['message']}  (sim t={event['ts']:.0f}s)")
        log.warning(line)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        if self.email_enabled and event["state"] == "RAISED" and event["severity"] in ("critical", "warning"):
            threading.Thread(target=self._send_email, args=(event,), daemon=True).start()

    def _send_email(self, event: dict):
        if not (self.user and self.password and self.to):
            log.error("e-mail enabled but credentials / recipient missing")
            return
        msg = EmailMessage()
        msg["Subject"] = f"[WiFi Heartbeat Monitor] {event['type']} in {self.room}"
        msg["From"], msg["To"] = self.user, self.to
        msg.set_content(
            f"{event['message']}\n\nHeart rate: {event['hr']} BPM\nBreathing: {event['br']} /min\n"
            f"Confidence: {event['confidence']}\nStatus: {event['status']}\n\n"
            "Research prototype - not a certified medical device.")
        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as s:
                s.starttls()
                s.login(self.user, self.password)
                s.send_message(msg)
            log.info("alert e-mail sent to %s", self.to)
        except Exception as exc:  # network problems must not stop monitoring
            log.error("e-mail failed: %s", exc)
