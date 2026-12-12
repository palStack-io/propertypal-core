"""The Home Assistant endpoints answer with an API key, as the docs describe."""
import pytest

from app import db
from app.models.api_key import APIKey


@pytest.fixture
def api_key(make_user, make_property):
    user, _ = make_user()
    prop = make_property(user, address='12 Example Lane')
    raw = APIKey.generate_key()
    db.session.add(APIKey(user_id=user.id, name='Home Assistant', key_hash=APIKey.hash_key(raw),
                          key_prefix=raw[:10], scopes='read:maintenance,write:maintenance'))
    db.session.commit()
    return {'X-API-Key': raw}, prop


def test_properties(client, api_key):
    headers, prop = api_key
    res = client.get('/api/integrations/ha/properties', headers=headers)
    assert res.status_code == 200
    assert res.get_json()['properties'][0]['zip_code'] == prop.zip


def test_task_round_trip(client, api_key):
    headers, prop = api_key
    res = client.post('/api/integrations/ha/maintenance', headers=headers, json={
        'title': 'Replace HVAC filter', 'priority': 'medium', 'property_id': prop.id})
    assert res.status_code == 201
    task_id = res.get_json()['task']['id']

    listed = client.get('/api/integrations/ha/maintenance', headers=headers).get_json()
    assert listed['count'] == 1 and listed['tasks'][0]['title'] == 'Replace HVAC filter'

    assert client.put(f'/api/integrations/ha/maintenance/{task_id}', headers=headers,
                      json={'status': 'completed'}).status_code == 200
    assert client.delete(f'/api/integrations/ha/maintenance/{task_id}', headers=headers).status_code == 200


def test_read_only_key_cannot_write(client, make_user):
    user, _ = make_user(email='ro@example.com')
    raw = APIKey.generate_key()
    db.session.add(APIKey(user_id=user.id, name='Read only', key_hash=APIKey.hash_key(raw),
                          key_prefix=raw[:10], scopes='read:maintenance'))
    db.session.commit()
    res = client.post('/api/integrations/ha/maintenance', headers={'X-API-Key': raw}, json={'title': 'x'})
    assert res.status_code == 403
