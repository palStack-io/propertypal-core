"""Changing the account email waits for the new address to be confirmed.

Until the link is opened, the old address stays the sign-in address, so a typo
or mail that never arrives cannot lock the owner out.
"""
from app import db
from app.models.user import User
from app.services import email_service


def _change(client, headers, email='new@example.com'):
    return client.put('/api/users/profile', headers=headers,
                      json={'email': email, 'current_password': 'first password'})


def _login(client, email):
    return client.post('/api/auth/login', json={'email': email, 'password': 'first password'})


def _with_mail(app, monkeypatch):
    app.config['MAIL_DEFAULT_SENDER'] = 'propertypal@example.com'
    app.config['SKIP_EMAIL_VERIFICATION'] = False
    sent = []
    monkeypatch.setattr(email_service.mail, 'send', lambda msg: sent.append(msg))
    return sent


def _token(message):
    return message.html.split('token=')[1].split('"')[0]


def test_with_mail_the_change_waits_for_the_link(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 200
    body = res.get_json()
    assert body['verification_sent'] is True
    assert body['user']['email'] == 'owner@example.com'
    assert body['user']['pending_email'] == 'new@example.com'
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.email_verified is True
    assert user.pending_email == 'new@example.com'
    assert [m.recipients for m in sent] == [['new@example.com']]
    token = _token(sent[0])
    assert user.pending_email_token not in (None, token)  # stored hashed

    # The old address still signs in; the new one does not yet
    assert _login(client, 'owner@example.com').status_code == 200
    assert _login(client, 'new@example.com').status_code == 401

    assert client.post('/api/auth/verify-email', json={'token': token}).status_code == 200
    db.session.refresh(user)
    assert user.email == 'new@example.com' and user.email_verified is True
    assert user.pending_email is None
    assert _login(client, 'new@example.com').status_code == 200
    assert _login(client, 'owner@example.com').status_code == 401


def test_mail_that_cannot_be_sent_is_reported_and_changes_nothing(app, client, make_user, monkeypatch):
    app.config['MAIL_DEFAULT_SENDER'] = 'propertypal@example.com'

    def refuse(msg):
        raise ConnectionRefusedError('no mail server')

    monkeypatch.setattr(email_service.mail, 'send', refuse)
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 502
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.pending_email is None
    assert user.verification_token is None
    assert _login(client, 'owner@example.com').status_code == 200


def test_a_change_clears_an_outstanding_password_reset(app, client, make_user, monkeypatch):
    _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    user.reset_token = 'hashed-reset-token'
    db.session.commit()

    assert _change(client, headers).status_code == 200
    db.session.refresh(user)
    assert user.reset_token is None and user.reset_token_expiry is None


def test_an_address_in_use_in_any_case_is_refused(app, client, make_user, monkeypatch):
    _with_mail(app, monkeypatch)
    make_user(email='taken@example.com')
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers, email='Taken@Example.com')

    assert res.status_code == 400
    db.session.refresh(user)
    assert user.pending_email is None


def test_an_address_taken_before_confirmation_is_refused_then(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    assert _change(client, headers).status_code == 200
    make_user(email='NEW@example.com')

    res = client.post('/api/auth/verify-email', json={'token': _token(sent[0])})

    assert res.status_code == 409
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.pending_email is None


def test_without_mail_and_verification_skipped_it_applies_at_once(app, client, make_user, monkeypatch):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = None
    app.config['SKIP_EMAIL_VERIFICATION'] = True
    monkeypatch.setattr(email_service.mail, 'send',
                        lambda *a: (_ for _ in ()).throw(AssertionError('no mail expected')))
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 200 and res.get_json()['verification_sent'] is False
    assert res.get_json()['user']['email'] == 'new@example.com'
    db.session.refresh(user)
    assert user.email == 'new@example.com' and user.pending_email is None
    # Signing in still works, because verification is skipped on this server
    assert _login(client, 'new@example.com').status_code == 200


def test_without_mail_and_verification_required_it_is_refused(app, client, make_user):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = None
    app.config['SKIP_EMAIL_VERIFICATION'] = False
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 400
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.email_verified is True
    assert user.pending_email is None


def test_a_token_for_the_current_address_does_not_confirm_the_pending_one(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    user.email_verified = False  # an account still confirming its own address
    db.session.commit()
    app.config['SKIP_EMAIL_VERIFICATION'] = True
    assert _change(client, headers).status_code == 200
    app.config['SKIP_EMAIL_VERIFICATION'] = False
    monkeypatch.setattr('app.api.auth.send_verification_email',
                        lambda u, url, **kw: sent.append(type('M', (), {'html': f'token={url.split("token=")[1]}"',
                                                                         'recipients': [u.email]})()))
    # A new link for the current address
    assert client.post('/api/auth/resend-verification',
                       json={'email': 'owner@example.com'}).status_code == 200
    assert sent[-1].recipients == ['owner@example.com']

    assert client.post('/api/auth/verify-email', json={'token': _token(sent[-1])}).status_code == 200

    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.email_verified is True
    assert user.pending_email == 'new@example.com'


def test_a_second_change_retires_the_first_link(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    assert _change(client, headers, email='first@example.com').status_code == 200
    assert _change(client, headers, email='second@example.com').status_code == 200
    first, second = _token(sent[0]), _token(sent[1])

    assert client.post('/api/auth/verify-email', json={'token': first}).status_code == 400
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.pending_email == 'second@example.com'

    assert client.post('/api/auth/verify-email', json={'token': second}).status_code == 200
    db.session.refresh(user)
    assert user.email == 'second@example.com' and user.pending_email is None


def test_confirming_a_new_address_retires_an_older_link_for_the_old_one(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    user.verification_token = 'hash-of-an-older-link'
    db.session.commit()
    assert _change(client, headers).status_code == 200
    assert client.post('/api/auth/verify-email', json={'token': _token(sent[0])}).status_code == 200
    db.session.refresh(user)
    assert user.verification_token is None and user.verification_token_expiry is None


def test_the_profile_shows_a_pending_address(app, client, make_user, monkeypatch):
    _with_mail(app, monkeypatch)
    user, headers = make_user(email='owner@example.com', password='first password')
    assert _change(client, headers).status_code == 200

    body = client.get('/api/users/profile', headers=headers).get_json()

    assert body['email'] == 'owner@example.com'
    assert body['pending_email'] == 'new@example.com'
    assert body['email_verified'] is True


def test_a_trailing_slash_on_the_frontend_address_is_not_doubled(app, client, make_user, monkeypatch):
    sent = _with_mail(app, monkeypatch)
    app.config['FRONTEND_URL'] = 'https://home.example.com/'
    user, headers = make_user(email='owner@example.com', password='first password')
    assert _change(client, headers).status_code == 200
    assert 'https://home.example.com/verify-email?token=' in sent[0].html
