"""Reset and verification tokens are stored hashed and still work from the emailed link."""
from datetime import datetime, timedelta

from app import db
from app.models.user import User


def _capture_reset_url(monkeypatch):
    sent = {}
    monkeypatch.setattr('app.api.auth.send_password_reset_email',
                        lambda user, url: sent.setdefault('url', url))
    return sent


def test_reset_token_is_stored_hashed_and_works_once(client, make_user, monkeypatch):
    user, _ = make_user(email='owner@example.com', password='old password 1')
    sent = _capture_reset_url(monkeypatch)

    assert client.post('/api/auth/forgot-password', json={'email': 'owner@example.com'}).status_code == 200
    raw = sent['url'].split('token=')[1]
    db.session.refresh(user)
    assert user.reset_token and user.reset_token != raw
    assert raw not in user.reset_token

    res = client.post('/api/auth/reset-password', json={'token': raw, 'password': 'new password 2'})
    assert res.status_code == 200
    assert client.post('/api/auth/login', json={'email': 'owner@example.com',
                                                 'password': 'new password 2'}).status_code == 200
    again = client.post('/api/auth/reset-password', json={'token': raw, 'password': 'another pw 3'})
    assert again.status_code == 400


def test_the_stored_hash_is_not_a_valid_token(client, make_user, monkeypatch):
    user, _ = make_user(email='owner@example.com')
    _capture_reset_url(monkeypatch)
    client.post('/api/auth/forgot-password', json={'email': 'owner@example.com'})
    db.session.refresh(user)
    res = client.post('/api/auth/reset-password', json={'token': user.reset_token, 'password': 'new password 2'})
    assert res.status_code == 400


def test_verification_token_is_stored_hashed(client, monkeypatch):
    sent = {}
    monkeypatch.setattr('app.api.auth.send_verification_email', lambda user, url: sent.setdefault('url', url))
    monkeypatch.setattr('app.api.auth.send_welcome_email', lambda user: None)
    user = User(email='new@example.com', email_verified=False)
    user.password = 'some password'
    db.session.add(user)
    db.session.commit()

    assert client.post('/api/auth/resend-verification', json={'email': 'new@example.com'}).status_code == 200
    raw = sent['url'].split('token=')[1]
    db.session.refresh(user)
    assert user.verification_token != raw

    assert client.post('/api/auth/verify-email', json={'token': raw}).status_code == 200
    db.session.refresh(user)
    assert user.email_verified is True
