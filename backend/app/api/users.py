# api/users.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, create_access_token, create_refresh_token
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, limiter
from app.models.user import User
from app.api.auth import password_problem, hash_token, email_taken
from app.services.email_service import send_verification_email
from datetime import datetime, timedelta
from flask import current_app
import secrets
from app.models.settings import Settings  # You'll need to create this model

users_bp = Blueprint('users', __name__)

@users_bp.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    """Get current user's profile information"""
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
        "email_verified": user.email_verified,
        "pending_email": user.pending_email,
    }), 200

@users_bp.route('/profile', methods=['PUT'])
@jwt_required()
@limiter.limit("10 per minute")
def update_profile():
    """Update user profile information"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    data = request.get_json() or {}
    verification_sent = None
    
    if 'first_name' in data:
        user.first_name = data['first_name']
    
    if 'last_name' in data:
        user.last_name = data['last_name']
    
    if 'phone' in data:
        user.phone = data['phone']
    
    # Changing the sign-in address needs the current password. With mail set up,
    # the new address is kept as pending_email and a link goes to it; email
    # changes only when the link is opened, so the old address keeps working
    # until then. Without mail, the change is refused unless verification is
    # skipped on this server, in which case it applies at once.
    new_email = data.get('email')
    if isinstance(new_email, str):
        new_email = new_email.strip()
    if 'email' in data and new_email != user.email:
        if not isinstance(new_email, str) or '@' not in new_email or len(new_email) > 255:
            return jsonify({"error": "Enter a valid email address"}), 400
        if not data.get('current_password') or not user.verify_password(data['current_password']):
            return jsonify({"error": "Enter your current password to change your email address"}), 403
        if email_taken(new_email, user.id):
            return jsonify({"error": "Email already in use"}), 400
        mail_ready = bool(current_app.config.get('MAIL_DEFAULT_SENDER') or current_app.config.get('MAIL_USERNAME'))
        skip_verification = current_app.config.get('SKIP_EMAIL_VERIFICATION', False)
        if not mail_ready and not skip_verification:
            return jsonify({"error": "Email is not set up on this server, so a new address cannot be confirmed"}), 400
        # A reset link sent to the old address should not outlive the change
        user.reset_token = None
        user.reset_token_expiry = None
        if mail_ready:
            token = secrets.token_urlsafe(32)
            # Replaces any earlier pending address, and with it that address's link
            user.pending_email = new_email
            user.pending_email_token = hash_token(token)
            user.pending_email_token_expiry = datetime.utcnow() + timedelta(hours=24)
            frontend_url = current_app.config.get('FRONTEND_URL', 'http://localhost:3000').rstrip('/')
            sent = send_verification_email(user, f"{frontend_url}/verify-email?token={token}",
                                           to=new_email, wait=True)
            if not sent:
                db.session.rollback()
                return jsonify({"error": "The confirmation email could not be sent, so nothing was "
                                         "changed. Check the server's mail settings."}), 502
            verification_sent = True
        else:
            user.email = new_email
            user.email_verified = False
            user.pending_email = None
            user.pending_email_token = None
            user.pending_email_token_expiry = None
            user.verification_token = None
            user.verification_token_expiry = None

    db.session.commit()

    return jsonify({
        "message": "Profile updated successfully",
        "user": {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "email_verified": user.email_verified,
            "pending_email": user.pending_email,
        },
        "verification_sent": bool(verification_sent)
    }), 200

@users_bp.route('/password', methods=['PUT'])
@jwt_required()
@limiter.limit("10 per minute")
def update_password():
    """Update user password"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    data = request.get_json()
    
    if not data or not data.get('current_password') or not data.get('new_password'):
        return jsonify({"error": "Current password and new password are required"}), 400
    
    # Verify current password
    if not user.verify_password(data.get('current_password')):
        # 403, not 401: the web app signs out on any 401
        return jsonify({"error": "Current password is incorrect"}), 403

    problem = password_problem(data.get('new_password'))
    if problem:
        return jsonify({"error": problem}), 400
    
    # Update password. Every other session ends because its tokens carry the old
    # password's fingerprint; this one continues with the new tokens below.
    user.password = data.get('new_password')
    db.session.commit()

    return jsonify({
        "message": "Password updated successfully",
        "access_token": create_access_token(identity=str(user.id)),
        "refresh_token": create_refresh_token(identity=str(user.id)),
    }), 200