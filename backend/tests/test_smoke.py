"""Smoke tests: the app starts, answers its health check and signs a user in."""


def test_health(client):
    res = client.get('/health')
    assert res.status_code == 200
    assert res.get_json()['status'] == 'healthy'


def test_first_user_can_register_and_sign_in(client):
    res = client.post('/api/auth/register', json={
        'email': 'first@example.com', 'password': 'a long enough password',
    })
    assert res.status_code == 201
    assert res.get_json()['access_token']

    res = client.post('/api/auth/login', json={
        'email': 'first@example.com', 'password': 'a long enough password',
    })
    assert res.status_code == 200
    token = res.get_json()['access_token']

    res = client.get('/api/auth/me', headers={'Authorization': f'Bearer {token}'})
    assert res.status_code == 200
    assert res.get_json()['email'] == 'first@example.com'


def test_second_sign_up_is_closed_by_default(client, make_user):
    make_user()
    res = client.post('/api/auth/register', json={
        'email': 'second@example.com', 'password': 'a long enough password',
    })
    assert res.status_code == 403


def test_wrong_password_is_refused(client, make_user):
    make_user(email='owner@example.com', password='right password here')
    res = client.post('/api/auth/login', json={
        'email': 'owner@example.com', 'password': 'wrong password here',
    })
    assert res.status_code == 401


def test_property_list_needs_sign_in(client):
    assert client.get('/api/properties/').status_code == 401


def test_owner_sees_own_property(client, make_user, make_property):
    user, headers = make_user()
    make_property(user)
    res = client.get('/api/properties/', headers=headers)
    assert res.status_code == 200


def test_database_location_in_logs_has_no_credentials():
    from app import safe_db_location
    shown = safe_db_location('postgresql://propertypal:s3cret-pass@db:5432/propertypal')
    assert 's3cret-pass' not in shown
    assert 'propertypal@' not in shown
    assert shown == 'postgresql://db:5432/propertypal'
    assert safe_db_location('sqlite://') == 'sqlite'
