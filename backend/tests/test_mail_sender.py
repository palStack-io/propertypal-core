"""Mail is sent from the configured address, never from a built-in one."""
import pytest

from app.services import email_service


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, 'send_async_email', lambda app, msg: sent.append(msg))
    return sent


def test_no_sender_configured_sends_nothing(app, outbox):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = None
    assert email_service.send_email('Hello', ['to@example.com'], '<p>Hi</p>') is False
    assert outbox == []


def test_falls_back_to_the_smtp_user_name(app, outbox):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = 'me@example.org'
    assert email_service.send_email('Hello', ['to@example.com'], '<p>Hi</p>') is True
    import time
    for _ in range(50):
        if outbox:
            break
        time.sleep(0.01)
    assert outbox[0].sender == 'me@example.org'


def test_config_has_no_built_in_sender(monkeypatch):
    import importlib
    import config
    monkeypatch.delenv('MAIL_DEFAULT_SENDER', raising=False)
    monkeypatch.delenv('MAIL_USERNAME', raising=False)
    reloaded = importlib.reload(config)
    try:
        assert reloaded.Config.MAIL_DEFAULT_SENDER is None
    finally:
        importlib.reload(config)
