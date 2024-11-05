import os
import smtplib
from email.message import EmailMessage

from flask import current_app


def send_reset_link(address, link):
    """Email the link if SMTP is configured. LOG_RESET_LINKS=1 prints it for local use."""
    if os.environ.get("LOG_RESET_LINKS") == "1":
        current_app.logger.warning("Password reset link for %s: %s", address, link)
    server = os.environ.get("MAIL_SERVER")
    if not server:
        return
    message = EmailMessage()
    message["Subject"] = "Reset your CampusCart password"
    message["From"] = os.environ.get("MAIL_FROM", os.environ.get("MAIL_USERNAME", "no-reply@campuscart.local"))
    message["To"] = address
    message.set_content(f"Use this link within 30 minutes to set a new password:\n\n{link}\n")
    try:
        with smtplib.SMTP(server, int(os.environ.get("MAIL_PORT", "587")), timeout=15) as smtp:
            smtp.starttls()
            if os.environ.get("MAIL_USERNAME"):
                smtp.login(os.environ["MAIL_USERNAME"], os.environ.get("MAIL_PASSWORD", ""))
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        current_app.logger.exception("Could not send the reset email")
