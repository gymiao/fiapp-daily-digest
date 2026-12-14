from __future__ import annotations

import logging
import os
import smtplib
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import List

logger = logging.getLogger(__name__)


def _parse_recipients(raw: str) -> List[str]:
    return [addr.strip() for addr in raw.replace(";", ",").split(",") if addr.strip()]


def send_digest_email(
    subject: str,
    markdown_body: str,
    html_body: str,
) -> bool:
    """Send digest email via SMTP. Returns True if sent, False if skipped due to missing config."""
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    email_to_raw = os.getenv("EMAIL_TO", "").strip() or smtp_user
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    smtp_port_str = os.getenv("SMTP_PORT", "465").strip() or "465"
    sender_name = os.getenv("EMAIL_SENDER_NAME", "Fiapp 每日推送").strip() or "Fiapp 每日推送"

    if not smtp_user or not smtp_pass:
        logger.warning(
            "SMTP_USER or SMTP_PASS is not configured; skipping email delivery."
        )
        return False

    recipients = _parse_recipients(email_to_raw)
    if not recipients:
        logger.warning("EMAIL_TO is empty; skipping email delivery.")
        return False

    smtp_port = int(smtp_port_str)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header(sender_name, "utf-8")), smtp_user))
    msg["To"] = ", ".join(recipients)

    msg.attach(MIMEText(markdown_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    logger.info("Sending email '%s' to %s via %s:%d...", subject, recipients, smtp_host, smtp_port)
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())

    logger.info("Email sent successfully.")
    return True
