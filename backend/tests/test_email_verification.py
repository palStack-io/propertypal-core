"""Email verification is skipped only when SKIP_EMAIL_VERIFICATION is set."""
import pytest

from app import db
from app.models.user import User


@pytest.fixture
def open_registration(monkeypatch, make_user):
    monkeypatch.setenv('ALLOW_REGISTRATION', 'true')
    make_user(email='owner@example.com')


def _register(client, email='added@example.com'):
    return client.post('/api/auth/register', json={'email': email, 'password': 'a long password'})


def test_first_account_is_signed_in_at_once(client):
    res = _register(client, email='first@example.com')
    assert res.status_code == 201
    body = res.get_json()
    assert body['is_first_user'] is True
    assert body['access_token']


def test_added_account_must_confirm_its_email(app, client, open_registration, monkeypatch):
    sent = []
    monkeypatch.setattr('app.api.auth.send_verification_email', lambda user, url: sent.append(url))
    app.config['SKIP_EMAIL_VERIFICATION'] = False

    res = _register(client)
    assert res.status_code == 201
    body = res.get_json()
    assert body['requires_email_verification'] is True
    assert 'access_token' not in body
    assert len(sent) == 1

    login = client.post('/api/auth/login', json={'email': 'added@example.com', 'password': 'a long password'})
    assert login.status_code == 401
    assert login.get_json()['email_verified'] is False


def test_added_account_is_trusted_when_skip_is_set(app, client, open_registration):
    app.config['SKIP_EMAIL_VERIFICATION'] = True
    res = _register(client)
    assert res.get_json()['access_token']
    assert User.query.filter_by(email='added@example.com').one().email_verified is True


@pytest.mark.parametrize('flag', ['DEBUG', 'DEMO_MODE'])
def test_debug_and_demo_flags_do_not_skip_verification(app, client, flag):
    app.config['SKIP_EMAIL_VERIFICATION'] = False
    app.config[flag] = True
    user = User(email='unverified@example.com', email_verified=False)
    user.password = 'a long password'
    db.session.add(user)
    db.session.commit()

    res = client.post('/api/auth/login', json={'email': 'unverified@example.com', 'password': 'a long password'})
    assert res.status_code == 401


def test_an_address_registered_in_another_letter_case_is_refused(client, open_registration):
    res = _register(client, email='Owner@Example.com')
    assert res.status_code == 409
    assert User.query.count() == 1
