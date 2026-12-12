"""Bring the database schema up to date. Run once at start-up by entrypoint.sh.

Every revision in migrations/versions checks what already exists before it
changes anything, so the same command works on an empty database, on an
install made by an older version (tables but no migration history), and on an
install that is already up to date.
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


def forget_unknown_revisions(engine, log=print):
    """Drop alembic_version rows that name a revision this code does not have.

    An old image shipped a helper that generated throwaway revisions; a database
    stamped with one would otherwise refuse to upgrade. Forgetting it is safe
    because every revision here checks before it acts.
    """
    if not sa.inspect(engine).has_table('alembic_version'):
        return []
    known = known_revisions()
    with engine.begin() as conn:
        rows = [r[0] for r in conn.execute(sa.text('SELECT version_num FROM alembic_version'))]
        unknown = [rev for rev in rows if rev not in known]
        for rev in unknown:
            conn.execute(sa.text('DELETE FROM alembic_version WHERE version_num = :rev'), {'rev': rev})
    if unknown:
        log(f"Forgot unknown migration revision(s) {', '.join(unknown)}; upgrading from the baseline")
    return unknown


def upgrade_database(app, log=print):
    from flask_migrate import upgrade
    from app import db

    with app.app_context():
        forget_unknown_revisions(db.engine, log=log)
        upgrade(directory=MIGRATIONS_DIR)
