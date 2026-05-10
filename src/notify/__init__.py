"""通知层（邮件 + 钉钉）。"""

from src.notify import dingtalk, email
from src.notify.dingtalk import DingTalkConfig, send_markdown, send_text
from src.notify.email import EmailConfig, send_email

__all__ = [
    "DingTalkConfig",
    "EmailConfig",
    "dingtalk",
    "email",
    "send_email",
    "send_markdown",
    "send_text",
]
