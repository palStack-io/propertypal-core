"""Sign-in, sign-up and reset endpoints are rate-limited per client address."""


def _login(client, ip='203.0.113.10', password='wrong password'):
    return client.post('/api/auth/login', json={'email': 'owner@example.com', 'password': password},
                       headers={'X-Forwarded-For': ip})


def test_login_is_limited_after_ten_tries_a_minute(client, make_user):
    make_user(email='owner@example.com')
    codes = [_login(client).status_code for _ in range(10)]
    assert codes == [401] * 10
    assert _login(client).status_code == 429


def test_limit_is_per_client_address(client, make_user):
    make_user(email='owner@example.com')
    for _ in range(11):
        _login(client, ip='203.0.113.10')
    assert _login(client, ip='203.0.113.10').status_code == 429
    assert _login(client, ip='198.51.100.7').status_code == 401


def test_forgot_password_is_limited(client):
    codes = [client.post('/api/auth/forgot-password', json={'email': 'x@example.com'}).status_code
             for _ in range(6)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429


def test_reset_password_is_limited(client):
    codes = [client.post('/api/auth/reset-password', json={'token': 'nope', 'password': 'long enough pw'}).status_code
             for _ in range(6)]
    assert codes[5] == 429
