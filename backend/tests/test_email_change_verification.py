"""Changing the account email clears the verified state of the old address."""
from app import db
from app.models.user import User


def _change(client, headers, email='new@example.com'):
    return client.put('/api/users/profile', headers=headers,
                      json={'email': email, 'current_password': 'first password'})


def test_with_mail_a_link_goes_to_the_new_address(app, client, make_user, monkeypatch):
    app.config['MAIL_DEFAULT_SENDER'] = 'propertypal@example.com'
    sent = {}
    monkeypatch.setattr('app.api.users.send_verification_email',
                        lambda user, url: sent.update(to=user.email, url=url))
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 200
    assert res.get_json()['verification_sent'] is True
    db.session.refresh(user)
    assert user.email == 'new@example.com' and user.email_verified is False
    assert sent['to'] == 'new@example.com'
    token = sent['url'].split('token=')[1]
    assert user.verification_token != token  # stored hashed
    assert client.post('/api/auth/verify-email', json={'token': token}).status_code == 200
    db.session.refresh(user)
    assert user.email_verified is True


def test_without_mail_and_verification_skipped_it_only_clears(app, client, make_user, monkeypatch):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = None
    app.config['SKIP_EMAIL_VERIFICATION'] = True
    monkeypatch.setattr('app.api.users.send_verification_email',
                        lambda *a: (_ for _ in ()).throw(AssertionError('no mail expected')))
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 200 and res.get_json()['verification_sent'] is False
    db.session.refresh(user)
    assert user.email == 'new@example.com' and user.email_verified is False
    # Signing in still works, because verification is skipped on this server
    assert client.post('/api/auth/login', json={'email': 'new@example.com',
                                                'password': 'first password'}).status_code == 200


def test_without_mail_and_verification_required_it_is_refused(app, client, make_user):
    app.config['MAIL_DEFAULT_SENDER'] = None
    app.config['MAIL_USERNAME'] = None
    app.config['SKIP_EMAIL_VERIFICATION'] = False
    user, headers = make_user(email='owner@example.com', password='first password')

    res = _change(client, headers)

    assert res.status_code == 400
    db.session.refresh(user)
    assert user.email == 'owner@example.com' and user.email_verified is True
