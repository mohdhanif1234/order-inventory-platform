import logging
from email.message import EmailMessage
from pathlib import Path

import aiosmtplib
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent.parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


async def _send(to: str, subject: str, template: str, **ctx: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content("Please view this email in an HTML-capable client.")
    msg.add_alternative(_env.get_template(template).render(**ctx), subtype="html")
    try:
        await aiosmtplib.send(
            msg, hostname=s.smtp_host, port=s.smtp_port,
            username=s.smtp_user, password=s.smtp_password, start_tls=s.smtp_starttls, use_tls=False
        )
    except Exception:  # background task: log, never crash the request
        logger.exception("failed to send '%s' email to %s", subject, to)


async def send_verification_email(email: str, name: str, token: str) -> None:
    url = f"{get_settings().backend_url}/api/v1/auth/verify-email?token={token}"
    await _send(email, "Verify your email", "verify_email.html", name=name, url=url)


async def send_reset_email(email: str, name: str, token: str) -> None:
    url = f"{get_settings().frontend_url}/reset-password?token={token}"
    await _send(email, "Reset your password", "reset_password.html", name=name, url=url)