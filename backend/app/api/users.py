# api/users.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, create_access_token, create_refresh_token
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, limiter
from app.models.user import User
from app.api.auth import password_problem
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
        "phone": user.phone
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
    
    if 'first_name' in data:
        user.first_name = data['first_name']
    
    if 'last_name' in data:
        user.last_name = data['last_name']
    
    if 'phone' in data:
        user.phone = data['phone']
    
    # Update email only if it's different and not already taken. Changing the
    # sign-in address needs the current password.
    if 'email' in data and data['email'] != user.email:
        new_email = data['email'].strip() if isinstance(data['email'], str) else ''
        if '@' not in new_email or len(new_email) > 255:
            return jsonify({"error": "Enter a valid email address"}), 400
        data['email'] = new_email
        if not data.get('current_password') or not user.verify_password(data['current_password']):
            return jsonify({"error": "Enter your current password to change your email address"}), 403
        existing_user = User.query.filter_by(email=data['email']).first()
        if existing_user:
            return jsonify({"error": "Email already in use"}), 400
        user.email = data['email']
    
    db.session.commit()
    
    return jsonify({
        "message": "Profile updated successfully",
        "user": {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone
        }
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