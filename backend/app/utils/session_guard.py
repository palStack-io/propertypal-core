"""End every session when an account's password changes.

Each access and refresh token carries a short fingerprint of the account's
password hash. A token whose fingerprint no longer matches (the password was
reset or changed since it was issued) or whose account is gone is treated as
revoked. Tokens issued before this check existed carry no fingerprint and are
refused too, so everyone signs in once after upgrading.
"""
import hashlib

CLAIM = 'pwd'


def password_fingerprint(user):
    return hashlib.sha256((user.password_hash or '').encode()).hexdigest()[:16]


def _load_user(identity):
    from app import db
    from app.models.user import User
    try:
        return db.session.get(User, int(identity))
    except (TypeError, ValueError):
        return None


def init_session_guard(jwt):
    @jwt.additional_claims_loader
    def add_password_fingerprint(identity):
        user = _load_user(identity)
        return {CLAIM: password_fingerprint(user)} if user else {}

    @jwt.token_in_blocklist_loader
    def token_is_revoked(_jwt_header, jwt_payload):
        user = _load_user(jwt_payload.get('sub'))
        return user is None or jwt_payload.get(CLAIM) != password_fingerprint(user)
