"""
ARES Intelligence - alert notifications (email and webhook).

Sends ONE digest message per channel listing new Warning and Critical alerts.
Every alert is logged per channel, so it is never sent twice on the same
channel, and a failed send is retried next time.

Configuration is read only from environment variables. Nothing secret is ever
stored in the code, the database or the log.

Email (SMTP)
    ARES_SMTP_HOST        e.g. smtp.gmail.com
    ARES_SMTP_PORT        default 587
    ARES_SMTP_SECURITY    starttls (default) | ssl | none
    ARES_SMTP_USER        optional - login name
    ARES_SMTP_PASSWORD    optional - password or app password
    ARES_EMAIL_FROM       sender address
    ARES_EMAIL_TO         one or more recipients, comma separated

Webhook (Slack, Teams, Discord or any service that accepts a JSON POST)
    ARES_WEBHOOK_URL      the incoming-webhook URL

Alerts are advisory. The message always tells the reader to verify with the
Jamaica Meteorological Service and ODPEM before acting.
"""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage

from Modules.alert_management import get_connection

NOTIFY_PRIORITIES = ("Critical", "Warning")
MAX_ALERTS_PER_MESSAGE = 25


# ---------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------
def _recipients():
    return [r.strip() for r in os.getenv("ARES_EMAIL_TO", "").split(",") if r.strip()]


def channel_status():
    """Which channels are configured. Never returns a secret."""
    email_ok = bool(os.getenv("ARES_SMTP_HOST") and os.getenv("ARES_EMAIL_FROM") and _recipients())
    webhook_ok = bool(os.getenv("ARES_WEBHOOK_URL"))
    return {
        "email": email_ok,
        "webhook": webhook_ok,
        "any": email_ok or webhook_ok,
        "email_recipients": len(_recipients()),
    }


def configured_channels():
    status = channel_status()
    return [name for name in ("email", "webhook") if status[name]]


# ---------------------------------------------------------------------
# log table
# ---------------------------------------------------------------------
def _ensure_log_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS notification_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_id TEXT,
            channel TEXT NOT NULL,
            recipient TEXT,
            status TEXT NOT NULL,
            detail TEXT,
            created_at_utc TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_notification_alert_channel
        ON notification_log (alert_id, channel, status)
    """)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_notification_log(limit=20):
    """Most recent log rows, newest first, as a list of dicts."""
    with get_connection() as connection:
        _ensure_log_table(connection)
        rows = connection.execute(
            """
            SELECT n.created_at_utc, n.channel, n.recipient, n.status, n.detail,
                   m.facility_name, m.alert_type, m.priority
            FROM notification_log AS n
            LEFT JOIN managed_alerts AS m ON m.alert_id = n.alert_id
            ORDER BY n.log_id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------
# which alerts still need sending
# ---------------------------------------------------------------------
def pending_notifications(channel):
    """New Warning/Critical alerts not yet sent successfully on this channel."""
    placeholders = ",".join("?" for _ in NOTIFY_PRIORITIES)
    with get_connection() as connection:
        _ensure_log_table(connection)
        rows = connection.execute(
            f"""
            SELECT m.*
            FROM managed_alerts AS m
            WHERE m.status = 'New'
              AND m.priority IN ({placeholders})
              AND NOT EXISTS (
                  SELECT 1 FROM notification_log AS n
                  WHERE n.alert_id = m.alert_id
                    AND n.channel = ?
                    AND n.status = 'Sent'
              )
            ORDER BY CASE m.priority WHEN 'Critical' THEN 0 ELSE 1 END, m.facility_name
            """,
            (*NOTIFY_PRIORITIES, channel),
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------
# message text
# ---------------------------------------------------------------------
def _digest(alerts):
    shown = alerts[:MAX_ALERTS_PER_MESSAGE]
    lines = [f"ARES Intelligence - {len(alerts)} new Warning/Critical alert(s)", ""]
    for a in shown:
        lines.append(f"[{a.get('priority')}] {a.get('alert_type')}")
        lines.append(f"  Facility: {a.get('facility_name')}")
        lines.append(f"  {a.get('message')}")
        lines.append("")
    if len(alerts) > len(shown):
        lines.append(f"...and {len(alerts) - len(shown)} more. Open ARES to see them all.")
        lines.append("")
    lines.append(
        "These are advisory research alerts, not official warnings. Verify with the "
        "Jamaica Meteorological Service (alert.metservice.gov.jm) and ODPEM before acting."
    )
    return "\n".join(lines)


def _subject(alerts):
    critical = sum(1 for a in alerts if a.get("priority") == "Critical")
    tag = f"{critical} Critical, " if critical else ""
    return f"ARES: {tag}{len(alerts)} new alert(s) need review"


# ---------------------------------------------------------------------
# senders
# ---------------------------------------------------------------------
def _send_email(subject, body):
    host = os.getenv("ARES_SMTP_HOST")
    port = int(os.getenv("ARES_SMTP_PORT", "587"))
    security = os.getenv("ARES_SMTP_SECURITY", "starttls").lower()
    user = os.getenv("ARES_SMTP_USER")
    password = os.getenv("ARES_SMTP_PASSWORD")
    recipients = _recipients()

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("ARES_EMAIL_FROM")
    message["To"] = ", ".join(recipients)
    message.set_content(body)

    context = ssl.create_default_context()
    if security == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=30, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=30)
    try:
        server.ehlo()
        if security == "starttls":
            server.starttls(context=context)
            server.ehlo()
        if user and password:
            server.login(user, password)
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:
            pass
    return ", ".join(recipients)


def _send_webhook(subject, body):
    url = os.getenv("ARES_WEBHOOK_URL")
    text = f"{subject}\n\n{body}"
    # "text" is read by Slack and Teams, "content" by Discord.
    payload = json.dumps({"text": text, "content": text[:1900]}).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status >= 300:
            raise RuntimeError(f"Webhook returned HTTP {response.status}")
    return "webhook"


_SENDERS = {"email": _send_email, "webhook": _send_webhook}


def _log(connection, alert_ids, channel, recipient, status, detail):
    for alert_id in alert_ids or [None]:
        connection.execute(
            """
            INSERT INTO notification_log (alert_id, channel, recipient, status, detail, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (alert_id, channel, recipient, status, (detail or "")[:300], _now()),
        )


# ---------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------
def send_pending(channels=None):
    """
    Send one digest per configured channel for alerts not yet sent on it.

    Returns {"sent": {channel: n_alerts}, "failed": {channel: reason},
             "nothing_to_send": bool, "no_channel": bool}
    """
    channels = list(channels) if channels else configured_channels()
    result = {"sent": {}, "failed": {}, "nothing_to_send": False, "no_channel": not channels}
    if not channels:
        return result

    any_pending = False
    for channel in channels:
        alerts = pending_notifications(channel)
        if not alerts:
            continue
        any_pending = True
        ids = [a["alert_id"] for a in alerts]
        try:
            recipient = _SENDERS[channel](_subject(alerts), _digest(alerts))
        except Exception as exc:  # network, auth, bad address...
            reason = f"{type(exc).__name__}: {exc}"
            with get_connection() as connection:
                _ensure_log_table(connection)
                _log(connection, ids, channel, None, "Failed", reason)
            result["failed"][channel] = reason
            continue
        with get_connection() as connection:
            _ensure_log_table(connection)
            _log(connection, ids, channel, recipient, "Sent", f"Digest of {len(ids)} alert(s)")
        result["sent"][channel] = len(ids)

    result["nothing_to_send"] = not any_pending
    return result


def send_test(channels=None):
    """Send a clearly labelled test message. Not tied to any alert."""
    channels = list(channels) if channels else configured_channels()
    result = {"sent": [], "failed": {}, "no_channel": not channels}
    for channel in channels:
        try:
            recipient = _SENDERS[channel](
                "ARES test message",
                "This is a test from ARES Intelligence. If you can read this, "
                "notifications on this channel are working. No alert is attached.")
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
            with get_connection() as connection:
                _ensure_log_table(connection)
                _log(connection, None, channel, None, "Test failed", reason)
            result["failed"][channel] = reason
            continue
        with get_connection() as connection:
            _ensure_log_table(connection)
            _log(connection, None, channel, recipient, "Test sent", "Test message")
        result["sent"].append(channel)
    return result
