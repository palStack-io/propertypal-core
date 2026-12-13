"""Two sign-ups at the same moment cannot both become the first account."""
import os
import threading
import time

import pytest
from sqlalchemy import event

from app import db

needs_postgres = pytest.mark.skipif(not os.environ.get('TEST_DATABASE_URL'),
                                    reason='needs Postgres (TEST_DATABASE_URL)')


@needs_postgres
def test_only_one_of_two_simultaneous_sign_ups_succeeds(app):
    with app.app_context():
        engine = db.engine

    def slow_count(conn, cursor, statement, params, context, executemany):
        # Widen the gap between counting accounts and adding one.
        if statement.lstrip().upper().startswith('SELECT COUNT(*)') and 'users' in statement:
            time.sleep(0.5)

    event.listen(engine, 'before_cursor_execute', slow_count)
    barrier = threading.Barrier(2)
    results = []

    def sign_up(n):
        client = app.test_client()
        barrier.wait()
        res = client.post('/api/auth/register', json={
            'email': f'person{n}@example.com', 'password': 'long enough pw',
            'first_name': 'P', 'last_name': str(n)})
        results.append(res.status_code)

    try:
        threads = [threading.Thread(target=sign_up, args=(n,)) for n in (1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
    finally:
        event.remove(engine, 'before_cursor_execute', slow_count)

    assert sorted(results) == [201, 403]


def test_sign_up_takes_the_lock(client, monkeypatch):
    calls = []
    monkeypatch.setattr('app.api.auth._lock_registration', lambda: calls.append(1))
    client.post('/api/auth/register', json={'email': 'a@example.com', 'password': 'long enough pw'})
    assert calls == [1]
