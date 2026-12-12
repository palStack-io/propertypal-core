"""Shared pytest fixtures for the propertyPal Core backend.

The suite runs against an in-memory SQLite database by default, so it needs no
services. Set TEST_DATABASE_URL to a throwaway Postgres database to run the same
tests, migrations included, against Postgres (CI does both).
"""
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# create_app reads these straight from the environment; keep a developer's shell
# or .env from pointing the tests at a real database or turning on demo seeding.
for _name in ('SQLALCHEMY_DATABASE_URI', 'DATABASE_URL', 'DEMO_MODE', 'ALLOW_REGISTRATION'):
    os.environ.pop(_name, None)

from config import Config  # noqa: E402


class TestConfig(Config):
    TESTING = True
    DEBUG = False
    SECRET_KEY = 'test-secret-key-' + 'x' * 32
    JWT_SECRET_KEY = 'test-jwt-secret-' + 'y' * 32
    SQLALCHEMY_DATABASE_URI = os.environ.get('TEST_DATABASE_URL', 'sqlite://')
    MAIL_SUPPRESS_SEND = True
    SKIP_EMAIL_VERIFICATION = False


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('UPLOAD_FOLDER', str(tmp_path / 'uploads'))
    from app import create_app, db

    from app import limiter

    app = create_app(TestConfig)
    limiter.reset()
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Create a verified user and return (user, auth headers)."""
    from flask_jwt_extended import create_access_token
    from app import db
    from app.models.user import User

    def _make(email='owner@example.com', password='correct horse battery'):
        user = User(email=email, first_name='Test', last_name='User', email_verified=True)
        user.password = password
        db.session.add(user)
        db.session.commit()
        token = create_access_token(identity=str(user.id))
        return user, {'Authorization': f'Bearer {token}'}

    return _make


@pytest.fixture
def make_property(app):
    from app import db
    from app.models.property import Property

    def _make(user, address='1 Test Street'):
        prop = Property(user_id=user.id, address=address, city='Testville', state='MA',
                        zip='01000', property_type='residential')
        db.session.add(prop)
        db.session.commit()
        return prop

    return _make
