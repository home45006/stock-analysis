"""邮件推送（SMTP）。

为方便测试，``send_email`` 接受可注入的 ``smtp_factory``。生产环境用默认的
``smtplib.SMTP_SSL``。
"""

from __future__ import annotations

import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

from loguru import logger

from src.exceptions import NotifyError


@dataclass(frozen=True)
class EmailConfig:
    """邮件配置（来自 secrets.yaml::notify.email）。"""

    smtp_host: str
    smtp_port: int
    username: str
    password: str
    from_addr: str
    to_addrs: list[str]
    use_ssl: bool = True


SMTPFactory = Callable[[str, int], Any]


def _default_smtp_factory(host: str, port: int) -> Any:  # pragma: no cover - 真实 SMTP 走这里
    return smtplib.SMTP_SSL(host, port, timeout=30)


def send_email(
    *,
    config: EmailConfig,
    subject: str,
    body: str,
    smtp_factory: SMTPFactory | None = None,
) -> None:
    """发邮件。失败抛 ``NotifyError``。"""
    factory = smtp_factory or _default_smtp_factory
    msg = EmailMessage()
    msg["From"] = config.from_addr
    msg["To"] = ", ".join(config.to_addrs)
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with factory(config.smtp_host, config.smtp_port) as smtp:
            smtp.login(config.username, config.password)
            smtp.send_message(msg)
    except Exception as exc:  # noqa: BLE001
        logger.error("send_email failed: {}", exc)
        raise NotifyError(f"send email failed: {exc}") from exc


__all__ = ["EmailConfig", "send_email"]
