"""A checklist item can only be attached to a property its author owns."""
import pytest

from app.models.maintenance_checklist import MaintenanceChecklistItem


@pytest.fixture
def two_owners(make_user, make_property):
    alice, alice_headers = make_user(email='alice@example.com')
    bob, bob_headers = make_user(email='bob@example.com')
    alice_home = make_property(alice, address='1 Alice Road')
    bob_home = make_property(bob, address='2 Bob Road')
    return {
        'alice': (alice, alice_headers, alice_home),
        'bob': (bob, bob_headers, bob_home),
    }


def test_create_on_someone_elses_property_is_refused(client, two_owners):
    _, alice_headers, _ = two_owners['alice']
    _, _, bob_home = two_owners['bob']
    res = client.post('/api/maintenance/checklist/', headers=alice_headers, json={
        'task': 'Not mine', 'season': 'Spring', 'property_id': bob_home.id,
    })
    assert res.status_code == 404
    assert MaintenanceChecklistItem.query.filter_by(property_id=bob_home.id).count() == 0


def test_create_on_own_property_works(client, two_owners):
    _, alice_headers, alice_home = two_owners['alice']
    res = client.post('/api/maintenance/checklist/', headers=alice_headers, json={
        'task': 'Clean gutters', 'season': 'Fall', 'property_id': alice_home.id,
    })
    assert res.status_code == 201
    assert res.get_json()['property_id'] == alice_home.id


def test_create_without_a_property_works(client, two_owners):
    _, alice_headers, _ = two_owners['alice']
    res = client.post('/api/maintenance/checklist/', headers=alice_headers, json={
        'task': 'General task', 'season': 'Winter',
    })
    assert res.status_code == 201


def test_moving_an_item_to_someone_elses_property_is_refused(client, two_owners):
    _, alice_headers, alice_home = two_owners['alice']
    _, _, bob_home = two_owners['bob']
    item_id = client.post('/api/maintenance/checklist/', headers=alice_headers, json={
        'task': 'Mine', 'season': 'Spring', 'property_id': alice_home.id,
    }).get_json()['id']

    res = client.put(f'/api/maintenance/checklist/{item_id}', headers=alice_headers,
                     json={'property_id': bob_home.id})
    assert res.status_code == 404
    assert MaintenanceChecklistItem.query.get(item_id).property_id == alice_home.id


def test_reset_for_someone_elses_property_is_refused(client, two_owners):
    _, alice_headers, _ = two_owners['alice']
    _, _, bob_home = two_owners['bob']
    res = client.post(f'/api/maintenance/checklist/reset/Spring?property_id={bob_home.id}',
                      headers=alice_headers)
    assert res.status_code == 404
    assert MaintenanceChecklistItem.query.filter_by(property_id=bob_home.id).count() == 0


def test_listing_someone_elses_property_is_refused(client, two_owners):
    _, alice_headers, _ = two_owners['alice']
    _, _, bob_home = two_owners['bob']
    assert client.get(f'/api/maintenance/checklist/Spring?property_id={bob_home.id}',
                      headers=alice_headers).status_code == 404
    assert client.get(f'/api/maintenance/checklist/?property_id={bob_home.id}',
                      headers=alice_headers).status_code == 404


def test_other_peoples_items_are_not_listed_on_a_property(app, client, two_owners):
    """Items written onto a property by another account before this fix stay hidden."""
    from app import db
    alice, alice_headers, alice_home = two_owners['alice']
    bob, _, _ = two_owners['bob']
    db.session.add(MaintenanceChecklistItem(user_id=bob.id, property_id=alice_home.id,
                                            task='Planted', season='Summer', is_default=False))
    db.session.commit()

    listed = client.get(f'/api/maintenance/checklist/Summer?property_id={alice_home.id}',
                        headers=alice_headers).get_json()
    assert 'Planted' not in [item['task'] for item in listed]
    grouped = client.get(f'/api/maintenance/checklist/?property_id={alice_home.id}',
                         headers=alice_headers).get_json()
    assert 'Planted' not in [item['task'] for item in grouped['Summer']]


def test_an_empty_property_id_means_no_property(client, two_owners):
    _, alice_headers, _ = two_owners['alice']
    res = client.post('/api/maintenance/checklist/', headers=alice_headers, json={
        'task': 'General task', 'season': 'Winter', 'property_id': '',
    })
    assert res.status_code == 201
    assert res.get_json()['property_id'] is None
