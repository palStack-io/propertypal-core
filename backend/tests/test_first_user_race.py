"""Two sign-ups at the same moment cannot both become the first account.

On Postgres and on a SQLite file (each thread with its own connection).
"""
import os
import threading
import time

import pytest
from sqlalchemy import event

from app import db

needs_postgres = pytest.mark.skipif(not os.environ.get('TEST_DATABASE_URL'),
                                    reason='needs Postgres (TEST_DATABASE_URL)')


def _two_sign_ups_at_once(app):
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

    return sorted(results)


@needs_postgres
def test_only_one_of_two_simultaneous_sign_ups_succeeds(app):
    assert _two_sign_ups_at_once(app) == [201, 403]


def test_sign_up_takes_the_lock(client, monkeypatch):
    calls = []
    monkeypatch.setattr('app.api.auth._lock_registration', lambda: calls.append(1))
    client.post('/api/auth/register', json={'email': 'a@example.com', 'password': 'long enough pw'})
    assert calls == [1]


@pytest.fixture
def sqlite_file_app(tmp_path, monkeypatch):
    """An app on a SQLite file, where each thread has its own connection."""
    if os.environ.get('TEST_DATABASE_URL'):
        pytest.skip('SQLite only')
    monkeypatch.setenv('UPLOAD_FOLDER', str(tmp_path / 'uploads'))
    from app import create_app, limiter
    from tests.conftest import TestConfig

    class FileConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'race.db'}"

    app = create_app(FileConfig)
    limiter.reset()
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_sqlite_lets_only_one_of_two_simultaneous_sign_ups_succeed(sqlite_file_app):
    assert _two_sign_ups_at_once(sqlite_file_app) == [201, 403]
