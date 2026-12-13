"""A password reset or change ends existing sessions; an email change needs the password."""
from flask_jwt_extended import create_access_token

from app import db


def _login(client, email='owner@example.com', password='first password'):
    body = client.post('/api/auth/login', json={'email': email, 'password': password}).get_json()
    return body['access_token'], body['refresh_token']


def _bearer(token):
    return {'Authorization': f'Bearer {token}'}


def test_password_change_ends_other_sessions_and_keeps_this_one(client, make_user):
    make_user(email='owner@example.com', password='first password')
    other_access, other_refresh = _login(client)
    mine_access, _ = _login(client)

    res = client.put('/api/users/password', headers=_bearer(mine_access),
                     json={'current_password': 'first password', 'new_password': 'second password'})
    assert res.status_code == 200
    new_access = res.get_json()['access_token']

    assert client.get('/api/auth/me', headers=_bearer(other_access)).status_code == 401
    assert client.post('/api/auth/refresh', headers=_bearer(other_refresh)).status_code == 401
    assert client.get('/api/auth/me', headers=_bearer(new_access)).status_code == 200


def test_password_reset_ends_existing_sessions(client, make_user, monkeypatch):
    make_user(email='owner@example.com', password='first password')
    access, refresh = _login(client)
    sent = {}
    monkeypatch.setattr('app.api.auth.send_password_reset_email', lambda user, url: sent.setdefault('url', url))
    client.post('/api/auth/forgot-password', json={'email': 'owner@example.com'})
    token = sent['url'].split('token=')[1]

    assert client.post('/api/auth/reset-password',
                       json={'token': token, 'password': 'reset password'}).status_code == 200

    assert client.get('/api/auth/me', headers=_bearer(access)).status_code == 401
    assert client.post('/api/auth/refresh', headers=_bearer(refresh)).status_code == 401
    new_access, _ = _login(client, password='reset password')
    assert client.get('/api/auth/me', headers=_bearer(new_access)).status_code == 200


def test_refresh_still_works_without_a_password_change(client, make_user):
    make_user(email='owner@example.com', password='first password')
    _, refresh = _login(client)
    res = client.post('/api/auth/refresh', headers=_bearer(refresh))
    assert res.status_code == 200
    assert client.get('/api/auth/me', headers=_bearer(res.get_json()['access_token'])).status_code == 200


def test_token_without_a_fingerprint_is_refused(app, client, make_user):
    """Tokens issued before the upgrade carry no fingerprint."""
    user, _ = make_user()
    old_style = create_access_token(identity=str(user.id), additional_claims={'pwd': None})
    assert client.get('/api/auth/me', headers=_bearer(old_style)).status_code == 401


def test_token_for_a_deleted_account_is_refused(app, client, make_user):
    user, headers = make_user()
    db.session.delete(user)
    db.session.commit()
    assert client.get('/api/auth/me', headers=headers).status_code == 401


def test_email_change_needs_the_current_password(app, client, make_user):
    app.config['SKIP_EMAIL_VERIFICATION'] = True  # no mail in tests; see test_email_change_verification
    _, headers = make_user(email='owner@example.com', password='first password')

    res = client.put('/api/users/profile', headers=headers, json={'email': 'new@example.com'})
    assert res.status_code == 403
    res = client.put('/api/users/profile', headers=headers,
                     json={'email': 'new@example.com', 'current_password': 'wrong password'})
    assert res.status_code == 403
    assert client.get('/api/users/profile', headers=headers).get_json()['email'] == 'owner@example.com'

    res = client.put('/api/users/profile', headers=headers,
                     json={'email': 'new@example.com', 'current_password': 'first password'})
    assert res.status_code == 200
    assert res.get_json()['user']['email'] == 'new@example.com'


def test_other_profile_fields_need_no_password(client, make_user):
    _, headers = make_user(email='owner@example.com')
    res = client.put('/api/users/profile', headers=headers,
                     json={'email': 'owner@example.com', 'first_name': 'Sam'})
    assert res.status_code == 200
    assert res.get_json()['user']['first_name'] == 'Sam'


def test_an_empty_or_missing_email_is_refused(client, make_user):
    _, headers = make_user(email='owner@example.com', password='first password')
    for bad in ('', None, 'not-an-address'):
        res = client.put('/api/users/profile', headers=headers,
                         json={'email': bad, 'current_password': 'first password'})
        assert res.status_code == 400
    assert client.get('/api/users/profile', headers=headers).get_json()['email'] == 'owner@example.com'


def test_password_guesses_on_the_settings_endpoints_are_limited(client, make_user):
    _, headers = make_user(email='owner@example.com', password='first password')
    codes = [client.put('/api/users/password', headers=headers,
                        json={'current_password': 'wrong guess', 'new_password': 'another password'}).status_code
             for _ in range(11)]
    assert codes[:10] == [403] * 10
    assert codes[10] == 429
