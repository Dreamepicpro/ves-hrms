from functools import wraps
from flask import jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from ..Db_connection import get_db_connection
from .audit import audit_log

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        @jwt_required()
        def wrapper(*args, **kwargs):
            user = get_jwt_identity()
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT role FROM users WHERE username=? AND is_active=1",
                (user,)
            )
            result = cursor.fetchone()
            conn.close()

            if not result or result['role'] not in roles:
                audit_log("UNAUTHORIZED_ACCESS", user, request.endpoint)
                return jsonify({'error': 'Insufficient permissions'}), 403

            return f(*args, **kwargs)
        return wrapper
    return decorator
