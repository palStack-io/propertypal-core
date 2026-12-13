"""The migrations bring every known shape of an existing database up to date.

Runs on SQLite by default and on Postgres when TEST_DATABASE_URL points at one.
"""
import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from tests.conftest import TestConfig

HEAD = '0004_users_pending_email'


@pytest.fixture
def bare_app(tmp_path, monkeypatch):
    """An app whose database starts with no tables at all."""
    monkeypatch.setenv('UPLOAD_FOLDER', str(tmp_path / 'uploads'))
    from app import create_app, db

    app = create_app(TestConfig)
    with app.app_context():
        _drop_everything(db.engine)
        yield app
        db.session.remove()
        _drop_everything(db.engine)


def _drop_everything(engine):
    meta = sa.MetaData()
    meta.reflect(bind=engine)
    meta.drop_all(bind=engine)


def _schema_drift(engine, metadata):
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={'compare_type': True})
        diffs = compare_metadata(context, metadata)
    # Tables left by older versions (tenants and friends) are kept on purpose.
    return [d for d in diffs if not (isinstance(d, tuple) and d[0] == 'remove_table')
            and not (isinstance(d, tuple) and d[0] == 'remove_column')]


def _current_revision(engine):
    with engine.connect() as conn:
        return conn.execute(sa.text('SELECT version_num FROM alembic_version')).scalar()


def _seed_owner(engine):
    with engine.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO users (id, email, password_hash, email_verified) "
            "VALUES (1, 'owner@example.com', 'x', true)"))
        conn.execute(sa.text(
            "INSERT INTO properties (id, user_id, address, city, state, zip, property_type) "
            "VALUES (1, 1, '1 Test Street', 'Testville', 'MA', '01000', 'residential')"))


def _upgrade(app):
    from app.db_setup import upgrade_database
    upgrade_database(app, log=lambda *_: None)


def test_empty_database_gets_the_full_schema(bare_app):
    from app import db
    _upgrade(bare_app)
    assert _current_revision(db.engine) == HEAD
    assert _schema_drift(db.engine, db.metadata) == []


def test_current_install_without_history_is_adopted(bare_app):
    """Made by create_all with today's models, no alembic_version table."""
    from app import db
    db.create_all()
    _seed_owner(db.engine)

    _upgrade(bare_app)

    assert _current_revision(db.engine) == HEAD
    assert _schema_drift(db.engine, db.metadata) == []
    with db.engine.connect() as conn:
        assert conn.execute(sa.text('SELECT address FROM properties')).scalar() == '1 Test Street'


def test_install_from_before_contractors_gets_the_table(bare_app):
    from app import db
    db.create_all()
    with db.engine.begin() as conn:
        conn.execute(sa.text('DROP TABLE contractors'))
    _seed_owner(db.engine)

    _upgrade(bare_app)

    assert sa.inspect(db.engine).has_table('contractors')
    assert _current_revision(db.engine) == HEAD
    assert _schema_drift(db.engine, db.metadata) == []
    with db.engine.connect() as conn:
        assert conn.execute(sa.text('SELECT email FROM users')).scalar() == 'owner@example.com'


def test_install_from_before_february_is_repaired_and_keeps_old_tables(bare_app):
    """No contractors, no users.is_admin, plus a table the models no longer have."""
    from app import db
    db.create_all()
    with db.engine.begin() as conn:
        conn.execute(sa.text('DROP TABLE contractors'))
        conn.execute(sa.text('ALTER TABLE users DROP COLUMN is_admin'))
        conn.execute(sa.text('CREATE TABLE tenants (id INTEGER PRIMARY KEY, name VARCHAR(50))'))
        conn.execute(sa.text("INSERT INTO tenants (id, name) VALUES (1, 'kept')"))
    _seed_owner(db.engine)

    _upgrade(bare_app)

    assert _current_revision(db.engine) == HEAD
    assert _schema_drift(db.engine, db.metadata) == []
    with db.engine.connect() as conn:
        assert conn.execute(sa.text('SELECT name FROM tenants')).scalar() == 'kept'
        assert conn.execute(sa.text('SELECT is_admin FROM users')).scalar() in (True, 1)


def test_unknown_revision_stops_the_upgrade_and_changes_nothing(bare_app):
    """A database a newer version already upgraded is not touched by this one."""
    from app import db
    from app.db_setup import UnknownRevisionError
    db.create_all()
    with db.engine.begin() as conn:
        conn.execute(sa.text('DROP TABLE contractors'))
        conn.execute(sa.text('CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)'))
        conn.execute(sa.text("INSERT INTO alembic_version VALUES ('a1b2c3d4e5f6')"))

    with pytest.raises(UnknownRevisionError):
        _upgrade(bare_app)

    assert _current_revision(db.engine) == 'a1b2c3d4e5f6'
    assert not sa.inspect(db.engine).has_table('contractors')


def test_upgrade_twice_is_a_no_op(bare_app):
    from app import db
    _upgrade(bare_app)
    _upgrade(bare_app)
    assert _current_revision(db.engine) == HEAD


def test_install_at_0003_gets_the_pending_email_columns(bare_app):
    """An install already upgraded to 0003 by the previous release."""
    from app import db
    db.create_all()
    with db.engine.begin() as conn:
        for col in ('pending_email_token_expiry', 'pending_email_token', 'pending_email'):
            conn.execute(sa.text(f'ALTER TABLE users DROP COLUMN {col}'))
        conn.execute(sa.text('CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)'))
        conn.execute(sa.text("INSERT INTO alembic_version VALUES ('0003_users_is_admin')"))
    _seed_owner(db.engine)

    _upgrade(bare_app)

    assert _current_revision(db.engine) == HEAD
    assert _schema_drift(db.engine, db.metadata) == []
    with db.engine.connect() as conn:
        assert conn.execute(sa.text('SELECT email FROM users')).scalar() == 'owner@example.com'
