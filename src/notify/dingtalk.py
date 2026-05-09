"""钉钉机器人 Webhook 推送。

支持加签（HMAC-SHA256）。``http_send`` 可注入用于测试。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from loguru import logger

from src.exceptions import NotifyError

HttpSender = Callable[[str, dict[str, Any]], int]


@dataclass(frozen=True)
class DingTalkConfig:
    webhook_url: str
    secret: str | None = None  # 加签密钥，可空


def _signed_url(webhook_url: str, secret: str) -> str:
    """生成带 timestamp + sign 的 URL。"""
    timestamp = str(round(time.time() * 1000))
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
    sep = "&" if "?" in webhook_url else "?"
    return f"{webhook_url}{sep}timestamp={timestamp}&sign={sign}"


def _default_http_send(url: str, payload: dict[str, Any]) -> int:  # pragma: no cover
    import json
    import urllib.request

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return int(resp.status)


def send_text(
    config: DingTalkConfig,
    text: str,
    *,
    at_mobiles: list[str] | None = None,
    at_all: bool = False,
    http_send: HttpSender | None = None,
) -> None:
    """发送钉钉文本消息。"""
    sender = http_send or _default_http_send
    url = _signed_url(config.webhook_url, config.secret) if config.secret else config.webhook_url
    payload: dict[str, Any] = {
        "msgtype": "text",
        "text": {"content": text},
    }
    if at_mobiles or at_all:
        payload["at"] = {"atMobiles": at_mobiles or [], "isAtAll": at_all}
    try:
        status = sender(url, payload)
    except Exception as exc:  # noqa: BLE001
        logger.error("dingtalk send failed: {}", exc)
        raise NotifyError(f"dingtalk send failed: {exc}") from exc
    if status >= 400:
        raise NotifyError(f"dingtalk returned HTTP {status}")


def send_markdown(
    config: DingTalkConfig,
    title: str,
    markdown: str,
    *,
    http_send: HttpSender | None = None,
) -> None:
    sender = http_send or _default_http_send
    url = _signed_url(config.webhook_url, config.secret) if config.secret else config.webhook_url
    payload = {
        "msgtype": "markdown",
        "markdown": {"title": title, "text": markdown},
    }
    try:
        status = sender(url, payload)
    except Exception as exc:  # noqa: BLE001
        raise NotifyError(f"dingtalk send failed: {exc}") from exc
    if status >= 400:
        raise NotifyError(f"dingtalk returned HTTP {status}")


__all__ = ["DingTalkConfig", "send_markdown", "send_text"]
