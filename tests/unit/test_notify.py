"""单元测试：通知层（邮件 + 钉钉），用 mock 替代真实 IO。"""

from __future__ import annotations

from typing import Any

import pytest

from src.exceptions import NotifyError
from src.notify.dingtalk import DingTalkConfig, _signed_url, send_markdown, send_text
from src.notify.email import EmailConfig, send_email

# ---------------------------------------------------------------------------
# email
# ---------------------------------------------------------------------------


class FakeSMTP:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.logged_in: tuple[str, str] | None = None
        self.sent: list[Any] = []
        self.closed = False

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: object) -> None:
        self.closed = True

    def login(self, user: str, pwd: str) -> None:
        self.logged_in = (user, pwd)

    def send_message(self, msg: Any) -> None:
        self.sent.append(msg)


def test_send_email_calls_login_and_send() -> None:
    smtp_inst: FakeSMTP | None = None

    def factory(host: str, port: int) -> FakeSMTP:
        nonlocal smtp_inst
        smtp_inst = FakeSMTP(host, port)
        return smtp_inst

    cfg = EmailConfig(
        smtp_host="smtp.test.com",
        smtp_port=465,
        username="me@test.com",
        password="pwd",
        from_addr="me@test.com",
        to_addrs=["a@test.com", "b@test.com"],
    )
    send_email(config=cfg, subject="hello", body="world", smtp_factory=factory)

    assert smtp_inst is not None
    assert smtp_inst.logged_in == ("me@test.com", "pwd")
    assert len(smtp_inst.sent) == 1
    msg = smtp_inst.sent[0]
    assert msg["Subject"] == "hello"
    assert "a@test.com" in msg["To"]


def test_send_email_wraps_smtp_errors() -> None:
    def failing_factory(host: str, port: int) -> Any:
        raise OSError("connection refused")

    cfg = EmailConfig(
        smtp_host="x",
        smtp_port=465,
        username="u",
        password="p",
        from_addr="a@b",
        to_addrs=["c@d"],
    )
    with pytest.raises(NotifyError):
        send_email(config=cfg, subject="t", body="b", smtp_factory=failing_factory)


# ---------------------------------------------------------------------------
# dingtalk
# ---------------------------------------------------------------------------


def test_signed_url_includes_timestamp_and_sign() -> None:
    url = _signed_url("https://example.com/webhook?token=abc", "SECRET")
    assert "timestamp=" in url
    assert "sign=" in url


def test_send_text_calls_http() -> None:
    sent: list[tuple[str, dict]] = []

    def fake_http(url: str, payload: dict) -> int:
        sent.append((url, payload))
        return 200

    cfg = DingTalkConfig(webhook_url="https://example.com/wh", secret="S")
    send_text(cfg, "hello", http_send=fake_http)
    assert len(sent) == 1
    url, payload = sent[0]
    assert "timestamp=" in url
    assert payload["msgtype"] == "text"
    assert payload["text"]["content"] == "hello"


def test_send_text_at_options() -> None:
    sent: list[tuple[str, dict]] = []

    def fake(url: str, payload: dict) -> int:
        sent.append((url, payload))
        return 200

    cfg = DingTalkConfig(webhook_url="https://example.com/wh")
    send_text(cfg, "x", at_mobiles=["13800000000"], at_all=True, http_send=fake)
    assert sent[0][1]["at"] == {"atMobiles": ["13800000000"], "isAtAll": True}


def test_send_text_raises_on_4xx() -> None:
    def fake(url: str, payload: dict) -> int:
        return 401

    cfg = DingTalkConfig(webhook_url="https://example.com/wh")
    with pytest.raises(NotifyError):
        send_text(cfg, "x", http_send=fake)


def test_send_markdown_payload() -> None:
    captured: list[tuple[str, dict]] = []

    def fake(url: str, payload: dict) -> int:
        captured.append((url, payload))
        return 200

    cfg = DingTalkConfig(webhook_url="https://example.com/wh")
    send_markdown(cfg, "标题", "## 内容\n- a\n- b", http_send=fake)
    assert captured[0][1]["msgtype"] == "markdown"
    assert captured[0][1]["markdown"]["title"] == "标题"
