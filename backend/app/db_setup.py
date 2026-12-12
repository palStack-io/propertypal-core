"""Bring the database schema up to date. Run once at start-up by entrypoint.sh.

Every revision in migrations/versions checks what already exists before it
changes anything, so the same command works on an empty database, on an
install made by an older version (tables but no migration history), and on an
install that is already up to date. A database stamped with a revision this
code does not know is left alone and start-up stops.
"""
import os

import sqlalchemy as sa
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'migrations')


def known_revisions():
    config = AlembicConfig(os.path.join(MIGRATIONS_DIR, 'alembic.ini'))
    config.set_main_option('script_location', MIGRATIONS_DIR)
    return {rev.revision for rev in ScriptDirectory.from_config(config).walk_revisions()}


class UnknownRevisionError(RuntimeError):
    pass


def check_revisions(engine):
    """Refuse to touch a database stamped with a revision this code does not have.

    That happens when an older image is started on a database a newer version
    has already upgraded. Upgrading anyway could undo or repeat newer changes,
    so start-up stops with an explanation instead.
    """
    if not sa.inspect(engine).has_table('alembic_version'):
        return
    known = known_revisions()
    with engine.connect() as conn:
        rows = [r[0] for r in conn.execute(sa.text('SELECT version_num FROM alembic_version'))]
    unknown = [rev for rev in rows if rev not in known]
    if unknown:
        raise UnknownRevisionError(
            f"The database is at migration {', '.join(unknown)}, which this version of propertyPal "
            "does not know. It was probably upgraded by a newer version: run that version, or restore "
            "a backup made before the upgrade. If you created that revision yourself and want this "
            "version to take over, delete the row from the alembic_version table and start again."
        )


def upgrade_database(app, log=print):
    from flask_migrate import upgrade
    from app import db

    with app.app_context():
        check_revisions(db.engine)
        upgrade(directory=MIGRATIONS_DIR)
