from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from app.models.user import User
from app.models.settings import Settings
from app import db, limiter
from app.services.email_service import send_password_reset_email,send_welcome_email,send_verification_email
import hashlib
import os
import secrets
from datetime import datetime, timedelta
from sqlalchemy import func, text

# Create blueprint
auth_bp = Blueprint('auth', __name__)


MIN_PASSWORD_LENGTH = 8


def password_problem(password):
    """Return an error message when a new password is too short, else None."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters long"
    return None


def hash_token(token):
    """Reset and verification tokens are stored as SHA-256 hashes; the raw token only goes in the email."""
    return hashlib.sha256(token.encode()).hexdigest()

def email_taken(email, except_user_id=None):
    """True when another account already signs in with this address, in any letter case."""
    query = User.query.filter(func.lower(User.email) == email.lower())
    if except_user_id is not None:
        query = query.filter(User.id != except_user_id)
    return db.session.query(query.exists()).scalar()

# Only declare features that core actually supports. Any key absent here is treated
# as False by the client, so new premium features need no changes in core.
CORE_CAPABILITIES = {
    'server_type': 'core',
    'subscription_tier': None,
    'features': {
        'maintenance_to_expense': True,
    },
}


# Any fixed number; it names the lock that serialises sign-ups.
REGISTRATION_LOCK_KEY = 7310001


def _lock_registration():
    """Hold a database lock until this request's transaction ends.

    Sign-up reads how many accounts exist and then adds one. Without the lock,
    two sign-ups at the same moment could both see none and both become the
    first account. Postgres takes an advisory lock. SQLite takes its write lock
    now (BEGIN IMMEDIATE) instead of at the first insert, so the second sign-up
    waits here and then counts the first one's account. This must be the first
    statement of the request's transaction.
    """
    dialect = db.engine.dialect.name
    if dialect == 'postgresql':
        db.session.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': REGISTRATION_LOCK_KEY})
    elif dialect == 'sqlite':
        db.session.execute(text('BEGIN IMMEDIATE'))


@auth_bp.route('/register', methods=['POST'])
@limiter.limit("5 per minute")
def register():
    """Register a new user - PropertyPal Core (Single User)

    PropertyPal Core is a single-user application.
    Only the first user (property owner) can register.
    """
    data = request.get_json()

    # Check if required fields are provided
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({"error": "Email and password are required"}), 400

    problem = password_problem(data.get('password'))
    if problem:
        return jsonify({"error": problem}), 400

    _lock_registration()

    # Check if email already exists, in any letter case
    if email_taken(str(data.get('email')).strip()):
        return jsonify({"error": "Email already registered"}), 409

    # Check user count - block registration unless ALLOW_REGISTRATION is enabled
    existing_user_count = User.query.count()
    allow_registration = os.environ.get('ALLOW_REGISTRATION', 'false').lower() == 'true'
    if existing_user_count > 0 and not allow_registration:
        return jsonify({
            "error": "PropertyPal Core is a single-user application. Registration is closed.",
            "single_user_mode": True
        }), 403

    # The first account is the owner and is trusted as it is created. Accounts added
    # later (ALLOW_REGISTRATION=true) confirm their address by email unless
    # SKIP_EMAIL_VERIFICATION=true.
    is_first_user = existing_user_count == 0
    verified = is_first_user or current_app.config.get('SKIP_EMAIL_VERIFICATION', False)

    new_user = User(
        email=data.get('email'),
        first_name=data.get('first_name', 'Admin'),
        last_name=data.get('last_name', 'User'),
        phone=data.get('phone', ''),
        role='admin',
        is_admin=True,
        email_verified=verified,
    )
    new_user.password = data.get('password')

    verification_token = None
    if not verified:
        verification_token = secrets.token_urlsafe(32)
        new_user.verification_token = hash_token(verification_token)
        new_user.verification_token_expiry = datetime.utcnow() + timedelta(hours=24)

    db.session.add(new_user)
    db.session.commit()

    # Create default settings
    settings = Settings(user_id=new_user.id)
    db.session.add(settings)
    db.session.commit()

    if not verified:
        frontend_url = current_app.config.get('FRONTEND_URL', 'http://localhost:3000')
        send_verification_email(new_user, f"{frontend_url}/verify-email?token={verification_token}")
        return jsonify({
            "message": "Account created. Check your email for a link to confirm your address, then sign in.",
            "user_id": new_user.id,
            "is_first_user": False,
            "requires_property_setup": False,
            "requires_email_verification": True,
        }), 201

    # Sign the new account straight in
    access_token = create_access_token(identity=str(new_user.id))
    refresh_token = create_refresh_token(identity=str(new_user.id))

    return jsonify({
        "message": "Account created successfully. Please create your property.",
        "user_id": new_user.id,
        "is_first_user": is_first_user,
        "requires_property_setup": True,
        "access_token": access_token,
        "refresh_token": refresh_token
    }), 201

@auth_bp.route('/login', methods=['POST'])
@limiter.limit("10 per minute")
def login():
    """Authenticate user and return JWT token"""
    data = request.get_json()
    
    # Check if required fields are provided
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({"error": "Email and password are required"}), 400
    
    # Check if user exists
    user = User.query.filter_by(email=data.get('email')).first()
    if not user or not user.verify_password(data.get('password')):
        return jsonify({"error": "Invalid credentials"}), 401
    
    # Unverified accounts may sign in only when SKIP_EMAIL_VERIFICATION=true.
    # DEBUG and DEMO_MODE do not change this (the demo config sets the flag itself).
    skip_verification = current_app.config.get('SKIP_EMAIL_VERIFICATION', False)

    if not skip_verification and not user.email_verified:
        return jsonify({"error": "Please verify your email address before logging in", "email_verified": False}), 401
    
    # Create access and refresh tokens - Convert to string
    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))
    
    return jsonify({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user": {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email_verified": user.email_verified,
            **CORE_CAPABILITIES,
        }
    }), 200

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """Refresh access token"""
    current_user_id = get_jwt_identity()
    access_token = create_access_token(identity=str(current_user_id))
    
    return jsonify({
        "access_token": access_token
    }), 200

@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def get_user():
    """Get current authenticated user's information"""
    current_user_id = int(get_jwt_identity())

    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    return jsonify({
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "phone": user.phone,
        **CORE_CAPABILITIES,
    }), 200

@auth_bp.route('/forgot-password', methods=['POST'])
@limiter.limit("5 per minute")
def forgot_password():
    """Generate a password reset token and send reset email"""
    data = request.get_json()
    
    if not data or not data.get('email'):
        return jsonify({"error": "Email is required"}), 400
    
    user = User.query.filter_by(email=data.get('email')).first()
    
    # Always return success message even if email doesn't exist (for security)
    if not user:
        return jsonify({
            "message": "If an account with that email exists, a password reset link has been sent."
        }), 200
    
    # Generate a secure random token
    reset_token = secrets.token_urlsafe(32)
    
    # Set token expiry (60 minutes from now)
    reset_token_expiry = datetime.utcnow() + timedelta(minutes=60)
    
    # Save only the token's hash
    user.reset_token = hash_token(reset_token)
    user.reset_token_expiry = reset_token_expiry
    db.session.commit()
    
    # Generate reset URL - this should be your frontend URL
    frontend_url = current_app.config.get('FRONTEND_URL', 'http://localhost:3000')
    reset_url = f"{frontend_url}/reset-password?token={reset_token}"
    
    # Send password reset email
    send_password_reset_email(user, reset_url)
    
    return jsonify({
        "message": "If an account with that email exists, a password reset link has been sent."
    }), 200

@auth_bp.route('/reset-password', methods=['POST'])
@limiter.limit("5 per minute")
def reset_password():
    """Reset user password using token"""
    data = request.get_json()
    
    if not data or not data.get('token') or not data.get('password'):
        return jsonify({"error": "Token and new password are required"}), 400

    problem = password_problem(data.get('password'))
    if problem:
        return jsonify({"error": problem}), 400
    
    # Find user by the token's hash
    user = User.query.filter_by(reset_token=hash_token(str(data.get('token')))).first()
    
    # Check if user exists and token is valid/not expired
    if not user or not user.reset_token_expiry or user.reset_token_expiry < datetime.utcnow():
        return jsonify({"error": "Invalid or expired reset token"}), 400
    
    # Update password
    user.password = data.get('password')
    
    # Clear reset token and expiry
    user.reset_token = None
    user.reset_token_expiry = None
    
    db.session.commit()
    
    return jsonify({
        "message": "Password has been reset successfully. You can now log in with your new password."
    }), 200

@auth_bp.route('/verify-email', methods=['POST'])
@limiter.limit("10 per minute")
def verify_email():
    """Verify user email with token"""
    data = request.get_json()
    
    if not data or not data.get('token'):
        return jsonify({"error": "Verification token is required"}), 400
    
    token_hash = hash_token(str(data.get('token')))
    now = datetime.utcnow()

    # A link sent to a new address (users.update_profile) makes that address
    # the sign-in address. Only its own token does: it is stored apart from
    # the token that confirms the current address.
    user = User.query.filter_by(pending_email_token=token_hash).first()
    if user and user.pending_email and user.pending_email_token_expiry and user.pending_email_token_expiry >= now:
        new_email = user.pending_email
        user.pending_email = None
        user.pending_email_token = None
        user.pending_email_token_expiry = None
        if email_taken(new_email, user.id):
            db.session.commit()
            return jsonify({"error": "That email address is now used by another account. "
                                     "Your address was not changed."}), 409
        user.email = new_email
        user.email_verified = True
        # Older links for the previous address stop working too
        user.verification_token = None
        user.verification_token_expiry = None
        user.reset_token = None
        user.reset_token_expiry = None
        db.session.commit()
        return jsonify({"message": "Your new email address is confirmed. Use it to sign in from now on."}), 200

    # Otherwise it confirms the account's current address; a pending one is left alone
    user = User.query.filter_by(verification_token=token_hash).first()

    # Check if user exists and token is valid/not expired
    if not user or not user.verification_token_expiry or user.verification_token_expiry < now:
        return jsonify({"error": "Invalid or expired verification token"}), 400

    # Clear verification token and expiry
    user.verification_token = None
    user.verification_token_expiry = None

    # Mark email as verified
    user.email_verified = True

    db.session.commit()
    
    # Now send the welcome email since the user is verified
    send_welcome_email(user)
    
    return jsonify({
        "message": "Email verified successfully. You can now log in to your account."
    }), 200

@auth_bp.route('/demo-status', methods=['GET'])
def demo_status():
    """Check if demo mode is enabled"""
    is_demo = current_app.config.get('DEMO_MODE', False)
    return jsonify({
        "demo_mode": is_demo,
        "demo_accounts": [
            {"email": "demo@example.com", "name": "Demo User"},
            {"email": "demo2@example.com", "name": "Jane Smith"},
            {"email": "demo3@example.com", "name": "Mike Johnson"}
        ] if is_demo else []
    }), 200

@auth_bp.route('/resend-verification', methods=['POST'])
@limiter.limit("5 per minute")
def resend_verification():
    """Resend verification email"""
    data = request.get_json()
    
    if not data or not data.get('email'):
        return jsonify({"error": "Email is required"}), 400
    
    user = User.query.filter_by(email=data.get('email')).first()
    
    # Don't disclose if the email exists or not
    if not user or user.email_verified:
        return jsonify({
            "message": "If your email is registered and not verified, a new verification link has been sent."
        }), 200
    
    # Generate new verification token
    verification_token = secrets.token_urlsafe(32)
    user.verification_token = hash_token(verification_token)
    user.verification_token_expiry = datetime.utcnow() + timedelta(hours=24)
    
    db.session.commit()
    
    # Generate verification URL
    frontend_url = current_app.config.get('FRONTEND_URL', 'http://localhost:3000')
    verification_url = f"{frontend_url}/verify-email?token={verification_token}"
    
    # Send verification email
    send_verification_email(user, verification_url)
    
    return jsonify({
        "message": "If your email is registered and not verified, a new verification link has been sent."
    }), 200