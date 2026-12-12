"""New passwords must be at least 8 characters, wherever they are set."""


def test_sign_up_refuses_a_short_password(client):
    res = client.post('/api/auth/register', json={'email': 'first@example.com', 'password': 'short'})
    assert res.status_code == 400
    assert '8 characters' in res.get_json()['error']


def test_reset_refuses_a_short_password(client):
    res = client.post('/api/auth/reset-password', json={'token': 'anything', 'password': 'short'})
    assert res.status_code == 400
    assert '8 characters' in res.get_json()['error']


def test_password_change_refuses_a_short_password(client, make_user):
    _, headers = make_user(password='current password')
    res = client.put('/api/users/password', headers=headers,
                     json={'current_password': 'current password', 'new_password': 'short'})
    assert res.status_code == 400


def test_password_change_accepts_a_long_password(client, make_user):
    _, headers = make_user(password='current password')
    res = client.put('/api/users/password', headers=headers,
                     json={'current_password': 'current password', 'new_password': 'a new long password'})
    assert res.status_code == 200
