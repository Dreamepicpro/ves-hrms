# VES HRMS - Flask Backend
# Elite HR fortress with role-morphing dashboards and bulletproof security
# ============================================================
# DATABASE CONFIGURATION NOTES:
# 
# CURRENT: SQLite (for local development)
# PRODUCTION: SQL Server (for client deployment)
#
# To switch to SQL Server:
# 1. Comment out: import sqlite3
# 2. Uncomment: import pyodbc
# 3. Comment out: DATABASE_PATH line
# 4. Uncomment: SQLSERVER_CONFIG section
# 5. Replace get_db_connection() function with SQL Server version
#
# See production/DEPLOYMENT_GUIDE.md for detailed instructions
# ============================================================

import os
import re
import json
import logging
import secrets
from dotenv import load_dotenv
from datetime import datetime, timedelta
from functools import wraps
import bcrypt
from flask import Flask, request, jsonify, send_from_directory
from flask_jwt_extended import JWTManager, verify_jwt_in_request, jwt_required, create_access_token, create_refresh_token, get_jwt_identity, get_jwt
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.utils import secure_filename
from engine.Db_connection import get_db_connection, get_ehr_db_connection
import payroll_engine
from engine.Email_config import *
from engine.auth.decorators import role_required
from engine.auth.audit import *

# Pandas import - optional, only needed for holiday sync
try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    logger.warning("pandas not installed - holiday auto-sync will be disabled")
# Initialize Flask app
REACT_BUILD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'frontend', 'build')
app = Flask(__name__, static_folder=os.path.join(REACT_BUILD_DIR, 'static'), static_url_path='/static')
load_dotenv()

app.config['SECRET_KEY'] = os.getenv("SECRET_KEY")
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES", 3)))  # 3 hour access token validity
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=int(os.getenv("JWT_REFRESH_TOKEN_EXPIRES", 7)))  # 7 day refresh token validity
app.config['JWT_BLOCKLIST_ENABLED'] = True 
app.config['JWT_BLOCKLIST_TOKEN_CHECKS'] = ['access', 'refresh']  # Check both access and refresh tokens
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload

# Email Configuration - Now loaded from database via get_email_config()
# No need to set environment variables - configure via Admin Settings in UI

# Initialize extensions
jwt = JWTManager(app)
CORS(app, origins='*', supports_credentials=True, 
     allow_headers=['Content-Type', 'Authorization'],
     methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])  # Allow all origins for internal network
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["40000 per day", "6000 per hour"]  # Increased for development
)

# ============================================================
# DATABASE CONFIGURATION
# ============================================================
# DEVELOPMENT (SQLite) - Currently Active
DATABASE_TYPE = 'sqlite'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Simple request logging (no complex middleware)
@app.after_request
def log_request_end(response):
    """Log request completion"""
    if response.status_code >= 400:
        logger.warning(f"HTTP {response.status_code}: {request.method} {request.path}")
    return response


# JWT blacklist (in production, use Redis)
blacklisted_tokens = set()


# ============================================================
# STARTUP INITIALIZATION
# ============================================================

def _check_holiday_date(value, day_name):
    """Excel can swap day and month (05/01 for 1 May). The Day column shows which one is right."""
    day = str(day_name or '').strip().lower()[:3]
    if day not in ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun') or value.strftime('%a').lower() == day:
        return value
    if value.day <= 12:
        swapped = value.replace(day=value.month, month=value.day)
        if swapped.strftime('%a').lower() == day:
            return swapped
    raise ValueError(f"{value.strftime('%d/%m/%Y')} is not a {str(day_name).strip()}")

def sync_holidays_on_startup():
    """Auto-sync holidays from Calendar.xlsx on backend startup"""
    try:
        # Check if pandas is available
        if not PANDAS_AVAILABLE:
            logger.info("Pandas not available - skipping holiday sync. Install with: pip install pandas openpyxl")
            return
        
        excel_path = r'D:\Calendar.xlsx'
        
        # Check if Excel file exists
        if not os.path.exists(excel_path):
            logger.info("Calendar.xlsx not found at D:\\ - skipping holiday sync")
            return
        
        logger.info("Starting holiday auto-sync from Calendar.xlsx...")
        
        # Read Excel file
        df = pd.read_excel(excel_path, engine='openpyxl')
        
        # Validate columns
        required_cols = ['S.NO', 'Description of Holiday', 'Day', 'Date(dd/mm/yyyy)']
        if not all(col in df.columns for col in required_cols):
            logger.warning("Calendar.xlsx has invalid format - skipping sync")
            return
        
        conn = get_db_connection()
        if not conn:
            logger.error("Database connection failed - skipping holiday sync")
            return
        
        cursor = conn.cursor()
        
        added_count = 0
        updated_count = 0
        
        for idx, row in df.iterrows():
            try:
                # Parse date - handle both string (DD/MM/YYYY) and datetime formats
                date_val = row['Date(dd/mm/yyyy)']
                if pd.isna(date_val):
                    continue
                
                if isinstance(date_val, str):
                    # Parse DD/MM/YYYY format
                    holiday_date = datetime.strptime(date_val.strip(), '%d/%m/%Y').date()
                else:
                    # Handle datetime objects (Excel may convert dates)
                    holiday_date = pd.to_datetime(date_val).date()
                holiday_date = _check_holiday_date(holiday_date, row['Day'])
                
                holiday_name = str(row['Description of Holiday']).strip()
                day_of_week = str(row['Day']).strip() if pd.notna(row['Day']) else ''
                year = holiday_date.year
                
                # Convert date to string for SQL Server compatibility
                date_str = holiday_date.strftime('%Y-%m-%d')
                
                # Check if holiday already exists
                cursor.execute("SELECT id FROM holidays WHERE holiday_date = ?", [date_str])
                existing = cursor.fetchone()
                
                if existing:
                    # Update existing
                    cursor.execute("""
                        UPDATE holidays
                        SET holiday_name = ?, day_of_week = ?, year = ?
                        WHERE holiday_date = ?
                    """, [holiday_name, day_of_week, year, date_str])
                    updated_count += 1
                else:
                    # Insert new
                    cursor.execute("""
                        INSERT INTO holidays (holiday_date, holiday_name, day_of_week, year)
                        VALUES (?, ?, ?, ?)
                    """, [date_str, holiday_name, day_of_week, year])
                    added_count += 1
                    
            except Exception as row_error:
                logger.error(f"Error processing holiday row {idx + 1}: {row_error}")
        
        conn.commit()
        conn.close()
        
        logger.info(f"✓ Holiday sync completed: {added_count} added, {updated_count} updated")
        
    except Exception as e:
        logger.error(f"Holiday auto-sync failed: {e}")


# Ensure attendance_regularisation + ot_entries tables exist
def ensure_regularisation_tables():
    """Create attendance_regularisation and ot_entries tables if they don't exist"""
    try:
        conn = get_db_connection()
        if not conn:
            logger.error('Cannot create regularisation tables - DB connection failed')
            return
        cursor = conn.cursor()

        cursor.execute("""
            IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'attendance_regularisation')
            BEGIN
                CREATE TABLE attendance_regularisation (
                    id INT IDENTITY(1,1) PRIMARY KEY,
                    employee_id NVARCHAR(50) NOT NULL,
                    date DATE NOT NULL,
                    original_clock_in NVARCHAR(20),
                    original_clock_out NVARCHAR(20),
                    corrected_clock_in NVARCHAR(20),
                    corrected_clock_out NVARCHAR(20),
                    original_status NVARCHAR(20),
                    corrected_status NVARCHAR(20) DEFAULT 'Present',
                    corrected_hours_worked DECIMAL(5,2),
                    reason NVARCHAR(500),
                    applied_by NVARCHAR(100),
                    created_at DATETIME2 DEFAULT GETDATE()
                );
            END
        """)

        cursor.execute("""
            IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'ot_entries')
            BEGIN
                CREATE TABLE ot_entries (
                    id INT IDENTITY(1,1) PRIMARY KEY,
                    employee_id NVARCHAR(50) NOT NULL,
                    date DATE NOT NULL,
                    ot_hours DECIMAL(5,2) DEFAULT 0,
                    holiday_ot_hours DECIMAL(5,2) DEFAULT 0,
                    shift_name NVARCHAR(50),
                    entered_by NVARCHAR(100),
                    created_at DATETIME2 DEFAULT GETDATE()
                );
            END
        """)

        conn.commit()
        conn.close()
        logger.info('attendance_regularisation + ot_entries tables verified/created')
    except Exception as e:
        logger.error(f'Ensure regularisation tables error: {e}')


# Call on startup
clear_all_sessions_on_startup()
sync_holidays_on_startup()  # Auto-sync holidays from Excel
ensure_regularisation_tables()  # Ensure attendance regularisation + OT tables exist


@jwt.token_in_blocklist_loader
def _is_signed_out(_header, payload):
    """Logout and 'log out the other device' really end the session."""
    return payload.get('jti') in blacklisted_tokens or payload.get('session_id') in blacklisted_tokens


@jwt.revoked_token_loader
def _signed_out_response(_header, _payload):
    return jsonify({'error': 'Session has ended. Please sign in again.', 'revoked': True}), 401


HR_ROLES = ('HR', 'Admin', 'MD')
HR_ONLY_PATHS = ('/api/hr/', '/api/admin/', '/api/salary-reports', '/api/statutory-reports')
CHECKED_WRITES = ('/api/hr/attendance', '/api/hr/ot-entry', '/api/hr/punch-sync', '/api/hr/meal-entries',
                  '/api/hr/shift-allocations', '/api/leaves')


def _bad_date(value):
    try:
        return not 2000 <= datetime.strptime(str(value)[:10], '%Y-%m-%d').year <= 2100
    except ValueError:
        return True


def _bad_time(value):
    return not re.fullmatch(r'([01]?\d|2[0-3]):[0-5]\d(:[0-5]\d)?', str(value))


@app.before_request
def guard_request():
    """One place for the checks every screen needs: who may call it, and sane input."""
    path = request.path
    if request.method == 'OPTIONS' or not path.startswith('/api/'):
        return None
    if path.startswith(HR_ONLY_PATHS) and not path.startswith('/api/hr/payroll/payslip/'):
        verify_jwt_in_request()
        if get_jwt().get('role') not in HR_ROLES:
            return jsonify({'error': 'Only HR can open this'}), 403
    bad = lambda msg: (jsonify({'error': msg}), 400)
    for key in ('page', 'per_page'):
        if request.args.get(key) and not re.fullmatch(r'[1-9]\d{0,5}', request.args[key]):
            return bad('The page number is not valid')
    first, last = request.args.get('date_from'), request.args.get('date_to')
    if (first and _bad_date(first)) or (last and _bad_date(last)):
        return bad('Please enter a valid date')
    if first and last and last < first:
        return bad('To Date cannot be before From Date')
    if request.method not in ('POST', 'PUT') or not request.is_json or not request.get_data():
        return None
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return bad('The request could not be read')
    if re.fullmatch(r'/api/hr/employees(/[^/]+)?', path):
        try:
            if body.get('gross_salary') not in (None, '') and not 0 <= float(str(body['gross_salary']).replace(',', '')) < 1e8:
                return bad('Gross salary must be 0 or more')
        except ValueError:
            return bad('Gross salary must be a number')
        if request.method == 'POST':
            try:
                born = str(body.get('date_of_birth') or '')[:10]
                if born and not '1930-01-01' <= datetime.strptime(born, '%Y-%m-%d').strftime('%Y-%m-%d') <= datetime.now().strftime('%Y-%m-%d'):
                    return bad('Please enter a valid date of birth')
            except ValueError:
                return bad('Please enter a valid date of birth')
            if body.get('mobile') and len(re.sub(r'\D', '', str(body['mobile']))) < 10:
                return bad('Mobile number must have 10 digits')
    if not path.startswith(CHECKED_WRITES):
        return None
    for key in ('date', 'start_date', 'end_date'):
        if body.get(key) and _bad_date(body[key]):
            return bad('Please enter a valid date')
    for key in ('clock_in', 'clock_out', 'corrected_clock_in', 'corrected_clock_out'):
        if body.get(key) and _bad_time(body[key]):
            return bad('Please enter a valid time')
    if path.startswith(('/api/hr/attendance', '/api/hr/ot-entry', '/api/hr/punch-sync')):
        if body.get('date') and str(body['date'])[:10] > datetime.now().strftime('%Y-%m-%d'):
            return bad('The date cannot be in the future')
        entries = body.get('entries') or []
        ids = {str(e.get('employee_id') or '').strip() for e in entries} if entries else {str(body.get('employee_id') or '').strip()}
        for e in entries:
            for key in ('ot_hours', 'holiday_ot_hours'):
                try:
                    if not 0 <= float(e.get(key) or 0) <= 24:
                        return bad('Overtime must be between 0 and 24 hours')
                except (TypeError, ValueError):
                    return bad('Overtime must be a number')
        ids.discard('')
        conn = get_db_connection() if ids else None
        if conn:
            cur = conn.cursor()
            missing = []
            for i in sorted(ids):
                cur.execute("SELECT 1 AS found FROM users WHERE employee_id = ?", (i,))
                if not cur.fetchone():
                    missing.append(i)
            conn.close()
            if missing:
                return jsonify({'error': 'Employee not found: ' + ', '.join(missing[:5])}), 404
    return None


# Authentication Routes
@app.route('/api/login', methods=['POST', 'OPTIONS'])
@limiter.limit("20 per minute", methods=['POST'])
def login():
    """Authenticate user and return JWT token"""
    # Handle OPTIONS request for CORS preflight BEFORE rate limiting
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers.add('Access-Control-Allow-Origin', '*')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        response.headers.add('Access-Control-Allow-Methods', 'POST, OPTIONS')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response, 200
    
    
    # Rate limiting disabled for development
    # Uncomment for production:
    # try:
    #     limiter.check()
    # except Exception as e:
    #     return jsonify({'error': 'Too many login attempts. Please try again later.'}), 429
    
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        force_login = data.get('force_login', False)  # Allow force logout from other device
        
        if not username or not password:
            return jsonify({'error': 'Username and password required'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()
        # Support login by username OR email
        cursor.execute(
            "SELECT employee_id, username, full_name, password_hash, role, email, is_active, account_status, active_session_id FROM users WHERE (username = ? OR email = ?)",
            (username, username)
        )
        user = cursor.fetchone()
        
        # Debug logging
        logger.info(f"Login attempt for username: {username}, User found: {user is not None}")
        
        if not user:
            conn.close()
            audit_log('LOGIN_FAILED', username, {'reason': 'User not found'})
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Check account status (Active/Inactive/Blocked)
        account_status = user['account_status'] if 'account_status' in user.keys() else 'Active'
        if not user['is_active'] or account_status == 'Inactive':
            conn.close()
            audit_log('LOGIN_FAILED', username, {'reason': 'Account inactive'})
            return jsonify({'error': 'Account is inactive. Please contact HR.'}), 401
        
        if account_status == 'Blocked':
            conn.close()
            audit_log('LOGIN_FAILED', username, {'reason': 'Account blocked'})
            return jsonify({'error': 'Account is blocked. Please contact administrator.'}), 401
        
        if not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            conn.close()
            audit_log('LOGIN_FAILED', username, {'reason': 'Invalid password'})
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Check for active session on another device (for HR, Admin, MD roles)
        active_session = user['active_session_id'] if 'active_session_id' in user.keys() else None
        
        # Debug logging
        logger.info(f"Login check - Role: {user['role']}, Active Session: {active_session}, Force Login: {force_login}")
        
        # Only check for multiple logins if there's an active session AND it's not a force login
        # The active_session stores a session_id (UUID), if it exists and not blacklisted, another device is using it
        if user['role'] in ('HR', 'Admin', 'MD') and active_session and not force_login:
            # Check if the active session is still valid (not blacklisted)
            logger.info(f"Checking if session {active_session} is in blacklist: {active_session in blacklisted_tokens}")
            if active_session not in blacklisted_tokens:
                conn.close()
                audit_log('LOGIN_BLOCKED', username, {'reason': 'Already logged in on another device'})
                logger.warning(f"LOGIN BLOCKED for {username} - Already logged in with session {active_session}")
                return jsonify({
                    'error': 'This account is already logged in on another device.',
                    'already_logged_in': True,
                    'message': 'Do you want to logout from the other device and login here?'
                }), 409  # Conflict status code
        
        # Generate unique session ID
        import uuid
        session_id = str(uuid.uuid4())
        
        # If force login for HR/Admin/MD, blacklist the old session
        if user['role'] in ('HR', 'Admin', 'MD') and active_session and force_login:
            blacklisted_tokens.add(active_session)
            audit_log('FORCE_LOGOUT', username, {'reason': 'Logged in from new device'})
            logger.warning(f"🔴 BLACKLISTED SESSION: {active_session} for user {username}")
            logger.warning(f"🔴 Total blacklisted tokens: {len(blacklisted_tokens)}")
            logger.info(f"Force logout - Blacklisted session: {active_session}, New session: {session_id}")
        
        # Update active session in database ONLY for HR/Admin/MD
        # Employees don't have session tracking - they can login from multiple devices
        if user['role'] in ('HR', 'Admin', 'MD'):
            cursor.execute(
                "UPDATE users SET active_session_id = ? WHERE username = ?",
                (session_id, user['username'])
            )
            conn.commit()
            logger.info(f"Updated active_session_id to {session_id} for user {username}")
        else:
            logger.info(f"Employee login - No session tracking (multi-device allowed) for {username}")
        
        conn.close()
        
        # Create JWT access token (3 hours) with user info
        access_token = create_access_token(
            identity=user['username'],
            additional_claims={
                'role': user['role'],
                'name': user['full_name'],
                'email': user['email'],
                'employee_id': user['employee_id'],
                'session_id': session_id
            }
        )
        
        # Create refresh token (7 days) for token renewal
        refresh_token = create_refresh_token(
            identity=user['username'],
            additional_claims={
                'role': user['role'],
                'employee_id': user['employee_id'],
                'session_id': session_id
            }
        )
        
        audit_log('LOGIN_SUCCESS', user['username'])
        
        return jsonify({
            'token': access_token,
            'refresh_token': refresh_token,
            'expires_in': 10800,  # 3 hours in seconds
            'user': {
                'employee_id': user['employee_id'],
                'username': user['username'],
                'name': user['full_name'],
                'role': user['role'],
                'email': user['email']
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({'error': 'Login failed'}), 500


@app.route('/api/employee-login', methods=['POST'])
@limiter.limit("10 per minute")
def employee_login():
    """Direct login for employees using just employee ID (no password required)"""
    try:
        data = request.get_json()
        employee_id = data.get('employee_id', '').strip()
        
        if not employee_id:
            return jsonify({'error': 'Employee ID is required'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()
        
        # Find user by employee_id
        cursor.execute(
            "SELECT employee_id, username, full_name, role, email, is_active, account_status FROM users WHERE employee_id = ?",
            (employee_id,)
        )
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            audit_log('EMPLOYEE_LOGIN_FAILED', employee_id, {'reason': 'Employee not found'})
            return jsonify({'error': 'Employee ID not found. Please check your ID.'}), 401
        
        if user['role'] != 'Employee':
            conn.close()
            audit_log('EMPLOYEE_LOGIN_FAILED', employee_id, {'reason': 'HR account needs password'})
            return jsonify({'error': 'Please use the HR Portal tab and your password.'}), 403
        
        # Check account status
        account_status = user['account_status'] if 'account_status' in user.keys() else 'Active'
        if not user['is_active'] or account_status == 'Inactive':
            conn.close()
            audit_log('EMPLOYEE_LOGIN_FAILED', employee_id, {'reason': 'Account inactive'})
            return jsonify({'error': 'Account is inactive. Please contact HR.'}), 401
        
        if account_status == 'Blocked':
            conn.close()
            audit_log('EMPLOYEE_LOGIN_FAILED', employee_id, {'reason': 'Account blocked'})
            return jsonify({'error': 'Account is blocked. Please contact administrator.'}), 401
        
        conn.close()
        
        # Generate session ID
        import uuid
        session_id = str(uuid.uuid4())
        
        # Create JWT access token (3 hours)
        access_token = create_access_token(
            identity=user['username'],
            additional_claims={
                'role': user['role'],
                'name': user['full_name'],
                'email': user['email'],
                'employee_id': user['employee_id'],
                'session_id': session_id
            }
        )
        
        audit_log('EMPLOYEE_LOGIN_SUCCESS', user['username'])
        logger.info(f"Employee direct login: {user['username']} (ID: {employee_id})")
        
        return jsonify({
            'token': access_token,
            'expires_in': 10800,  # 3 hours in seconds
            'user': {
                'employee_id': user['employee_id'],
                'username': user['username'],
                'name': user['full_name'],
                'role': user['role'],
                'email': user['email']
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Employee login error: {e}")
        return jsonify({'error': 'Login failed'}), 500


@app.route('/api/logout', methods=['POST'])

@jwt_required()
def logout():
    """Logout user and blacklist token"""
    try:
        jti = get_jwt()['jti']
        blacklisted_tokens.add(jti)
        
        user_id = get_jwt_identity()
        jwt_data = get_jwt()
        
        # Clear active session from database for HR/Admin/MD
        if jwt_data.get('role') in ('HR', 'Admin', 'MD'):
            conn = get_db_connection()
            if conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE users SET active_session_id = NULL WHERE username = ?",
                    (user_id,)
                )
                conn.commit()
                conn.close()
        
        audit_log('LOGOUT', user_id)
        
        return jsonify({'message': 'Successfully logged out'}), 200
    except Exception as e:
        logger.error(f"Logout error: {e}")
        return jsonify({'error': 'Logout failed'}), 500

@app.route('/api/token/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh_token():
    """Refresh access token using refresh token"""
    try:
        current_user = get_jwt_identity()
        current_jwt = get_jwt()
        
        # Get fresh user data from database
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute(
            "SELECT employee_id, username, full_name, role, email, is_active, account_status FROM users WHERE username = ?",
            (current_user,)
        )
        user = cursor.fetchone()
        conn.close()
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        # Verify account is still active
        account_status = user['account_status'] if 'account_status' in user.keys() else 'Active'
        if not user['is_active'] or account_status in ('Inactive', 'Blocked'):
            return jsonify({'error': 'Account is no longer active'}), 401
        
        # Generate new access token
        new_access_token = create_access_token(
            identity=current_user,
            additional_claims={
                'role': user['role'],
                'name': user['full_name'],
                'email': user['email'],
                'employee_id': user['employee_id'],
                'session_id': current_jwt.get('session_id')
            }
        )
        
        audit_log('TOKEN_REFRESH', current_user)
        
        return jsonify({
            'token': new_access_token,
            'expires_in': 10800  # 3 hours in seconds
        }), 200
        
    except Exception as e:
        logger.error(f"Token refresh error: {e}")
        return jsonify({'error': 'Token refresh failed'}), 500

@app.route('/api/auth/validate', methods=['GET'])
@jwt_required()
def validate_token():
    """Validate current token and return user info"""
    try:
        current_user = get_jwt_identity()
        jwt_claims = get_jwt()
        
        return jsonify({
            'valid': True,
            'user': {
                'username': current_user,
                'role': jwt_claims.get('role'),
                'name': jwt_claims.get('name'),
                'email': jwt_claims.get('email'),
                'employee_id': jwt_claims.get('employee_id')
            }
        }), 200
    except Exception as e:
        return jsonify({'valid': False, 'error': str(e)}), 401

# Password Reset Routes
@app.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    """Send password reset email to user"""
    try:
        data = request.get_json()
        email = data.get('email', '').strip().lower()
        
        if not email:
            return jsonify({'error': 'Email is required'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Find user by email
        cursor.execute(
            "SELECT id, username, full_name, email, account_status FROM users WHERE LOWER(email) = ?",
            (email,)
        )
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            # Don't reveal if email exists - always return success message
            return jsonify({
                'message': 'If an account with that email exists, you will receive a password reset link shortly.'
            }), 200
        
        # Check if account is blocked
        if user['account_status'] == 'Blocked':
            conn.close()
            return jsonify({'error': 'This account has been blocked. Please contact HR.'}), 403
        
        # Generate reset token (32 characters)
        reset_token = secrets.token_urlsafe(32)
        
        # Set token expiry to 1 hour from now
        expiry_time = datetime.now() + timedelta(hours=1)
        
        # Store reset token in database
        cursor.execute(
            """UPDATE users 
               SET password_reset_token = ?, reset_token_expiry = ? 
               WHERE id = ?""",
            (reset_token, expiry_time.isoformat(), user['id'])
        )
        conn.commit()
        conn.close()
        
        # Send password reset email
        try:
            send_password_reset_link_email(
                employee_email=user['email'],
                employee_name=user['full_name'],
                reset_token=reset_token
            )
            audit_log('PASSWORD_RESET_REQUESTED', user['username'], {'email': email})
        except Exception as email_error:
            logger.error(f"Failed to send reset email: {email_error}")
            # Still return success to not reveal if email exists
        
        return jsonify({
            'message': 'If an account with that email exists, you will receive a password reset link shortly.'
        }), 200
        
    except Exception as e:
        logger.error(f"Forgot password error: {e}")
        return jsonify({'error': 'Failed to process request'}), 500


@app.route('/api/reset-password', methods=['POST'])
def reset_password():
    """Reset password using reset token"""
    try:
        data = request.get_json()
        token = data.get('token', '').strip()
        new_password = data.get('new_password', '')
        
        if not token:
            return jsonify({'error': 'Reset token is required'}), 400
        
        if not new_password or len(new_password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Find user with this reset token
        cursor.execute(
            """SELECT id, username, full_name, password_reset_token, reset_token_expiry 
               FROM users WHERE password_reset_token = ?""",
            (token,)
        )
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'Invalid or expired reset token'}), 400
        
        # Check if token has expired
        if user['reset_token_expiry']:
            expiry_time = datetime.fromisoformat(user['reset_token_expiry'])
            if datetime.now() > expiry_time:
                # Clear expired token
                cursor.execute(
                    "UPDATE users SET password_reset_token = NULL, reset_token_expiry = NULL WHERE id = ?",
                    (user['id'],)
                )
                conn.commit()
                conn.close()
                return jsonify({'error': 'Reset token has expired. Please request a new one.'}), 400
        
        # Hash new password and update
        hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
        
        cursor.execute(
            """UPDATE users 
               SET password_hash = ?, 
                   password_reset_token = NULL, 
                   reset_token_expiry = NULL,
                   must_change_password = 0
               WHERE id = ?""",
            (hashed_password.decode('utf-8'), user['id'])
        )
        conn.commit()
        conn.close()
        
        audit_log('PASSWORD_RESET_COMPLETED', user['username'])
        
        return jsonify({
            'message': 'Password has been reset successfully. You can now login with your new password.'
        }), 200
        
    except Exception as e:
        logger.error(f"Reset password error: {e}")
        return jsonify({'error': 'Failed to reset password'}), 500


@app.route('/api/change-password', methods=['POST'])
@jwt_required()
def change_password():
    """Change password for logged-in user (used for first-time login)"""
    try:
        username = get_jwt_identity()
        data = request.get_json()
        
        current_password = data.get('current_password', '')
        new_password = data.get('new_password', '')
        
        if not current_password or not new_password:
            return jsonify({'error': 'Current and new password are required'}), 400
        
        if len(new_password) < 6:
            return jsonify({'error': 'New password must be at least 6 characters'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get user
        cursor.execute(
            "SELECT id, password_hash FROM users WHERE username = ?",
            (username,)
        )
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Verify current password
        if not bcrypt.checkpw(current_password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            conn.close()
            return jsonify({'error': 'Current password is incorrect'}), 401
        
        # Hash and update new password
        hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
        
        cursor.execute(
            """UPDATE users 
               SET password_hash = ?, must_change_password = 0 
               WHERE id = ?""",
            (hashed_password.decode('utf-8'), user['id'])
        )
        conn.commit()
        conn.close()
        
        audit_log('PASSWORD_CHANGED', username)
        
        return jsonify({
            'message': 'Password changed successfully'
        }), 200
        
    except Exception as e:
        logger.error(f"Change password error: {e}")
        return jsonify({'error': 'Failed to change password'}), 500


@app.route('/api/resend-credentials', methods=['POST'])
@jwt_required()
def resend_credentials():
    """HR can resend credentials to an employee via email"""
    try:
        current_user = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Only HR, Admin, MD can resend credentials
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized - HR access required'}), 403
        
        data = request.get_json()
        employee_id = data.get('employee_id')
        
        if not employee_id:
            return jsonify({'error': 'Employee ID is required'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee details
        cursor.execute(
            "SELECT id, username, full_name, email, account_status FROM users WHERE employee_id = ?",
            (employee_id,)
        )
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        if not employee['email']:
            conn.close()
            return jsonify({'error': 'Employee does not have an email address'}), 400
        
        # Generate new temporary password
        temp_password = generate_temp_password()
        hashed_password = bcrypt.hashpw(temp_password.encode('utf-8'), bcrypt.gensalt())
        
        # Update password and set must_change_password flag
        cursor.execute(
            """UPDATE users 
               SET password_hash = ?, must_change_password = 1 
               WHERE id = ?""",
            (hashed_password.decode('utf-8'), employee['id'])
        )
        conn.commit()
        conn.close()
        
        # Send welcome email with new credentials
        try:
            send_welcome_email(
                employee_name=employee['full_name'],
                email=employee['email'],
                username=employee['username'],
                temp_password=temp_password
            )
            audit_log('CREDENTIALS_RESENT', current_user, {
                'target_employee': employee_id,
                'target_username': employee['username']
            })
            
            return jsonify({
                'message': f"Credentials sent successfully to {employee['email']}"
            }), 200
            
        except Exception as email_error:
            logger.error(f"Failed to send credentials email: {email_error}")
            return jsonify({'error': 'Failed to send email. Please try again.'}), 500
        
    except Exception as e:
        logger.error(f"Resend credentials error: {e}")
        return jsonify({'error': 'Failed to resend credentials'}), 500


# Personal Employee Routes
# ---- Live attendance: device punches, with HR corrections on top ----
def _fetch_live_punches(date_from, date_to, employee_id=None):
    """Read punches (read only) from every monthly device table in the range.
    Each row gets a WorkDay: a night shift that ends the next morning stays
    on the day it started."""
    first_day, last_day = date_from, date_to
    date_from = (datetime.strptime(date_from, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
    date_to = (datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
    from engine.Db_connection import get_punch_table_name, get_checkinout_db_connection
    conn = get_checkinout_db_connection()
    if not conn:
        raise RuntimeError('Could not connect to punch records database')
    rows = []
    try:
        cur = conn.cursor()
        start = datetime.strptime(date_from, '%Y-%m-%d')
        end = min(datetime.strptime(date_to, '%Y-%m-%d'), datetime.now())
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            table = get_punch_table_name(y, m)
            cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = ?", (table,))
            if cur.fetchone():
                q = f"SELECT UserId, LogDate, Direction FROM [{table}] WHERE CAST(LogDate AS DATE) >= ? AND CAST(LogDate AS DATE) <= ?"
                params = [date_from, date_to]
                if employee_id:
                    q += " AND UserId = ?"
                    params.append(employee_id)
                cur.execute(q + " ORDER BY UserId, LogDate", params)
                rows.extend(cur.fetchall())
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    finally:
        conn.close()

    rows = [{'UserId': str(r['UserId']).strip(), 'LogDate': r['LogDate'],
             'Direction': str(r['Direction']).strip().lower()} for r in rows]
    rows.sort(key=lambda r: (r['UserId'], r['LogDate']))
    prev = None
    for r in rows:
        r['WorkDay'] = r['LogDate'].strftime('%Y-%m-%d')
        if prev and prev['UserId'] == r['UserId'] and prev['WorkDay'] < r['WorkDay']:
            gap = (r['LogDate'] - prev['LogDate']).total_seconds() / 3600
            leaving = r['Direction'] in ('out', '1')
            was_in = prev['Direction'] in ('in', '0')
            # still the same shift: leaving after midnight, or back from a short break
            if (leaving and was_in and gap <= 16) or gap <= 3 or (leaving and begin.hour >= 12 and (r['LogDate'] - begin).total_seconds() <= 57600):
                r['WorkDay'] = prev['WorkDay']
        if r['LogDate'].hour < 4 and r['WorkDay'] == r['LogDate'].strftime('%Y-%m-%d') and r['Direction'] in ('in', '0'):
            before = (r['LogDate'] - timedelta(days=1)).strftime('%Y-%m-%d')
            if not prev or prev['UserId'] != r['UserId'] or prev['WorkDay'] < before:
                r['WorkDay'] = before
        if not prev or prev['UserId'] != r['UserId'] or prev['WorkDay'] != r['WorkDay']:
            begin = r['LogDate']
        prev = r
    return [r for r in rows if first_day <= r['WorkDay'] <= last_day]


def _fetch_attendance_corrections(date_from, date_to, employee_id=None):
    """Rows HR (or a web check-in) saved in our own attendance table."""
    conn = get_db_connection()
    if not conn:
        return {}
    cur = conn.cursor()
    q = "SELECT employee_id, date, clock_in, clock_out, status, hours_worked FROM attendance WHERE date >= ? AND date <= ? AND ISNULL(notes, '') NOT LIKE 'Synced from device%'"
    params = [date_from, date_to]
    if employee_id:
        q += " AND employee_id = ?"
        params.append(employee_id)
    cur.execute(q, params)
    out = {}
    for r in cur.fetchall():
        out[(str(r['employee_id']).strip(), str(r['date'])[:10])] = {
            'clock_in': str(r['clock_in'])[:8] if r['clock_in'] else None,
            'clock_out': str(r['clock_out'])[:8] if r['clock_out'] else None,
            'status': r['status'] or 'Present',
            'hours_worked': float(r['hours_worked'] or 0),
        }
    conn.close()
    return out


def shift_length_hours(n_hrs):
    """The shift table stores 8 hours 30 minutes as 8.3"""
    n = round(float(n_hrs or 8), 2)
    return int(n) + (n - int(n)) * 100 / 60


def is_late_in(first_in, shift_from):
    """Late = 15 minutes to 4 hours after the shift start. Further away than
    that means the person worked another shift that day."""
    start = datetime.strptime(str(shift_from or '08:00')[:5], '%H:%M')
    mins = (first_in.hour * 60 + first_in.minute - start.hour * 60 - start.minute) % 1440
    return 15 < mins <= 240


def get_live_attendance_days(date_from, date_to, employee_id=None):
    """{(employee_id, 'YYYY-MM-DD'): {clock_in, clock_out, status, hours_worked}}"""
    from engine.Db_connection import get_ehr_db_connection
    shift_start = {}
    try:
        ec = get_ehr_db_connection()
        if ec:
            cur = ec.cursor()
            cur.execute("SELECT e.vEmpNo, s.vFrm FROM Eview e JOIN Shift s ON e.nSid = s.nShift_id")
            for r in cur.fetchall():
                shift_start[str(r['vEmpNo']).strip()] = str(r['vFrm'] or '08:00')[:5]
            ec.close()
    except Exception as e:
        logger.warning(f"Could not load shift start times: {e}")

    grouped = {}
    for p in _fetch_live_punches(date_from, date_to, employee_id):
        grouped.setdefault((p['UserId'], p['WorkDay']), []).append((p['LogDate'], p['Direction']))

    days = {}
    for (emp, day), punches in grouped.items():
        punches.sort()
        ins = [t for t, d in punches if d in ('in', '0')]
        outs = [t for t, d in punches if d in ('out', '1')]
        first_in = ins[0] if ins else None
        last_out = outs[-1] if outs else None
        if first_in is None:
            first_in = punches[0][0]
            if last_out is None and len(punches) >= 2:
                last_out = punches[-1][0]
        hours = round(max(0, (last_out - first_in).total_seconds() / 3600), 2) if last_out else 0
        status = 'Present'
        try:
            if is_late_in(first_in, shift_start.get(emp)):
                status = 'Late'
        except ValueError:
            pass
        days[(emp, day)] = {
            'clock_in': first_in.strftime('%H:%M:%S'),
            'clock_out': last_out.strftime('%H:%M:%S') if last_out else None,
            'status': status,
            'hours_worked': hours,
        }
    days.update(_fetch_attendance_corrections(date_from, date_to, employee_id))
    return days


@app.route('/api/attendance/personal', methods=['GET'])
@jwt_required()
def get_personal_attendance():
    """Get employee's personal attendance records"""
    try:
        username = get_jwt_identity()
        days = request.args.get('days', 30, type=int)
        
        # Get employee_id from username
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        conn.close()
        start = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
        today = datetime.now().strftime('%Y-%m-%d')
        live = get_live_attendance_days(start, today, employee_id)
        records = [dict(v, date=k[1], notes=None) for k, v in sorted(live.items(), key=lambda x: x[0][1], reverse=True)]
        
        return jsonify({'attendance': records}), 200
        
    except Exception as e:
        logger.error(f"Personal attendance error: {e}")
        return jsonify({'error': 'Failed to fetch attendance'}), 500



OFFICE_START_TIME = os.getenv("OFFICE_START_TIME", "09:00")
OFFICE_END_TIME = os.getenv("OFFICE_END_TIME", "18:00")
LATE_THRESHOLD_MINUTES = int(os.getenv("LATE_THRESHOLD_MINUTE", 15))
EARLY_THRESHOLD_MINUTES = int(os.getenv("EARLY_THRESHOLD_MINUTE", 30))


@app.route('/api/attendance/check-in', methods=['POST'])
@jwt_required()
def check_in():
    """Record employee check-in with late detection"""
    try:
        username = get_jwt_identity()
        now = datetime.now()
        today = now.strftime('%Y-%m-%d')
        current_time = now.strftime('%H:%M:%S')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id, full_name FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        # Get employee's shift from eHR (Deeproots method)
        ehr_conn = get_ehr_db_connection()
        shift_start_time = OFFICE_START_TIME  # Default fallback
        shift_hours = 8.0
        
        if ehr_conn:
            try:
                ehr_cursor = ehr_conn.cursor()
                ehr_cursor.execute("""
                    SELECT s.vFrm, s.vTo, s.nHrs
                    FROM Eview e
                    LEFT JOIN Shift s ON e.nSid = s.nShift_id
                    WHERE e.vEmpNo = ?
                """, (employee_id,))
                shift_data = ehr_cursor.fetchone()
                if shift_data and shift_data['vFrm']:
                    shift_start_time = shift_data['vFrm']
                    shift_hours = float(shift_data['nHrs']) if shift_data['nHrs'] else 8.0
                ehr_conn.close()
            except:
                if ehr_conn:
                    ehr_conn.close()
        
        # Check if already checked in today
        cursor.execute(
            "SELECT id, clock_in FROM attendance WHERE employee_id = ? AND date = ?",
            (employee_id, today)
        )
        existing = cursor.fetchone()
        
        if existing and existing['clock_in']:
            conn.close()
            return jsonify({
                'error': 'Already checked in today',
                'check_in_time': existing['clock_in']
            }), 409
        
        # Determine if late based on shift start time
        shift_start = datetime.strptime(f"{today} {shift_start_time}", '%Y-%m-%d %H:%M')
        late_threshold = shift_start + timedelta(minutes=LATE_THRESHOLD_MINUTES)
        is_late = now > late_threshold
        late_by_minutes = int((now - shift_start).total_seconds() / 60) if is_late else 0
        
        status = 'Present'
        notes = f"Late by {late_by_minutes} minutes" if is_late else "On time"
        
        if existing:
            # Update existing record
            cursor.execute("""
                UPDATE attendance SET clock_in = ?, status = ?, notes = ?, updated_at = ?
                WHERE employee_id = ? AND date = ?
            """, (current_time, status, notes, now.isoformat(), employee_id, today))
        else:
            # Insert new record
            cursor.execute("""
                INSERT INTO attendance (employee_id, date, clock_in, status, notes)
                VALUES (?, ?, ?, ?, ?)
            """, (employee_id, today, current_time, status, notes))
        
        conn.commit()
        
        # Auto-generate meal token for eligible employees
        meal_token_generated = False
        meal_token_info = None
        
        try:
            # Check if employee is eligible for meal tokens
            cursor.execute("""
                SELECT employee_category, shift, full_name 
                FROM users WHERE username = ?
            """, (username,))
            user_info = cursor.fetchone()
            
            if user_info and user_info['employee_category'] in ('W001', 'M001'):
                shift = user_info['shift'] or 1
                meal_type_map = {1: 'Lunch', 2: 'Dinner', 3: 'Breakfast'}
                meal_type = meal_type_map.get(shift, 'Lunch')
                
                # Check if token already exists for today
                cursor.execute("""
                    SELECT id FROM meal_tokens 
                    WHERE employee_id = ? AND token_date = ?
                """, (employee_id, today))
                existing_token = cursor.fetchone()
                
                if not existing_token:
                    # Generate token automatically
                    token_id = f"MTK-{today.replace('-', '')}-{employee_id}"
                    cursor.execute("""
                        INSERT INTO meal_tokens (employee_id, token_date, shift, meal_type, status, generated_at)
                        VALUES (?, ?, ?, ?, 'Issued', GETDATE())
                    """, (employee_id, today, shift, meal_type))
                    conn.commit()
                    meal_token_generated = True
                    meal_token_info = {
                        'token_id': token_id,
                        'meal_type': meal_type,
                        'shift': shift
                    }
                    logger.info(f"Auto-generated meal token for {employee_id}")
        except Exception as token_error:
            logger.warning(f"Failed to auto-generate meal token: {token_error}")
        
        conn.close()
        
        audit_log('CHECK_IN', username, {'time': current_time, 'is_late': is_late})
        
        response_data = {
            'message': 'Check-in successful',
            'check_in_time': current_time,
            'is_late': is_late,
            'late_by_minutes': late_by_minutes,
            'notes': notes
        }
        
        if meal_token_generated:
            response_data['meal_token'] = meal_token_info
            response_data['message'] += ' - Meal token generated!'
        
        return jsonify(response_data), 200
        
    except Exception as e:
        logger.error(f"Check-in error: {e}")
        return jsonify({'error': 'Check-in failed'}), 500

@app.route('/api/attendance/check-out', methods=['POST'])
@jwt_required()
def check_out():
    """Record employee check-out with early leave detection and hours calculation"""
    try:
        username = get_jwt_identity()
        now = datetime.now()
        today = now.strftime('%Y-%m-%d')
        current_time = now.strftime('%H:%M:%S')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        # Get employee's shift from eHR (Deeproots method)
        ehr_conn = get_ehr_db_connection()
        shift_end_time = OFFICE_END_TIME  # Default fallback
        shift_hours = 8.0
        
        if ehr_conn:
            try:
                ehr_cursor = ehr_conn.cursor()
                ehr_cursor.execute("""
                    SELECT s.vFrm, s.vTo, s.nHrs
                    FROM Eview e
                    LEFT JOIN Shift s ON e.nSid = s.nShift_id
                    WHERE e.vEmpNo = ?
                """, (employee_id,))
                shift_data = ehr_cursor.fetchone()
                if shift_data and shift_data['vTo']:
                    shift_end_time = shift_data['vTo']
                    shift_hours = float(shift_data['nHrs']) if shift_data['nHrs'] else 8.0
                ehr_conn.close()
            except:
                if ehr_conn:
                    ehr_conn.close()
        
        # Check if checked in today
        cursor.execute(
            "SELECT id, clock_in, clock_out FROM attendance WHERE employee_id = ? AND date = ?",
            (employee_id, today)
        )
        existing = cursor.fetchone()
        
        if not existing or not existing['clock_in']:
            conn.close()
            return jsonify({'error': 'No check-in record found for today'}), 400
        
        if existing['clock_out']:
            conn.close()
            return jsonify({
                'error': 'Already checked out today',
                'check_out_time': existing['clock_out']
            }), 409
        
        # Calculate hours worked
        check_in_time = datetime.strptime(f"{today} {str(existing['clock_in'])[:8]}", '%Y-%m-%d %H:%M:%S')
        hours_worked = round((now - check_in_time).total_seconds() / 3600, 2)
        
        # Determine if early leave based on shift end time
        shift_end = datetime.strptime(f"{today} {shift_end_time}", '%Y-%m-%d %H:%M')
        early_threshold = shift_end - timedelta(minutes=EARLY_THRESHOLD_MINUTES)
        is_early = now < early_threshold
        early_by_minutes = int((shift_end - now).total_seconds() / 60) if is_early else 0
        
        # Update notes
        cursor.execute("SELECT notes FROM attendance WHERE id = ?", (existing['id'],))
        current_record = cursor.fetchone()
        existing_notes = current_record['notes'] if current_record else ''
        
        if is_early:
            notes = f"{existing_notes} | Early leave by {early_by_minutes} minutes"
        else:
            notes = f"{existing_notes} | Regular checkout"
        
        # Determine final status based on hours
        status = 'Present' if hours_worked >= 4 else 'Half-Day'
        
        cursor.execute("""
            UPDATE attendance SET clock_out = ?, hours_worked = ?, status = ?, notes = ?, updated_at = ?
            WHERE id = ?
        """, (current_time, hours_worked, status, notes, now.isoformat(), existing['id']))
        
        conn.commit()
        conn.close()
        
        audit_log('CHECK_OUT', username, {'time': current_time, 'hours': hours_worked, 'is_early': is_early})
        
        return jsonify({
            'message': 'Check-out successful',
            'check_out_time': current_time,
            'hours_worked': hours_worked,
            'is_early': is_early,
            'early_by_minutes': early_by_minutes,
            'status': status
        }), 200
        
    except Exception as e:
        logger.error(f"Check-out error: {e}")
        return jsonify({'error': 'Check-out failed'}), 500

@app.route('/api/attendance/today', methods=['GET'])
@jwt_required()
def get_today_attendance():
    """Get today's attendance status for current user"""
    try:
        username = get_jwt_identity()
        today = datetime.now().strftime('%Y-%m-%d')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        # Get today's record
        cursor.execute("""
            SELECT date, clock_in, clock_out, status, hours_worked, notes
            FROM attendance WHERE employee_id = ? AND date = ?
        """, (employee_id, today))
        
        record = cursor.fetchone()
        conn.close()
        
        if record:
            return jsonify({
                'has_record': True,
                'date': record['date'],
                'clock_in': record['clock_in'],
                'clock_out': record['clock_out'],
                'status': record['status'],
                'hours_worked': record['hours_worked'],
                'notes': record['notes']
            }), 200
        live = None
        try:
            live = get_live_attendance_days(today, today, employee_id).get((str(employee_id), today))
        except Exception as e:
            logger.warning(f"Could not read today's punches: {e}")
        if live:
            return jsonify(dict(live, has_record=True, date=today, notes=None)), 200
        else:
            return jsonify({
                'has_record': False,
                'date': today,
                'clock_in': None,
                'clock_out': None,
                'status': None
            }), 200
        
    except Exception as e:
        logger.error(f"Today attendance error: {e}")
        return jsonify({'error': 'Failed to fetch today attendance'}), 500

@app.route('/api/attendance/summary', methods=['GET'])
@jwt_required()
def get_attendance_summary():
    """Get attendance summary with statistics for pie chart"""
    try:
        from engine.Db_connection import get_ehr_db_connection
        
        username = get_jwt_identity()
        month = request.args.get('month', datetime.now().month, type=int)
        year = request.args.get('year', datetime.now().year, type=int)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        conn.close()
        
        import calendar
        first = f'{year}-{month:02d}-01'
        last = f'{year}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}'
        live = {k[1]: v for k, v in get_live_attendance_days(first, last, employee_id).items()}
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT hire_date, employee_category FROM users WHERE username = ?", (username,))
        me = cursor.fetchone()
        joined = str(me['hire_date'])[:10] if me['hire_date'] else ''
        cursor.execute("SELECT holiday_date FROM holidays WHERE holiday_date >= ? AND holiday_date <= ?", (first, last))
        holidays = {str(r['holiday_date'])[:10] for r in cursor.fetchall()}
        cursor.execute("SELECT start_date, end_date, is_half_day FROM leave_applications WHERE employee_id = ? AND status = 'Approved' AND start_date <= ? AND end_date >= ?", (employee_id, last, first))
        on_leave = {}
        for r in cursor.fetchall():
            d, end = datetime.strptime(str(r['start_date'])[:10], '%Y-%m-%d'), str(r['end_date'])[:10]
            while d.strftime('%Y-%m-%d') <= end:
                on_leave[d.strftime('%Y-%m-%d')] = 0.5 if r['is_half_day'] else 1
                d += timedelta(days=1)
        conn.close()
        shift_len = 8.5
        try:
            ec = get_ehr_db_connection()
            cur = ec.cursor()
            cur.execute("SELECT s.nHrs, s.vTo FROM Eview e JOIN Shift s ON e.nSid = s.nShift_id WHERE e.vEmpNo = ?", (str(employee_id),))
            sh = cur.fetchone()
            ec.close()
            if sh and sh['nHrs']:
                shift_len = shift_length_hours(sh['nHrs'])
        except Exception as e:
            logger.warning(f"Could not load shift length: {e}")
        days, absent, leave, working_days = [], 0, 0, 0
        today = datetime.now().strftime('%Y-%m-%d')
        d = datetime.strptime(first, '%Y-%m-%d')
        while d.strftime('%Y-%m-%d') <= min(last, today):
            ds = d.strftime('%Y-%m-%d')
            rec = live.get(ds)
            workday = d.weekday() != 6 and ds not in holidays and ds >= joined
            working_days += workday
            if rec:
                hrs = float(rec['hours_worked'] or 0)
                ot = round(hrs - shift_len, 2) if hrs > shift_len and me['employee_category'] != 'Management' else 0
                days.append({'date': ds, 'check_in': rec['clock_in'], 'check_out': rec['clock_out'], 'status': rec['status'], 'hours': hrs, 'ot_hours': ot})
                leave += rec['status'] == 'Leave'
                absent += rec['status'] == 'Absent'
            elif workday and ds in on_leave:
                leave += on_leave[ds]
                absent += 1 - on_leave[ds]
                days.append({'date': ds, 'check_in': None, 'check_out': None, 'status': 'Leave', 'hours': 0, 'ot_hours': 0})
            elif workday and ds < today:
                absent += 1
                days.append({'date': ds, 'check_in': None, 'check_out': None, 'status': 'Absent', 'hours': 0, 'ot_hours': 0})
            d += timedelta(days=1)
        came = [x for x in days if x['status'] not in ('Absent', 'Leave')]
        half = sum(1 for x in came if x['status'] == 'Half-Day')
        return jsonify({
            'month': month, 'year': year, 'working_days': working_days,
            'summary': {'present': len(came), 'absent': absent, 'half_day': half, 'leave': leave,
                        'overtime': round(sum(x['ot_hours'] for x in came), 2)},
            'total_hours': round(sum(x['hours'] for x in came), 1),
            'late_days': sum(1 for x in came if x['status'] == 'Late'),
            'early_leaves': sum(1 for x in came if x['check_out'] and x['date'] != today and 0 < x['hours'] < shift_len - 0.5),
            'attendance_rate': round(100 * len(came) / (len(came) + absent + leave), 1) if came else 0,
            'days': days
        }), 200

    except Exception as e:
        logger.error(f"Attendance summary error: {e}")
        return jsonify({'error': 'Failed to fetch attendance summary'}), 500

# Leave Management Configuration
# Policy: EL only, 12 days/year (Jan-Dec), max 1 per month, half-day allowed
# Carry forward: unused EL rolls over, expires after 1 year
LEAVE_TYPES = {
    'EL': {'name': 'Earned Leave', 'max_per_year': 12, 'max_per_month': 1, 'advance_notice_days': 0},
    'LOP': {'name': 'Loss of Pay', 'max_per_year': 999, 'max_per_month': 30, 'advance_notice_days': 0},
}

def _log_leave_history(cursor, employee_id, application_id, action_type, action_by, leave_days, balance_before, balance_after, remarks, leave_year=None, leave_type='EL'):
    """Insert a record into leave_history for audit tracking"""
    try:
        if leave_year is None:
            leave_year = datetime.now().year
        cursor.execute("""
            INSERT INTO leave_history 
            (employee_id, application_id, action_type, action_by, action_date, leave_days, 
             balance_before, balance_after, remarks, leave_year, leave_type, created_at)
            VALUES (?, ?, ?, ?, GETDATE(), ?, ?, ?, ?, ?, ?, GETDATE())
        """, (employee_id, application_id, action_type, action_by, leave_days,
              balance_before, balance_after, remarks, leave_year, leave_type))
    except Exception as e:
        logger.error(f"Failed to log leave history: {e}")


def _get_or_create_leave_balance(cursor, employee_id, year):
    """Get or create leave balance for employee/year, handling carry forward"""
    cursor.execute("""
        SELECT * FROM leave_balances WHERE employee_id = ? AND leave_year = ?
    """, (employee_id, year))
    balance = cursor.fetchone()
    
    if not balance:
        # Create new balance for this year with 12 EL
        # Check for carry forward from previous year
        carry_forward = 0
        carry_expiry = None
        
        cursor.execute("""
            SELECT el_available, carry_forward_days FROM leave_balances 
            WHERE employee_id = ? AND leave_year = ?
        """, (employee_id, year - 1))
        prev_balance = cursor.fetchone()
        
        if prev_balance:
            unused_el = float(prev_balance.get('el_available', 0) or 0)
            if unused_el > 0:
                carry_forward = unused_el
                # Carry forward expires after 1 year from year start
                carry_expiry = f'{year + 1}-01-01'
        
        # EL entitlement is entered employee-wise by HR (no default 12 days)
        cursor.execute("SELECT el_entitlement FROM users WHERE employee_id = ?", (employee_id,))
        ent_row = cursor.fetchone()
        entitlement = float(ent_row['el_entitlement'] or 0) if ent_row else 0.0

        cursor.execute("""
            INSERT INTO leave_balances
            (employee_id, leave_year, el_total, el_used, el_available,
             carry_forward_days, carried_forward, carry_forward_expiry, created_at, updated_at)
            VALUES (?, ?, ?, 0, ?, ?, ?, ?, GETDATE(), GETDATE())
        """, (employee_id, year, entitlement + carry_forward, entitlement + carry_forward,
              carry_forward, carry_forward, carry_expiry))
        
        cursor.execute("""
            SELECT * FROM leave_balances WHERE employee_id = ? AND leave_year = ?
        """, (employee_id, year))
        balance = cursor.fetchone()
    
    return balance


def _expire_carry_forward(cursor, employee_id, year):
    """Check and expire carry forward leaves if past expiry date"""
    cursor.execute("""
        SELECT carry_forward_days, carry_forward_expiry, el_available 
        FROM leave_balances WHERE employee_id = ? AND leave_year = ?
    """, (employee_id, year))
    balance = cursor.fetchone()
    
    if balance and balance.get('carry_forward_expiry'):
        expiry = balance['carry_forward_expiry']
        if isinstance(expiry, str):
            expiry = datetime.strptime(expiry, '%Y-%m-%d').date()
        
        today = datetime.now().date()
        cf_days = float(balance.get('carry_forward_days', 0) or 0)
        
        if today >= expiry and cf_days > 0:
            # Expire the carry forward
            el_available = float(balance.get('el_available', 0) or 0)
            new_available = max(0, el_available - cf_days)
            
            cursor.execute("""
                UPDATE leave_balances 
                SET carry_forward_days = 0, el_available = ?, updated_at = GETDATE()
                WHERE employee_id = ? AND leave_year = ?
            """, (new_available, employee_id, year))
            
            _log_leave_history(cursor, employee_id, None, 'CF_EXPIRED', 'SYSTEM',
                             cf_days, el_available, new_available,
                             f'Carry forward of {cf_days} days expired on {expiry}',
                             leave_year=year)
            return True
    return False


@app.route('/api/leaves', methods=['POST'])
@jwt_required()
def submit_leave_request():
    """Submit new leave request - EL only, max 1 per month, half-day allowed"""
    try:
        username = get_jwt_identity()
        data = request.get_json()
        
        required_fields = ['start_date', 'end_date', 'leave_type', 'reason']
        if not all(field in data for field in required_fields):
            return jsonify({'error': 'Missing required fields: start_date, end_date, leave_type, reason'}), 400
        
        leave_type = data['leave_type']
        if leave_type not in LEAVE_TYPES:
            return jsonify({'error': f'Invalid leave type. Valid types: {", ".join(LEAVE_TYPES.keys())}'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id, role, employee_category FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        user_role = user['role']
        employee_category = user['employee_category']
        
        # Check if category is eligible for leave
        if employee_category in ('M001', 'T001'):
            conn.close()
            return jsonify({
                'error': 'Employees in your category are not eligible for paid leave',
                'category': employee_category
            }), 403
        
        # Parse dates
        start_date = datetime.strptime(data['start_date'], '%Y-%m-%d')
        end_date = datetime.strptime(data['end_date'], '%Y-%m-%d')
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Validate date range
        if end_date < start_date:
            conn.close()
            return jsonify({'error': 'End date cannot be before start date'}), 400
        
        # Rule: Cannot apply for past dates (except Admin)
        if start_date < today and user_role not in ('Admin', 'MD'):
            conn.close()
            return jsonify({
                'error': 'Cannot apply for past dates. Only Admin can submit backdated leave requests.',
                'start_date': data['start_date'],
                'today': today.strftime('%Y-%m-%d')
            }), 400
        
        # Calculate days requested
        is_half_day = data.get('is_half_day', False)
        half_day_session = data.get('half_day_session', None)
        
        if is_half_day:
            days_requested = 0.5
            if not half_day_session:
                half_day_session = 'First Half'
        else:
            days_requested = (end_date - start_date).days + 1
        
        current_month = start_date.month
        current_year = start_date.year
        leave_config = LEAVE_TYPES[leave_type]
        
        # EL-specific validation: max 1 EL per month (including half-days)
        if leave_type == 'EL':
            cursor.execute("""
                SELECT COALESCE(SUM(total_days), 0) as month_leaves
                FROM leave_applications 
                WHERE employee_id = ? 
                  AND leave_type = 'EL'
                  AND MONTH(start_date) = ?
                  AND YEAR(start_date) = ?
                  AND status NOT IN ('Rejected', 'Cancelled')
            """, (employee_id, current_month, current_year))
            
            month_result = cursor.fetchone()
            month_leaves = float(month_result['month_leaves']) if month_result else 0
            
            if (month_leaves + days_requested) > leave_config['max_per_month']:
                conn.close()
                return jsonify({
                    'error': f'Monthly EL limit exceeded. You can only use {leave_config["max_per_month"]} EL per month.',
                    'max_per_month': leave_config['max_per_month'],
                    'already_used': month_leaves,
                    'requested': days_requested
                }), 400
            
            # For EL spanning multiple days, each day must be in same month
            if not is_half_day and days_requested > 1:
                if start_date.month != end_date.month:
                    conn.close()
                    return jsonify({
                        'error': 'EL cannot span across months. Max 1 EL per month. Please apply separately for each month.'
                    }), 400
        
        # Get or create leave balance, handle carry forward expiry
        balance = _get_or_create_leave_balance(cursor, employee_id, current_year)
        _expire_carry_forward(cursor, employee_id, current_year)
        
        # Re-fetch after potential expiry
        cursor.execute("""
            SELECT * FROM leave_balances WHERE employee_id = ? AND leave_year = ?
        """, (employee_id, current_year))
        balance = cursor.fetchone()
        
        # Check EL balance
        if leave_type == 'EL':
            el_available = float(balance['el_available'] or 0)
            
            if days_requested > el_available:
                conn.close()
                return jsonify({
                    'error': f'Insufficient Earned Leave balance',
                    'available': el_available,
                    'requested': days_requested
                }), 400
        
        cursor.execute("""
            SELECT is_half_day, half_day_session FROM leave_applications
            WHERE employee_id = ? AND status IN ('Pending', 'Approved') AND start_date <= ? AND end_date >= ?
        """, (employee_id, data['end_date'], data['start_date']))
        for other in cursor.fetchall():
            if not (is_half_day and other['is_half_day'] and other['half_day_session'] != half_day_session):
                conn.close()
                return jsonify({'error': 'You already have a leave request for these dates'}), 400
        
        # Insert leave application
        cursor.execute("""
            INSERT INTO leave_applications 
            (employee_id, leave_type, start_date, end_date, total_days, 
             is_half_day, half_day_session, reason, status, applied_on)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', GETDATE())
        """, (
            employee_id, leave_type, data['start_date'], data['end_date'], 
            days_requested, 1 if is_half_day else 0, half_day_session, data['reason']
        ))
        
        # Get the inserted ID
        cursor.execute("SELECT SCOPE_IDENTITY() as id")
        result = cursor.fetchone()
        leave_id = result['id'] if result else None
        
        # Log to leave_history
        el_available = float(balance['el_available'] or 0) if leave_type == 'EL' else None
        _log_leave_history(cursor, employee_id, leave_id, 'APPLIED', employee_id,
                          days_requested, el_available, el_available,
                          f'Leave applied: {leave_type} for {days_requested} day(s)',
                          leave_year=current_year, leave_type=leave_type)
        
        conn.commit()
        conn.close()
        
        audit_log('LEAVE_REQUEST_SUBMITTED', username, {
            'leave_id': leave_id,
            'start_date': data['start_date'],
            'end_date': data['end_date'],
            'leave_type': leave_type,
            'days': days_requested
        })
        
        return jsonify({
            'message': 'Leave request submitted successfully',
            'leave_id': leave_id,
            'days_requested': days_requested,
            'leave_type': leave_config['name'],
            'status': 'Pending'
        }), 201
        
    except ValueError as e:
        logger.error(f"Leave date parsing error: {e}")
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
    except Exception as e:
        logger.error(f"Leave submission error: {e}")
        return jsonify({'error': 'Failed to submit leave request'}), 500

@app.route('/api/leaves', methods=['GET'])
@jwt_required()
def get_leave_requests():
    """Get leave requests for current user"""
    try:
        username = get_jwt_identity()
        status_filter = request.args.get('status', None)
        year = request.args.get('year', datetime.now().year, type=int)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        query = """
            SELECT id, leave_type, start_date, end_date, total_days, 
                   is_half_day, half_day_session,
                   reason, status, reviewed_by, reviewed_on, 
                   reviewer_comments, applied_on
            FROM leave_applications 
            WHERE employee_id = ? AND YEAR(start_date) >= ?
        """
        params = [employee_id, year]
        
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        
        query += " ORDER BY applied_on DESC"
        
        cursor.execute(query, params)
        leaves = cursor.fetchall()
        conn.close()
        
        leave_list = []
        for leave in leaves:
            leave_list.append({
                'id': leave['id'],
                'leave_type': leave['leave_type'],
                'leave_type_name': LEAVE_TYPES.get(leave['leave_type'], {}).get('name', leave['leave_type']),
                'start_date': str(leave['start_date']) if leave['start_date'] else None,
                'end_date': str(leave['end_date']) if leave['end_date'] else None,
                'days_requested': float(leave['total_days']) if leave['total_days'] else 0,
                'is_half_day': bool(leave.get('is_half_day', False)),
                'half_day_session': leave.get('half_day_session', None),
                'reason': leave['reason'],
                'status': leave['status'],
                'approved_by': leave['reviewed_by'],
                'approved_on': str(leave['reviewed_on']) if leave['reviewed_on'] else None,
                'rejection_reason': leave['reviewer_comments'],
                'applied_on': str(leave['applied_on']) if leave['applied_on'] else None
            })
        
        return jsonify({'leaves': leave_list}), 200
        
    except Exception as e:
        logger.error(f"Get leaves error: {e}")
        return jsonify({'error': 'Failed to fetch leave requests'}), 500

@app.route('/api/leaves/balance', methods=['GET'])
@jwt_required()
def get_leave_balance():
    """Get leave balance for current user - EL only"""
    try:
        username = get_jwt_identity()
        year = request.args.get('year', datetime.now().year, type=int)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id and category
        cursor.execute("SELECT employee_id, employee_category FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        category = user['employee_category']
        
        # Not eligible categories
        if category in ('M001', 'T001'):
            conn.close()
            return jsonify({
                'eligible': False,
                'category': category,
                'message': 'Not eligible for paid leave'
            }), 200
        
        # Get or create balance with carry forward handling
        balance = _get_or_create_leave_balance(cursor, employee_id, year)
        _expire_carry_forward(cursor, employee_id, year)
        
        # Re-fetch after potential expiry
        cursor.execute("""
            SELECT * FROM leave_balances WHERE employee_id = ? AND leave_year = ?
        """, (employee_id, year))
        balance = cursor.fetchone()
        
        conn.commit()
        conn.close()
        
        el_total = float(balance['el_total'] or 0)
        el_used = float(balance['el_used'] or 0)
        el_available = float(balance['el_available'] or 0)
        carry_forward_days = float(balance['carry_forward_days'] or 0)
        carry_forward_expiry = str(balance['carry_forward_expiry']) if balance.get('carry_forward_expiry') else None
        
        return jsonify({
            'eligible': True,
            'year': year,
            'balance': {
                'earned_leave': {
                    'code': 'EL',
                    'name': 'Earned Leave',
                    'total': el_total,
                    'used': el_used,
                    'available': el_available,
                    'carry_forward': carry_forward_days,
                    'carry_forward_expiry': carry_forward_expiry
                }
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Get leave balance error: {e}")
        return jsonify({'error': 'Failed to fetch leave balance'}), 500

@app.route('/api/leaves/<int:leave_id>/cancel', methods=['PUT'])
@jwt_required()
def cancel_leave_request(leave_id):
    """Cancel a pending leave request"""
    try:
        username = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        # Get leave request
        cursor.execute("""
            SELECT * FROM leave_applications WHERE id = ? AND employee_id = ?
        """, (leave_id, employee_id))
        
        leave = cursor.fetchone()
        
        if not leave:
            conn.close()
            return jsonify({'error': 'Leave request not found'}), 404
        
        if leave['status'] != 'Pending':
            conn.close()
            return jsonify({'error': f'Cannot cancel a {leave["status"].lower()} leave request'}), 400
        
        # Cancel the request
        cursor.execute("""
            UPDATE leave_applications SET status = 'Cancelled'
            WHERE id = ?
        """, (leave_id,))
        
        # Log to leave_history
        start_date = leave['start_date']
        if isinstance(start_date, str):
            leave_year = datetime.strptime(start_date, '%Y-%m-%d').year
        else:
            leave_year = start_date.year
        
        _log_leave_history(cursor, employee_id, leave_id, 'CANCELLED', employee_id,
                          float(leave['total_days']), None, None,
                          'Leave request cancelled by employee',
                          leave_year=leave_year, leave_type=leave.get('leave_type', 'EL'))
        
        conn.commit()
        conn.close()
        
        audit_log('LEAVE_REQUEST_CANCELLED', username, {'leave_id': leave_id})
        
        return jsonify({'message': 'Leave request cancelled successfully'}), 200
        
    except Exception as e:
        logger.error(f"Cancel leave error: {e}")
        return jsonify({'error': 'Failed to cancel leave request'}), 500

@app.route('/api/hr/leaves', methods=['GET'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def get_all_leave_requests():
    """Get all leave requests for HR approval"""
    try:
        status_filter = request.args.get('status', 'Pending')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        query = """
            SELECT la.*, u.full_name, u.department, u.employee_category
            FROM leave_applications la
            JOIN users u ON la.employee_id = u.employee_id
        """
        
        if status_filter:
            query += " WHERE la.status = ?"
            cursor.execute(query + " ORDER BY la.applied_on DESC", (status_filter,))
        else:
            cursor.execute(query + " ORDER BY la.applied_on DESC")
        
        leaves = cursor.fetchall()
        conn.close()
        
        leave_list = []
        for leave in leaves:
            leave_list.append({
                'id': leave['id'],
                'employee_id': leave['employee_id'],
                'employee_name': leave['full_name'],
                'department': leave['department'],
                'category': leave['employee_category'],
                'leave_type': leave['leave_type'],
                'leave_type_name': LEAVE_TYPES.get(leave['leave_type'], {}).get('name', leave['leave_type']),
                'start_date': str(leave['start_date']) if leave['start_date'] else None,
                'end_date': str(leave['end_date']) if leave['end_date'] else None,
                'days_requested': float(leave['total_days']) if leave['total_days'] else 0,
                'is_half_day': bool(leave.get('is_half_day', False)),
                'half_day_session': leave.get('half_day_session', None),
                'reason': leave['reason'],
                'status': leave['status'],
                'applied_on': str(leave['applied_on']) if leave['applied_on'] else None,
                'reviewed_by': leave.get('reviewed_by'),
                'reviewer_comments': leave.get('reviewer_comments')
            })
        
        return jsonify({'leaves': leave_list}), 200
        
    except Exception as e:
        logger.error(f"HR get leaves error: {e}")
        return jsonify({'error': 'Failed to fetch leave requests'}), 500

@app.route('/api/hr/leaves/<int:leave_id>/approve', methods=['PUT'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def approve_leave_request(leave_id):
    """Approve a leave request - deducts from EL balance and logs history"""
    try:
        username = get_jwt_identity()
        data = request.get_json() or {}
        approve_message = data.get('message', '')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get approver's employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        approver = cursor.fetchone()
        
        if not approver:
            conn.close()
            return jsonify({'error': 'Approver not found'}), 404
        
        # Get leave request
        cursor.execute("SELECT * FROM leave_applications WHERE id = ?", (leave_id,))
        leave = cursor.fetchone()
        
        if not leave:
            conn.close()
            return jsonify({'error': 'Leave request not found'}), 404
        
        if leave['status'] != 'Pending':
            conn.close()
            return jsonify({'error': f'Cannot approve a {leave["status"].lower()} leave request'}), 400
        
        # Update leave status with optional message
        if approve_message:
            cursor.execute("""
                UPDATE leave_applications 
                SET status = 'Approved', reviewed_by = ?, reviewed_on = GETDATE(), reviewer_comments = ?
                WHERE id = ?
            """, (approver['employee_id'], approve_message, leave_id))
        else:
            cursor.execute("""
                UPDATE leave_applications 
                SET status = 'Approved', reviewed_by = ?, reviewed_on = GETDATE()
                WHERE id = ?
            """, (approver['employee_id'], leave_id))
        
        # Update leave balance - deduct from EL
        leave_type = leave['leave_type']
        days = float(leave['total_days'])
        
        start_date = leave['start_date']
        if isinstance(start_date, str):
            year = datetime.strptime(start_date, '%Y-%m-%d').year
        else:
            year = start_date.year
        
        if leave_type == 'EL':
            # Get current balance before update
            balance = _get_or_create_leave_balance(cursor, leave['employee_id'], year)
            el_available_before = float(balance['el_available'] or 0)
            el_used_before = float(balance['el_used'] or 0)
            
            el_available_after = el_available_before - days
            el_used_after = el_used_before + days
            
            cursor.execute("""
                UPDATE leave_balances 
                SET el_available = ?, el_used = ?, updated_at = GETDATE()
                WHERE employee_id = ? AND leave_year = ?
            """, (el_available_after, el_used_after, leave['employee_id'], year))
            
            # Log to leave_history
            remarks = f'Leave approved by HR'
            if approve_message:
                remarks += f': {approve_message}'
            _log_leave_history(cursor, leave['employee_id'], leave_id, 'APPROVED',
                              approver['employee_id'], days, el_available_before, el_available_after,
                              remarks, leave_year=year, leave_type='EL')
        elif leave_type == 'LOP':
            _log_leave_history(cursor, leave['employee_id'], leave_id, 'APPROVED',
                              approver['employee_id'], days, None, None,
                              f'LOP approved by HR. {approve_message}'.strip(),
                              leave_year=year, leave_type='LOP')
        
        conn.commit()
        conn.close()
        
        audit_log('LEAVE_APPROVED', username, {'leave_id': leave_id, 'employee_id': leave['employee_id']})
        
        return jsonify({'message': 'Leave request approved successfully'}), 200
        
    except Exception as e:
        logger.error(f"Approve leave error: {e}")
        return jsonify({'error': 'Failed to approve leave request'}), 500

@app.route('/api/hr/leaves/<int:leave_id>/reject', methods=['PUT'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def reject_leave_request(leave_id):
    """Reject a leave request with reason - logs to leave_history"""
    try:
        username = get_jwt_identity()
        data = request.get_json()
        rejection_reason = data.get('reason', 'No reason provided')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get approver's employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        approver = cursor.fetchone()
        
        if not approver:
            conn.close()
            return jsonify({'error': 'Approver not found'}), 404
        
        # Get leave request
        cursor.execute("SELECT * FROM leave_applications WHERE id = ?", (leave_id,))
        leave = cursor.fetchone()
        
        if not leave:
            conn.close()
            return jsonify({'error': 'Leave request not found'}), 404
        
        if leave['status'] != 'Pending':
            conn.close()
            return jsonify({'error': f'Cannot reject a {leave["status"].lower()} leave request'}), 400
        
        # Update leave status
        cursor.execute("""
            UPDATE leave_applications 
            SET status = 'Rejected', reviewed_by = ?, reviewed_on = GETDATE(), reviewer_comments = ?
            WHERE id = ?
        """, (approver['employee_id'], rejection_reason, leave_id))
        
        # Log to leave_history
        start_date = leave['start_date']
        if isinstance(start_date, str):
            leave_year = datetime.strptime(start_date, '%Y-%m-%d').year
        else:
            leave_year = start_date.year
        
        _log_leave_history(cursor, leave['employee_id'], leave_id, 'REJECTED',
                          approver['employee_id'], float(leave['total_days']), None, None,
                          f'Rejected: {rejection_reason}',
                          leave_year=leave_year, leave_type=leave.get('leave_type', 'EL'))
        
        conn.commit()
        conn.close()
        
        audit_log('LEAVE_REJECTED', username, {'leave_id': leave_id, 'reason': rejection_reason})
        
        return jsonify({'message': 'Leave request rejected'}), 200
        
    except Exception as e:
        logger.error(f"Reject leave error: {e}")
        return jsonify({'error': 'Failed to reject leave request'}), 500


@app.route('/api/leaves/history', methods=['GET'])
@jwt_required()
def get_leave_history():
    """Get leave history for current employee - tracks all leave actions"""
    try:
        username = get_jwt_identity()
        year = request.args.get('year', datetime.now().year, type=int)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        cursor.execute("""
            SELECT lh.*, la.leave_type as app_leave_type, la.start_date, la.end_date, 
                   la.total_days, la.status as app_status, la.reason as app_reason,
                   la.is_half_day, la.half_day_session
            FROM leave_history lh
            LEFT JOIN leave_applications la ON lh.application_id = la.id
            WHERE lh.employee_id = ?
              AND (lh.leave_year = ? OR YEAR(lh.action_date) = ?)
            ORDER BY lh.action_date DESC
        """, (employee_id, year, year))
        
        history = cursor.fetchall()
        conn.close()
        
        history_list = []
        for h in history:
            history_list.append({
                'id': h['id'],
                'application_id': h.get('application_id'),
                'action_type': h['action_type'],
                'action_by': h.get('action_by'),
                'action_date': str(h['action_date']) if h.get('action_date') else None,
                'leave_days': float(h['leave_days']) if h.get('leave_days') else None,
                'balance_before': float(h['balance_before']) if h.get('balance_before') else None,
                'balance_after': float(h['balance_after']) if h.get('balance_after') else None,
                'remarks': h.get('remarks'),
                'leave_type': h.get('leave_type') or h.get('app_leave_type'),
                'leave_year': h.get('leave_year'),
                # Application details
                'start_date': str(h.get('start_date')) if h.get('start_date') else None,
                'end_date': str(h.get('end_date')) if h.get('end_date') else None,
                'total_days': float(h['total_days']) if h.get('total_days') else None,
                'app_status': h.get('app_status'),
                'app_reason': h.get('app_reason'),
                'is_half_day': bool(h.get('is_half_day', False)),
                'half_day_session': h.get('half_day_session')
            })
        
        return jsonify({'history': history_list, 'year': year}), 200
        
    except Exception as e:
        logger.error(f"Get leave history error: {e}")
        return jsonify({'error': 'Failed to fetch leave history'}), 500


@app.route('/api/hr/leaves/history', methods=['GET'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def get_hr_leave_history():
    """Get leave history for all employees - HR view"""
    try:
        year = request.args.get('year', datetime.now().year, type=int)
        employee_id_filter = request.args.get('employee_id', None)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        query = """
            SELECT lh.*, u.full_name, u.department,
                   la.leave_type as app_leave_type, la.start_date, la.end_date, 
                   la.total_days, la.status as app_status, la.reason as app_reason
            FROM leave_history lh
            LEFT JOIN leave_applications la ON lh.application_id = la.id
            LEFT JOIN users u ON lh.employee_id = u.employee_id
            WHERE (lh.leave_year = ? OR YEAR(lh.action_date) = ?)
        """
        params = [year, year]
        
        if employee_id_filter:
            query += " AND lh.employee_id = ?"
            params.append(employee_id_filter)
        
        query += " ORDER BY lh.action_date DESC"
        
        cursor.execute(query, params)
        history = cursor.fetchall()
        conn.close()
        
        history_list = []
        for h in history:
            history_list.append({
                'id': h['id'],
                'employee_id': h['employee_id'],
                'employee_name': h.get('full_name', ''),
                'department': h.get('department', ''),
                'application_id': h.get('application_id'),
                'action_type': h['action_type'],
                'action_by': h.get('action_by'),
                'action_date': str(h['action_date']) if h.get('action_date') else None,
                'leave_days': float(h['leave_days']) if h.get('leave_days') else None,
                'balance_before': float(h['balance_before']) if h.get('balance_before') else None,
                'balance_after': float(h['balance_after']) if h.get('balance_after') else None,
                'remarks': h.get('remarks'),
                'leave_type': h.get('leave_type') or h.get('app_leave_type'),
                'start_date': str(h.get('start_date')) if h.get('start_date') else None,
                'end_date': str(h.get('end_date')) if h.get('end_date') else None,
                'total_days': float(h['total_days']) if h.get('total_days') else None,
                'app_status': h.get('app_status'),
                'app_reason': h.get('app_reason')
            })
        
        return jsonify({'history': history_list, 'year': year}), 200
        
    except Exception as e:
        logger.error(f"HR get leave history error: {e}")
        return jsonify({'error': 'Failed to fetch leave history'}), 500


# ============================================================
# HOLIDAYS MANAGEMENT
# ============================================================

@app.route('/api/holidays', methods=['GET'])
@jwt_required()
def get_holidays():
    """Get holidays for calendar display"""
    try:
        year = request.args.get('year', datetime.now().year, type=int)
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, holiday_date, holiday_name, day_of_week, year
            FROM holidays
            WHERE year = ?
            ORDER BY holiday_date
        """, [year])
        
        holidays = cursor.fetchall()
        conn.close()
        
        holidays_list = []
        for h in holidays:
            holidays_list.append({
                'id': h['id'],
                'date': str(h['holiday_date']),
                'name': h['holiday_name'],
                'day': h.get('day_of_week', ''),
                'year': h['year']
            })
        
        return jsonify({'holidays': holidays_list, 'year': year}), 200
        
    except Exception as e:
        logger.error(f"Get holidays error: {e}")
        return jsonify({'error': 'Failed to fetch holidays'}), 500


@app.route('/api/hr/holidays/sync', methods=['POST'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def sync_holidays_from_excel():
    """Sync holidays from Calendar.xlsx to database"""
    try:
        # Check if pandas is available
        if not PANDAS_AVAILABLE:
            return jsonify({'error': 'Pandas not installed. Install with: pip install pandas openpyxl'}), 500
        
        excel_path = r'D:\Calendar.xlsx'
        
        # Read Excel file
        if not os.path.exists(excel_path):
            return jsonify({'error': f'Calendar file not found at {excel_path}'}), 404
        
        df = pd.read_excel(excel_path, engine='openpyxl')
        
        # Validate columns
        required_cols = ['S.NO', 'Description of Holiday', 'Day', 'Date(dd/mm/yyyy)']
        if not all(col in df.columns for col in required_cols):
            return jsonify({'error': 'Invalid Excel format. Required columns: S.NO, Description of Holiday, Day, Date(dd/mm/yyyy)'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        added_count = 0
        updated_count = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                # Parse date - handle both string (DD/MM/YYYY) and datetime formats
                date_val = row['Date(dd/mm/yyyy)']
                if pd.isna(date_val):
                    continue
                
                if isinstance(date_val, str):
                    # Parse DD/MM/YYYY format
                    holiday_date = datetime.strptime(date_val.strip(), '%d/%m/%Y').date()
                else:
                    # Handle datetime objects (Excel may convert dates)
                    holiday_date = pd.to_datetime(date_val).date()
                holiday_date = _check_holiday_date(holiday_date, row['Day'])
                
                holiday_name = str(row['Description of Holiday']).strip()
                day_of_week = str(row['Day']).strip() if pd.notna(row['Day']) else ''
                year = holiday_date.year
                
                # Convert date to string for SQL Server compatibility
                date_str = holiday_date.strftime('%Y-%m-%d')
                
                # Check if holiday already exists
                cursor.execute("""
                    SELECT id FROM holidays WHERE holiday_date = ?
                """, [date_str])
                existing = cursor.fetchone()
                
                if existing:
                    # Update existing
                    cursor.execute("""
                        UPDATE holidays
                        SET holiday_name = ?, day_of_week = ?, year = ?
                        WHERE holiday_date = ?
                    """, [holiday_name, day_of_week, year, date_str])
                    updated_count += 1
                else:
                    # Insert new
                    cursor.execute("""
                        INSERT INTO holidays (holiday_date, holiday_name, day_of_week, year)
                        VALUES (?, ?, ?, ?)
                    """, [date_str, holiday_name, day_of_week, year])
                    added_count += 1
                    
            except Exception as row_error:
                errors.append(f"Row {idx + 1}: {str(row_error)}")
                logger.error(f"Error processing row {idx + 1}: {row_error}")
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Holidays synced successfully',
            'added': added_count,
            'updated': updated_count,
            'errors': errors
        }), 200
        
    except Exception as e:
        logger.error(f"Sync holidays error: {e}")
        return jsonify({'error': f'Failed to sync holidays: {str(e)}'}), 500


# ============================================================
# CLIENT REVIEW 24-11-2026 — shared helpers
# ============================================================
# (label, alternative payload keys) — Employee form mandatory fields
MANDATORY_EMPLOYEE_FIELDS = [
    ('Employee ID', ('employee_id',)),
    ('Employee Name', ('full_name',)),
    ('Gender', ('gender',)),
    ('Date of Birth', ('date_of_birth',)),
    ('Blood Group', ('blood_group_id',)),
    ('Category', ('employee_category', 'category_id')),
    ('Department', ('department_id', 'department')),
    ('Notice Period', ('resign_notice_days', 'notice_period_days')),
    ('District', ('perm_district', 'district')),
    ('PIN Code', ('perm_pincode', 'pincode')),
    ('Mobile Number', ('mobile', 'phone')),
    ('Aadhaar Card Number', ('aadhaar_number',)),
]


def _to_int(v):
    try:
        if v is None or str(v).strip() == '':
            return None
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _to_float(v):
    try:
        if v is None or str(v).strip() == '':
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _gender_label(g):
    s = str(g or '').strip().upper()
    if not s:
        return None
    return 'Female' if s.startswith('F') else 'Male'


def _marital_label(m):
    labels = {1: 'Single', 2: 'Married', 3: 'Divorced', 4: 'Widowed'}
    i = _to_int(m)
    if i in labels:
        return labels[i]
    return str(m) if m not in (None, '') else None


def _missing_mandatory_employee_fields(data):
    missing = []
    for label, keys in MANDATORY_EMPLOYEE_FIELDS:
        if not any(str(data.get(k) if data.get(k) is not None else '').strip() for k in keys):
            missing.append(label)
    return missing


def _validate_employee_formats(data):
    mobile = re.sub(r'\D', '', str(data.get('mobile') or data.get('phone') or ''))
    if mobile and len(mobile) != 10:
        return 'Mobile Number must be 10 digits'
    pin = re.sub(r'\D', '', str(data.get('perm_pincode') or data.get('pincode') or ''))
    if pin and len(pin) != 6:
        return 'PIN Code must be 6 digits'
    aadhaar = re.sub(r'\D', '', str(data.get('aadhaar_number') or ''))
    if aadhaar and len(aadhaar) != 12:
        return 'Aadhaar Card Number must be 12 digits'
    uan = str(data.get('uan_number') or '').strip()
    if uan and not re.fullmatch(r'\d{12}', uan):
        return 'UAN Number must be exactly 12 digits (numbers only)'
    notice = data.get('resign_notice_days', data.get('notice_period_days'))
    if notice not in (None, '') and (_to_int(notice) is None or _to_int(notice) < 0):
        return 'Notice Period must be a number of days'
    dob = str(data.get('date_of_birth') or '')[:10]
    if dob:
        try:
            if datetime.strptime(dob, '%Y-%m-%d').date() >= datetime.now().date():
                return 'Date of Birth must be in the past'
        except ValueError:
            return 'Date of Birth is not a valid date'
    return None


def _get_or_create_master(cursor, table, idcol, namecol, name, extra=None):
    """Return the id of a Live master row with this name (case-insensitive),
    creating it if needed. Used for 'Others' department/designation and for
    typed College / University names."""
    max_len = {'Colleges': 200, 'Universities': 200, 'designation': 100}.get(table, 50)
    name = re.sub(r'\s+', ' ', (name or '').strip())[:max_len]
    if not name:
        return None
    cursor.execute(f"SELECT TOP 1 {idcol} AS id, Live FROM {table} WHERE LOWER(LTRIM(RTRIM({namecol}))) = LOWER(?) "
                   f"ORDER BY Live DESC, {idcol}", (name,))
    row = cursor.fetchone()
    if row:
        if not row['Live']:
            cursor.execute(f"UPDATE {table} SET Live = 1 WHERE {idcol} = ?", (row['id'],))
        return row['id']
    cols, vals = [namecol, 'Live'], [name, 1]
    for k, v in (extra or {}).items():
        cols.append(k)
        vals.append(v)
    cursor.execute(f"INSERT INTO {table} ({', '.join(cols)}) OUTPUT INSERTED.{idcol} AS id "
                   f"VALUES ({', '.join('?' for _ in vals)})", vals)
    return cursor.fetchone()['id']


def _apply_other_org_values(data):
    """'Others' option (client feedback 12-12-2026): when HR picks Others and
    types a department / designation name, store that name as a new master
    entry and point the employee at it. Mutates and returns data."""
    dept_other = (data.get('department_other') or '').strip()
    desig_other = (data.get('designation_other') or '').strip()
    if not dept_other and not desig_other:
        return data
    conn = get_ehr_db_connection()
    if not conn:
        return data
    try:
        cur = conn.cursor()

        def _is_others(table, idcol, namecol, val):
            if val in (None, ''):
                return True
            if not str(val).strip().isdigit():
                return str(val).strip().lower() == 'others'
            cur.execute(f"SELECT {namecol} AS name FROM {table} WHERE {idcol} = ?", (int(val),))
            r = cur.fetchone()
            return (not r) or (r['name'] or '').strip().lower() == 'others'

        dept_val = data.get('department_id', data.get('department'))
        if dept_other and _is_others('Department', 'nDept_id', 'vDepartment', dept_val):
            new_id = _get_or_create_master(cur, 'Department', 'nDept_id', 'vDepartment', dept_other,
                                           {'vDesc': dept_other[:50], 'vShort': dept_other[:10]})
            data['department' if 'department' in data else 'department_id'] = new_id
            dept_val = new_id
        desig_val = data.get('designation_id')
        if desig_other and _is_others('designation', 'nDesig_id', 'vDesignation', desig_val):
            dept_for_desig = int(dept_val) if str(dept_val or '').strip().isdigit() else None
            data['designation_id'] = _get_or_create_master(
                cur, 'designation', 'nDesig_id', 'vDesignation', desig_other,
                {'vShort': desig_other[:10], 'nLevel': 1, 'nDept_id': dept_for_desig})
        conn.commit()
    except Exception as e:
        logger.error(f"Others department/designation error: {e}")
    finally:
        conn.close()
    return data


def _default_branch(cursor):
    """The form does not ask for a branch, and the payroll view needs a real one"""
    cursor.execute("SELECT TOP 1 nBranch_id FROM Branch WHERE Live = 1 ORDER BY nBranch_id")
    row = cursor.fetchone()
    return row[0] if row else None


def _resolve_org_names(data):
    """Map the eHR master IDs sent by the Employee form to names (users table
    stores names; EmployeeCompany stores IDs). Accepts IDs or names."""
    out = {'dept_id': None, 'department': None, 'cat_id': None, 'category': None,
           'division_id': None, 'division': None, 'desig_id': None, 'designation': None}
    wanted = {
        'dept': (data.get('department_id', data.get('department')), 'Department', 'nDept_id', 'vDepartment'),
        'cat': (data.get('employee_category', data.get('category_id')), 'Category', 'nCat_id', 'vCategory'),
        'division': (data.get('division_id', data.get('division')), 'Division', 'nDivision_id', 'vDivision'),
        'desig': (data.get('designation_id'), 'designation', 'nDesig_id', 'vDesignation'),
    }
    if not any(v[0] not in (None, '') for v in wanted.values()):
        return out
    conn = get_ehr_db_connection()
    if not conn:
        return out
    try:
        cur = conn.cursor()
        for key, (val, table, idcol, namecol) in wanted.items():
            if val in (None, ''):
                continue
            if str(val).strip().isdigit():
                cur.execute(f"SELECT {idcol} AS id, {namecol} AS name FROM {table} WHERE {idcol} = ?", (int(val),))
            else:
                cur.execute(f"SELECT {idcol} AS id, {namecol} AS name FROM {table} WHERE {namecol} = ?", (str(val).strip(),))
            row = cur.fetchone()
            if not row:
                continue
            name_key = {'dept': 'department', 'cat': 'category', 'division': 'division', 'desig': 'designation'}[key]
            id_key = {'dept': 'dept_id', 'cat': 'cat_id', 'division': 'division_id', 'desig': 'desig_id'}[key]
            out[id_key] = row['id']
            out[name_key] = (row['name'] or '').strip()
    finally:
        conn.close()
    return out


def _apply_el_entitlement(cursor, employee_id, year, entitlement):
    """Set the employee's EL entitlement for a year: el_total = entitlement +
    carry forward; el_available = el_total - el_used."""
    entitlement = float(entitlement or 0)
    cursor.execute("SELECT el_used, carry_forward_days FROM leave_balances WHERE employee_id = ? AND leave_year = ?",
                   (employee_id, year))
    row = cursor.fetchone()
    if row:
        used = float(row['el_used'] or 0)
        cf = float(row['carry_forward_days'] or 0)
        total = entitlement + cf
        cursor.execute("""UPDATE leave_balances SET el_total = ?, el_available = ?, updated_at = GETDATE()
                          WHERE employee_id = ? AND leave_year = ?""",
                       (total, max(0.0, total - used), employee_id, year))
    else:
        cursor.execute("""INSERT INTO leave_balances (employee_id, leave_year, el_total, el_used, el_available,
                              carry_forward_days, carried_forward, created_at, updated_at)
                          VALUES (?, ?, ?, 0, ?, 0, 0, GETDATE(), GETDATE())""",
                       (employee_id, year, entitlement, entitlement))


def _save_employee_deductions(cursor, employee_id, items, updated_by):
    """items: [{code, enabled, amount}] — fixed monthly deductions per employee."""
    for it in items or []:
        code = str(it.get('code') or '').strip().upper()
        if not code:
            continue
        enabled = 1 if it.get('enabled') else 0
        amount = _to_float(it.get('amount')) or 0
        cursor.execute("""
            MERGE employee_deductions AS t
            USING (SELECT ? AS employee_id, ? AS deduction_code) AS s
            ON t.employee_id = s.employee_id AND t.deduction_code = s.deduction_code
            WHEN MATCHED THEN UPDATE SET is_enabled = ?, amount = ?, updated_by = ?, updated_at = GETDATE()
            WHEN NOT MATCHED THEN INSERT (employee_id, deduction_code, is_enabled, amount, updated_by, updated_at)
                 VALUES (?, ?, ?, ?, ?, GETDATE());
        """, (employee_id, code, enabled, amount, updated_by, employee_id, code, enabled, amount, updated_by))


import math as _math

PF_WAGE_CEILING = 25000   # client's PF model: PF salary = (earned) Basic & DA, max 25,000
EPS_WAGE_CEILING = 15000  # statutory EPS (pension) wage ceiling - used in PF ECR / abstract
ESI_GROSS_LIMIT = 21000   # ESI applies only when fixed gross <= 21,000


def excel_round(n):
    """Round like Excel's ROUND(x, 0): .5 goes away from zero (18222.5 -> 18223)."""
    n = float(n or 0)
    return int(_math.floor(abs(n) + 0.5 + 1e-9)) * (1 if n >= 0 else -1)


def compute_salary_from_gross(gross_input):
    """Server-side salary calculator — authoritative mirror of the
    'Salary and CTC' Excel sheet. HR supplies Gross; everything else derives.
    Returns a dict of all derived components.
    """
    try:
        gross = float(gross_input or 0)
    except (TypeError, ValueError):
        gross = 0.0
    r0 = excel_round  # Excel ROUND (half away from zero), not Python's banker's rounding
    ru0 = lambda n: int(_math.ceil(n - 1e-9))
    basic_da = r0(gross * 0.50)
    hra = r0(gross * 0.25)
    oa = r0(gross * 0.15)
    wa = r0(gross * 0.10)
    per_day = r0(gross / 26) if gross else 0
    # PF / ESI per the client's 'PF Calculation Model.xlsx' (12-12-2026):
    #   PF salary  = Basic & DA, capped at PF_WAGE_CEILING;  EPF = ROUND(12%)
    #   ESI salary = BA&DA + HRA + OA (gross - WA), only when gross <= 21000; ESI = ROUND(0.75%)
    esi_salary = (basic_da + hra + oa) if gross <= ESI_GROSS_LIMIT else 0
    pf_salary = min(basic_da, PF_WAGE_CEILING)
    esi_deduction = r0(esi_salary * 0.0075)
    pf_deduction = r0(pf_salary * 0.12)
    esi_contribution = ru0(esi_salary * 0.0325)
    pf_contribution = pf_deduction
    net_salary = gross - esi_deduction - pf_deduction
    bonus = r0(gross * 0.0833)
    ctc = gross + esi_contribution + pf_contribution + bonus
    ot_per_hour = r0((gross / 26) / 8) if gross else 0
    return {
        'gross': gross, 'basic_da': basic_da, 'hra': hra, 'oa': oa, 'wa': wa,
        'per_day': per_day, 'esi_salary': esi_salary, 'pf_salary': pf_salary,
        'esi_deduction': esi_deduction, 'pf_deduction': pf_deduction,
        'esi_contribution': esi_contribution, 'pf_contribution': pf_contribution,
        'net_salary': net_salary, 'bonus': bonus, 'ctc': ctc, 'ot_per_hour': ot_per_hour,
    }


@app.route('/api/hr/employees', methods=['POST'])
@jwt_required()
def create_employee():
    """HR creates a new employee and sends credentials via email"""
    try:
        current_user = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Only HR, Admin, MD can create employees
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized - HR access required'}), 403
        
        data = request.get_json()
        
        # Map frontend form field names to backend field names
        field_aliases = {
            'division_id': 'division', 'department_id': 'department',
            'perm_address1': 'address', 'perm_address2': 'address_line2',
            'perm_city': 'city', 'perm_pincode': 'pincode',
            'skill_type': 'skill_name', 'reporting_to1': 'reporting_manager_name',
            'date_of_exit': 'date_of_leaving', 'net_salary': 'net_pay',
            'company_hostel': 'hostel_flag', 'bus_route': 'bus_id', 'mobile': 'phone',
        }
        normalized = {}
        for key, value in data.items():
            normalized[field_aliases.get(key, key)] = value
        data = normalized
        
        # Log received data for debugging
        logger.info(f"Create employee request data keys: {list(data.keys()) if data else 'None'}")
        logger.info(f"employee_id: {data.get('employee_id')}, full_name: {data.get('full_name')}, email: {data.get('email')}, role: {data.get('role')}")
        logger.info(f"username: {data.get('username')}, password: {'***' if data.get('password') else 'None'}")
        
        if not data.get('role'):
            data['role'] = 'Employee'

        # Mandatory fields (client review 24-11-2026) — everything else is optional
        missing = _missing_mandatory_employee_fields(data)
        if missing:
            logger.warning(f"Missing mandatory fields: {missing}")
            return jsonify({'error': 'Please fill the mandatory fields: ' + ', '.join(missing),
                            'missing_fields': missing}), 400
        format_err = _validate_employee_formats(data)
        if format_err:
            return jsonify({'error': format_err}), 400
        # The payroll master cannot store an employee without a division
        if not data.get('division'):
            return jsonify({'error': 'Please fill the mandatory fields: Division',
                            'missing_fields': ['Division']}), 400

        employee_id = str(data.get('employee_id')).strip()
        full_name = data.get('full_name')
        email = (data.get('email') or '').strip().lower() or None
        role = data.get('role', 'Employee')
        
        # Optional fields - Step 1: Personal
        gender = data.get('gender')
        date_of_birth = data.get('date_of_birth')
        blood_group_id = data.get('blood_group_id')
        marital_status = data.get('marital_status')
        
        # Step 2: Assignment — the form sends eHR master IDs; users table stores names
        _apply_other_org_values(data)
        org = _resolve_org_names(data)
        dept_id = org['dept_id']
        cat_id = org['cat_id']
        division_id = org['division_id']
        department = org['department'] or data.get('department', '')
        position = org['designation'] or data.get('position', '')
        designation_id = org['desig_id']
        division_name = org['division']
        phone = data.get('phone', '')
        employee_category = org['category'] or data.get('employee_category', '')
        shift = data.get('shift') or None
        hire_date = data.get('hire_date') or datetime.now().strftime('%Y-%m-%d')
        district = (data.get('perm_district') or data.get('district') or '').strip()
        notice_days = _to_int(data.get('resign_notice_days') or data.get('notice_period_days'))
        el_entitlement = _to_float(data.get('el_entitlement'))
        aadhaar_number = re.sub(r'\D', '', str(data.get('aadhaar_number') or ''))
        
        # Step 3: Address
        address_type = data.get('address_type', 'Current')
        address = data.get('address', '')
        address_line2 = data.get('address_line2', '')
        city = data.get('city', '')
        pincode = data.get('pincode', '')
        
        # Step 4: Compensation — HR provides Gross only; derive the rest from the
        # Excel formula (authoritative server-side, ignores any client-sent amounts).
        gross_salary = data.get('gross_salary') or data.get('salary') or 0
        _s = compute_salary_from_gross(gross_salary)
        gross_salary = _s['gross']
        salary = _s['per_day']                 # "Day Salary" column = per-day
        pf_contribution = _s['pf_contribution']
        esi_contribution = _s['esi_contribution']
        net_pay = _s['net_salary']
        ctc_value = _s['ctc']
        salary_per_hour = _s['ot_per_hour']

        # Step 5: Other
        bus_id = data.get('bus_id') or None
        room_number = data.get('room_number', '')
        leave_balance = int(el_entitlement) if el_entitlement is not None else 0

        # Login credentials are optional — default to emp<ID> / Ves@<ID>
        username = (data.get('username') or '').strip() or f"emp{employee_id}"
        password = (data.get('password') or '').strip() or f"Ves@{employee_id}"

        logger.info(f"Username: '{username}', Password: {'***' if password else 'empty'}")
        
        # Hash the password provided by HR
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if employee_id or email already exists
        cursor.execute("SELECT id FROM users WHERE employee_id = ?", (employee_id,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': f'Employee ID {employee_id} already exists'}), 400
        if email:
            cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,))
            if cursor.fetchone():
                conn.close()
                return jsonify({'error': 'Email already exists'}), 400
        
        # Check if username exists, if so append employee_id
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            username = f"{username}_{employee_id}"
        
        # Insert new employee
        cursor.execute("""
            INSERT INTO users (
                employee_id, username, full_name, email, password_hash, role,
                gender, date_of_birth, blood_group_id, marital_status,
                department, position, designation_id, phone, employee_category, shift, hire_date,
                address_type, address, address_line2, city, pincode,
                salary, gross_salary, ctc, salary_per_hour, pf_contribution, esi_contribution, net_pay,
                bus_id, room_number, leave_balance,
                is_active, account_status, created_at, updated_at,
                division, category_id, district, notice_period_days, el_entitlement
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'Active', ?, ?, ?, ?, ?, ?, ?)
        """, (
            employee_id, username, full_name, email, hashed_password.decode('utf-8'), role,
            _gender_label(gender), date_of_birth, blood_group_id or None, _marital_label(marital_status),
            department, position, designation_id, phone, employee_category, shift, hire_date,
            address_type, address, address_line2, city, pincode,
            salary, gross_salary, ctc_value, salary_per_hour, pf_contribution, esi_contribution, net_pay,
            bus_id, room_number, leave_balance,
            datetime.now().isoformat(), datetime.now().isoformat(),
            division_name, cat_id, district, notice_days, el_entitlement
        ))

        new_user_id = cursor.lastrowid

        # Earned-leave balance for the current year = the entitlement HR entered
        # (no default 12 days).
        current_year = datetime.now().year
        el_total = el_entitlement or 0
        cursor.execute("""
            INSERT INTO leave_balances (
                employee_id, leave_year, casual_leave, sick_leave, earned_leave,
                el_total, el_used, el_available, carried_forward, carry_forward_days
            )
            SELECT ?, ?, 0, 0, 0, ?, 0, ?, 0, 0
            WHERE NOT EXISTS (
                SELECT 1 FROM leave_balances WHERE employee_id = ? AND leave_year = ?
            )
        """, (employee_id, current_year, el_total, el_total,
              employee_id, current_year))

        # Employee-wise deductions entered on the Salary tab
        if isinstance(data.get('deductions'), list):
            _save_employee_deductions(cursor, employee_id, data['deductions'], current_user)
        
        conn.commit()
        conn.close()
        
        # ============================================================
        # INSERT INTO eHR EMPLOYEE TABLE (for payroll/attendance compatibility)
        # ============================================================
        payroll_warning = ''
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                
                # New internal ID: never reuse one that an earlier employee's records still have
                ehr_cursor.execute("""
                    SELECT MAX(v) + 1 FROM (
                        SELECT ISNULL(MAX(nEmp_id), 0) AS v FROM Employee
                        UNION ALL SELECT ISNULL(MAX(nEmp_id), 0) FROM EmployeeCompany
                        UNION ALL SELECT ISNULL(MAX(nEmp_id), 0) FROM ESalary
                        UNION ALL SELECT ISNULL(MAX(nEmp_id), 0) FROM EAddress
                        UNION ALL SELECT ISNULL(MAX(nEmp_id), 0) FROM EContact
                        UNION ALL SELECT ISNULL(MAX(nEmp_id), 0) FROM EProofNos
                        UNION ALL SELECT CAST(ISNULL(IDENT_CURRENT('Employee'), 0) AS INT)
                    ) m
                """)
                next_ehr_empno = ehr_cursor.fetchone()[0]
                # Employee number = the HR employee ID when it is numeric and free
                ehr_cursor.execute("SELECT ISNULL(MAX(nEmpNo), 0) + 1 FROM Employee")
                ehr_emp_number = ehr_cursor.fetchone()[0]
                if employee_id.isdigit():
                    ehr_cursor.execute("SELECT COUNT(*) FROM Employee WHERE nEmpNo = ?", (int(employee_id),))
                    if ehr_cursor.fetchone()[0] == 0:
                        ehr_emp_number = int(employee_id)

                # Convert gender to eHR format (1=Male, 2=Female)
                ehr_gender = 2 if str(gender or '').upper().startswith('F') else 1

                # PF/ESI applicability (nConPF 2=Yes, nConESI 1=Yes)
                pf_on = data.get('pf_applicable')
                esi_on = data.get('esi_applicable')
                pf_flag = 2 if (pf_on if pf_on is not None else (pf_contribution and float(pf_contribution) > 0)) else 0
                esi_flag = 1 if (esi_on if esi_on is not None else (esi_contribution and float(esi_contribution) > 0)) else 0

                # Insert into eHR Employee table
                last_name = data.get('last_name', '')

                ehr_cursor.execute("""
                    SET IDENTITY_INSERT Employee ON;
                    INSERT INTO Employee (
                        nEmp_id, nEmpNo, vEmpNo, vCode, vName, vLname, fGender, DOB, DOJ,
                        nBloodGrp_id, nConPF, nConESI, Live, nSid, nNoticeDys, fSingle,
                        nRelation_id, vRelation, D, U
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, GETDATE(), 1);
                    SET IDENTITY_INSERT Employee OFF;
                """, (
                    next_ehr_empno, ehr_emp_number, employee_id, employee_id, full_name, last_name, ehr_gender,
                    date_of_birth if date_of_birth else None,
                    hire_date,
                    blood_group_id if blood_group_id else None,
                    pf_flag, esi_flag, shift, notice_days,
                    _to_int(marital_status), data.get('relation_type') or None, data.get('emergency_contact') or ''
                ))

                # EmployeeCompany: org structure + salary derived from Gross
                ehr_cursor.execute("""
                    INSERT INTO EmployeeCompany (
                        nEmp_id, nDesig_id, nCat_id, nBranch_id, nDept_id, nDivision_id, DOA, RLive,
                        nSalary, nGross, nNetPay, nPF, nESI, nEPF, nEESI, CTC, nBonus, SALHR,
                        wUnit_id, Live, D, U
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, GETDATE(), 1)
                """, (
                    next_ehr_empno, designation_id or None, cat_id, data.get('branch_id') or _default_branch(ehr_cursor),
                    dept_id, division_id, hire_date,
                    float(gross_salary or 0), float(gross_salary or 0), float(net_pay or 0),
                    float(_s['pf_deduction']), float(_s['esi_deduction']),
                    float(pf_contribution or 0), float(esi_contribution or 0),
                    float(ctc_value or 0), float(_s['bonus']), float(salary_per_hour or 0),
                    data.get('working_branch_id') or None
                ))

                # Insert into EAddress (permanent address)
                if address or address_line2 or city or pincode or district:
                    ehr_cursor.execute("""
                        INSERT INTO EAddress (
                            nEmp_id, fAddrs_Type, vAddress1, vAddress2, vAddress3,
                            nCity_id, nPincode, vDistrict, Live, D, U
                        ) VALUES (?, 1, ?, ?, ?, NULL, ?, ?, 1, GETDATE(), 1)
                    """, (
                        next_ehr_empno,
                        address or '',
                        address_line2 or '',
                        city or '',
                        _to_int(pincode),
                        district
                    ))
                
                # Insert into EProofNos (PF/ESI numbers, Aadhaar, PAN, Bank account)
                pf_number = data.get('pf_number', '')
                esi_number = data.get('esi_number', '')
                uan_number = data.get('uan_number', '')
                aadhaar = aadhaar_number
                pan = data.get('pan_number', '')
                bank_account = data.get('account_number', '')
                account_holder = data.get('account_holder_name', full_name)
                
                if any([pf_number, esi_number, uan_number, aadhaar, pan, bank_account]):
                    ehr_cursor.execute("""
                        INSERT INTO EProofNos (
                            nEmp_id, nPFNo, nESINo, nUANNo, AdhNo, nPANNo,
                            vAcNo, vAccName, Live, D, U
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, GETDATE(), 1)
                    """, (
                        next_ehr_empno,
                        pf_number or '',
                        esi_number or '',
                        uan_number or '',
                        aadhaar or '',
                        pan or '',
                        bank_account or '',
                        account_holder or ''
                    ))
                
                # Insert into EContact (phone, email)
                if phone or email:
                    ehr_cursor.execute("""
                        INSERT INTO EContact (
                            nEmp_id, vPContactNos, vMobileNos, vEmailid, Live, D, U
                        ) VALUES (?, ?, ?, ?, 1, GETDATE(), 1)
                    """, (
                        next_ehr_empno,
                        phone or '',
                        phone or '',
                        email or ''
                    ))
                
                ehr_conn.commit()
                ehr_conn.close()
                logger.info(f"Employee {employee_id} inserted into eHR (nEmp_id: {next_ehr_empno}) with salary, address, PF/ESI, and contact data")
        except Exception as ehr_error:
            logger.error(f"New employee {employee_id} not fully saved to payroll master: {ehr_error}")
            payroll_warning = ' - WARNING: payroll details were not saved. Please contact support.'
            # Continue anyway - VesHRMS.db insert was successful
        
        audit_log('EMPLOYEE_CREATED', current_user, {
            'new_employee_id': employee_id,
            'username': username
        })

        
        # Return credentials to HR (no email sending)
        return jsonify({
            'message': 'Employee created successfully' + payroll_warning,
            'employee': {
                'id': new_user_id,
                'employee_id': employee_id,
                'username': username,
                'password': password,  # Return plain password for HR to see
                'full_name': full_name,
                'email': email,
                'role': role
            }
        }), 201
        
    except Exception as e:
        logger.error(f"Create employee error: {e}")
        return jsonify({'error': 'Failed to create employee'}), 500


@app.route('/api/hr/employees/<employee_id>', methods=['GET'])
@jwt_required()
def get_employee_details(employee_id):
    """Get FULL employee details for HR edit form - returns all fields"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Only HR, Admin, MD can view employee details
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        # Fetch ALL columns from users table for full edit form pre-fill
        cursor.execute("""
            SELECT employee_id, username, full_name, email, role, department, position,
                   designation_id, employee_category, shift, hire_date, is_active,
                   account_status, leave_balance, phone, address, address_line2,
                   address_type, city, pincode, emergency_contact,
                   gender, date_of_birth, blood_group_id, marital_status,
                   salary, pf_contribution, esi_contribution, net_pay,
                   bus_id, room_number, branch_id, division, grade_id, level_id,
                   section_id, job_role_id, category_id,
                   reporting_to_id, reporting_manager_name,
                   pf_applicable, esi_applicable,
                   hostel_flag, hostel_name,
                   date_of_leaving, experience, skill_name,
                   district, notice_period_days, el_entitlement,
                   created_at, updated_at
            FROM users
            WHERE employee_id = ?
        """, (employee_id,))
        
        employee = cursor.fetchone()
        conn.close()
        
        if not employee:
            return jsonify({'error': 'Employee not found'}), 404
        
        emp_data = dict(employee)
        logger.info(f"GET /api/hr/employees/{employee_id} - Found in ves_hrms with {len([k for k,v in emp_data.items() if v is not None])} non-null fields")
        
        # Also fetch eHR data for this employee (salary, address, PF/ESI from eHR database)
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                # Query Employee + EmployeeCompany + EAddress + EProofNos + EContact
                ehr_cursor.execute("""
                    SELECT e.nEmpNo, e.vEmpNo, e.vName, e.vLname, e.fGender, e.DOB, e.DOJ,
                           e.nBloodGrp_id, e.nConPF, e.nConESI,
                           e.fSingle, e.DOM, e.vRelation, e.nRelation_id, e.nVPFPer,
                           e.nOvertime, e.nCO, e.nLateMns, e.nEarlyMns, e.nAttInc,
                           e.nPTEli, e.nBonusEli, e.nGradEli, e.nELEncashEli,
                           e.nBus_id as emp_nBus_id, e.nRoom as emp_nRoom,
                           e.nMinWage, e.nOTWage, e.ShiftType,
                           e.DOLI, e.nNoticeDys, e.RDOL, e.DOLA,
                           e.nFFEli, e.nUniformDebit, e.nOthDebit, e.nRefund,
                           e.nResigFNo, e.LRemark, e.nLock, e.nConfirm,
                           ev.vCategory, ev.nCat_id, ev.vDepartment, ev.nDept_id,
                           ev.vDesignation, ev.nDesig_id, ev.vBranch, ev.nBranch_id,
                           ev.vDivision, ev.nDivision_id, ev.vsection, ev.nsection_id,
                           ev.vgrade, ev.nGrade_id, ev.DLevel, ev.nlevel_id,
                           ev.vJRoleName, ev.nJobrole_id, ev.nSid,
                           ec.nSalary, ec.nGross, ec.nPF, ec.nESI, ec.nEPF, ec.nEESI, 
                           ec.nNetPay, ec.CTC, ec.nBonus,
                           ec.wUnit_id, ec.nHostel_id, ec.nRoom_id as ec_nRoom_id,
                           ec.nBusNo_id, ec.nCostingType_id,
                           ec.nReportingTo_id, ec.nReportingTo2_id,
                           ec.nApprove1_id, ec.nApprove2_id, ec.nExpYr, ec.nSlab,
                           addr_perm.vAddress1 as perm_addr1, addr_perm.vAddress2 as perm_addr2,
                           addr_perm.vAddress3 as perm_addr3, addr_perm.nPincode as perm_pincode,
                           addr_perm.nCity_id as perm_city_id, addr_perm.nDistrict_id as perm_district_id,
                           addr_perm.nState_id as perm_state_id, addr_perm.nCountry_id as perm_country_id,
                           addr_perm.LandMark as perm_landmark, addr_perm.IsHostel as perm_is_hostel,
                           addr_curr.vAddress1 as curr_addr1, addr_curr.vAddress2 as curr_addr2,
                           addr_curr.vAddress3 as curr_addr3, addr_curr.nPincode as curr_pincode,
                           addr_curr.nCity_id as curr_city_id, addr_curr.nDistrict_id as curr_district_id,
                           addr_curr.nState_id as curr_state_id, addr_curr.nCountry_id as curr_country_id,
                           addr_curr.LandMark as curr_landmark, addr_curr.IsHostel as curr_is_hostel,
                           pf.nPFNo, pf.nESINo, pf.nUANNo, pf.AdhNo, pf.PFDOJ, pf.ESIDOJ,
                           pf.nPANNo, pf.vAcNo, pf.vAccName, pf.nbank_id, pf.nAcType_id,
                           pf.nPFBranch_id, pf.nESIBranch_id,
                           contact.vPContactNos, contact.vMobileNos, contact.vEmailid, contact.vWatsApp
                    FROM Employee e
                    LEFT JOIN Eview ev ON e.vEmpNo = ev.vEmpNo
                    LEFT JOIN EmployeeCompany ec ON e.nEmp_id = ec.nEmp_id
                    LEFT JOIN EAddress addr_perm ON e.nEmp_id = addr_perm.nEmp_id AND addr_perm.fAddrs_Type = 1
                    LEFT JOIN EAddress addr_curr ON e.nEmp_id = addr_curr.nEmp_id AND addr_curr.fAddrs_Type = 2
                    LEFT JOIN EProofNos pf ON e.nEmp_id = pf.nEmp_id
                    LEFT JOIN EContact contact ON e.nEmp_id = contact.nEmp_id
                    WHERE e.vEmpNo = ?
                """, (str(employee_id),))
                ehr_emp = ehr_cursor.fetchone()
                if ehr_emp:
                    ehr_data = dict(ehr_emp)
                    
                    # Merge eHR organizational data - use eHR IDs if local ones are empty
                    if not emp_data.get('department_id') and ehr_data.get('nDept_id'):
                        emp_data['department_id'] = ehr_data['nDept_id']
                    if not emp_data.get('designation_id') and ehr_data.get('nDesig_id'):
                        emp_data['designation_id'] = ehr_data['nDesig_id']
                    if not emp_data.get('branch_id') and ehr_data.get('nBranch_id'):
                        emp_data['branch_id'] = ehr_data['nBranch_id']
                    if not emp_data.get('division') and ehr_data.get('nDivision_id'):
                        emp_data['division_id'] = ehr_data['nDivision_id']
                    if not emp_data.get('section_id') and ehr_data.get('nsection_id'):
                        emp_data['section_id'] = ehr_data['nsection_id']
                    if not emp_data.get('grade_id') and ehr_data.get('nGrade_id'):
                        emp_data['grade_id'] = ehr_data['nGrade_id']
                    if not emp_data.get('level_id') and ehr_data.get('nlevel_id'):
                        emp_data['level_id'] = ehr_data['nlevel_id']
                    if not emp_data.get('job_role_id') and ehr_data.get('nJobrole_id'):
                        emp_data['job_role_id'] = ehr_data['nJobrole_id']
                    if not emp_data.get('employee_category') and ehr_data.get('nCat_id'):
                        emp_data['employee_category'] = ehr_data['nCat_id']
                    
                    # Merge eHR salary/compensation data (overwrite local if eHR has data)
                    if ehr_data.get('nSalary'):
                        emp_data['salary'] = ehr_data['nSalary']
                    if ehr_data.get('nGross'):
                        emp_data['gross_salary'] = ehr_data['nGross']
                    if ehr_data.get('nNetPay'):
                        emp_data['net_pay'] = ehr_data['nNetPay']
                    if ehr_data.get('nPF'):
                        emp_data['pf_contribution'] = ehr_data['nPF']
                    if ehr_data.get('nESI'):
                        emp_data['esi_contribution'] = ehr_data['nESI']
                    if ehr_data.get('CTC'):
                        emp_data['ctc'] = ehr_data['CTC']
                    
                    # Merge eHR blood group and shift if local is empty
                    if not emp_data.get('blood_group_id') and ehr_data.get('nBloodGrp_id'):
                        emp_data['blood_group_id'] = ehr_data['nBloodGrp_id']
                    if not emp_data.get('shift') and ehr_data.get('nSid'):
                        emp_data['shift'] = ehr_data['nSid']
                    
                    # Merge PF/ESI applicability from eHR (nConPF: 0=No,1/2=Yes; nConESI: 0=No,1=Yes)
                    if emp_data.get('pf_applicable') is None and ehr_data.get('nConPF') is not None:
                        emp_data['pf_applicable'] = 1 if ehr_data['nConPF'] > 0 else 0
                    if emp_data.get('esi_applicable') is None and ehr_data.get('nConESI') is not None:
                        emp_data['esi_applicable'] = 1 if ehr_data['nConESI'] > 0 else 0
                    
                    # Merge eHR address data (permanent address)
                    if ehr_data.get('perm_addr1'):
                        emp_data['address'] = ehr_data['perm_addr1']
                    if ehr_data.get('perm_addr2'):
                        emp_data['address_line2'] = ehr_data['perm_addr2']
                    if ehr_data.get('perm_addr3'):
                        emp_data['address_line3'] = ehr_data['perm_addr3']
                    if ehr_data.get('perm_pincode'):
                        emp_data['pincode'] = ehr_data['perm_pincode']
                    
                    # Merge eHR current/temporary address
                    if ehr_data.get('curr_addr1'):
                        emp_data['temp_address1'] = ehr_data['curr_addr1']
                    if ehr_data.get('curr_addr2'):
                        emp_data['temp_address2'] = ehr_data['curr_addr2']
                    if ehr_data.get('curr_addr3'):
                        emp_data['temp_address3'] = ehr_data['curr_addr3']
                    if ehr_data.get('curr_pincode'):
                        emp_data['temp_pincode'] = ehr_data['curr_pincode']
                    
                    # Merge eHR PF/ESI numbers
                    if ehr_data.get('nPFNo'):
                        emp_data['pf_number'] = ehr_data['nPFNo']
                    if ehr_data.get('nESINo'):
                        emp_data['esi_number'] = ehr_data['nESINo']
                    if ehr_data.get('nUANNo'):
                        emp_data['uan_number'] = ehr_data['nUANNo']
                    if ehr_data.get('AdhNo'):
                        emp_data['aadhaar_number'] = ehr_data['AdhNo']
                    if ehr_data.get('nPANNo'):
                        emp_data['pan_number'] = ehr_data['nPANNo']
                    
                    # Merge PF/ESI joining dates
                    if ehr_data.get('PFDOJ') and str(ehr_data['PFDOJ']) != '1900-01-01 00:00:00':
                        emp_data['pf_joining_date'] = str(ehr_data['PFDOJ']).split(' ')[0]
                    if ehr_data.get('ESIDOJ') and str(ehr_data['ESIDOJ']) != '1900-01-01 00:00:00':
                        emp_data['esi_joining_date'] = str(ehr_data['ESIDOJ']).split(' ')[0]
                    
                    # Merge eHR bank details
                    if ehr_data.get('vAcNo'):
                        emp_data['bank_account'] = ehr_data['vAcNo']
                    if ehr_data.get('vAccName'):
                        emp_data['account_holder_name'] = ehr_data['vAccName']
                    if ehr_data.get('nbank_id'):
                        emp_data['bank_id'] = ehr_data['nbank_id']
                    
                    # Merge eHR contact data
                    if ehr_data.get('vMobileNos'):
                        emp_data['phone'] = ehr_data['vMobileNos']
                    if ehr_data.get('vEmailid'):
                        emp_data['email'] = ehr_data['vEmailid']
                    
                    # Master IDs for the edit form dropdowns
                    if ehr_data.get('nCat_id'):
                        emp_data['category_id'] = ehr_data['nCat_id']
                    if ehr_data.get('nDivision_id'):
                        emp_data['division_id'] = ehr_data['nDivision_id']
                    if ehr_data.get('nDept_id'):
                        emp_data['department_id'] = ehr_data['nDept_id']

                    # Store eHR display names for reference
                    emp_data['ehr_department'] = ehr_data.get('vDepartment')
                    emp_data['ehr_designation'] = ehr_data.get('vDesignation')
                    emp_data['ehr_branch'] = ehr_data.get('vBranch')
                    emp_data['ehr_division'] = ehr_data.get('vDivision')
                    emp_data['ehr_category'] = ehr_data.get('vCategory')
                    emp_data['last_name'] = ehr_data.get('vLname') or ''
                    
                    # Merge marital/relation from eHR
                    if ehr_data.get('fSingle') is not None:
                        emp_data['marital_status'] = ehr_data['fSingle']
                    if ehr_data.get('DOM') and str(ehr_data['DOM']) not in ('None', '1900-01-01 00:00:00'):
                        emp_data['date_of_marriage'] = str(ehr_data['DOM']).split(' ')[0]
                    if ehr_data.get('vRelation'):
                        emp_data['emergency_contact'] = ehr_data['vRelation']
                    if ehr_data.get('nRelation_id'):
                        emp_data['relation_type'] = ehr_data['nRelation_id']
                    if ehr_data.get('nVPFPer') is not None:
                        emp_data['vpf_percent'] = float(ehr_data['nVPFPer'] or 0)
                    
                    # Merge payroll settings from Employee table
                    emp_data['overtime_eligible'] = bool(ehr_data.get('nOvertime'))
                    emp_data['comp_off_eligible'] = bool(ehr_data.get('nCO'))
                    emp_data['late_grace_mins'] = ehr_data.get('nLateMns') or 0
                    emp_data['early_grace_mins'] = ehr_data.get('nEarlyMns') or 0
                    emp_data['att_incentive'] = bool(ehr_data.get('nAttInc'))
                    emp_data['pt_applicable'] = bool(ehr_data.get('nPTEli'))
                    emp_data['bonus_eligible'] = bool(ehr_data.get('nBonusEli'))
                    emp_data['gratuity_eligible'] = bool(ehr_data.get('nGradEli'))
                    emp_data['el_encash_eligible'] = bool(ehr_data.get('nELEncashEli'))
                    emp_data['min_wage'] = float(ehr_data.get('nMinWage') or 0)
                    emp_data['ot_wage'] = float(ehr_data.get('nOTWage') or 0)
                    emp_data['shift_type'] = ehr_data.get('ShiftType') or ''
                    
                    # Merge EmployeeCompany org/amenity IDs
                    if ehr_data.get('wUnit_id'):
                        emp_data['working_branch_id'] = ehr_data['wUnit_id']
                    if ehr_data.get('nHostel_id'):
                        emp_data['hostel_id'] = ehr_data['nHostel_id']
                    if ehr_data.get('ec_nRoom_id'):
                        emp_data['room_id'] = ehr_data['ec_nRoom_id']
                    if ehr_data.get('nBusNo_id'):
                        emp_data['bus_no_id'] = ehr_data['nBusNo_id']
                    if ehr_data.get('nCostingType_id'):
                        emp_data['costing_type_id'] = ehr_data['nCostingType_id']
                    if ehr_data.get('nReportingTo_id'):
                        emp_data['reporting_to_id'] = ehr_data['nReportingTo_id']
                    if ehr_data.get('nReportingTo2_id'):
                        emp_data['reporting_to2_id'] = ehr_data['nReportingTo2_id']
                    if ehr_data.get('nApprove1_id'):
                        emp_data['approver1_id'] = ehr_data['nApprove1_id']
                    if ehr_data.get('nApprove2_id'):
                        emp_data['approver2_id'] = ehr_data['nApprove2_id']
                    if ehr_data.get('nExpYr') is not None:
                        emp_data['experience_years'] = float(ehr_data['nExpYr'] or 0)
                    if ehr_data.get('nSlab') is not None:
                        emp_data['slab'] = ehr_data['nSlab']
                    
                    # Merge resign data
                    if ehr_data.get('DOLI') and str(ehr_data['DOLI']) not in ('None', '1900-01-01 00:00:00'):
                        emp_data['resign_date_of_inform'] = str(ehr_data['DOLI']).split(' ')[0]
                    emp_data['resign_notice_days'] = ehr_data.get('nNoticeDys') or 0
                    if ehr_data.get('RDOL') and str(ehr_data['RDOL']) not in ('None', '1900-01-01 00:00:00'):
                        emp_data['resign_date_of_left'] = str(ehr_data['RDOL']).split(' ')[0]
                    if ehr_data.get('DOLA') and str(ehr_data['DOLA']) not in ('None', '1900-01-01 00:00:00'):
                        emp_data['resign_date_of_leaving'] = str(ehr_data['DOLA']).split(' ')[0]
                    emp_data['resign_form_no'] = ehr_data.get('nResigFNo') or ''
                    emp_data['resign_remark'] = ehr_data.get('LRemark') or ''
                    emp_data['resign_ff_eligible'] = bool(ehr_data.get('nFFEli'))
                    emp_data['resign_uniform_debit'] = bool(ehr_data.get('nUniformDebit'))
                    emp_data['resign_other_debit'] = float(ehr_data.get('nOthDebit') or 0)
                    emp_data['resign_refund'] = float(ehr_data.get('nRefund') or 0)
                    emp_data['lock_status'] = bool(ehr_data.get('nLock'))
                    emp_data['confirm_status'] = bool(ehr_data.get('nConfirm'))
                    
                    # Merge address extras (permanent)
                    if ehr_data.get('perm_landmark'):
                        emp_data['perm_landmark'] = ehr_data['perm_landmark']
                    emp_data['perm_is_hostel'] = bool(ehr_data.get('perm_is_hostel'))
                    # Merge address extras (current/temp)
                    if ehr_data.get('curr_landmark'):
                        emp_data['temp_landmark'] = ehr_data['curr_landmark']
                    emp_data['temp_is_hostel'] = bool(ehr_data.get('curr_is_hostel'))
                    
                    # PF/ESI branch IDs
                    if ehr_data.get('nPFBranch_id'):
                        emp_data['pf_branch_id'] = ehr_data['nPFBranch_id']
                    if ehr_data.get('nESIBranch_id'):
                        emp_data['esi_branch_id'] = ehr_data['nESIBranch_id']
                    
                    # WhatsApp from EContact
                    if ehr_data.get('vWatsApp'):
                        emp_data['whatsapp'] = ehr_data['vWatsApp']
                    
                    # Bonus from EmployeeCompany
                    if ehr_data.get('nBonus') is not None:
                        emp_data['bonus'] = float(ehr_data['nBonus'] or 0)
                    if ehr_data.get('nEPF') is not None:
                        emp_data['employer_pf'] = float(ehr_data['nEPF'] or 0)
                    if ehr_data.get('nEESI') is not None:
                        emp_data['employer_esi'] = float(ehr_data['nEESI'] or 0)
                ehr_conn.close()
        except Exception as ehr_err:
            logger.warning(f"Could not fetch eHR data for employee {employee_id}: {ehr_err}")

        # Client-review fields: district, notice period, EL entitlement, gender code
        emp_data['perm_district'] = emp_data.get('district') or ''
        if not emp_data.get('resign_notice_days') and emp_data.get('notice_period_days'):
            emp_data['resign_notice_days'] = emp_data['notice_period_days']
        if emp_data.get('el_entitlement') is not None:
            emp_data['el_entitlement'] = float(emp_data['el_entitlement'])
        g = str(emp_data.get('gender') or '')
        emp_data['gender'] = 'F' if g.upper().startswith('F') else ('M' if g else '')

        return jsonify({'employee': emp_data}), 200
        
    except Exception as e:
        logger.error(f"Get employee error: {e}")
        return jsonify({'error': 'Failed to fetch employee'}), 500


@app.route('/api/hr/employees', methods=['GET'])
@jwt_required()
def list_employees():
    """List all employees for HR"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Only HR, Admin, MD can list employees
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        status = request.args.get('status', 'all')
        category = request.args.get('category', 'all')
        department = request.args.get('department', 'all')
        division = request.args.get('division', 'all')
        gender = request.args.get('gender', 'all')
        
        # Query all 12 list view columns as per requirements
        query = """
            SELECT employee_id, full_name, gender, date_of_birth, hire_date,
                   department, position, designation_id, blood_group_id,
                   city, pincode, net_pay, is_active, account_status,
                   email, phone, employee_category
            FROM users 
            WHERE role = 'Employee'
        """
        params = []
        
        # Apply filters
        if status != 'all':
            query += " AND account_status = ?"
            params.append(status)
        
        if category != 'all':
            query += " AND employee_category = ?"
            params.append(category)
        
        if department != 'all':
            query += " AND department = ?"
            params.append(department)
        
        if division != 'all':
            query += " AND position = ?"
            params.append(division)
        
        if gender != 'all':
            query += " AND gender = ?"
            params.append(gender)
        
        query += " ORDER BY full_name"
        
        cursor.execute(query, params)
        employees = cursor.fetchall()
        
        # Format employee data with readable fields
        employee_list = []
        for emp in employees:
            emp_dict = dict(emp)
            # Calculate age from DOB if available
            if emp_dict.get('date_of_birth'):
                try:
                    from datetime import datetime
                    dob = datetime.strptime(str(emp_dict['date_of_birth']), '%Y-%m-%d')
                    today = datetime.today()
                    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
                    emp_dict['age'] = age
                except:
                    emp_dict['age'] = None
            else:
                emp_dict['age'] = None
            
            employee_list.append(emp_dict)
        
        conn.close()
        
        return jsonify({
            'employees': employee_list,
            'total': len(employee_list)
        }), 200
        
    except Exception as e:
        logger.error(f"List employees error: {e}")
        return jsonify({'error': 'Failed to list employees'}), 500


@app.route('/api/hr/employees/<employee_id>/status', methods=['PUT'])
@jwt_required()
def update_employee_status(employee_id):
    """Update employee status (activate/deactivate/block)"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        new_status = data.get('status')  # Active, Inactive, Blocked
        
        if new_status not in ('Active', 'Inactive', 'Blocked'):
            return jsonify({'error': 'Invalid status. Use: Active, Inactive, or Blocked'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if employee exists
        cursor.execute("SELECT id, full_name FROM users WHERE employee_id = ?", (employee_id,))
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        # Update status
        is_active = 1 if new_status == 'Active' else 0
        cursor.execute("""
            UPDATE users 
            SET account_status = ?, is_active = ?, updated_at = GETDATE()
            WHERE employee_id = ?
        """, (new_status, is_active, employee_id))
        
        conn.commit()
        conn.close()
        
        audit_log('EMPLOYEE_STATUS_UPDATED', username, {
            'employee_id': employee_id,
            'new_status': new_status
        })
        
        return jsonify({
            'message': f"Employee {employee['full_name']} status updated to {new_status}"
        }), 200
        
    except Exception as e:
        logger.error(f"Update employee status error: {e}")
        return jsonify({'error': 'Failed to update employee status'}), 500


@app.route('/api/hr/employees/<employee_id>/credentials', methods=['POST'])
@jwt_required()
def generate_employee_credentials(employee_id):
    """Generate login credentials for an employee (username and password)"""
    try:
        # Check role manually to avoid decorator issues
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('Admin', 'HR', 'MD'):
            return jsonify({'error': 'Unauthorized - HR/Admin access required'}), 403
        
        username = get_jwt_identity()
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee details
        cursor.execute("SELECT * FROM users WHERE employee_id = ?", (employee_id,))
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        if employee['role'] != 'Employee':
            conn.close()
            return jsonify({'error': 'Credentials can only be generated for employees'}), 400
        
        # Get regenerate flag from request body (optional)
        # Use silent=True to avoid 422 errors on empty body with Content-Type: application/json
        data = request.get_json(silent=True) or {}
        regenerate = data.get('regenerate', False)
        
        # Check if credentials already exist - only block if not regenerating
        if employee['username'] and employee['password_hash'] and not regenerate:
            conn.close()
            return jsonify({
                'error': 'Employee already has credentials',
                'existing_username': employee['username'],
                'can_regenerate': True
            }), 400
        
        # Generate username: firstname.lastname
        full_name = employee['full_name'] or ''
        name_parts = full_name.lower().strip().split()
        if len(name_parts) >= 2:
            generated_username = f"{name_parts[0]}.{name_parts[-1]}"
        else:
            # Fallback to employee_id if name parsing fails
            generated_username = f"emp{employee_id}"
        
        # Check if username already exists, append number if needed
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE username = ?", (generated_username,))
        count = cursor.fetchone()['count']
        if count > 0:
            generated_username = f"{generated_username}{count + 1}"
        
        # Generate password: Ves@employee_id
        generated_password = f"Ves@{employee_id}"
        password_hash = bcrypt.hashpw(generated_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        # Generate email if not exists
        generated_email = employee['email'] or f"{generated_username}@ves.com"
        
        # Update employee record with credentials
        cursor.execute("""
            UPDATE users 
            SET username = ?, email = ?, password_hash = ?, updated_at = GETDATE()
            WHERE employee_id = ?
        """, (generated_username, generated_email, password_hash, employee_id))
        
        conn.commit()
        conn.close()
        
        audit_log('CREDENTIALS_GENERATED', username, {
            'employee_id': employee_id,
            'generated_username': generated_username
        })
        
        return jsonify({
            'message': 'Credentials generated successfully',
            'employee_id': employee_id,
            'username': generated_username,
            'password': generated_password,  # Return plain password for HR to give to employee
            'email': generated_email
        }), 200
        
    except Exception as e:
        import traceback
        logger.error(f"Generate credentials error: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        return jsonify({'error': 'Failed to generate credentials', 'details': str(e)}), 500


@app.route('/api/hr/employees/<employee_id>', methods=['DELETE'])
@jwt_required()
def delete_employee(employee_id):
    """Permanently delete an employee (Admin/MD only)"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Only Admin and MD can permanently delete
        if user_role not in ('Admin', 'MD'):
            return jsonify({'error': 'Unauthorized - Only Admin/MD can delete employees'}), 403
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if employee exists
        cursor.execute("SELECT id, full_name, role FROM users WHERE employee_id = ?", (employee_id,))
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        # Prevent deleting Admin/MD accounts
        if employee['role'] in ('Admin', 'MD'):
            conn.close()
            return jsonify({'error': 'Cannot delete Admin/MD accounts'}), 403
        
        # Delete employee (cascade will handle related records)
        cursor.execute("DELETE FROM users WHERE employee_id = ?", (employee_id,))
        conn.commit()
        conn.close()
        
        audit_log('EMPLOYEE_DELETED', username, {
            'employee_id': employee_id,
            'employee_name': employee['full_name']
        })
        
        return jsonify({
            'message': f"Employee {employee['full_name']} has been permanently deleted"
        }), 200
        
    except Exception as e:
        logger.error(f"Delete employee error: {e}")
        return jsonify({'error': 'Failed to delete employee'}), 500


@app.route('/api/hr/employees/<employee_id>', methods=['PUT'])
@jwt_required()
def update_employee(employee_id):
    """Update employee details - supports all 23 fields across 5 steps"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if employee exists
        cursor.execute("SELECT id FROM users WHERE employee_id = ?", (employee_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        # Build dynamic update query - supports ALL employee fields
        updates = []
        params = []
        
        # Map frontend form field names to actual DB column names
        field_aliases = {
            'division_id': 'division',
            'department_id': 'department',
            'perm_address1': 'address',
            'perm_address2': 'address_line2',
            'perm_city': 'city',
            'perm_pincode': 'pincode',
            'skill_type': 'skill_name',
            'reporting_to1': 'reporting_manager_name',
            'date_of_exit': 'date_of_leaving',
            'net_salary': 'net_pay',
            'company_hostel': 'hostel_flag',
            'bus_route': 'bus_id',
            'mobile': 'phone',
        }
        
        # Normalize data: remap aliased field names to DB column names
        normalized_data = {}
        for key, value in data.items():
            db_field = field_aliases.get(key, key)
            normalized_data[db_field] = value

        # Mandatory fields (client review 24-11-2026) when the full form is submitted
        if 'full_name' in normalized_data:
            check = dict(normalized_data)
            check.setdefault('employee_id', employee_id)
            missing = _missing_mandatory_employee_fields(check)
            if missing:
                conn.close()
                return jsonify({'error': 'Please fill the mandatory fields: ' + ', '.join(missing),
                                'missing_fields': missing}), 400
            format_err = _validate_employee_formats(check)
            if format_err:
                conn.close()
                return jsonify({'error': format_err}), 400

        # users table keeps display names; the form sends eHR master IDs
        users_values = {}
        _apply_other_org_values(normalized_data)
        org = _resolve_org_names(normalized_data)
        if org['department']:
            users_values['department'] = org['department']
        if org['category']:
            users_values['employee_category'] = org['category']
            users_values['category_id'] = org['cat_id']
        if org['division']:
            users_values['division'] = org['division']
        if org['designation']:
            users_values['position'] = org['designation']
        if 'gender' in normalized_data:
            users_values['gender'] = _gender_label(normalized_data['gender'])
        if 'marital_status' in normalized_data:
            users_values['marital_status'] = _marital_label(normalized_data['marital_status'])
        if 'perm_district' in normalized_data:
            users_values['district'] = (normalized_data.get('perm_district') or '').strip()
        if 'resign_notice_days' in normalized_data:
            users_values['notice_period_days'] = _to_int(normalized_data.get('resign_notice_days'))
        if 'el_entitlement' in normalized_data:
            users_values['el_entitlement'] = _to_float(normalized_data.get('el_entitlement'))
        # The payroll view drops people without these, so a blank never overwrites a value
        for f in ('branch_id', 'division_id', 'division', 'department_id', 'department', 'employee_category', 'blood_group_id'):
            if normalized_data.get(f) in ('', None):
                normalized_data.pop(f, None)
        for f in ('blood_group_id', 'designation_id', 'shift', 'bus_id'):
            if f in normalized_data and normalized_data[f] in ('',):
                users_values[f] = None
        for f, v in users_values.items():
            updates.append(f"{f} = ?")
            params.append(v)

        # All updatable fields (matching users table columns)
        updatable_fields = [
            # Personal
            'full_name', 'gender', 'date_of_birth', 'blood_group_id', 'marital_status',
            'emergency_contact', 'phone',
            # Employment
            'department', 'position', 'designation_id', 'employee_category', 'shift',
            'hire_date', 'branch_id', 'division', 'grade_id', 'level_id',
            'section_id', 'job_role_id', 'category_id',
            'reporting_to_id', 'reporting_manager_name',
            'date_of_leaving', 'experience', 'skill_name',
            # Address
            'address_type', 'address', 'address_line2', 'city', 'pincode',
            # Compensation
            'salary', 'pf_contribution', 'esi_contribution', 'net_pay',
            'pf_applicable', 'esi_applicable',
            # Other
            'bus_id', 'room_number', 'leave_balance', 'email', 'role',
            'hostel_flag', 'hostel_name',
        ]
        
        # Compensation fields are derived from Gross — exclude from the generic
        # loop so we don't write client-sent amounts that could disagree with the formula.
        _comp_fields = {'salary', 'gross_salary', 'ctc', 'salary_per_hour',
                        'pf_contribution', 'esi_contribution', 'net_pay'}
        for field in updatable_fields:
            if field in _comp_fields or field in users_values:
                continue
            if field in normalized_data:
                updates.append(f"{field} = ?")
                params.append(normalized_data[field])

        # Recompute all compensation from Gross (authoritative) if gross supplied.
        if 'gross_salary' in normalized_data or 'salary' in normalized_data:
            gross_in = normalized_data.get('gross_salary') or normalized_data.get('salary') or 0
            _su = compute_salary_from_gross(gross_in)
            for col, val in (
                ('gross_salary', _su['gross']),
                ('salary', _su['per_day']),
                ('ctc', _su['ctc']),
                ('salary_per_hour', _su['ot_per_hour']),
                ('pf_contribution', _su['pf_contribution']),
                ('esi_contribution', _su['esi_contribution']),
                ('net_pay', _su['net_salary']),
            ):
                updates.append(f"{col} = ?")
                params.append(val)
        
        if not updates:
            conn.close()
            return jsonify({'error': 'No fields to update'}), 400
        
        updates.append("updated_at = GETDATE()")
        params.append(employee_id)
        
        query = f"UPDATE users SET {', '.join(updates)} WHERE employee_id = ?"
        cursor.execute(query, params)

        # EL entitlement change → re-base this year's EL balance
        if users_values.get('el_entitlement') is not None:
            _apply_el_entitlement(cursor, employee_id, datetime.now().year, users_values['el_entitlement'])
        # Employee-wise deductions from the Salary tab
        if isinstance(normalized_data.get('deductions'), list):
            _save_employee_deductions(cursor, employee_id, normalized_data['deductions'], username)

        conn.commit()
        conn.close()
        
        # ============================================================
        # UPDATE eHR DATABASE TABLES (salary, address, PF/ESI, contact)
        # ============================================================
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                
                # Detail tables link by the internal nEmp_id, which can differ from the
                # employee number, so nEmpNo below holds Employee.nEmp_id
                ehr_cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
                ehr_emp = ehr_cursor.fetchone()
                
                if ehr_emp:
                    nEmpNo = ehr_emp[0]
                    
                    # Update Employee table (basic info)
                    emp_updates = []
                    emp_params = []
                    
                    if 'full_name' in normalized_data:
                        emp_updates.append("vName = ?")
                        emp_params.append(normalized_data['full_name'])
                    if 'last_name' in normalized_data:
                        emp_updates.append("vLname = ?")
                        emp_params.append(normalized_data['last_name'])
                    if 'gender' in normalized_data:
                        emp_updates.append("fGender = ?")
                        emp_params.append(1 if normalized_data['gender'] == 'M' else 2)
                    if 'date_of_birth' in normalized_data:
                        emp_updates.append("DOB = ?")
                        emp_params.append(normalized_data['date_of_birth'])
                    if 'hire_date' in normalized_data:
                        emp_updates.append("DOJ = ?")
                        emp_params.append(normalized_data['hire_date'])
                    if 'blood_group_id' in normalized_data:
                        emp_updates.append("nBloodGrp_id = ?")
                        emp_params.append(normalized_data['blood_group_id'])
                    if 'marital_status' in normalized_data:
                        emp_updates.append("fSingle = ?")
                        emp_params.append(normalized_data['marital_status'])
                    if 'date_of_marriage' in normalized_data:
                        emp_updates.append("DOM = ?")
                        emp_params.append(normalized_data['date_of_marriage'] or None)
                    if 'emergency_contact' in normalized_data:
                        emp_updates.append("vRelation = ?")
                        emp_params.append(normalized_data['emergency_contact'])
                    if 'relation_type' in normalized_data:
                        emp_updates.append("nRelation_id = ?")
                        emp_params.append(normalized_data['relation_type'] or None)
                    if 'vpf_percent' in normalized_data:
                        emp_updates.append("nVPFPer = ?")
                        emp_params.append(float(normalized_data['vpf_percent'] or 0))
                    if 'shift' in normalized_data:
                        emp_updates.append("nSid = ?")
                        emp_params.append(normalized_data['shift'] or None)
                    if 'resign_notice_days' in normalized_data:
                        emp_updates.append("nNoticeDys = ?")
                        emp_params.append(_to_int(normalized_data.get('resign_notice_days')))
                    # Payroll settings on Employee table
                    if 'overtime_eligible' in normalized_data:
                        emp_updates.append("nOvertime = ?")
                        emp_params.append(1 if normalized_data['overtime_eligible'] else 0)
                    if 'comp_off_eligible' in normalized_data:
                        emp_updates.append("nCO = ?")
                        emp_params.append(1 if normalized_data['comp_off_eligible'] else 0)
                    if 'late_grace_mins' in normalized_data:
                        emp_updates.append("nLateMns = ?")
                        emp_params.append(int(normalized_data['late_grace_mins'] or 0))
                    if 'early_grace_mins' in normalized_data:
                        emp_updates.append("nEarlyMns = ?")
                        emp_params.append(int(normalized_data['early_grace_mins'] or 0))
                    if 'att_incentive' in normalized_data:
                        emp_updates.append("nAttInc = ?")
                        emp_params.append(1 if normalized_data['att_incentive'] else 0)
                    if 'pt_applicable' in normalized_data:
                        emp_updates.append("nPTEli = ?")
                        emp_params.append(1 if normalized_data['pt_applicable'] else 0)
                    if 'bonus_eligible' in normalized_data:
                        emp_updates.append("nBonusEli = ?")
                        emp_params.append(1 if normalized_data['bonus_eligible'] else 0)
                    if 'gratuity_eligible' in normalized_data:
                        emp_updates.append("nGradEli = ?")
                        emp_params.append(1 if normalized_data['gratuity_eligible'] else 0)
                    if 'el_encash_eligible' in normalized_data:
                        emp_updates.append("nELEncashEli = ?")
                        emp_params.append(1 if normalized_data['el_encash_eligible'] else 0)
                    if 'min_wage' in normalized_data:
                        emp_updates.append("nMinWage = ?")
                        emp_params.append(float(normalized_data['min_wage'] or 0))
                    if 'ot_wage' in normalized_data:
                        emp_updates.append("nOTWage = ?")
                        emp_params.append(float(normalized_data['ot_wage'] or 0))
                    if 'shift_type' in normalized_data:
                        emp_updates.append("ShiftType = ?")
                        emp_params.append(normalized_data['shift_type'] or '')
                    
                    if emp_updates:
                        emp_updates.append("U = 1")
                        emp_updates.append("D = GETDATE()")
                        emp_params.append(nEmpNo)
                        ehr_cursor.execute(f"UPDATE Employee SET {', '.join(emp_updates)} WHERE nEmp_id = ?", emp_params)
                    
                    # Update EmployeeCompany (salary, PF, ESI)
                    comp_updates = []
                    comp_params = []
                    
                    if 'salary' in normalized_data:
                        comp_updates.append("nSalary = ?")
                        comp_params.append(float(normalized_data['salary']))
                    if 'gross_salary' in normalized_data:
                        comp_updates.append("nGross = ?")
                        comp_params.append(float(normalized_data['gross_salary']))
                    if 'net_pay' in normalized_data:
                        comp_updates.append("nNetPay = ?")
                        comp_params.append(float(normalized_data['net_pay']))
                    if 'pf_contribution' in normalized_data:
                        comp_updates.extend(["nPF = ?", "nEPF = ?"])
                        comp_params.extend([float(normalized_data['pf_contribution'])] * 2)
                    if 'esi_contribution' in normalized_data:
                        comp_updates.extend(["nESI = ?", "nEESI = ?"])
                        comp_params.extend([float(normalized_data['esi_contribution'])] * 2)
                    if 'ctc' in normalized_data:
                        comp_updates.append("CTC = ?")
                        comp_params.append(float(normalized_data['ctc'] or 0))
                    if 'bonus' in normalized_data:
                        comp_updates.append("nBonus = ?")
                        comp_params.append(float(normalized_data['bonus'] or 0))
                    # Org structure on EmployeeCompany
                    if 'designation_id' in normalized_data:
                        comp_updates.append("nDesig_id = ?")
                        comp_params.append(normalized_data['designation_id'] or None)
                    if 'employee_category' in normalized_data:
                        comp_updates.append("nCat_id = ?")
                        comp_params.append(normalized_data['employee_category'] or None)
                    if 'branch_id' in normalized_data:
                        comp_updates.append("nBranch_id = ?")
                        comp_params.append(normalized_data['branch_id'] or None)
                    if 'department_id' in normalized_data or 'department' in normalized_data:
                        comp_updates.append("nDept_id = ?")
                        comp_params.append(normalized_data.get('department_id') or normalized_data.get('department') or None)
                    if 'division_id' in normalized_data or 'division' in normalized_data:
                        comp_updates.append("nDivision_id = ?")
                        comp_params.append(normalized_data.get('division_id') or normalized_data.get('division') or None)
                    if 'section_id' in normalized_data:
                        comp_updates.append("nSection_id = ?")
                        comp_params.append(normalized_data['section_id'] or None)
                    if 'job_role_id' in normalized_data:
                        comp_updates.append("nJobRole_id = ?")
                        comp_params.append(normalized_data['job_role_id'] or None)
                    if 'grade_id' in normalized_data:
                        comp_updates.append("nGrade_id = ?")
                        comp_params.append(normalized_data['grade_id'] or None)
                    if 'level_id' in normalized_data:
                        comp_updates.append("nlevel_id = ?")
                        comp_params.append(normalized_data['level_id'] or None)
                    if 'working_branch_id' in normalized_data:
                        comp_updates.append("wUnit_id = ?")
                        comp_params.append(normalized_data['working_branch_id'] or None)
                    if 'costing_type_id' in normalized_data:
                        comp_updates.append("nCostingType_id = ?")
                        comp_params.append(normalized_data['costing_type_id'] or None)
                    if 'reporting_to_id' in normalized_data:
                        comp_updates.append("nReportingTo_id = ?")
                        comp_params.append(normalized_data['reporting_to_id'] or None)
                    if 'reporting_to2_id' in normalized_data:
                        comp_updates.append("nReportingTo2_id = ?")
                        comp_params.append(normalized_data['reporting_to2_id'] or None)
                    if 'approver1_id' in normalized_data:
                        comp_updates.append("nApprove1_id = ?")
                        comp_params.append(normalized_data['approver1_id'] or None)
                    if 'approver2_id' in normalized_data:
                        comp_updates.append("nApprove2_id = ?")
                        comp_params.append(normalized_data['approver2_id'] or None)
                    
                    if comp_updates:
                        comp_updates.append("D = GETDATE()")
                        comp_params.append(nEmpNo)
                        # Check if record exists
                        ehr_cursor.execute("SELECT nEmp_id FROM EmployeeCompany WHERE nEmp_id = ?", (nEmpNo,))
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute(f"UPDATE EmployeeCompany SET {', '.join(comp_updates)} WHERE nEmp_id = ?", comp_params)
                        else:
                            # Insert if doesn't exist
                            ehr_cursor.execute("""
                                INSERT INTO EmployeeCompany (
                                    nEmp_id, nSalary, nGross, nNetPay, nPF, nESI, nEPF, nEESI, Live, D, U
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, GETDATE(), 1)
                            """, (
                                nEmpNo,
                                float(normalized_data.get('salary', 0)),
                                float(normalized_data.get('gross_salary', normalized_data.get('salary', 0))),
                                float(normalized_data.get('net_pay', 0)),
                                float(normalized_data.get('pf_contribution', 0)),
                                float(normalized_data.get('esi_contribution', 0)),
                                float(normalized_data.get('pf_contribution', 0)),
                                float(normalized_data.get('esi_contribution', 0))
                            ))
                    
                    # Update EAddress (permanent address)
                    addr_updates = []
                    addr_params = []
                    
                    if 'address' in normalized_data:
                        addr_updates.append("vAddress1 = ?")
                        addr_params.append(normalized_data['address'])
                    if 'address_line2' in normalized_data:
                        addr_updates.append("vAddress2 = ?")
                        addr_params.append(normalized_data['address_line2'])
                    if 'city' in normalized_data:
                        addr_updates.append("vAddress3 = ?")
                        addr_params.append(normalized_data['city'])
                    if 'pincode' in normalized_data:
                        addr_updates.append("nPincode = ?")
                        addr_params.append(_to_int(normalized_data['pincode']))
                    if 'perm_district' in normalized_data:
                        addr_updates.append("vDistrict = ?")
                        addr_params.append((normalized_data.get('perm_district') or '').strip())
                    if 'perm_landmark' in normalized_data:
                        addr_updates.append("LandMark = ?")
                        addr_params.append(normalized_data['perm_landmark'] or '')
                    if 'is_hostel' in normalized_data or 'perm_is_hostel' in normalized_data:
                        addr_updates.append("IsHostel = ?")
                        addr_params.append(1 if normalized_data.get('perm_is_hostel') or normalized_data.get('is_hostel') else 0)
                    
                    if addr_updates:
                        addr_updates.append("D = GETDATE()")
                        addr_params.extend([nEmpNo, 1])  # nEmp_id and fAddrs_Type=1 (permanent)
                        ehr_cursor.execute("SELECT nEmp_id FROM EAddress WHERE nEmp_id = ? AND fAddrs_Type = 1", (nEmpNo,))
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute(f"UPDATE EAddress SET {', '.join(addr_updates)} WHERE nEmp_id = ? AND fAddrs_Type = ?", addr_params)
                        else:
                            ehr_cursor.execute("""
                                INSERT INTO EAddress (
                                    nEmp_id, fAddrs_Type, vAddress1, vAddress2, vAddress3, nPincode, vDistrict, Live, D, U
                                ) VALUES (?, 1, ?, ?, ?, ?, ?, 1, GETDATE(), 1)
                            """, (
                                nEmpNo,
                                normalized_data.get('address', ''),
                                normalized_data.get('address_line2', ''),
                                normalized_data.get('city', ''),
                                _to_int(normalized_data.get('pincode')),
                                (normalized_data.get('perm_district') or '').strip()
                            ))
                    
                    # Update EAddress (current/temporary address - fAddrs_Type=2)
                    temp_addr_updates = []
                    temp_addr_params = []
                    if 'temp_address1' in normalized_data:
                        temp_addr_updates.append("vAddress1 = ?")
                        temp_addr_params.append(normalized_data['temp_address1'])
                    if 'temp_address2' in normalized_data:
                        temp_addr_updates.append("vAddress2 = ?")
                        temp_addr_params.append(normalized_data['temp_address2'])
                    if 'temp_address3' in normalized_data:
                        temp_addr_updates.append("vAddress3 = ?")
                        temp_addr_params.append(normalized_data['temp_address3'])
                    if 'temp_pincode' in normalized_data:
                        temp_addr_updates.append("nPincode = ?")
                        temp_addr_params.append(normalized_data['temp_pincode'])
                    if 'temp_landmark' in normalized_data:
                        temp_addr_updates.append("LandMark = ?")
                        temp_addr_params.append(normalized_data['temp_landmark'] or '')
                    if 'temp_is_hostel' in normalized_data:
                        temp_addr_updates.append("IsHostel = ?")
                        temp_addr_params.append(1 if normalized_data['temp_is_hostel'] else 0)
                    
                    if temp_addr_updates:
                        temp_addr_updates.append("D = GETDATE()")
                        temp_addr_params.extend([nEmpNo, 2])
                        ehr_cursor.execute("SELECT nEmp_id FROM EAddress WHERE nEmp_id = ? AND fAddrs_Type = 2", (nEmpNo,))
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute(f"UPDATE EAddress SET {', '.join(temp_addr_updates)} WHERE nEmp_id = ? AND fAddrs_Type = ?", temp_addr_params)
                        else:
                            ehr_cursor.execute("""
                                INSERT INTO EAddress (
                                    nEmp_id, fAddrs_Type, vAddress1, vAddress2, vAddress3, nPincode, Live, D, U
                                ) VALUES (?, 2, ?, ?, ?, ?, 1, GETDATE(), 1)
                            """, (
                                nEmpNo,
                                normalized_data.get('temp_address1', ''),
                                normalized_data.get('temp_address2', ''),
                                normalized_data.get('temp_address3', ''),
                                normalized_data.get('temp_pincode', '')
                            ))
                    
                    # Update EProofNos (PF/ESI numbers, Aadhaar, PAN, bank)
                    proof_updates = []
                    proof_params = []
                    
                    if 'pf_number' in normalized_data:
                        proof_updates.append("nPFNo = ?")
                        proof_params.append(normalized_data['pf_number'])
                    if 'esi_number' in normalized_data:
                        proof_updates.append("nESINo = ?")
                        proof_params.append(normalized_data['esi_number'])
                    if 'uan_number' in normalized_data:
                        proof_updates.append("nUANNo = ?")
                        proof_params.append(normalized_data['uan_number'])
                    if 'aadhaar_number' in normalized_data:
                        proof_updates.append("AdhNo = ?")
                        proof_params.append(normalized_data['aadhaar_number'])
                    if 'pan_number' in normalized_data:
                        proof_updates.append("nPANNo = ?")
                        proof_params.append(normalized_data['pan_number'])
                    if 'account_number' in normalized_data:
                        proof_updates.append("vAcNo = ?")
                        proof_params.append(normalized_data['account_number'])
                    if 'account_holder_name' in normalized_data:
                        proof_updates.append("vAccName = ?")
                        proof_params.append(normalized_data['account_holder_name'])
                    if 'bank_id' in normalized_data:
                        proof_updates.append("nbank_id = ?")
                        proof_params.append(normalized_data['bank_id'] or None)
                    if 'pf_branch_id' in normalized_data:
                        proof_updates.append("nPFBranch_id = ?")
                        proof_params.append(normalized_data['pf_branch_id'] or None)
                    if 'esi_branch_id' in normalized_data:
                        proof_updates.append("nESIBranch_id = ?")
                        proof_params.append(normalized_data['esi_branch_id'] or None)
                    if 'pf_joining_date' in normalized_data:
                        proof_updates.append("PFDOJ = ?")
                        proof_params.append(normalized_data['pf_joining_date'] or None)
                    if 'esi_joining_date' in normalized_data:
                        proof_updates.append("ESIDOJ = ?")
                        proof_params.append(normalized_data['esi_joining_date'] or None)
                    
                    if proof_updates:
                        proof_updates.append("D = GETDATE()")
                        proof_params.append(nEmpNo)
                        ehr_cursor.execute("SELECT nEmp_id FROM EProofNos WHERE nEmp_id = ?", (nEmpNo,))
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute(f"UPDATE EProofNos SET {', '.join(proof_updates)} WHERE nEmp_id = ?", proof_params)
                        else:
                            ehr_cursor.execute("""
                                INSERT INTO EProofNos (
                                    nEmp_id, nPFNo, nESINo, nUANNo, AdhNo, nPANNo, vAcNo, vAccName, Live, D, U
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, GETDATE(), 1)
                            """, (
                                nEmpNo,
                                normalized_data.get('pf_number', ''),
                                normalized_data.get('esi_number', ''),
                                normalized_data.get('uan_number', ''),
                                normalized_data.get('aadhaar_number', ''),
                                normalized_data.get('pan_number', ''),
                                normalized_data.get('account_number', ''),
                                normalized_data.get('account_holder_name', '')
                            ))
                    
                    # Update EContact (phone, email)
                    contact_updates = []
                    contact_params = []
                    
                    if 'phone' in normalized_data:
                        contact_updates.extend(["vPContactNos = ?", "vMobileNos = ?"])
                        contact_params.extend([normalized_data['phone']] * 2)
                    if 'email' in normalized_data:
                        contact_updates.append("vEmailid = ?")
                        contact_params.append(normalized_data['email'])
                    if 'whatsapp' in normalized_data:
                        contact_updates.append("vWatsApp = ?")
                        contact_params.append(normalized_data['whatsapp'])
                    
                    if contact_updates:
                        contact_updates.append("D = GETDATE()")
                        contact_params.append(nEmpNo)
                        ehr_cursor.execute("SELECT nEmp_id FROM EContact WHERE nEmp_id = ?", (nEmpNo,))
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute(f"UPDATE EContact SET {', '.join(contact_updates)} WHERE nEmp_id = ?", contact_params)
                        else:
                            ehr_cursor.execute("""
                                INSERT INTO EContact (
                                    nEmp_id, vPContactNos, vMobileNos, vEmailid, Live, D, U
                                ) VALUES (?, ?, ?, ?, 1, GETDATE(), 1)
                            """, (
                                nEmpNo,
                                normalized_data.get('phone', ''),
                                normalized_data.get('phone', ''),
                                normalized_data.get('email', '')
                            ))
                    
                    ehr_conn.commit()
                    logger.info(f"Updated eHR data for employee {employee_id} (nEmp_id: {nEmpNo})")
                
                ehr_conn.close()
        except Exception as ehr_err:
            logger.warning(f"Could not update eHR data for employee {employee_id}: {ehr_err}")
        
        audit_log('EMPLOYEE_UPDATED', username, {'employee_id': employee_id, 'fields': list(data.keys())})
        
        return jsonify({'message': 'Employee updated successfully'}), 200
        
    except Exception as e:
        logger.error(f"Update employee error: {e}")
        return jsonify({'error': 'Failed to update employee'}), 500


# ============== HR ATTENDANCE MANAGEMENT ==============

@app.route('/api/hr/attendance', methods=['GET'])
@jwt_required()
def get_all_attendance():
    """Get attendance records from etimetracklite1 DeviceLogs for HR - paired IN/OUT with OT"""
    try:
        from engine.Db_connection import get_punch_table_name, get_checkinout_db_connection, get_ehr_db_connection
        
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Get filter parameters
        date_from = request.args.get('date_from') or request.args.get('date')
        date_to = request.args.get('date_to') or request.args.get('date')
        department = request.args.get('department')
        division_filter = request.args.get('division', '').strip()
        search = (request.args.get('search') or request.args.get('employee_id') or '').strip()
        
        # Get ves_hrms connection for employee info
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()
        
        # Get departments for filter options
        cursor.execute("SELECT DISTINCT department FROM users WHERE department IS NOT NULL AND department != ''")
        dept_results = cursor.fetchall()
        departments = []
        for row in dept_results:
            dept = row['department']
            # Handle if department is an object or string
            if isinstance(dept, dict):
                dept_str = dept.get('dept_name', '')
            else:
                dept_str = str(dept) if dept else ''
            if dept_str and dept_str not in departments:
                departments.append(dept_str)
        
        # Get ALL employees for the roster (to detect absent)
        cursor.execute("SELECT employee_id, full_name, department, employee_category FROM users WHERE is_active = 1 AND (role = 'Employee' OR employee_id IN (SELECT vEmpNo FROM Employee))")
        all_employees = cursor.fetchall()
        user_map = {}
        for row in all_employees:
            dept = row['department']
            # Handle if department is an object (from FK/join) or string
            if isinstance(dept, dict):
                dept_str = dept.get('dept_name', '')
            else:
                dept_str = str(dept) if dept else ''
            
            user_map[str(row['employee_id'])] = {
                'name': row['full_name'],
                'department': dept_str,
                'category': row['employee_category'] or ''
            }
        conn.close()
        
        # Get shift data from eHR
        shift_map = {}
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                ehr_cursor.execute("""
                    SELECT e.vEmpNo, e.vDivision, s.vShift, s.nHrs, s.nOTAft, s.vFrm, s.vTo
                    FROM Eview e 
                    LEFT JOIN Shift s ON e.nSid = s.nShift_id
                """)
                for row in ehr_cursor.fetchall():
                    emp_no = str(row['vEmpNo']).strip()
                    shift_map[emp_no] = {
                        'shift_name': row['vShift'] or 'General',
                        'shift_hours': float(row['nHrs']) if row['nHrs'] else 8.0,
                        'ot_threshold_mins': int(row['nOTAft']) if row['nOTAft'] else 480,
                        'shift_from': row['vFrm'] or '08:00',
                        'shift_to': row['vTo'] or '17:00',
                        'division': row['vDivision'] or ''
                    }
                ehr_conn.close()
        except Exception as e:
            logger.warning(f"Could not load shift data: {e}")
        
        # Connect to etimetracklite1
        punch_conn = get_checkinout_db_connection()
        if not punch_conn:
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        punch_cursor = punch_conn.cursor()
        
        # Determine which month's table to query
        if date_from:
            query_date = datetime.strptime(date_from, '%Y-%m-%d')
        else:
            query_date = datetime.now()
        
        table_name = get_punch_table_name(query_date.year, query_date.month)
        
        # Check if table exists
        punch_cursor.execute(f"""
            SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'
        """)
        if not punch_cursor.fetchone():
            punch_conn.close()
            return jsonify({
                'attendance': [],
                'summary': {'total': 0, 'present': 0, 'absent': 0, 'late': 0, 'ot_employees': 0, 'total_ot_hours': 0},
                'message': f'No punch data table for {query_date.strftime("%B %Y")}',
                'filters': {'departments': departments}
            }), 200
        
        # Build date filter
        date_filter = ""
        params = []
        if date_from:
            date_filter += " AND CAST(LogDate AS DATE) >= ?"
            params.append(date_from)
        if date_to:
            date_filter += " AND CAST(LogDate AS DATE) <= ?"
            params.append(date_to)
        
        punch_conn.close()
        # Every month in the range, not only the first one
        range_from = date_from or query_date.strftime('%Y-%m-01')
        range_to = date_to or datetime.now().strftime('%Y-%m-%d')
        raw_punches = _fetch_live_punches(range_from, range_to)
        corrections = _fetch_attendance_corrections(range_from, range_to)
        
        # Group punches by employee + date, pair IN/OUT
        from collections import defaultdict
        punches_grouped = defaultdict(list)
        for p in raw_punches:
            emp_id = str(p['UserId']).strip()
            punch_date = p['WorkDay']
            key = (emp_id, punch_date)
            punches_grouped[key].append({
                'time': p['LogDate'],
                'direction': p['Direction']
            })
        
        # Process paired records
        attendance_records = []
        total_ot_hours = 0
        ot_employee_count = 0
        present_count = 0
        late_count = 0
        
        # Determine target dates for absent calculation
        target_dates = set()
        if date_from and date_to:
            d = datetime.strptime(date_from, '%Y-%m-%d')
            end_d = datetime.strptime(date_to, '%Y-%m-%d')
            while d <= end_d:
                if d.weekday() < 6:  # Skip Sundays (weekday 6)
                    target_dates.add(d.strftime('%Y-%m-%d'))
                d += timedelta(days=1)
        elif date_from:
            target_dates.add(date_from)
        
        # Track who was present on which date
        present_set = set()
        
        for (emp_id, punch_date), punches in punches_grouped.items():
            user_info = user_map.get(emp_id)
            if not user_info:
                continue
            
            # Apply filters
            if department and department != 'all' and user_info['department'] != department:
                continue
            if division_filter and division_filter != 'all':
                emp_division = shift_map.get(emp_id, {}).get('division', '')
                if emp_division != division_filter:
                    continue
            if search:
                search_lower = search.lower()
                if search_lower not in emp_id.lower() and search_lower not in user_info['name'].lower():
                    continue
            
            # Sort by time
            punches.sort(key=lambda x: x['time'])
            
            # Get first IN and last OUT
            first_in = None
            last_out = None
            for p in punches:
                direction = p['direction']
                # Handle both string ('in'/'out') and integer (0/1) Direction
                is_in = direction == 0 or direction == '0' or (isinstance(direction, str) and direction.lower() == 'in')
                is_out = direction == 1 or direction == '1' or (isinstance(direction, str) and direction.lower() == 'out')
                
                if is_in and first_in is None:
                    first_in = p['time']
                if is_out:
                    last_out = p['time']
            
            # If no explicit in/out direction, use first and last punch
            if first_in is None and last_out is None and len(punches) >= 2:
                first_in = punches[0]['time']
                last_out = punches[-1]['time']
            elif first_in is None and len(punches) >= 1:
                first_in = punches[0]['time']
            
            # Get shift info
            shift_info = shift_map.get(emp_id, {
                'shift_name': 'General',
                'shift_hours': 8.0,
                'ot_threshold_mins': 480,
                'shift_from': '08:00',
                'shift_to': '17:00'
            })
            
            # Calculate hours worked
            hours_worked = 0
            ot_hours = 0
            if first_in and last_out:
                diff = (last_out - first_in).total_seconds() / 3600
                hours_worked = round(max(0, diff), 2)
                
                # Calculate OT
                # OT = time beyond the length of the shift
                ot_threshold_hours = shift_length_hours(shift_info['shift_hours'])
                if hours_worked > ot_threshold_hours:
                    ot_hours = round(hours_worked - ot_threshold_hours, 2)
                    total_ot_hours += ot_hours
            
            # Determine status
            status = 'Present'
            is_late = False
            try:
                if first_in:
                    in_time = first_in.strftime('%H:%M') if hasattr(first_in, 'strftime') else str(first_in)[11:16]
                    shift_start = shift_info['shift_from'][:5]
                    # Add 15 min grace period
                    from datetime import time as time_type
                    shift_start_parts = shift_start.split(':')
                    grace_time = datetime.strptime(shift_start, '%H:%M') + timedelta(minutes=15)
                    punch_time_obj = datetime.strptime(in_time, '%H:%M')
                    if is_late_in(first_in, shift_start):
                        is_late = True
                        status = 'Late'
                        late_count += 1
            except:
                pass
            
            present_count += 1
            present_set.add((emp_id, punch_date))
            if ot_hours > 0:
                ot_employee_count += 1
            
            clock_in_str = first_in.strftime('%H:%M:%S') if first_in and hasattr(first_in, 'strftime') else (str(first_in)[11:19] if first_in else None)
            clock_out_str = last_out.strftime('%H:%M:%S') if last_out and hasattr(last_out, 'strftime') else (str(last_out)[11:19] if last_out else None)
            
            attendance_records.append({
                'employee_id': emp_id,
                'full_name': user_info['name'],
                'department': user_info['department'],
                'category': user_info['category'],
                'division': shift_info.get('division', ''),
                'date': punch_date,
                'clock_in': clock_in_str,
                'clock_out': clock_out_str,
                'hours_worked': hours_worked,
                'ot_hours': ot_hours,
                'status': status,
                'is_late': is_late,
                'shift_name': shift_info['shift_name'],
                'shift_from': shift_info['shift_from'],
                'shift_to': shift_info['shift_to'],
                'punch_count': len(punches)
            })
        
        # Calculate absent employees (only for single date or short range)
        absent_records = []
        if len(target_dates) <= 31:
            for target_date in target_dates:
                for emp_id, info in user_map.items():
                    if (emp_id, target_date) not in present_set:
                        if department and department != 'all' and info['department'] != department:
                            continue
                        if division_filter and division_filter != 'all':
                            emp_division = shift_map.get(emp_id, {}).get('division', '')
                            if emp_division != division_filter:
                                continue
                        if search:
                            search_lower = search.lower()
                            if search_lower not in emp_id.lower() and search_lower not in info['name'].lower():
                                continue
                        absent_records.append({
                            'employee_id': emp_id,
                            'full_name': info['name'],
                            'department': info['department'],
                            'category': info['category'],
                            'division': shift_map.get(emp_id, {}).get('division', ''),
                            'date': target_date,
                            'clock_in': None,
                            'clock_out': None,
                            'hours_worked': 0,
                            'ot_hours': 0,
                            'status': 'Absent',
                            'is_late': False,
                            'shift_name': shift_map.get(emp_id, {}).get('shift_name', 'General'),
                            'shift_from': shift_map.get(emp_id, {}).get('shift_from', '08:00'),
                            'shift_to': shift_map.get(emp_id, {}).get('shift_to', '17:00'),
                            'punch_count': 0
                        })
        
        # HR corrections replace what the device recorded
        merged = []
        for rec in attendance_records + absent_records:
            fix = corrections.get((rec['employee_id'], rec['date']))
            if fix:
                rec.update(fix)
                rec['is_late'] = fix['status'] == 'Late'
                limit = shift_length_hours(shift_map.get(rec['employee_id'], {}).get('shift_hours'))
                rec['ot_hours'] = round(max(0, fix['hours_worked'] - limit), 2)
            merged.append(rec)
        attendance_records = [r for r in merged if r['status'] not in ('Absent', 'Leave')]
        absent_records = [r for r in merged if r['status'] in ('Absent', 'Leave')]
        present_count = len(attendance_records)
        late_count = sum(1 for r in attendance_records if r['is_late'])
        ot_employee_count = sum(1 for r in attendance_records if r['ot_hours'] > 0)
        total_ot_hours = sum(r['ot_hours'] for r in attendance_records)
        
        # Sort: present first (by employee name), then absent
        attendance_records.sort(key=lambda x: (x['date'], x['full_name']))
        absent_records.sort(key=lambda x: (x['date'], x['full_name']))
        
        all_records = attendance_records + absent_records
        
        summary = {
            'total': len(all_records),
            'present': present_count,
            'absent': len(absent_records),
            'late': late_count,
            'ot_employees': ot_employee_count,
            'total_ot_hours': round(total_ot_hours, 2),
            'total_active_employees': len(user_map)
        }
        
        return jsonify({
            'attendance': all_records,
            'summary': summary,
            'table': table_name,
            'filters': {
                'departments': departments
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Get all attendance error: {e}")
        return jsonify({'error': f'Failed to fetch attendance: {str(e)}'}), 500


@app.route('/api/hr/attendance/shift-summary', methods=['GET'])
@jwt_required()
def get_shift_attendance_summary():
    """Shift-wise attendance summary for a date (Req 5).
    Groups all active employees by their current shift and reports
    present/absent/total per shift, with the employee list for drill-down."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        date = request.args.get('date') or datetime.now().strftime('%Y-%m-%d')

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cur = conn.cursor()
        cur.execute("""
            SELECT u.employee_id, u.full_name, u.department,
                   ISNULL(s.vShift, 'Unassigned') AS shift_name,
                   a.status, a.clock_in, a.clock_out
            FROM users u
            LEFT JOIN Employee e ON e.vEmpNo = u.employee_id
            LEFT JOIN Shift s    ON s.nShift_id = e.nSid
            LEFT JOIN attendance a ON a.employee_id = u.employee_id AND a.date = ?
            WHERE u.role = 'Employee' AND u.is_active = 1
            ORDER BY shift_name, u.full_name
        """, (date,))
        rows = cur.fetchall()
        conn.close()

        live = get_live_attendance_days(date, date)
        present_set = {'present', 'late', 'wfh', 'half day'}
        shifts = {}
        for r in rows:
            sn = r['shift_name'] or 'Unassigned'
            if sn not in shifts:
                shifts[sn] = {'shift_name': sn, 'total': 0, 'present': 0, 'absent': 0, 'employees': []}
            grp = shifts[sn]
            day = live.get((str(r['employee_id']).strip(), date), {})
            status = day.get('status') or 'No Record'
            is_present = status.lower().replace(chr(45),chr(32)) in present_set
            grp['total'] += 1
            if is_present:
                grp['present'] += 1
            else:
                grp['absent'] += 1
            grp['employees'].append({
                'employee_id': r['employee_id'],
                'full_name': r['full_name'],
                'department': r['department'] or '',
                'status': status,
                'clock_in': day.get('clock_in'),
                'clock_out': day.get('clock_out'),
            })

        summary = sorted(shifts.values(), key=lambda x: x['shift_name'])
        totals = {
            'total': sum(s['total'] for s in summary),
            'present': sum(s['present'] for s in summary),
            'absent': sum(s['absent'] for s in summary),
        }
        return jsonify({'date': date, 'shifts': summary, 'totals': totals}), 200
    except Exception as e:
        logger.error(f"Shift attendance summary error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/attendance/employee-history', methods=['GET'])
@jwt_required()
def get_employee_attendance_history():
    """Get detailed punch history for a specific employee - paired IN/OUT with OT, for CSV download"""
    try:
        from engine.Db_connection import get_punch_table_name, get_checkinout_db_connection, get_ehr_db_connection, get_available_punch_tables
        
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        employee_id = request.args.get('employee_id')
        months_back = request.args.get('months', 3, type=int)
        
        if not employee_id:
            return jsonify({'error': 'employee_id is required'}), 400
        
        # Get employee info
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()
        cursor.execute("SELECT employee_id, full_name, department, employee_category FROM users WHERE employee_id = ?", (employee_id,))
        emp = cursor.fetchone()
        conn.close()
        
        if not emp:
            return jsonify({'error': 'Employee not found'}), 404
        
        # Get shift info from eHR
        shift_info = {'shift_name': 'General', 'shift_hours': 8.0, 'ot_threshold_mins': 480, 'shift_from': '08:00', 'shift_to': '17:00'}
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                ehr_cursor.execute("""
                    SELECT s.vShift, s.nHrs, s.nOTAft, s.vFrm, s.vTo
                    FROM Eview e 
                    JOIN Shift s ON e.nSid = s.nShift_id
                    WHERE e.vEmpNo = ?
                """, (employee_id,))
                srow = ehr_cursor.fetchone()
                if srow:
                    shift_info = {
                        'shift_name': srow['vShift'] or 'General',
                        'shift_hours': float(srow['nHrs']) if srow['nHrs'] else 8.0,
                        'ot_threshold_mins': int(srow['nOTAft']) if srow['nOTAft'] else 480,
                        'shift_from': srow['vFrm'] or '08:00',
                        'shift_to': srow['vTo'] or '17:00'
                    }
                ehr_conn.close()
        except Exception as e:
            logger.warning(f"Could not load shift info for {employee_id}: {e}")
        
        # Connect to etimetracklite1
        punch_conn = get_checkinout_db_connection()
        if not punch_conn:
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        punch_cursor = punch_conn.cursor()
        
        # Query multiple months
        all_records = []
        total_ot = 0
        total_present = 0
        total_absent = 0
        total_late = 0
        total_hours = 0
        
        now = datetime.now()
        for i in range(months_back):
            month = now.month - i
            year = now.year
            while month <= 0:
                month += 12
                year -= 1
            
            table_name = get_punch_table_name(year, month)
            
            # Check if table exists
            punch_cursor.execute(f"SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'")
            if not punch_cursor.fetchone():
                continue
            
            # Get all punches for this employee in this month
            import calendar
            month_end = calendar.monthrange(year, month)[1]
            month_punches = _fetch_live_punches(f"{year}-{month:02d}-01", f"{year}-{month:02d}-{month_end:02d}", employee_id)
            
            # Group by date
            from collections import defaultdict
            daily = defaultdict(list)
            for p in month_punches:
                daily[p['WorkDay']].append(p)
            
            # Generate records for each working day in the month
            import calendar
            num_days = calendar.monthrange(year, month)[1]
            for day in range(1, num_days + 1):
                date_str = f"{year}-{month:02d}-{day:02d}"
                date_obj = datetime(year, month, day)
                
                # Skip Sundays and future dates
                if date_obj.weekday() == 6:
                    continue
                if date_obj > now:
                    continue
                
                if date_str in daily:
                    punches = daily[date_str]
                    punches.sort(key=lambda x: x['LogDate'])
                    
                    first_in = None
                    last_out = None
                    for p in punches:
                        direction = p['Direction']
                        is_in = direction == 0 or direction == '0' or (isinstance(direction, str) and direction.lower() == 'in')
                        is_out = direction == 1 or direction == '1' or (isinstance(direction, str) and direction.lower() == 'out')
                        if is_in and first_in is None:
                            first_in = p['LogDate']
                        if is_out:
                            last_out = p['LogDate']
                    
                    if first_in is None and last_out is None and len(punches) >= 2:
                        first_in = punches[0]['LogDate']
                        last_out = punches[-1]['LogDate']
                    elif first_in is None and len(punches) >= 1:
                        first_in = punches[0]['LogDate']
                    
                    hours_worked = 0
                    ot_hours = 0
                    if first_in and last_out:
                        diff = (last_out - first_in).total_seconds() / 3600
                        hours_worked = round(max(0, diff), 2)
                        ot_threshold = shift_length_hours(shift_info['shift_hours'])
                        if hours_worked > ot_threshold:
                            ot_hours = round(hours_worked - ot_threshold, 2)
                    
                    is_late = False
                    status = 'Present'
                    try:
                        if first_in:
                            in_time_str = first_in.strftime('%H:%M') if hasattr(first_in, 'strftime') else str(first_in)[11:16]
                            grace = datetime.strptime(shift_info['shift_from'][:5], '%H:%M') + timedelta(minutes=15)
                            if is_late_in(first_in, shift_info['shift_from']):
                                is_late = True
                                status = 'Late'
                    except:
                        pass
                    
                    total_present += 1
                    total_hours += hours_worked
                    total_ot += ot_hours
                    if is_late:
                        total_late += 1
                    
                    clock_in_str = first_in.strftime('%H:%M:%S') if first_in and hasattr(first_in, 'strftime') else None
                    clock_out_str = last_out.strftime('%H:%M:%S') if last_out and hasattr(last_out, 'strftime') else None
                    
                    all_records.append({
                        'date': date_str,
                        'day': date_obj.strftime('%A'),
                        'clock_in': clock_in_str,
                        'clock_out': clock_out_str,
                        'hours_worked': hours_worked,
                        'ot_hours': ot_hours,
                        'status': status,
                        'is_late': is_late,
                        'punch_count': len(punches)
                    })
                else:
                    total_absent += 1
                    all_records.append({
                        'date': date_str,
                        'day': date_obj.strftime('%A'),
                        'clock_in': None,
                        'clock_out': None,
                        'hours_worked': 0,
                        'ot_hours': 0,
                        'status': 'Absent',
                        'is_late': False,
                        'punch_count': 0
                    })
        
        punch_conn.close()
        
        # Sort by date descending (most recent first)
        all_records.sort(key=lambda x: x['date'], reverse=True)
        
        return jsonify({
            'success': True,
            'employee': {
                'employee_id': emp['employee_id'],
                'full_name': emp['full_name'],
                'department': emp['department'],
                'category': emp['employee_category']
            },
            'shift': shift_info,
            'records': all_records,
            'summary': {
                'total_days': total_present + total_absent,
                'present': total_present,
                'absent': total_absent,
                'late': total_late,
                'total_hours': round(total_hours, 2),
                'total_ot': round(total_ot, 2),
                'avg_hours': round(total_hours / total_present, 2) if total_present > 0 else 0
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Employee attendance history error: {e}")
        return jsonify({'error': f'Failed to fetch employee history: {str(e)}'}), 500


@app.route('/api/hr/attendance/<int:attendance_id>', methods=['PUT'])
@jwt_required()
def modify_attendance(attendance_id):
    """HR can modify attendance records"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if record exists
        cursor.execute("SELECT id, employee_id FROM attendance WHERE id = ?", (attendance_id,))
        record = cursor.fetchone()
        
        if not record:
            conn.close()
            return jsonify({'error': 'Attendance record not found'}), 404
        
        # Update fields
        clock_in = data.get('clock_in')
        clock_out = data.get('clock_out')
        status = data.get('status')
        notes = data.get('notes', '')
        
        # Calculate hours worked if both times provided
        hours_worked = None
        if clock_in and clock_out:
            try:
                from datetime import datetime as dt
                t1 = dt.strptime(clock_in, '%H:%M')
                t2 = dt.strptime(clock_out, '%H:%M')
                diff = (t2 - t1).seconds / 3600
                hours_worked = round(diff, 2)
            except:
                pass
        
        # Determine late/early flags
        is_late = 0
        is_early_leave = 0
        if clock_in:
            try:
                check_in_time = datetime.strptime(clock_in, '%H:%M').time()
                late_threshold = datetime.strptime('09:15', '%H:%M').time()
                is_late = 1 if check_in_time > late_threshold else 0
            except:
                pass
        
        if clock_out:
            try:
                check_out_time = datetime.strptime(clock_out, '%H:%M').time()
                early_threshold = datetime.strptime('17:30', '%H:%M').time()
                is_early_leave = 1 if check_out_time < early_threshold else 0
            except:
                pass
        
        cursor.execute("""
            UPDATE attendance 
            SET clock_in = COALESCE(?, clock_in),
                clock_out = COALESCE(?, clock_out),
                status = COALESCE(?, status),
                hours_worked = COALESCE(?, hours_worked),
                notes = ?,
                updated_at = GETDATE()
            WHERE id = ?
        """, (clock_in, clock_out, status, hours_worked, 
              notes + f" [Modified by {username}]", attendance_id))
        
        conn.commit()
        conn.close()
        
        audit_log('ATTENDANCE_MODIFIED', username, {
            'attendance_id': attendance_id,
            'employee_id': record['employee_id'],
            'changes': data
        })
        
        return jsonify({'message': 'Attendance record updated successfully'}), 200
        
    except Exception as e:
        logger.error(f"Modify attendance error: {e}")
        return jsonify({'error': 'Failed to modify attendance'}), 500


@app.route('/api/hr/attendance', methods=['POST'])
@jwt_required()
def add_attendance_record():
    """HR can add attendance record manually"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        employee_id = data.get('employee_id')
        date = data.get('date')
        clock_in = data.get('clock_in')
        clock_out = data.get('clock_out')
        status = data.get('status', 'Present')
        notes = data.get('notes', '')
        
        if not employee_id or not date:
            return jsonify({'error': 'Employee ID and date are required'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if record already exists
        cursor.execute(
            "SELECT id FROM attendance WHERE employee_id = ? AND date = ?",
            (employee_id, date)
        )
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Attendance record already exists for this date'}), 400
        
        # Calculate hours worked
        hours_worked = None
        if clock_in and clock_out:
            try:
                from datetime import datetime as dt
                t1 = dt.strptime(clock_in, '%H:%M')
                t2 = dt.strptime(clock_out, '%H:%M')
                diff = (t2 - t1).seconds / 3600
                hours_worked = round(diff, 2)
            except:
                pass
        
        cursor.execute("""
            INSERT INTO attendance (employee_id, date, clock_in, clock_out, status, hours_worked, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (employee_id, date, clock_in, clock_out, status, hours_worked, 
              notes + f" [Added by {username}]"))
        
        conn.commit()
        conn.close()
        
        audit_log('ATTENDANCE_ADDED', username, {
            'employee_id': employee_id,
            'date': date,
            'status': status
        })
        
        return jsonify({'message': 'Attendance record added successfully'}), 201
        
    except Exception as e:
        logger.error(f"Add attendance error: {e}")
        return jsonify({'error': 'Failed to add attendance'}), 500


# ============== REPORTS APIs ==============

@app.route('/api/hr/reports/attendance', methods=['GET'])
@jwt_required()
def get_attendance_report():
    """Generate attendance report with optional CSV export"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Get filter parameters
        date_from = request.args.get('date_from', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        date_to = request.args.get('date_to', datetime.now().strftime('%Y-%m-%d'))
        department = request.args.get('department')
        export_format = request.args.get('format', 'json')  # json or csv
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        query = "SELECT employee_id, full_name, department, shift, hire_date FROM users WHERE is_active = 1 AND (role = 'Employee' OR employee_id IN (SELECT vEmpNo FROM Employee))"
        params = []
        if department and department != 'all':
            query += " AND department = ?"
            params.append(department)
        cursor.execute(query + " ORDER BY department, full_name", params)
        people = cursor.fetchall()
        
        holidays = set()
        try:
            cursor.execute("SELECT holiday_date FROM holidays WHERE holiday_date >= ? AND holiday_date <= ?", (date_from, date_to))
            holidays = {str(r['holiday_date'])[:10] for r in cursor.fetchall()}
        except Exception as e:
            logger.warning(f"Could not load holidays: {e}")
        conn.close()
        
        live = get_live_attendance_days(date_from, date_to)
        by_emp = {}
        for (emp, day), rec in live.items():
            by_emp.setdefault(emp, {})[day] = rec
        
        # Working days: Monday to Saturday, not a holiday, not in the future
        working_days = []
        d = datetime.strptime(date_from, '%Y-%m-%d')
        last = min(datetime.strptime(date_to, '%Y-%m-%d'), datetime.now())
        while d <= last:
            ds = d.strftime('%Y-%m-%d')
            if d.weekday() != 6 and ds not in holidays:
                working_days.append(ds)
            d += timedelta(days=1)
        
        report_data = []
        for u in people:
            mine = by_emp.get(str(u['employee_id']).strip(), {})
            came = [r for r in mine.values() if r['status'] not in ('Absent', 'Leave')]
            joined = str(u['hire_date'])[:10] if u['hire_date'] else ''
            absent = sum(1 for ds in working_days if ds >= joined and mine.get(ds, {'status': 'Absent'})['status'] == 'Absent')
            hours = [r['hours_worked'] for r in came if r['hours_worked']]
            report_data.append({
                'employee_id': u['employee_id'], 'full_name': u['full_name'],
                'department': u['department'], 'shift': u['shift'],
                'present_days': len(came), 'absent_days': absent,
                'late_days': sum(1 for r in came if r['status'] == 'Late'),
                'avg_hours': round(sum(hours) / len(hours), 2) if hours else 0,
                'total_hours': round(sum(hours), 2), '_n': len(hours),
            })
        n_hours = sum(r.pop('_n') for r in report_data)
        summary = {
            'total_employees': len(report_data),
            'total_present': sum(r['present_days'] for r in report_data),
            'total_absent': sum(r['absent_days'] for r in report_data),
            'avg_hours_all': round(sum(r['total_hours'] for r in report_data) / n_hours, 2) if n_hours else 0,
        }
        
        if export_format == 'csv':
            # Generate CSV
            import io
            import csv
            
            output = io.StringIO()
            writer = csv.writer(output)
            
            # Header
            writer.writerow(['Employee ID', 'Name', 'Department', 'Shift', 
                           'Present Days', 'Absent Days', 'Avg Hours', 'Total Hours'])
            
            # Data
            for row in report_data:
                writer.writerow([
                    row['employee_id'], row['full_name'], row['department'],
                    row['shift'], row['present_days'] or 0, row['absent_days'] or 0,
                    row['avg_hours'] or 0, row['total_hours'] or 0
                ])
            
            csv_content = output.getvalue()
            
            from flask import Response
            return Response(
                csv_content,
                mimetype='text/csv',
                headers={'Content-Disposition': f'attachment; filename=attendance_report_{date_from}_to_{date_to}.csv'}
            )
        
        return jsonify({
            'report': [dict(r) for r in report_data],
            'summary': dict(summary) if summary else {},
            'period': {'from': date_from, 'to': date_to}
        }), 200
        
    except Exception as e:
        logger.error(f"Attendance report error: {e}")
        return jsonify({'error': 'Failed to generate report'}), 500


@app.route('/api/hr/reports/leaves', methods=['GET'])
@jwt_required()
def get_leave_report():
    """Generate leave report with optional CSV export"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Get filter parameters
        date_from = request.args.get('date_from', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        date_to = request.args.get('date_to', datetime.now().strftime('%Y-%m-%d'))
        department = request.args.get('department')
        leave_type = request.args.get('leave_type')
        status = request.args.get('status')
        export_format = request.args.get('format', 'json')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        query = """
            SELECT l.id, l.employee_id, u.full_name, u.department,
                   l.leave_type, l.start_date, l.end_date, l.total_days,
                   l.reason, l.status, l.reviewed_by, l.reviewed_on,
                   l.reviewer_comments, l.applied_on
            FROM leave_applications l
            JOIN users u ON l.employee_id = u.employee_id
            WHERE l.start_date >= ? AND l.end_date <= ?
        """
        params = [date_from, date_to]
        
        if department and department != 'all':
            query += " AND u.department = ?"
            params.append(department)
        
        if leave_type and leave_type != 'all':
            query += " AND l.leave_type = ?"
            params.append(leave_type)
        
        if status and status != 'all':
            query += " AND l.status = ?"
            params.append(status)
        
        query += " ORDER BY l.applied_on DESC"
        
        cursor.execute(query, params)
        leaves = cursor.fetchall()
        
        # Get summary by type
        cursor.execute("""
            SELECT leave_type, 
                   COUNT(*) as count,
                   SUM(total_days) as total_days,
                   COUNT(CASE WHEN status = 'Approved' THEN 1 END) as approved,
                   COUNT(CASE WHEN status = 'Rejected' THEN 1 END) as rejected,
                   COUNT(CASE WHEN status = 'Pending' THEN 1 END) as pending
            FROM leave_applications
            WHERE start_date >= ? AND end_date <= ?
            GROUP BY leave_type
        """, [date_from, date_to])
        summary_by_type = cursor.fetchall()
        
        conn.close()
        
        if export_format == 'csv':
            import io
            import csv
            
            output = io.StringIO()
            writer = csv.writer(output)
            
            writer.writerow(['Employee ID', 'Name', 'Department', 'Leave Type',
                           'Start Date', 'End Date', 'Days', 'Status', 
                           'Reason', 'Applied On'])
            
            for row in leaves:
                writer.writerow([
                    row['employee_id'], row['full_name'], row['department'],
                    row['leave_type'], row['start_date'], row['end_date'],
                    row['total_days'], row['status'], row['reason'],
                    row['applied_on']
                ])
            
            csv_content = output.getvalue()
            
            from flask import Response
            return Response(
                csv_content,
                mimetype='text/csv',
                headers={'Content-Disposition': f'attachment; filename=leave_report_{date_from}_to_{date_to}.csv'}
            )
        
        return jsonify({
            'leaves': [dict(l) for l in leaves],
            'summary_by_type': [dict(s) for s in summary_by_type],
            'total': len(leaves),
            'period': {'from': date_from, 'to': date_to}
        }), 200
        
    except Exception as e:
        logger.error(f"Leave report error: {e}")
        return jsonify({'error': 'Failed to generate report'}), 500


@app.route('/api/hr/departments', methods=['GET'])
@jwt_required()
def get_departments():
    """Get list of departments"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT department, COUNT(*) as employee_count
            FROM users 
            WHERE department IS NOT NULL AND department != '' AND is_active = 1
            GROUP BY department
            ORDER BY department
        """)
        departments = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'departments': [{'name': d['department'], 'count': d['employee_count']} for d in departments]
        }), 200
        
    except Exception as e:
        logger.error(f"Get departments error: {e}")
        return jsonify({'error': 'Failed to fetch departments'}), 500


# ============== HR DASHBOARD - MASTER DATA APIs ==============

@app.route('/api/hr/master/departments', methods=['GET'])
@jwt_required()
def get_master_departments():
    """Get all departments from eHR Department table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT nDept_id as id, vDepartment as department_name FROM Department WHERE Live = 1 "
                       "ORDER BY CASE WHEN vDepartment = 'Others' THEN 1 ELSE 0 END, vDepartment")
        departments = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'departments': [dict(d) for d in departments]
        }), 200
        
    except Exception as e:
        logger.error(f"Get master departments error: {e}")
        return jsonify({'error': 'Failed to fetch departments'}), 500


@app.route('/api/hr/master/designations', methods=['GET'])
@jwt_required()
def get_master_designations():
    """Get all designations from eHR Designation table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT nDesig_id as id, vDesignation as designation_name, nDept_id as department_id "
                       "FROM Designation WHERE Live = 1 "
                       "ORDER BY CASE WHEN vDesignation = 'Others' THEN 1 ELSE 0 END, vDesignation")
        designations = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'designations': [dict(d) for d in designations]
        }), 200
        
    except Exception as e:
        logger.error(f"Get master designations error: {e}")
        return jsonify({'error': 'Failed to fetch designations'}), 500


@app.route('/api/hr/master/branches', methods=['GET'])
@jwt_required()
def get_master_branches():
    """Get all branches from eHR Branch table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT nBranch_id as id, vBranch as branch_name FROM Branch WHERE Live = 1 ORDER BY vBranch")
        branches = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'branches': [dict(b) for b in branches]
        }), 200
        
    except Exception as e:
        logger.error(f"Get master branches error: {e}")
        return jsonify({'error': 'Failed to fetch branches'}), 500


@app.route('/api/hr/master/divisions', methods=['GET'])
@jwt_required()
def get_master_divisions():
    """Get all divisions from eHR Division table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT nDivision_id as id, vDivision as division_name FROM Division WHERE Live = 1 ORDER BY vDivision")
        divisions = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'divisions': [dict(d) for d in divisions]
        }), 200
        
    except Exception as e:
        logger.error(f"Get master divisions error: {e}")
        return jsonify({'error': 'Failed to fetch divisions'}), 500


@app.route('/api/hr/dashboard/stats', methods=['GET'])
@jwt_required()
def get_hr_dashboard_stats():
    """Get HR dashboard statistics"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Total employees
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE role = 'Employee'")
        total = cursor.fetchone()['count']
        
        # Active employees
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE role = 'Employee' AND is_active = 1")
        active = cursor.fetchone()['count']
        
        # Inactive employees
        inactive = total - active
        
        # Department wise count (TOP instead of LIMIT for SQL Server)
        cursor.execute("""
            SELECT TOP 5 department, COUNT(*) as count 
            FROM users 
            WHERE role = 'Employee' AND is_active = 1 AND department IS NOT NULL
            GROUP BY department 
            ORDER BY count DESC
        """)
        dept_stats = cursor.fetchall()
        
        # New joiners this month
        first_day_of_month = datetime.now().replace(day=1).strftime('%Y-%m-%d')
        cursor.execute("""
            SELECT COUNT(*) as count 
            FROM users 
            WHERE role = 'Employee' AND hire_date >= ?
        """, (first_day_of_month,))
        new_joiners = cursor.fetchone()['count']
        
        # Employees by category
        cursor.execute("""
            SELECT employee_category, COUNT(*) as count 
            FROM users 
            WHERE role = 'Employee' AND is_active = 1
            GROUP BY employee_category
        """)
        category_stats = cursor.fetchall()
        
        conn.close()
        
        return jsonify({
            'total_employees': total,
            'active_employees': active,
            'inactive_employees': inactive,
            'new_joiners_this_month': new_joiners,
            'department_stats': [{'department': d['department'], 'count': d['count']} for d in dept_stats],
            'category_stats': [{'category': c['employee_category'], 'count': c['count']} for c in category_stats]
        }), 200
        
    except Exception as e:
        logger.error(f"Get dashboard stats error: {e}")
        return jsonify({'error': 'Failed to fetch dashboard stats'}), 500


@app.route('/api/hr/employees/search', methods=['GET'])
@jwt_required()
def search_employees():
    """Advanced employee search with filters"""
    try:
        # Get query parameters
        search_term = (request.args.get('q') or request.args.get('search') or '').strip()
        department = request.args.get('department', '').strip()
        designation = request.args.get('designation', '').strip()
        division_filter = request.args.get('division', '').strip()
        status = request.args.get('status', 'active').strip()
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Build dynamic query
        base_query = """
            SELECT id, employee_id, full_name, email, department, position, 
                   hire_date, phone, is_active, employee_category, shift, 
                   leave_balance, address, username,
                   IIF(password_hash IS NOT NULL AND password_hash != '', 'SET', NULL) as password_hash
            FROM users 
            WHERE role = 'Employee'
        """
        count_conditions = " WHERE role = 'Employee'"
        params = []
        count_params = []
        
        # Status filter
        if status == 'active':
            base_query += " AND is_active = 1"
            count_conditions += " AND is_active = 1"
        elif status == 'inactive':
            base_query += " AND is_active = 0"
            count_conditions += " AND is_active = 0"
        
        # Search term (name or employee_id)
        if search_term:
            base_query += " AND (full_name LIKE ? OR employee_id LIKE ?)"
            count_conditions += " AND (full_name LIKE ? OR employee_id LIKE ?)"
            params.extend([f'%{search_term}%', f'%{search_term}%'])
            count_params.extend([f'%{search_term}%', f'%{search_term}%'])
        
        # Department filter
        if department:
            base_query += " AND department = ?"
            count_conditions += " AND department = ?"
            params.append(department)
            count_params.append(department)
        
        # Designation filter
        if designation:
            base_query += " AND position = ?"
            count_conditions += " AND position = ?"
            params.append(designation)
            count_params.append(designation)
        
        # Count total records
        count_query = f"SELECT COUNT(*) as total FROM users {count_conditions}"
        cursor.execute(count_query, count_params)
        total = cursor.fetchone()['total']
        
        # Add pagination (SQL Server syntax)
        offset = (page - 1) * per_page
        # The division is filtered further down, so the page is cut there
        base_query += " ORDER BY full_name" if division_filter else f" ORDER BY full_name OFFSET {offset} ROWS FETCH NEXT {per_page} ROWS ONLY"
        
        cursor.execute(base_query, params)
        employees = cursor.fetchall()
        conn.close()
        
        # Enrich with category data from eHR database
        employee_list = [dict(e) for e in employees]
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                # Fetch category, shift, and division data for all employees from Eview
                ehr_cursor.execute("""
                    SELECT vEmpNo, vCategory, nCat_id, nSid, vDivision 
                    FROM Eview WHERE Live = 1
                """)
                ehr_rows = ehr_cursor.fetchall()
                ehr_cursor.execute(MONTHLY_SALARY_SQL)
                pay = {str(r['emp']).strip(): r['gross'] for r in ehr_cursor.fetchall()}
                for emp in employee_list:
                    emp['salary'] = pay.get(str(emp.get('employee_id', '')).strip()) or None
                ehr_conn.close()
                
                # Build lookup map by employee number
                ehr_map = {}
                for r in ehr_rows:
                    ehr_map[str(r['vEmpNo']).strip()] = {
                        'category': r['vCategory'],
                        'category_id': r['nCat_id'],
                        'ehr_shift_id': r['nSid'],
                        'division': r['vDivision'] or ''
                    }
                
                # Enrich employee data
                for emp in employee_list:
                    ehr_data = ehr_map.get(str(emp.get('employee_id', '')).strip())
                    if ehr_data:
                        emp['employee_category'] = ehr_data['category']
                        emp['category_id'] = ehr_data['category_id']
                        emp['division'] = ehr_data['division']
                        if not emp.get('shift'):
                            emp['shift'] = ehr_data['ehr_shift_id']
                
                # Apply division filter post-enrichment (division lives in eHR, not users table)
                if division_filter:
                    employee_list = [e for e in employee_list if e.get('division', '') == division_filter]
                    total = len(employee_list)
                    employee_list = employee_list[offset:offset + per_page]
        except Exception as ehr_err:
            logger.warning(f"Could not enrich with eHR data: {ehr_err}")
        
        return jsonify({
            'employees': employee_list,
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': (total + per_page - 1) // per_page
        }), 200
        
    except Exception as e:
        logger.error(f"Search employees error: {e}")
        return jsonify({'error': 'Failed to search employees'}), 500


@app.route('/api/hr/employees/next-id', methods=['GET'])
@jwt_required()
def get_next_employee_id():
    """Get next available employee ID"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get the highest numeric employee_id (SQL Server syntax)
        cursor.execute("""
            SELECT TOP 1 employee_id FROM users 
            WHERE ISNUMERIC(employee_id) = 1
            ORDER BY CAST(employee_id AS INT) DESC
        """)
        result = cursor.fetchone()
        conn.close()
        
        if result and result['employee_id']:
            try:
                next_id = str(int(result['employee_id']) + 1)
            except:
                next_id = "1001"
        else:
            next_id = "1001"
        
        return jsonify({'next_employee_id': next_id}), 200
        
    except Exception as e:
        logger.error(f"Get next employee ID error: {e}")
        return jsonify({'error': 'Failed to generate employee ID'}), 500


# ============================================================
# LOOKUP DATA APIS - For Dropdowns in Employee Form
# ============================================================

@app.route('/api/hr/lookup/blood-groups', methods=['GET'])
@jwt_required()
def get_blood_groups_lookup():
    """Get all blood groups for dropdown"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT nBloodGrp_id AS id, vBloodGroup AS blood_group FROM BloodGroup WHERE Live = 1 ORDER BY vBloodGroup")
        blood_groups = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'blood_groups': [dict(bg) for bg in blood_groups]
        }), 200
        
    except Exception as e:
        logger.error(f"Get blood groups error: {e}")
        return jsonify({'error': 'Failed to fetch blood groups'}), 500


@app.route('/api/hr/lookup/departments', methods=['GET'])
@jwt_required()
def get_departments_lookup():
    """Get all departments for dropdown from lookup table"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT dept_id, dept_name, dept_short FROM departments ORDER BY dept_name")
        departments = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'departments': [dict(dept) for dept in departments]
        }), 200
        
    except Exception as e:
        logger.error(f"Get departments error: {e}")
        return jsonify({'error': 'Failed to fetch departments'}), 500


@app.route('/api/hr/lookup/divisions', methods=['GET'])
@jwt_required()
def get_divisions_lookup():
    """Get all divisions for dropdown from lookup table, optionally filtered by department"""
    try:
        dept_id = request.args.get('dept_id')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        if dept_id:
            cursor.execute("""
                SELECT division_id, division_name, dept_id 
                FROM divisions 
                WHERE dept_id = ?
                ORDER BY division_name
            """, (dept_id,))
        else:
            cursor.execute("SELECT division_id, division_name, dept_id FROM divisions ORDER BY division_name")
        
        divisions = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'divisions': [dict(div) for div in divisions]
        }), 200
        
    except Exception as e:
        logger.error(f"Get divisions error: {e}")
        return jsonify({'error': 'Failed to fetch divisions'}), 500


@app.route('/api/hr/lookup/designations', methods=['GET'])
@jwt_required()
def get_designations_lookup():
    """Get all designations for dropdown from lookup table"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT designation_id, designation_name FROM designations ORDER BY designation_name")
        designations = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'designations': [dict(desig) for desig in designations]
        }), 200
        
    except Exception as e:
        logger.error(f"Get designations error: {e}")
        return jsonify({'error': 'Failed to fetch designations'}), 500


@app.route('/api/hr/lookup/sections', methods=['GET'])
@jwt_required()
def get_sections_lookup():
    """Get all sections from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'sections': []}), 200
        
        cursor = ehr_conn.cursor()
        cursor.execute("SELECT nsection_id as id, vsection as name FROM Section WHERE Live = 1 ORDER BY vsection")
        sections = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'sections': [dict(sec) for sec in sections]
        }), 200
        
    except Exception as e:
        logger.error(f"Get sections error: {e}")
        return jsonify({'sections': []}), 200


@app.route('/api/hr/lookup/grades', methods=['GET'])
@jwt_required()
def get_grades_lookup():
    """Get all grades from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'grades': []}), 200
        
        cursor = ehr_conn.cursor()
        cursor.execute("SELECT nGrade_id as id, vGrade as name FROM Grade ORDER BY vGrade")
        grades = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'grades': [dict(grade) for grade in grades]
        }), 200
        
    except Exception as e:
        logger.error(f"Get grades error: {e}")
        return jsonify({'grades': []}), 200


@app.route('/api/hr/lookup/levels', methods=['GET'])
@jwt_required()
def get_levels_lookup():
    """Get all levels from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'levels': []}), 200
        
        cursor = ehr_conn.cursor()
        cursor.execute("SELECT nlevel_id as id, vlevel as name FROM Levels WHERE live = 1 ORDER BY vlevel")
        levels = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'levels': [dict(level) for level in levels]
        }), 200
        
    except Exception as e:
        logger.error(f"Get levels error: {e}")
        return jsonify({'levels': []}), 200


@app.route('/api/hr/lookup/categories', methods=['GET'])
@jwt_required()
def get_categories_lookup():
    """Get all employee categories from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'categories': []}), 200
        
        cursor = ehr_conn.cursor()
        # Fixed column names: nCat_id, vCategory, vSName (actual schema)
        cursor.execute("SELECT nCat_id as id, vCategory as category_name, vSName as category_code FROM Category WHERE Live = 1 ORDER BY vCategory")
        categories = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'categories': [dict(cat) for cat in categories]
        }), 200
        
    except Exception as e:
        logger.error(f"Get categories error: {e}")
        return jsonify({'categories': []}), 200


@app.route('/api/hr/lookup/job-roles', methods=['GET'])
@jwt_required()
def get_job_roles_lookup():
    """Get all job roles from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'job_roles': []}), 200
        
        cursor = ehr_conn.cursor()
        cursor.execute("SELECT nJobRole_id as id, vJRoleName as name FROM JobRole ORDER BY vJRoleName")
        job_roles = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'job_roles': [dict(jr) for jr in job_roles]
        }), 200
        
    except Exception as e:
        logger.error(f"Get job roles error: {e}")
        return jsonify({'job_roles': []}), 200


@app.route('/api/hr/lookup/relation-types', methods=['GET'])
@jwt_required()
def get_relation_types_lookup():
    """Get all relation types from eHR database"""
    try:
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'relation_types': []}), 200
        
        cursor = ehr_conn.cursor()
        cursor.execute("SELECT nRelation_id as id, vRelation as name FROM Relation WHERE Live = 1 ORDER BY vRelation")
        relation_types = cursor.fetchall()
        ehr_conn.close()
        
        return jsonify({
            'relation_types': [dict(rt) for rt in relation_types]
        }), 200
        
    except Exception as e:
        logger.error(f"Get relation types error: {e}")
        return jsonify({'relation_types': []}), 200


@app.route('/api/hr/lookup/marital-status', methods=['GET'])
@jwt_required()
def get_marital_status_lookup():
    """Get marital status options"""
    return jsonify({
        'marital_status': [
            {'id': 1, 'name': 'Single'},
            {'id': 2, 'name': 'Married'},
            {'id': 3, 'name': 'Divorced'},
            {'id': 4, 'name': 'Widowed'}
        ]
    }), 200


# ============== EDUCATION & FAMILY LOOKUP + CRUD APIS ==============

@app.route('/api/hr/lookup/qualifications', methods=['GET'])
@jwt_required()
def get_qualifications_lookup():
    """Get qualifications from eHR for dropdown"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'qualifications': []}), 200
        cursor = conn.cursor()
        cursor.execute("SELECT nQual_id as id, vQualification as name FROM Qualification WHERE Live=1 ORDER BY vQualification")
        rows = cursor.fetchall()
        conn.close()
        return jsonify({'qualifications': [dict(r) for r in rows]}), 200
    except Exception as e:
        logger.error(f"Get qualifications error: {e}")
        return jsonify({'qualifications': []}), 200


@app.route('/api/hr/lookup/qualification-branches', methods=['GET'])
@jwt_required()
def get_qualification_branches_lookup():
    """Get qualification branches/specializations from eHR"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'branches': []}), 200
        cursor = conn.cursor()
        cursor.execute("SELECT nQB_id as id, vQualBranch as name FROM Qualification_Branch WHERE Live=1 ORDER BY vQualBranch")
        rows = cursor.fetchall()
        conn.close()
        return jsonify({'branches': [dict(r) for r in rows]}), 200
    except Exception as e:
        logger.error(f"Get qualification branches error: {e}")
        return jsonify({'branches': []}), 200


@app.route('/api/hr/lookup/colleges', methods=['GET'])
@jwt_required()
def get_colleges_lookup():
    """Get colleges/schools from eHR"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'colleges': []}), 200
        cursor = conn.cursor()
        cursor.execute("SELECT nCollege_id as id, vCollege as name FROM Colleges WHERE Live=1 ORDER BY vCollege")
        rows = cursor.fetchall()
        conn.close()
        return jsonify({'colleges': [dict(r) for r in rows]}), 200
    except Exception as e:
        logger.error(f"Get colleges error: {e}")
        return jsonify({'colleges': []}), 200


@app.route('/api/hr/lookup/universities', methods=['GET'])
@jwt_required()
def get_universities_lookup():
    """Get universities from eHR"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'universities': []}), 200
        cursor = conn.cursor()
        cursor.execute("SELECT nUniversity_id as id, vUniversity as name FROM Universities WHERE Live=1 ORDER BY vUniversity")
        rows = cursor.fetchall()
        conn.close()
        return jsonify({'universities': [dict(r) for r in rows]}), 200
    except Exception as e:
        logger.error(f"Get universities error: {e}")
        return jsonify({'universities': []}), 200


@app.route('/api/hr/employees/<employee_id>/education', methods=['GET'])
@jwt_required()
def get_employee_education(employee_id):
    """Get education records for an employee from eHR EStudies"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'education': []}), 200
        cursor = conn.cursor()
        # Get the internal ID (detail tables link by nEmp_id)
        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'education': []}), 200

        cursor.execute("""
            SELECT es.nEStudy_id as id, es.nQual_id as qualification_id,
                   q.vQualification as qualification_name,
                   es.nQB_id as branch_id, qb.vQualBranch as branch_name,
                   es.nCollegeSchool_id as college_id, c.vCollege as college_name,
                   es.nUniversityBoard_id as university_id, u.vUniversity as university_name,
                   es.nYearodCom as year_of_completion, es.nPercentage as percentage
            FROM EStudies es
            LEFT JOIN Qualification q ON q.nQual_id = es.nQual_id
            LEFT JOIN Qualification_Branch qb ON qb.nQB_id = es.nQB_id
            LEFT JOIN Colleges c ON c.nCollege_id = es.nCollegeSchool_id
            LEFT JOIN Universities u ON u.nUniversity_id = es.nUniversityBoard_id
            WHERE es.nEmp_id = ? AND es.Live = 1
            ORDER BY es.nYearodCom DESC
        """, (emp[0],))
        rows = cursor.fetchall()
        conn.close()

        education = []
        for r in rows:
            education.append({
                'id': r['id'],
                'qualification_id': r['qualification_id'],
                'qualification_name': r['qualification_name'] or '',
                'branch_id': r['branch_id'],
                'branch_name': r['branch_name'] or '',
                'college_id': r['college_id'],
                'college_name': r['college_name'] or '',
                'university_id': r['university_id'],
                'university_name': r['university_name'] or '',
                'year_of_completion': (r['year_of_completion'] or '').strip(),
                'percentage': float(r['percentage'] or 0)
            })
        return jsonify({'education': education}), 200
    except Exception as e:
        logger.error(f"Get employee education error: {e}")
        return jsonify({'education': []}), 200


@app.route('/api/hr/employees/<employee_id>/education', methods=['POST'])
@jwt_required()
def save_employee_education(employee_id):
    """Save education records to eHR EStudies"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        records = data.get('education', [])

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        # Get the internal ID (detail tables link by nEmp_id)
        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Delete old records and insert new ones (simpler than merge for multi-record)
        cursor.execute("UPDATE EStudies SET Live=0 WHERE nEmp_id = ?", (nEmpNo,))

        saved = 0
        for rec in records:
            # College / University are typed by HR (client feedback 12-12-2026).
            # A typed name is matched to the master list, or added to it.
            college_id = rec.get('college_id') or None
            university_id = rec.get('university_id') or None
            if (rec.get('university_name') or '').strip():
                university_id = _get_or_create_master(cursor, 'Universities', 'nUniversity_id', 'vUniversity',
                                                      rec['university_name'])
            if (rec.get('college_name') or '').strip():
                college_id = _get_or_create_master(cursor, 'Colleges', 'nCollege_id', 'vCollege',
                                                   rec['college_name'], {'nUniversity_id': university_id})
            cursor.execute("""
                INSERT INTO EStudies (nEmp_id, nQual_id, nQB_id, nCollegeSchool_id,
                    nUniversityBoard_id, nYearodCom, nPercentage, Live)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                nEmpNo,
                rec.get('qualification_id') or None,
                rec.get('branch_id') or None,
                college_id,
                university_id,
                rec.get('year_of_completion', ''),
                float(rec.get('percentage', 0))
            ))
            saved += 1

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'{saved} education records saved'}), 200
    except Exception as e:
        logger.error(f"Save employee education error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/employees/<employee_id>/family', methods=['GET'])
@jwt_required()
def get_employee_family(employee_id):
    """Get family/dependent records from eHR ERelation"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'family': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'family': []}), 200

        cursor.execute("""
            SELECT er.nERelation_id as id, er.nRelation_id as relation_id,
                   r.vRelation as relation_name,
                   er.vRelationName as name, er.Dob as dob, er.nAge as age,
                   er.vOccupication as occupation,
                   er.PFnom as pf_nominee, er.ESInom as esi_nominee,
                   er.Share as share_percent, er.nActive as is_active
            FROM ERelation er
            LEFT JOIN Relation r ON r.nRelation_id = er.nRelation_id
            WHERE er.nEmp_id = ? AND er.Live = 1
            ORDER BY er.nRelation_id
        """, (emp[0],))
        rows = cursor.fetchall()
        conn.close()

        family = []
        for r in rows:
            family.append({
                'id': r['id'],
                'relation_id': r['relation_id'],
                'relation_name': r['relation_name'] or '',
                'name': r['name'] or '',
                'dob': str(r['dob']).split(' ')[0] if r['dob'] else '',
                'age': r['age'] or 0,
                'occupation': r['occupation'] or '',
                'pf_nominee': bool(r['pf_nominee']),
                'esi_nominee': bool(r['esi_nominee']),
                'share_percent': float(r['share_percent'] or 0),
                'is_active': bool(r['is_active']) if r['is_active'] is not None else True
            })
        return jsonify({'family': family}), 200
    except Exception as e:
        logger.error(f"Get employee family error: {e}")
        return jsonify({'family': []}), 200


@app.route('/api/hr/employees/<employee_id>/family', methods=['POST'])
@jwt_required()
def save_employee_family(employee_id):
    """Save family/dependent records to eHR ERelation"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        records = data.get('family', [])

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Soft-delete old records and insert new
        cursor.execute("UPDATE ERelation SET Live=0 WHERE nEmp_id = ?", (nEmpNo,))

        saved = 0
        for rec in records:
            cursor.execute("""
                INSERT INTO ERelation (nEmp_id, nRelation_id, vRelationName, Dob, nAge,
                    vOccupication, PFnom, ESInom, Share, nActive, Live, D, U)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, GETDATE(), 0)
            """, (
                nEmpNo,
                rec.get('relation_id') or None,
                rec.get('name', ''),
                rec.get('dob') or None,
                rec.get('age', 0),
                rec.get('occupation', ''),
                1 if rec.get('pf_nominee') else 0,
                1 if rec.get('esi_nominee') else 0,
                float(rec.get('share_percent', 0))
            ))
            saved += 1

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'{saved} family records saved'}), 200
    except Exception as e:
        logger.error(f"Save employee family error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== EXPERIENCE CRUD ==============

@app.route('/api/hr/employees/<employee_id>/experience', methods=['GET'])
@jwt_required()
def get_employee_experience(employee_id):
    """Get experience records for an employee from eHR EExperience"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'experience': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'experience': []}), 200

        cursor.execute("""
            SELECT nExperience_id, nEmp_id, cCompany, cYearFrom, cYearTo,
                   nExpYears, cDesignation, nLastSalary
            FROM EExperience
            WHERE nEmp_id = ? AND Live = 1
            ORDER BY nExperience_id
        """, (emp[0],))
        rows = cursor.fetchall()
        conn.close()

        experience = []
        for r in rows:
            experience.append({
                'id': r['nExperience_id'],
                'company': r['cCompany'] or '',
                'year_from': (r['cYearFrom'] or '').strip() if r['cYearFrom'] else '',
                'year_to': (r['cYearTo'] or '').strip() if r['cYearTo'] else '',
                'exp_years': float(r['nExpYears'] or 0),
                'designation': r['cDesignation'] or '',
                'last_salary': float(r['nLastSalary'] or 0)
            })
        return jsonify({'experience': experience}), 200
    except Exception as e:
        logger.error(f"Get employee experience error: {e}")
        return jsonify({'experience': []}), 200


@app.route('/api/hr/employees/<employee_id>/experience', methods=['POST'])
@jwt_required()
def save_employee_experience(employee_id):
    """Save experience records to eHR EExperience"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        records = data.get('experience', [])

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Soft-delete old records
        cursor.execute("UPDATE EExperience SET Live=0 WHERE nEmp_id = ?", (nEmpNo,))

        saved = 0
        for rec in records:
            cursor.execute("""
                INSERT INTO EExperience (nEmp_id, cCompany, cYearFrom, cYearTo,
                    nExpYears, cDesignation, nLastSalary, Live, D, U)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, GETDATE(), 0)
            """, (
                nEmpNo,
                rec.get('company', ''),
                rec.get('year_from', ''),
                rec.get('year_to', ''),
                float(rec.get('exp_years', 0)),
                rec.get('designation', ''),
                float(rec.get('last_salary', 0))
            ))
            saved += 1

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'{saved} experience records saved'}), 200
    except Exception as e:
        logger.error(f"Save employee experience error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== LANGUAGES CRUD ==============

@app.route('/api/hr/employees/<employee_id>/languages', methods=['GET'])
@jwt_required()
def get_employee_languages(employee_id):
    """Get language records for an employee from eHR EmpLanguages"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'languages': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'languages': []}), 200

        cursor.execute("""
            SELECT el.nEmpLang_id, el.nemp_id, el.nLang_id,
                   el.nread, el.nwrite, el.nspeak,
                   l.vLanguage
            FROM EmpLanguages el
            LEFT JOIN Languages l ON l.nLang_id = el.nLang_id
            WHERE el.nemp_id = ? AND el.Live = 1
            ORDER BY el.nEmpLang_id
        """, (emp[0],))
        rows = cursor.fetchall()
        conn.close()

        languages = []
        for r in rows:
            languages.append({
                'id': r['nEmpLang_id'],
                'language_id': r['nLang_id'],
                'language_name': r['vLanguage'] or '',
                'read': bool(r['nread']),
                'write': bool(r['nwrite']),
                'speak': bool(r['nspeak'])
            })
        return jsonify({'languages': languages}), 200
    except Exception as e:
        logger.error(f"Get employee languages error: {e}")
        return jsonify({'languages': []}), 200


@app.route('/api/hr/employees/<employee_id>/languages', methods=['POST'])
@jwt_required()
def save_employee_languages(employee_id):
    """Save language records to eHR EmpLanguages"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        records = data.get('languages', [])

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Soft-delete old records
        cursor.execute("UPDATE EmpLanguages SET Live=0 WHERE nemp_id = ?", (nEmpNo,))

        saved = 0
        for rec in records:
            cursor.execute("""
                INSERT INTO EmpLanguages (nemp_id, nLang_id, nread, nwrite, nspeak, Live)
                VALUES (?, ?, ?, ?, ?, 1)
            """, (
                nEmpNo,
                rec.get('language_id') or None,
                1 if rec.get('read') else 0,
                1 if rec.get('write') else 0,
                1 if rec.get('speak') else 0
            ))
            saved += 1

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'{saved} language records saved'}), 200
    except Exception as e:
        logger.error(f"Save employee languages error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== LOOKUP ENDPOINTS ==============

@app.route('/api/hr/lookup/languages', methods=['GET'])
@jwt_required()
def get_languages_lookup():
    """Get all languages from Languages master table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'languages': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nLang_id, vLanguage FROM Languages ORDER BY vLanguage")
        rows = cursor.fetchall()
        conn.close()

        languages = [{'id': r['nLang_id'], 'name': r['vLanguage'] or ''} for r in rows]
        return jsonify({'languages': languages}), 200
    except Exception as e:
        logger.error(f"Get languages lookup error: {e}")
        return jsonify({'languages': []}), 200


@app.route('/api/hr/lookup/shifts', methods=['GET'])
@jwt_required()
def get_hr_shifts_lookup():
    """Get all active shifts from Shift table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'shifts': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nShift_id, vShift FROM Shift WHERE Live = 1 ORDER BY vShift")
        rows = cursor.fetchall()
        conn.close()

        shifts = [{'id': r['nShift_id'], 'name': r['vShift'] or ''} for r in rows]
        return jsonify({'shifts': shifts}), 200
    except Exception as e:
        logger.error(f"Get shifts lookup error: {e}")
        return jsonify({'shifts': []}), 200


@app.route('/api/hr/lookup/working-branches', methods=['GET'])
@jwt_required()
def get_working_branches_lookup():
    """Get all working branches from WorkingBranch table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'working_branches': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nWrkBranch_id, vWBranch FROM WorkingBranch ORDER BY vWBranch")
        rows = cursor.fetchall()
        conn.close()

        branches = [{'id': r['nWrkBranch_id'], 'name': r['vWBranch'] or ''} for r in rows]
        return jsonify({'working_branches': branches}), 200
    except Exception as e:
        logger.error(f"Get working branches lookup error: {e}")
        return jsonify({'working_branches': []}), 200


@app.route('/api/hr/lookup/hostels', methods=['GET'])
@jwt_required()
def get_hostels_lookup():
    """Get all hostels from Hostel table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'hostels': []}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nHostel_id, vHostel FROM Hostel WHERE Live = 1 ORDER BY vHostel")
        rows = cursor.fetchall()
        conn.close()

        hostels = [{'id': r['nHostel_id'], 'name': r['vHostel'] or ''} for r in rows]
        return jsonify({'hostels': hostels}), 200
    except Exception as e:
        logger.error(f"Get hostels lookup error: {e}")
        return jsonify({'hostels': []}), 200


# ============== RESIGN DATA ==============

@app.route('/api/hr/employees/<employee_id>/resign', methods=['GET'])
@jwt_required()
def get_employee_resign(employee_id):
    """Get resign information for an employee from eHR Employee table"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'resign': {}}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'resign': {}}), 200

        cursor.execute("""
            SELECT nResigFNo, DOLI, nNoticeDys, RDOL, DOLA, LRemark,
                   nFFEli, nIDDebit, nUniformDebit, nOthDebit, nRefund,
                   nLock, nConfirm
            FROM Employee
            WHERE nEmp_id = ?
        """, (emp[0],))
        r = cursor.fetchone()
        conn.close()

        if not r:
            return jsonify({'resign': {}}), 200

        resign = {
            'form_no': r['nResigFNo'] or '',
            'date_of_inform': str(r['DOLI']).split(' ')[0] if r['DOLI'] else '',
            'notice_days': r['nNoticeDys'] or 0,
            'date_of_left_indicate': str(r['RDOL']).split(' ')[0] if r['RDOL'] else '',
            'date_of_leaving': str(r['DOLA']).split(' ')[0] if r['DOLA'] else '',
            'remark': r['LRemark'] or '',
            'ff_settlement': bool(r['nFFEli']) if r['nFFEli'] is not None else False,
            'id_card_returned': bool(r['nIDDebit']) if r['nIDDebit'] is not None else False,
            'uniform_returned': bool(r['nUniformDebit']) if r['nUniformDebit'] is not None else False,
            'other_debit': float(r['nOthDebit'] or 0),
            'refund': float(r['nRefund'] or 0),
            'lock_status': bool(r['nLock']) if r['nLock'] is not None else False,
            'confirm_status': bool(r['nConfirm']) if r['nConfirm'] is not None else False
        }
        return jsonify({'resign': resign}), 200
    except Exception as e:
        logger.error(f"Get employee resign error: {e}")
        return jsonify({'resign': {}}), 200


@app.route('/api/hr/employees/<employee_id>/resign', methods=['PUT'])
@jwt_required()
def update_employee_resign(employee_id):
    """Update resign information for an employee in eHR Employee table"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Map JSON fields to DB columns
        field_map = {
            'form_no': 'nResigFNo',
            'date_of_inform': 'DOLI',
            'notice_days': 'nNoticeDys',
            'date_of_left_indicate': 'RDOL',
            'date_of_leaving': 'DOLA',
            'remark': 'LRemark',
            'ff_settlement': 'nFFEli',
            'id_card_returned': 'nIDDebit',
            'uniform_returned': 'nUniformDebit',
            'other_debit': 'nOthDebit',
            'refund': 'nRefund',
            'lock_status': 'nLock',
            'confirm_status': 'nConfirm'
        }

        set_clauses = []
        params = []
        for json_key, db_col in field_map.items():
            if json_key in data:
                val = data[json_key]
                # Convert booleans to int
                if isinstance(val, bool):
                    val = 1 if val else 0
                # Handle empty date strings
                if db_col in ('DOLI', 'RDOL', 'DOLA') and val == '':
                    val = None
                set_clauses.append(f"{db_col} = ?")
                params.append(val)

        if not set_clauses:
            return jsonify({'error': 'No fields to update'}), 400

        params.append(nEmpNo)
        sql = f"UPDATE Employee SET {', '.join(set_clauses)} WHERE nEmp_id = ?"
        cursor.execute(sql, params)
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'message': 'Resign information updated'}), 200
    except Exception as e:
        logger.error(f"Update employee resign error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== AMENITIES ==============

@app.route('/api/hr/employees/<employee_id>/amenities', methods=['GET'])
@jwt_required()
def get_employee_amenities(employee_id):
    """Get amenity records for an employee from eHR EmpAmenities"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'amenities': {}}), 200
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'amenities': {}}), 200

        cursor.execute("""
            SELECT * FROM EmpAmenities WHERE nEmp_id = ?
        """, (emp[0],))
        r = cursor.fetchone()
        conn.close()

        if not r:
            return jsonify({'amenities': {}}), 200

        amenities = {
            'hostel_id': r['nHostel_id'] if 'nHostel_id' in r.keys() else None,
            'room_id': r['nRoom_id'] if 'nRoom_id' in r.keys() else None,
            'bus_id': r['nBus_id'] if 'nBus_id' in r.keys() else None,
            'canteen': bool(r['nCanteen']) if 'nCanteen' in r.keys() and r['nCanteen'] is not None else False,
            'breakfast': bool(r['nBreakfast']) if 'nBreakfast' in r.keys() and r['nBreakfast'] is not None else False,
            'lunch': bool(r['nLunch']) if 'nLunch' in r.keys() and r['nLunch'] is not None else False,
            'dinner': bool(r['nDinner']) if 'nDinner' in r.keys() and r['nDinner'] is not None else False,
            'hostel': bool(r['nHostel']) if 'nHostel' in r.keys() and r['nHostel'] is not None else False,
            'transport': bool(r['nTransport']) if 'nTransport' in r.keys() and r['nTransport'] is not None else False,
            'bus_fare': float(r['nBusFare']) if 'nBusFare' in r.keys() and r['nBusFare'] is not None else 0
        }
        return jsonify({'amenities': amenities}), 200
    except Exception as e:
        logger.error(f"Get employee amenities error: {e}")
        return jsonify({'amenities': {}}), 200


@app.route('/api/hr/employees/<employee_id>/amenities', methods=['POST'])
@jwt_required()
def save_employee_amenities(employee_id):
    """Upsert amenity records for an employee in eHR EmpAmenities"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        if jwt_claims.get('role', '') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(employee_id),))
        emp = cursor.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found in eHR'}), 404
        nEmpNo = emp[0]

        # Check if record exists
        cursor.execute("SELECT COUNT(*) as cnt FROM EmpAmenities WHERE nEmp_id = ?", (nEmpNo,))
        exists = cursor.fetchone()['cnt'] > 0

        hostel_id = data.get('hostel_id') or None
        room_id = data.get('room_id') or None
        bus_id = data.get('bus_id') or None
        canteen = 1 if data.get('canteen') else 0
        breakfast = 1 if data.get('breakfast') else 0
        lunch = 1 if data.get('lunch') else 0
        dinner = 1 if data.get('dinner') else 0
        hostel = 1 if data.get('hostel') else 0
        transport = 1 if data.get('transport') else 0
        bus_fare = float(data.get('bus_fare', 0))

        if exists:
            cursor.execute("""
                UPDATE EmpAmenities SET
                    nHostel_id=?, nRoom_id=?, nBus_id=?,
                    nCanteen=?, nBreakfast=?, nLunch=?, nDinner=?,
                    nHostel=?, nTransport=?, nBusFare=?
                WHERE nEmp_id=?
            """, (hostel_id, room_id, bus_id, canteen, breakfast, lunch, dinner,
                  hostel, transport, bus_fare, nEmpNo))
        else:
            cursor.execute("""
                INSERT INTO EmpAmenities (nEmp_id, nHostel_id, nRoom_id, nBus_id,
                    nCanteen, nBreakfast, nLunch, nDinner, nHostel, nTransport, nBusFare)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (nEmpNo, hostel_id, room_id, bus_id, canteen, breakfast, lunch,
                  dinner, hostel, transport, bus_fare))

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Amenities saved'}), 200
    except Exception as e:
        logger.error(f"Save employee amenities error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== PAYROLL MANAGEMENT APIs ==============


@app.route('/api/hr/payroll/salary-config', methods=['GET'])
@jwt_required()
def get_salary_configs():
    """Get salary configurations for all employees from eHR database"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Connect to eHR database
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee salary info from the latest ESalary record
        cursor.execute("""
            SELECT DISTINCT
                e.nEmp_id,
                e.nEmpNo as employee_id,
                e.vName as full_name,
                e.vDepartment as department,
                e.vDesignation as position,
                e.vCategory as category,
                s.nDaySal as day_salary,
                s.nGrossPay as gross_salary,
                s.nMonth_id as last_month,
                s.nYear as last_year
            FROM Eview e
            LEFT JOIN (
                SELECT nEmp_id, nDaySal, nGrossPay, nMonth_id, nYear,
                    ROW_NUMBER() OVER (PARTITION BY nEmp_id ORDER BY nYear DESC, nMonth_id DESC) as rn
                FROM ESalary
                WHERE nNetPay > 0
            ) s ON e.nEmp_id = s.nEmp_id AND s.rn = 1
            WHERE e.Live = 1 AND (ISNULL(e.DOLI, '1900-01-01') <= '1901-01-01' OR e.RDOL >= CAST(GETDATE() AS DATE))
            ORDER BY e.vDepartment, e.vName
        """)
        employees = cursor.fetchall()
        cursor.execute(MONTHLY_SALARY_SQL)
        on_file = {str(r['emp']).strip(): float(r['gross'] or 0) for r in cursor.fetchall()}
        
        conn.close()
        
        # Format response for frontend
        salary_configs = []
        for emp in employees:
            basic_salary = on_file.get(str(emp['employee_id']).strip(), 0)
            salary_configs.append({
                'employee_id': str(emp['employee_id']),
                'full_name': emp['full_name'],
                'department': emp['department'],
                'position': emp['position'],
                'employee_category': emp['category'],
                'basic_salary': round(basic_salary, 2)
            })
        
        return jsonify({
            'employees': salary_configs
        }), 200
        
    except Exception as e:
        logger.error(f"Get salary configs error: {e}")
        return jsonify({'error': f'Failed to fetch salary configurations: {str(e)}'}), 500


@app.route('/api/hr/payroll/salary-config/<employee_id>', methods=['PUT'])
@jwt_required()
def update_salary_config(employee_id):
    """HR sets the monthly gross salary; the breakup follows the client's Excel formula"""
    if get_jwt().get('role', '') not in ('HR', 'Admin', 'MD'):
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        gross = float((request.get_json(silent=True) or {}).get('basic_salary') or 0)
    except (TypeError, ValueError):
        gross = 0
    if not 0 < gross <= 10000000:
        return jsonify({'error': 'Please enter the monthly gross salary'}), 400
    conn = get_ehr_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        c = compute_salary_from_gross(gross)
        cur = conn.cursor()
        cur.execute("""UPDATE ec SET nGross = ?, nSalary = ?, nNetPay = ?, nPF = ?, nESI = ?, nEPF = ?, nEESI = ?, CTC = ?, nBonus = ?, SALHR = ?
                       OUTPUT INSERTED.nEmp_id AS id FROM EmployeeCompany ec JOIN Employee e ON e.nEmp_id = ec.nEmp_id
                       WHERE e.vEmpNo = ? AND ec.RLive = 1""",
                    (gross, gross, c['net_salary'], c['pf_deduction'], c['esi_deduction'], c['pf_contribution'], c['esi_contribution'],
                     c['ctc'], c['bonus'], c['ot_per_hour'], str(employee_id)))
        if not cur.fetchall():
            return jsonify({'error': 'Employee not found'}), 404
        cur.execute("UPDATE users SET gross_salary = ?, salary = ?, ctc = ?, salary_per_hour = ?, pf_contribution = ?, esi_contribution = ?, net_pay = ?, updated_at = GETDATE() WHERE employee_id = ?",
                    (gross, c['per_day'], c['ctc'], c['ot_per_hour'], c['pf_contribution'], c['esi_contribution'], c['net_salary'], str(employee_id)))
        conn.commit()
        audit_log('SALARY_UPDATED', get_jwt_identity(), {'employee_id': employee_id})
        return jsonify({'message': 'Monthly salary saved. It is used the next time payroll is calculated.'}), 200
    except Exception as e:
        conn.rollback()
        logger.error(f"Update salary config error: {e}")
        return jsonify({'error': 'Failed to save the salary'}), 500
    finally:
        conn.close()


def _payroll_month(text):
    try:
        d = datetime.strptime(str(text or ''), '%Y-%m')
        return (d.year, d.month) if 2000 < d.year < 2100 else None
    except ValueError:
        return None


def _payroll_run(cur, year, month):
    """Who made this month's payroll: the old software, this HRMS, or nobody yet"""
    cur.execute("SELECT COUNT(*) AS n FROM ESalary WHERE nYear = ? AND nMonth_id = ? AND nDateLog_id < ?", (year, month, payroll_engine.RUN_BASE))
    if cur.fetchone()['n']:
        return {'source': 'old', 'status': 'Final'}
    cur.execute("SELECT status, processed_by, processed_at, finalized_by, finalized_at FROM payroll_runs WHERE month = ?", (f'{year}-{month:02d}',))
    row = cur.fetchone()
    if not row:
        return {'source': 'none', 'status': 'Not calculated'}
    return {'source': 'hrms', 'status': row['status'], 'processed_by': row['processed_by'], 'processed_at': str(row['processed_at'] or '')[:16],
            'finalized_by': row['finalized_by'], 'finalized_at': str(row['finalized_at'] or '')[:16]}


@app.route('/api/hr/payroll/calculate', methods=['POST'])
@jwt_required()
def calculate_payroll():
    """Calculate one month from attendance, leave, overtime and salary, and save it"""
    if get_jwt().get('role', '') not in ('HR', 'Admin', 'MD'):
        return jsonify({'error': 'Unauthorized'}), 403
    body, user = request.get_json(silent=True) or {}, get_jwt_identity()
    ym = _payroll_month(body.get('month'))
    if not ym:
        return jsonify({'error': 'Month is required (YYYY-MM format)'}), 400
    today = datetime.now().date()
    if ym > (today.year, today.month):
        return jsonify({'error': 'This month has not started yet'}), 400
    only = str(body.get('employee_id') or '').strip() or None
    conn = get_ehr_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cur = conn.cursor()
        run = _payroll_run(cur, *ym)
        if run['source'] == 'old':
            return jsonify({'error': 'This month was processed in the old software. It is kept as it is.'}), 409
        if run['status'] == 'Final':
            return jsonify({'error': 'This month is final. Reopen it before you calculate again.'}), 409
        key = f'{ym[0]}-{ym[1]:02d}'
        import calendar as _cal
        live = get_live_attendance_days(key + '-01', f'{key}-{_cal.monthrange(*ym)[1]:02d}', only)
        done, warnings, first, last = payroll_engine.load_month(cur, ym[0], ym[1], live, MONTHLY_SALARY_SQL, today, only)
        payroll_engine.save_month(cur, ym[0], ym[1], first, last, done, only)
        cur.execute("""MERGE payroll_runs AS t USING (SELECT ? AS month) AS s ON t.month = s.month
                       WHEN MATCHED THEN UPDATE SET status = 'Draft', processed_by = ?, processed_at = GETDATE()
                       WHEN NOT MATCHED THEN INSERT (month, status, processed_by, processed_at) VALUES (?, 'Draft', ?, GETDATE());""", (key, user, key, user))
        conn.commit()
        audit_log('PAYROLL_CALCULATED', user, {'month': key, 'employees_processed': len(done)})
        note = '' if today > last else ' The month is not over, so days after today are not counted yet.'
        return jsonify({'message': f'Payroll calculated for {len(done)} employees.{note}', 'month': key, 'employees': len(done),
                        'net_total': sum(p['pay']['nNetPay'] for p in done), 'warnings': warnings}), 200
    except Exception as e:
        conn.rollback()
        logger.error(f"Calculate payroll error: {e}")
        return jsonify({'error': 'Failed to calculate payroll. Nothing was changed.'}), 500
    finally:
        conn.close()


@app.route('/api/hr/payroll/status', methods=['PUT'])
@jwt_required()
def set_payroll_status():
    """Mark a calculated month as final, or reopen it"""
    if get_jwt().get('role', '') not in ('HR', 'Admin', 'MD'):
        return jsonify({'error': 'Unauthorized'}), 403
    body, user = request.get_json(silent=True) or {}, get_jwt_identity()
    ym, status = _payroll_month(body.get('month')), body.get('status')
    if not ym or status not in ('Draft', 'Final'):
        return jsonify({'error': 'Month and status (Draft or Final) are required'}), 400
    if status == 'Final' and ym >= (datetime.now().year, datetime.now().month):
        return jsonify({'error': 'The month is not over yet'}), 400
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cur = conn.cursor()
        if _payroll_run(cur, *ym)['source'] != 'hrms':
            return jsonify({'error': 'Only a month calculated here can be changed'}), 409
        key = f'{ym[0]}-{ym[1]:02d}'
        cur.execute("UPDATE payroll_runs SET status = ?, finalized_by = ?, finalized_at = CASE WHEN ? = 'Final' THEN GETDATE() END WHERE month = ?",
                    (status, user if status == 'Final' else None, status, key))
        audit_log('PAYROLL_' + status.upper(), user, {'month': key})
        return jsonify({'message': f'Payroll for {key} is now ' + ('final.' if status == 'Final' else 'open again.')}), 200
    except Exception as e:
        logger.error(f"Payroll status error: {e}")
        return jsonify({'error': 'Failed to update the payroll status'}), 500
    finally:
        conn.close()


@app.route('/api/hr/payroll', methods=['GET'])
@jwt_required()
def get_payroll_list():
    """Get payroll list for a specific month from eHR database (ESalary table) with optional filtering"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        month = request.args.get('month')  # Format: YYYY-MM
        search = request.args.get('search', '').strip()  # Filter by employee ID or name
        
        if not month:
            # Default to current month
            month = datetime.now().strftime('%Y-%m')
        
        # Parse month to get year and month number
        try:
            year, month_num = map(int, month.split('-'))
        except:
            month_num = datetime.now().month
            year = datetime.now().year
        
        # Connect to eHR database for salary data
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Build query with optional search filter
        base_query = """
            SELECT 
                s.nSalary_id as id,
                s.nEmp_id as emp_id,
                e.nEmpNo as employee_id,
                e.vName as full_name,
                e.vDepartment as department,
                e.vDesignation as position,
                e.vCategory as category,
                s.nMonth_id as month_num,
                s.nYear as year,
                s.nFixedSal as basic_salary,
                s.nDaySal as day_salary,
                s.nGrossPay as gross_salary,
                s.nAllowance as allowances,
                s.nOTPay as overtime_pay,
                s.nPF as pf_deduction,
                s.nESI as esi_deduction,
                s.nProTax as professional_tax,
                s.nTotDedtn as total_deductions,
                s.nNetPay as net_pay,
                ISNULL(m.nX + ISNULL(m.nHH, 0) + ISNULL(m.nEL, 0), s.nPrDys) as present_days,
                s.nLOPDays as lop_days,
                s.nOTHours as ot_hours,
                s.nTDays as total_days
            FROM ESalary s
            LEFT JOIN Eview e ON s.nEmp_id = e.nEmp_id
            LEFT JOIN EMonthDays m ON m.nEmp_id = s.nEmp_id AND m.nDateLog_id = s.nDateLog_id
            WHERE s.nMonth_id = ? AND s.nYear = ? AND s.nNetPay > 0
        """
        
        params = [month_num, year]
        
        # Add search filter if provided
        if search:
            base_query += " AND (CAST(e.nEmpNo AS VARCHAR) LIKE ? OR e.vName LIKE ?)"
            search_param = f'%{search}%'
            params.extend([search_param, search_param])
        
        base_query += " ORDER BY e.vDepartment, e.vName"
        
        cursor.execute(base_query, params)
        payroll_raw = cursor.fetchall()
        
        # Format payroll data for frontend with all fields
        payroll = []
        for row in payroll_raw:
            day_salary = float(row['day_salary'] or 0)
            monthly_basic = float(row['basic_salary'] or 0)
            payroll.append({
                'id': row['id'],
                'employee_id': str(row['employee_id']),
                'full_name': row['full_name'],
                'department': row['department'],
                'position': row['position'],
                'category': row['category'],
                'month': month,
                'day_salary': round(day_salary, 2),
                'basic_salary': round(monthly_basic, 2),
                'gross_salary': float(row['gross_salary'] or 0),
                'allowances': float(row['allowances'] or 0),
                'overtime_pay': float(row['overtime_pay'] or 0),
                'pf_deduction': float(row['pf_deduction'] or 0),
                'esi_deduction': float(row['esi_deduction'] or 0),
                'professional_tax': float(row['professional_tax'] or 0),
                'deductions': float(row['gross_salary'] or 0) - float(row['net_pay'] or 0) if not row['total_deductions'] else float(row['total_deductions']),
                'net_pay': float(row['net_pay'] or 0),
                'present_days': float(row['present_days'] or 0),
                'lop_days': float(row['lop_days'] or 0),
                'ot_hours': float(row['ot_hours'] or 0),
                'total_days': float(row['total_days'] or 26),
                'status': 'Approved'
            })
        
        # Calculate summary (for filtered results)
        summary_query = """
            SELECT 
                COUNT(*) as total_employees,
                SUM(s.nFixedSal) as total_basic,
                SUM(s.nAllowance) as total_allowances,
                SUM(s.nOTPay) as total_overtime,
                SUM(s.nTotDedtn) as total_deductions,
                SUM(s.nNetPay) as total_net_pay
            FROM ESalary s
            LEFT JOIN Eview e ON s.nEmp_id = e.nEmp_id
            WHERE s.nMonth_id = ? AND s.nYear = ? AND s.nNetPay > 0
        """
        
        summary_params = [month_num, year]
        
        if search:
            summary_query += " AND (CAST(e.nEmpNo AS VARCHAR) LIKE ? OR e.vName LIKE ?)"
            summary_params.extend([search_param, search_param])
        
        cursor.execute(summary_query, summary_params)
        summary = cursor.fetchone()
        run = _payroll_run(cursor, year, month_num)
        
        conn.close()
        
        return jsonify({
            'month': month,
            'search': search,
            'run': run,
            'payroll': payroll,
            'summary': {
                'total_employees': summary['total_employees'] or 0,
                'total_basic': round(summary['total_basic'] or 0, 2),
                'total_allowances': round(summary['total_allowances'] or 0, 2),
                'total_overtime': round(summary['total_overtime'] or 0, 2),
                'total_deductions': round(summary['total_deductions'] or 0, 2),
                'total_net_pay': round(summary['total_net_pay'] or 0, 2)
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Get payroll list error: {e}")
        return jsonify({'error': f'Failed to fetch payroll: {str(e)}'}), 500


@app.route('/api/hr/payroll/payslip/<employee_id>', methods=['GET'])
@jwt_required()
def get_payslip(employee_id):
    """Get payslip for an employee for a specific month from eHR database"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        # Employees can only view their own payslip
        if user_role == 'Employee' and username != employee_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        month = request.args.get('month')
        if not month:
            month = datetime.now().strftime('%Y-%m')
        
        # Parse month to get year and month number
        try:
            year, month_num = map(int, month.split('-'))
        except:
            month_num = datetime.now().month
            year = datetime.now().year
        
        # Connect to eHR database for salary data
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'eHR Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee details and salary from eHR database
        # employee_id is the nEmpNo from eHR
        cursor.execute("""
            SELECT 
                e.nEmp_id, e.nEmpNo, e.vName, e.vDepartment, e.vDesignation, 
                e.vCategory, e.DOJ, e.vCode
            FROM Eview e 
            WHERE e.nEmpNo = ? AND e.Live = 1
        """, (employee_id,))
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        # Get payroll data from ESalary
        cursor.execute("""
            SELECT 
                s.nSalary_id, s.nEmp_id, s.nMonth_id, s.nYear,
                s.nGrossPay, s.nPFGrossPay, s.nESIGrossPay,
                s.nAllowance, s.nOTPay, s.nDaySal,
                s.nPF, s.nESI, s.nProTax, s.nDeduction, s.nNetPay,
                s.nPrDys, s.nLOPDays, s.nOTHours, s.nTDays, s.nEarned, s.nFixedSal, s.nTotDedtn, s.nTDS, s.nMess, s.nMastery,
                s.nSalAdv, s.nDress, m.nX, m.nHH, m.nEL, m.nSalDays
            FROM ESalary s LEFT JOIN EMonthDays m ON m.nEmp_id = s.nEmp_id AND m.nDateLog_id = s.nDateLog_id
            WHERE s.nEmp_id = ? AND s.nMonth_id = ? AND s.nYear = ?
        """, (employee['nEmp_id'], month_num, year))
        payroll = cursor.fetchone()
        
        if not payroll:
            conn.close()
            return jsonify({'error': 'Payroll not found for this month.'}), 404
        
        conn.close()
        
        val = lambda c: float(payroll[c] or 0)
        earned = val('nEarned') or val('nGrossPay') - val('nOTPay') - val('nAllowance')
        # Same split as the salary reports: 50 / 25 / 15 / 10 %, the last part takes the rounding
        basic, hra, other = (payroll_engine.r0(earned * x) for x in (0.50, 0.25, 0.15))
        earnings = [('Basic & DA', basic), ('HRA', hra), ('Other Allowance', other), ('Washing Allowance', earned - basic - hra - other),
                    ('Overtime', val('nOTPay')), ('Additional Allowance', val('nAllowance'))]
        deductions = [('Provident Fund', val('nPF')), ('ESI', val('nESI')), ('Professional Tax', val('nProTax')), ('Income Tax (TDS)', val('nTDS')),
                      ('Canteen', val('nMess')), ('Room Rent', val('nMastery')), ('Salary Advance', val('nSalAdv')), ('Uniform', val('nDress'))]
        total_deductions = val('nTotDedtn')
        deductions.append(('Other Deductions', total_deductions - sum(a for _, a in deductions)))
        lines = lambda rows, keep: [{'label': n, 'amount': round(a, 2)} for n, a in rows if n in keep or abs(a) >= 0.5]
        payslip = {
            'company_name': 'VES Engineering Services',
            'month': month,
            'generated_on': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'monthly_salary': val('nFixedSal'),
            'employee': {
                'employee_id': str(employee['nEmpNo']),
                'name': employee['vName'],
                'department': employee['vDepartment'],
                'designation': employee['vDesignation'],
                'category': employee['vCategory'],
                'date_of_joining': str(employee['DOJ'])[:10] if employee['DOJ'] else None
            },
            'attendance': {
                'working_days': val('nSalDays') or val('nTDays') or 26,
                'days_worked': round(val('nX') if payroll['nX'] is not None else val('nPrDys'), 1),
                'holidays': round(val('nHH'), 1),
                'leave_days': round(val('nEL'), 1),
                'lop_days': round(val('nLOPDays'), 1),
                'ot_hours': round(val('nOTHours'), 1)
            },
            'earnings': {'lines': lines(earnings, ('Basic & DA', 'HRA')), 'overtime_pay': val('nOTPay'), 'total_earnings': round(val('nGrossPay'), 2)},
            'deductions': {'lines': lines(deductions, ('Provident Fund', 'ESI', 'Professional Tax')), 'total_deductions': round(total_deductions, 2)},
            'net_pay': round(val('nNetPay'), 2)
        }
        
        return jsonify(payslip), 200
        
    except Exception as e:
        logger.error(f"Get payslip error: {e}")
        return jsonify({'error': f'Failed to generate payslip: {str(e)}'}), 500


@app.route('/api/employee/payslip', methods=['GET'])
@jwt_required()
def get_my_payslip():
    """Get own payslip (for employees)"""
    try:
        username = get_jwt_identity()
        month = request.args.get('month')
        
        if not month:
            month = datetime.now().strftime('%Y-%m')
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee details
        cursor.execute("""
            SELECT u.employee_id, u.full_name, u.email, u.department, u.position, 
                   u.employee_category, u.hire_date, u.salary
            FROM users u WHERE u.username = ? OR u.employee_id = ?
        """, (username, username))
        employee = cursor.fetchone()
        
        if not employee:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        # Get payroll data
        cursor.execute("""
            SELECT * FROM payroll WHERE employee_id = ? AND month = ?
        """, (employee['employee_id'], month))
        payroll = cursor.fetchone()
        
        if not payroll:
            conn.close()
            return jsonify({'error': 'Payslip not available for this month'}), 404
        
        # Get company name
        cursor.execute("SELECT setting_value FROM system_settings WHERE setting_key = 'company_name'")
        company_row = cursor.fetchone()
        company_name = company_row['setting_value'] if company_row else 'VES Engineering Services'
        
        basic_salary = payroll['basic_salary']
        hra = basic_salary * 0.1
        conveyance = 1600
        medical = 1250
        pf = excel_round(min(excel_round(float(basic_salary or 0) * 0.50), PF_WAGE_CEILING) * 0.12)  # client's PF model
        professional_tax = 200 if basic_salary > 10000 else 0
        
        conn.close()
        
        payslip = {
            'company_name': company_name,
            'month': month,
            'employee': {
                'employee_id': employee['employee_id'],
                'name': employee['full_name'],
                'department': employee['department'],
                'designation': employee['position']
            },
            'attendance': {
                'days_worked': payroll['worked_days'],
                'leave_days': payroll['leave_days']
            },
            'earnings': {
                'basic_salary': round(basic_salary, 2),
                'hra': round(hra, 2),
                'conveyance_allowance': conveyance,
                'medical_allowance': medical,
                'overtime_pay': round(payroll['overtime_pay'], 2),
                'total_earnings': round(basic_salary + hra + conveyance + medical + payroll['overtime_pay'], 2)
            },
            'deductions': {
                'provident_fund': round(pf, 2),
                'professional_tax': professional_tax,
                'other_deductions': round(max(0, payroll['deductions'] - pf - professional_tax), 2),
                'total_deductions': round(payroll['deductions'], 2)
            },
            'net_pay': round(payroll['net_pay'], 2)
        }
        
        return jsonify(payslip), 200
        
    except Exception as e:
        logger.error(f"Get my payslip error: {e}")
        return jsonify({'error': 'Failed to fetch payslip'}), 500


@app.route('/api/employee/payslip-history', methods=['GET'])
@jwt_required()
def get_payslip_history():
    """Get payslip history for employee"""
    try:
        username = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT u.employee_id FROM users u WHERE u.username = ? OR u.employee_id = ?
        """, (username, username))
        emp = cursor.fetchone()
        
        if not emp:
            conn.close()
            return jsonify({'error': 'Employee not found'}), 404
        
        cursor.execute("""
            SELECT TOP 12 month, basic_salary, net_pay, processed_at
            FROM payroll 
            WHERE employee_id = ?
            ORDER BY month DESC
        """, (emp['employee_id'],))
        history = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'history': [dict(h) for h in history]
        }), 200
        
    except Exception as e:
        logger.error(f"Get payslip history error: {e}")
        return jsonify({'error': 'Failed to fetch history'}), 500


# Employee Category and Meal Token Routes
@app.route('/api/employee/category', methods=['GET'])
@jwt_required()
def get_employee_category():
    """Get employee category, shift, and leave balance"""
    try:
        username = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("""
            SELECT employee_id, employee_category, shift, leave_balance 
            FROM users 
            WHERE username = ? AND is_active = 1
        """, (username,))
        user = cursor.fetchone()
        conn.close()
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        return jsonify({
            'employee_id': user['employee_id'],
            'employee_category': user['employee_category'],
            'shift': user['shift'],
            'leave_balance': user['leave_balance']
        }), 200
        
    except Exception as e:
        logger.error(f"Employee category fetch error: {e}")
        return jsonify({'error': 'Failed to fetch employee category'}), 500

@app.route('/api/hr/meal-report', methods=['GET'])
@jwt_required()
def get_hr_meal_report():
    """Get meal report for HR dashboard - all employees"""
    try:
        username = get_jwt_identity()
        date = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Check if user is HR
        cursor.execute("SELECT role FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        if not user or user['role'] not in ['HR', 'Admin', 'MD']:
            conn.close()
            return jsonify({'error': 'Unauthorized access'}), 403
        
        # Get meal token summary by shift/meal type
        cursor.execute("""
            SELECT 
                mt.meal_type,
                mt.shift,
                mt.status,
                COUNT(*) as count
            FROM meal_tokens mt
            WHERE mt.token_date = ?
            GROUP BY mt.meal_type, mt.shift, mt.status
        """, (date,))
        summary = cursor.fetchall()
        
        # Get category-wise breakdown
        cursor.execute("""
            SELECT 
                u.employee_category,
                COUNT(mt.id) as tokens_issued,
                SUM(CASE WHEN mt.status = 'Used' THEN 1 ELSE 0 END) as tokens_used
            FROM users u
            LEFT JOIN meal_tokens mt ON u.employee_id = mt.employee_id AND mt.token_date = ?
            WHERE u.employee_category IN ('W001', 'M001')
            GROUP BY u.employee_category
        """, (date,))
        category_breakdown = cursor.fetchall()
        
        # Get detailed token list
        cursor.execute("""
            SELECT 
                mt.id,
                mt.employee_id,
                u.full_name AS name,
                u.employee_category,
                mt.shift,
                mt.meal_type,
                mt.status,
                mt.generated_at,
                mt.redeemed_at AS used_at
            FROM meal_tokens mt
            JOIN users u ON mt.employee_id = u.employee_id
            WHERE mt.token_date = ?
            ORDER BY mt.generated_at DESC
        """, (date,))
        tokens = cursor.fetchall()
        
        # Calculate shift-wise counts
        breakfast_count = sum(1 for s in summary if s['meal_type'] == 'Breakfast' and s['status'] in ('Issued', 'Used'))
        lunch_count = sum(1 for s in summary if s['meal_type'] == 'Lunch' and s['status'] in ('Issued', 'Used'))
        dinner_count = sum(1 for s in summary if s['meal_type'] == 'Dinner' and s['status'] in ('Issued', 'Used'))
        
        conn.close()
        
        return jsonify({
            'date': date,
            'meal_summary': {
                'breakfast': breakfast_count,
                'lunch': lunch_count,
                'dinner': dinner_count,
                'total': breakfast_count + lunch_count + dinner_count
            },
            'category_breakdown': [dict(c) for c in category_breakdown],
            'tokens': [dict(t) for t in tokens]
        }), 200
        
    except Exception as e:
        logger.error(f"HR meal report error: {e}")
        return jsonify({'error': 'Failed to fetch meal report'}), 500

@app.route('/api/meal-tokens/generate', methods=['POST'])
@jwt_required()
def generate_meal_token():
    """Generate a meal token for the current user"""
    try:
        username = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("""
            SELECT employee_id, employee_category, shift, full_name AS name 
            FROM users WHERE username = ?
        """, (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Check if eligible for meal tokens
        if user['employee_category'] not in ('W001', 'M001'):
            conn.close()
            return jsonify({'error': 'Your category is not eligible for meal tokens'}), 403
        
        employee_id = user['employee_id']
        shift = user['shift'] or 1
        
        # Determine meal type based on shift
        meal_type_map = {1: 'Lunch', 2: 'Dinner', 3: 'Breakfast'}
        meal_type = meal_type_map.get(shift, 'Lunch')
        
        today = datetime.now().strftime('%Y-%m-%d')
        
        # Check if token already exists for today
        cursor.execute("""
            SELECT id, status FROM meal_tokens 
            WHERE employee_id = ? AND token_date = ?
        """, (employee_id, today))
        existing = cursor.fetchone()
        
        if existing:
            conn.close()
            return jsonify({
                'error': 'Token already exists for today',
                'token_id': existing['id'],
                'status': existing['status']
            }), 409
        
        # Generate token
        token_id = f"MTK-{today.replace('-', '')}-{employee_id}"
        
        cursor.execute("""
            INSERT INTO meal_tokens (employee_id, token_date, shift, meal_type, status, generated_at)
            VALUES (?, ?, ?, ?, 'Issued', GETDATE())
        """, (employee_id, today, shift, meal_type))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Token generated successfully',
            'token': {
                'token_id': token_id,
                'employee_name': user['name'],
                'date': today,
                'shift': shift,
                'meal_type': meal_type,
                'status': 'Issued'
            }
        }), 201
        
    except Exception as e:
        logger.error(f"Token generation error: {e}")
        return jsonify({'error': 'Failed to generate meal token'}), 500

@app.route('/api/meal-tokens/mark-used/<int:token_id>', methods=['PUT'])
@jwt_required()
def mark_token_used(token_id):
    """Mark a meal token as used (HR only or self)"""
    try:
        username = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get user role
        cursor.execute("SELECT role, employee_id FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Get token details
        cursor.execute("SELECT * FROM meal_tokens WHERE id = ?", (token_id,))
        token = cursor.fetchone()
        
        if not token:
            conn.close()
            return jsonify({'error': 'Token not found'}), 404
        
        # Check authorization (HR/Admin or token owner)
        if user['role'] not in ('HR', 'Admin', 'MD') and token['employee_id'] != user['employee_id']:
            conn.close()
            return jsonify({'error': 'Unauthorized'}), 403
        
        if token['status'] == 'Used':
            conn.close()
            return jsonify({'error': 'Token already used'}), 409
        
        if token['status'] == 'Cancelled':
            conn.close()
            return jsonify({'error': 'Cannot use a cancelled token'}), 409
        
        # Mark as used
        cursor.execute("""
            UPDATE meal_tokens 
            SET status = 'Used', redeemed_at = GETDATE()
            WHERE id = ?
        """, (token_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Token marked as used'}), 200
        
    except Exception as e:
        logger.error(f"Mark token used error: {e}")
        return jsonify({'error': 'Failed to update token'}), 500


# ============== ADMIN SETTINGS API ==============

@app.route('/api/admin/settings', methods=['GET'])
@jwt_required()
def get_settings():
    """Get all system settings (Admin/HR only)"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT setting_key, setting_value, description, updated_at FROM system_settings")
        settings = cursor.fetchall()
        conn.close()
        
        # Convert to dict, mask password
        settings_dict = {}
        for s in settings:
            value = s['setting_value']
            if 'password' in s['setting_key'].lower() and value:
                value = '••••••••'  # Mask password
            settings_dict[s['setting_key']] = {
                'value': value,
                'description': s['description'],
                'updated_at': s['updated_at']
            }
        
        return jsonify({'settings': settings_dict}), 200
        
    except Exception as e:
        logger.error(f"Get settings error: {e}")
        return jsonify({'error': 'Failed to fetch settings'}), 500


@app.route('/api/admin/settings', methods=['PUT'])
@jwt_required()
def update_settings():
    """Update system settings (Admin/HR only)"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        settings_to_update = data.get('settings', {})
        
        if not settings_to_update:
            return jsonify({'error': 'No settings provided'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        for key, value in settings_to_update.items():
            # Don't update password if it's masked
            if 'password' in key.lower() and value == '••••••••':
                continue
            
            cursor.execute("""
                UPDATE system_settings 
                SET setting_value = ?, updated_at = GETDATE()
                WHERE setting_key = ?
            """, (value, key))
        
        conn.commit()
        conn.close()
        
        audit_log('SETTINGS_UPDATED', username, {'keys': list(settings_to_update.keys())})
        
        return jsonify({'message': 'Settings updated successfully'}), 200
        
    except Exception as e:
        logger.error(f"Update settings error: {e}")
        return jsonify({'error': 'Failed to update settings'}), 500


@app.route('/api/admin/settings/test-email', methods=['POST'])
@jwt_required()
def test_email_settings():
    """Send a test email to verify SMTP configuration"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        test_email = data.get('email', jwt_claims.get('email', ''))
        
        if not test_email:
            return jsonify({'error': 'Test email address required'}), 400
        
        config = get_email_config()
        company_name = config['COMPANY_NAME']
        
        # Send test email
        subject = f"{company_name} HRMS - Email Configuration Test"
        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 30px;">
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #A020F0;">{company_name}</h1>
                    <p style="color: #666;">Email Configuration Test</p>
                </div>
                
                <div style="background: #d4edda; border: 1px solid #c3e6cb; padding: 20px; border-radius: 8px; margin: 20px 0;">
                    <h3 style="color: #155724; margin: 0;">✅ Email Configuration Successful!</h3>
                </div>
                
                <p>This is a test email to verify that your SMTP settings are configured correctly.</p>
                
                <p><strong>Settings Used:</strong></p>
                <ul>
                    <li>SMTP Server: {config['SMTP_SERVER']}</li>
                    <li>SMTP Port: {config['SMTP_PORT']}</li>
                    <li>From Email: {config['SMTP_EMAIL']}</li>
                </ul>
                
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                
                <p style="color: #888; font-size: 12px;">
                    Test sent by: {username}<br>
                    Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
                </p>
            </div>
        </body>
        </html>
        """
        
        success = send_email(test_email, subject, html_content)
        
        if success:
            audit_log('EMAIL_TEST_SENT', username, {'to': test_email})
            return jsonify({
                'message': f'Test email sent successfully to {test_email}',
                'success': True
            }), 200
        else:
            return jsonify({
                'error': 'Failed to send test email. Check SMTP settings.',
                'success': False
            }), 400
        
    except Exception as e:
        logger.error(f"Test email error: {e}")
        return jsonify({'error': f'Email test failed: {str(e)}'}), 500


# ============================================================
# DOCUMENT UPLOAD MANAGEMENT ENDPOINTS
# ============================================================

def init_documents_table():
    """Initialize employee_documents table if it doesn't exist"""
    try:
        conn = get_db_connection()
        if not conn:
            return False
        
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS employee_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id TEXT NOT NULL,
                document_type TEXT NOT NULL,
                document_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER,
                upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'Pending',
                notes TEXT,
                FOREIGN KEY (employee_id) REFERENCES users(employee_id)
            )
        ''')
        conn.commit()
        conn.close()
        logger.info("employee_documents table initialized")
        return True
    except Exception as e:
        logger.error(f"Error initializing documents table: {e}")
        return False


ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx'}
MAX_FILE_SIZE = 10 * 1024 * 1024 

def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_employee_folder(employee_id, employee_name):
    """Get or create employee-specific folder"""
    # Sanitize employee name
    safe_name = "".join(c for c in employee_name if c.isalnum() or c in (' ', '_')).strip().replace(' ', '_')
    folder_name = f"{safe_name}_{employee_id}"
    folder_path = os.path.join(app.config['UPLOAD_FOLDER'], folder_name)
    
    # Create folder if it doesn't exist
    os.makedirs(folder_path, exist_ok=True)
    
    return folder_path, folder_name

@app.route('/api/employee/documents/upload', methods=['POST'])
@jwt_required()
def upload_document():
    """Upload employee document"""
    try:
        current_user = get_jwt_identity()
        claims = get_jwt()
        
        # Get employee details
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        cursor.execute(
            "SELECT employee_id, full_name FROM users WHERE username = ?",
            (current_user,)
        )
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        employee_name = user['full_name']
        
        # Check if file is present
        if 'file' not in request.files:
            conn.close()
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        document_type = request.form.get('document_type', 'Other')
        notes = request.form.get('notes', '')
        
        if file.filename == '':
            conn.close()
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate file
        if not allowed_file(file.filename):
            conn.close()
            return jsonify({'error': 'File type not allowed. Allowed: PDF, PNG, JPG, JPEG, DOC, DOCX'}), 400
        
        # Check file size
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            conn.close()
            return jsonify({'error': f'File too large. Maximum size: {MAX_FILE_SIZE / (1024*1024)}MB'}), 400
        
        # Get employee folder
        folder_path, folder_name = get_employee_folder(employee_id, employee_name)
        
        # Secure filename
        filename = secure_filename(file.filename)
        
        # Add timestamp to avoid conflicts
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        name, ext = os.path.splitext(filename)
        unique_filename = f"{name}_{timestamp}{ext}"
        
        file_path = os.path.join(folder_path, unique_filename)
        
        # Save file
        file.save(file_path)
        
        # Store document record in employee_documents table
        relative_path = os.path.join(folder_name, unique_filename)
        cursor.execute('''
            INSERT INTO employee_documents 
            (employee_id, document_type, document_name, file_path, uploaded_by, uploaded_at)
            VALUES (?, ?, ?, ?, ?, GETDATE())
        ''', (employee_id, document_type, filename, relative_path, current_user))
        
        # Update document_folder_path in users table (store the absolute path)
        cursor.execute('''
            UPDATE users SET document_folder_path = ? WHERE employee_id = ?
        ''', (folder_path, employee_id))
        
        conn.commit()
        
        # Get document ID
        cursor.execute('SELECT @@IDENTITY AS id')
        result = cursor.fetchone()
        document_id = result['id'] if result else None
        conn.close()
        
        audit_log('DOCUMENT_UPLOADED', current_user, {
            'document_id': document_id,
            'document_type': document_type,
            'filename': filename,
            'folder_path': folder_path
        })
        
        return jsonify({
            'message': 'Document uploaded successfully',
            'document_id': document_id,
            'filename': filename
        }), 201
        
    except Exception as e:
        logger.error(f"Document upload error: {e}")
        return jsonify({'error': 'Document upload failed'}), 500

@app.route('/api/employee/documents', methods=['GET'])
@jwt_required()
def get_employee_documents():
    """Get all documents for current employee"""
    try:
        current_user = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (current_user,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user['employee_id']
        
        # Get employee documents with approval status
        cursor.execute('''
            SELECT id, employee_id, document_type, document_name,
                   file_path, uploaded_at, approval_status, approved_by, approved_at, notes
            FROM employee_documents
            WHERE employee_id = ?
            ORDER BY uploaded_at DESC
        ''', (employee_id,))
        
        documents = []
        for row in cursor.fetchall():
            documents.append({
                'id': row['id'],
                'document_type': row['document_type'],
                'document_name': row['document_name'],
                'uploaded_at': str(row['uploaded_at']) if row.get('uploaded_at') else None,
                'approval_status': row.get('approval_status', 'Pending'),
                'approved_by': row.get('approved_by'),
                'approved_at': str(row['approved_at']) if row.get('approved_at') else None,
                'notes': row.get('notes')
            })
        
        conn.close()
        
        return jsonify({'documents': documents}), 200
        
    except Exception as e:
        logger.error(f"Get documents error: {e}")
        return jsonify({'error': 'Failed to retrieve documents'}), 500

@app.route('/api/employee/documents/<int:document_id>', methods=['GET'])
@jwt_required()
def download_document(document_id):
    """Download a specific document"""
    try:
        current_user = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id, role FROM users WHERE username = ?", (current_user,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Get document
        cursor.execute('''
            SELECT employee_id, document_name, file_path
            FROM employee_documents
            WHERE id = ?
        ''', (document_id,))
        
        document = cursor.fetchone()
        conn.close()
        
        if not document:
            return jsonify({'error': 'Document not found'}), 404
        
        # Check permissions - employee can only download their own, HR/Admin can download all
        if user['role'] == 'Employee' and document['employee_id'] != user['employee_id']:
            return jsonify({'error': 'Access denied'}), 403
        
        # Send file
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], document['file_path'])
        
        if not os.path.exists(file_path):
            return jsonify({'error': 'File not found on server'}), 404
        
        audit_log('DOCUMENT_DOWNLOADED', current_user, {
            'document_id': document_id,
            'filename': document['document_name']
        })
        
        return send_from_directory(
            os.path.dirname(file_path),
            os.path.basename(file_path),
            as_attachment=True,
            download_name=document['document_name']
        )
        
    except Exception as e:
        logger.error(f"Document download error: {e}")
        return jsonify({'error': 'Document download failed'}), 500

@app.route('/api/employee/documents/<int:document_id>', methods=['DELETE'])
@jwt_required()
def delete_document(document_id):
    """Delete a document"""
    try:
        current_user = get_jwt_identity()
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get employee_id
        cursor.execute("SELECT employee_id, role FROM users WHERE username = ?", (current_user,))
        user = cursor.fetchone()
        
        if not user:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Get document
        cursor.execute('''
            SELECT employee_id, file_path, document_name
            FROM employee_documents
            WHERE id = ?
        ''', (document_id,))
        
        document = cursor.fetchone()
        
        if not document:
            conn.close()
            return jsonify({'error': 'Document not found'}), 404
        
        # Check permissions - employee can only delete their own, HR/Admin can delete all
        if user['role'] == 'Employee' and document['employee_id'] != user['employee_id']:
            conn.close()
            return jsonify({'error': 'Access denied'}), 403
        
        # Delete file from filesystem
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], document['file_path'])
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # Delete from database
        cursor.execute('DELETE FROM employee_documents WHERE id = ?', (document_id,))
        conn.commit()
        conn.close()
        
        audit_log('DOCUMENT_DELETED', current_user, {
            'document_id': document_id,
            'filename': document['document_name']
        })
        
        return jsonify({'message': 'Document deleted successfully'}), 200
        
    except Exception as e:
        logger.error(f"Document delete error: {e}")
        return jsonify({'error': 'Document deletion failed'}), 500

@app.route('/api/hr/documents', methods=['GET'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def get_all_documents():
    """Get all documents for HR/Admin"""
    try:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Get all documents with employee info
        cursor.execute('''
            SELECT d.id, d.employee_id, d.document_type, d.document_name, 
                   d.file_path, d.uploaded_at, d.approval_status, d.notes,
                   d.approved_by, d.approved_at, u.full_name, u.department
            FROM employee_documents d
            LEFT JOIN users u ON d.employee_id = u.employee_id
            ORDER BY d.uploaded_at DESC
        ''')
        
        documents = []
        for row in cursor.fetchall():
            documents.append({
                'id': row['id'],
                'employee_id': row['employee_id'],
                'employee_name': row.get('full_name', 'Unknown'),
                'department': row.get('department', 'N/A'),
                'document_type': row['document_type'],
                'document_name': row['document_name'],
                'file_path': row['file_path'],
                'uploaded_at': str(row['uploaded_at']) if row.get('uploaded_at') else None,
                'approval_status': row.get('approval_status', 'Pending'),
                'notes': row.get('notes'),
                'approved_by': row.get('approved_by'),
                'approved_at': str(row['approved_at']) if row.get('approved_at') else None
            })
        
        conn.close()
        
        return jsonify({'documents': documents}), 200
        
    except Exception as e:
        logger.error(f"Get all documents error: {e}")
        return jsonify({'error': 'Failed to retrieve documents'}), 500

@app.route('/api/hr/documents/<int:document_id>/approve', methods=['PUT'])
@jwt_required()
@role_required('HR', 'Admin', 'MD')
def approve_document(document_id):
    """Approve/Reject a document (HR/Admin only)"""
    try:
        current_user = get_jwt_identity()
        
        data = request.get_json()
        status = data.get('status', 'Approved')  # 'Approved' or 'Rejected'
        notes = data.get('notes', '')
        
        if status not in ['Approved', 'Rejected']:
            return jsonify({'error': 'Invalid status. Must be Approved or Rejected'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        
        cursor = conn.cursor()
        
        # Update document status
        cursor.execute('''
            UPDATE employee_documents
            SET approval_status = ?, notes = ?, approved_by = ?, approved_at = GETDATE()
            WHERE id = ?
        ''', (status, notes, current_user, document_id))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Document not found'}), 404
        
        conn.commit()
        conn.close()
        
        audit_log(f'DOCUMENT_{status.upper()}', current_user, {
            'document_id': document_id,
            'notes': notes
        })
        
        return jsonify({
            'message': f'Document {status.lower()} successfully',
            'status': status
        }), 200
        
    except Exception as e:
        logger.error(f"Document approval error: {e}")
        return jsonify({'error': 'Document approval failed'}), 500


if __name__ == '__main__':
    print("[*] VES HRMS Backend Starting...")
    print("[*] Backend URL: http://localhost:5000")
    print("[*] Login Credentials:")
    print("   Admin:    admin / admin123")
    print("   HR:       hr_manager / hr123")
    print("   Employee: Use employee username from Excel (lowercase name without spaces)")
    print("")
    print("[*] Role-Morphing Dashboards Ready!")
    print("[*] Employee Dashboard: Purple Theme")
    print("[*] HR Dashboard: Blue Theme") 
    print("="*50)


# ============== SHIFT MANAGEMENT API ENDPOINTS ==============

@app.route('/api/shifts', methods=['GET'])
@jwt_required()
def get_shifts():
    """
    Get all shifts from eHR database (Shift table)
    Returns shift details including OT threshold configuration
    """
    try:
        from engine.Db_connection import get_ehr_db_connection
        
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'error': 'Could not connect to eHR database'}), 500
        
        cursor = ehr_conn.cursor()
        
        # Query the Shift table from eHR database
        cursor.execute("""
            SELECT 
                nShift_id as shift_id,
                vShift as shift_name,
                vSrtName as shift_code,
                vFrm as shift_from,
                vTo as shift_to,
                nhrs as shift_hours,
                nBhrs as break_hours,
                nHalfDay as half_day_hours,
                nAsFullday as full_day_hours,
                nOTAft as ot_after_hours,
                nStype as shift_type,
                Live as is_active
            FROM Shift
            WHERE Live = 1
            ORDER BY vShift
        """)
        
        rows = cursor.fetchall()
        ehr_conn.close()
        
        shifts = []
        for row in rows:
            shifts.append({
                'shift_id': row['shift_id'],
                'shift_name': row['shift_name'],
                'shift_code': row['shift_code'],
                'shift_from': str(row['shift_from']) if row['shift_from'] else None,
                'shift_to': str(row['shift_to']) if row['shift_to'] else None,
                'shift_hours': float(row['shift_hours']) if row['shift_hours'] else 8.0,
                'break_hours': float(row['break_hours']) if row['break_hours'] else 0.0,
                'half_day_hours': float(row['half_day_hours']) if row['half_day_hours'] else 4.0,
                'full_day_hours': float(row['full_day_hours']) if row['full_day_hours'] else 8.0,
                'ot_after_hours': float(row['ot_after_hours']) if row['ot_after_hours'] else 8.0,
                'shift_type': row['shift_type'],
                'is_active': row['is_active'] == 1
            })
        
        return jsonify({
            'success': True,
            'shifts': shifts,
            'total': len(shifts)
        })
        
    except Exception as e:
        logger.error(f"Get shifts error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/shifts/lookup', methods=['GET'])
@jwt_required()
def get_shifts_lookup():
    """Get shifts for dropdown selection"""
    try:
        from engine.Db_connection import get_ehr_db_connection
        
        ehr_conn = get_ehr_db_connection()
        if not ehr_conn:
            return jsonify({'error': 'Could not connect to eHR database'}), 500
        
        cursor = ehr_conn.cursor()
        cursor.execute("""
            SELECT nShift_id as id, vShift as name, vSrtName as code, 
                   nHrs as hours, nOTAft as ot_threshold_mins,
                   vFrm as shift_from, vTo as shift_to
            FROM Shift WHERE Live = 1 ORDER BY vShift
        """)
        
        rows = cursor.fetchall()
        ehr_conn.close()
        
        shifts = [{
            'id': row['id'],
            'name': row['name'],
            'code': row['code'],
            'hours': float(row['hours']) if row['hours'] else 8.0,
            'ot_threshold_mins': int(row['ot_threshold_mins']) if row['ot_threshold_mins'] else 0,
            'shift_from': row['shift_from'],
            'shift_to': row['shift_to']
        } for row in rows]
        
        return jsonify({'success': True, 'shifts': shifts})
        
    except Exception as e:
        logger.error(f"Get shifts lookup error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/employees/<employee_id>/shift', methods=['GET', 'PUT', 'OPTIONS'])
def employee_shift_handler(employee_id):
    """
    Handle employee shift operations
    GET: Get employee's assigned shift
    PUT: Assign shift to employee (HR/Admin only)
    Note: employee_id here is the employee number (vEmpNo in eHR), NOT the internal nEmp_id
    """
    # Handle OPTIONS request for CORS preflight
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers.add('Access-Control-Allow-Origin', 'http://localhost:3000')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        response.headers.add('Access-Control-Allow-Methods', 'GET, PUT, OPTIONS')
        response.headers.add('Access-Control-Allow-Credentials', 'true')
        return response, 200
    
    # JWT verification for GET and PUT requests
    from flask_jwt_extended import verify_jwt_in_request
    verify_jwt_in_request()
    
    if request.method == 'GET':
        # GET: Retrieve employee's current shift
        try:
            from engine.Db_connection import get_ehr_db_connection
            
            ehr_conn = get_ehr_db_connection()
            if not ehr_conn:
                return jsonify({'error': 'Could not connect to eHR database'}), 500
            
            cursor = ehr_conn.cursor()
            
            # Get employee's shift from Eview (join with Shift table for details)
            # Use vEmpNo to match employee_id from local DB (NOT nEmp_id which is internal)
            cursor.execute("""
                SELECT 
                    e.nEmp_id,
                    e.vEmpNo,
                    e.nSid,
                    e.vCategory,
                    e.nCat_id,
                    s.nShift_id,
                    s.vShift as shift_name,
                    s.vSrtName as shift_code,
                    s.vFrm as shift_from,
                    s.vTo as shift_to,
                    s.nHrs as shift_hours,
                    s.nOTAft as ot_after_hours
                FROM Eview e
                LEFT JOIN Shift s ON e.nSid = s.nShift_id
                WHERE e.vEmpNo = ?
            """, (str(employee_id),))
            
            row = cursor.fetchone()
            ehr_conn.close()
            
            if not row:
                return jsonify({
                    'success': True,
                    'shift': None,
                    'message': 'Employee not found in eHR or no shift assigned'
                })
            
            return jsonify({
                'success': True,
                'shift': {
                    'shift_id': row['nShift_id'],
                    'shift_name': row['shift_name'],
                    'shift_code': row['shift_code'],
                    'shift_from': str(row['shift_from']) if row['shift_from'] else None,
                    'shift_to': str(row['shift_to']) if row['shift_to'] else None,
                    'shift_hours': float(row['shift_hours']) if row['shift_hours'] else 8.0,
                    'ot_after_hours': float(row['ot_after_hours']) if row['ot_after_hours'] else 8.0
                },
                'category': row['vCategory'],
                'category_id': row['nCat_id']
            })
            
        except Exception as e:
            logger.error(f"Get employee shift error: {e}")
            return jsonify({'error': str(e)}), 500
    
    elif request.method == 'PUT':
        # PUT: Assign shift to employee (HR/Admin only)
        try:
            from engine.Db_connection import get_ehr_db_connection, get_db_connection
            
            claims = get_jwt()
            if claims.get('role') not in HR_ROLES:
                return jsonify({'error': 'Access denied. HR or Admin role required.'}), 403
            
            data = request.get_json()
            shift_id = data.get('shift_id')
            
            if not shift_id:
                return jsonify({'error': 'shift_id is required'}), 400
            
            ehr_conn = get_ehr_db_connection()
            if not ehr_conn:
                return jsonify({'error': 'Could not connect to eHR database'}), 500
            
            cursor = ehr_conn.cursor()
            
            # Update employee's shift in Employee table using vEmpNo (employee number)
            # NOT nEmp_id (internal auto-increment ID)
            cursor.execute("""
                UPDATE Employee SET nSid = ? WHERE vEmpNo = ?
            """, (shift_id, str(employee_id)))
            
            if cursor.rowcount == 0:
                ehr_conn.close()
                return jsonify({'error': f'Employee {employee_id} not found in eHR database'}), 404
            
            ehr_conn.commit()
            ehr_conn.close()
            
            # Also update shift in local ves_hrms users table
            try:
                local_conn = get_db_connection()
                if local_conn:
                    local_cursor = local_conn.cursor()
                    local_cursor.execute("""
                        UPDATE users SET shift = ? WHERE employee_id = ?
                    """, (shift_id, str(employee_id)))

                    # Mirror into shift_allocations: close any open-ended row for this employee,
                    # then insert a new open-ended row starting today. Keeps the date-range
                    # history table in sync with the legacy single-shift assignment path.
                    today = datetime.now().date()
                    local_cursor.execute("""
                        UPDATE shift_allocations
                        SET end_date = ?, updated_at = GETDATE()
                        WHERE employee_id = ? AND end_date IS NULL
                    """, ((today - timedelta(days=1)).isoformat(), str(employee_id)))
                    local_cursor.execute("""
                        SELECT vShift FROM Shift WHERE nShift_id = ?
                    """, (shift_id,))
                    sn = local_cursor.fetchone()
                    shift_name = sn['vShift'] if sn else f'Shift {shift_id}'
                    local_cursor.execute("""
                        INSERT INTO shift_allocations
                          (employee_id, shift_id, shift_name, start_date, end_date, notes, created_by)
                        VALUES (?, ?, ?, ?, NULL, 'Assigned via single-shift endpoint', ?)
                    """, (str(employee_id), shift_id, shift_name, today.isoformat(),
                          get_jwt_identity()))

                    local_conn.commit()
                    local_conn.close()
            except Exception as local_err:
                logger.warning(f"Failed to update local shift for employee {employee_id}: {local_err}")

            current_user = get_jwt_identity()
            audit_log('SHIFT_ASSIGNED', current_user, {
                'employee_id': employee_id,
                'shift_id': shift_id
            })

            return jsonify({
                'success': True,
                'message': f'Shift {shift_id} assigned to employee {employee_id}'
            })
            
        except Exception as e:
            logger.error(f"Assign shift error: {e}")
            return jsonify({'error': str(e)}), 500


# ============== SHIFT ALLOCATIONS (date-range schedule) ==============

@app.route('/api/hr/shift-allocations', methods=['GET'])
@jwt_required()
def list_shift_allocations():
    """List shift allocations. Filter by employee_id (?employee_id=1001) or
    return the most recent allocation per employee when no filter given."""
    try:
        employee_id = request.args.get('employee_id', '').strip()
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cur = conn.cursor()

        if employee_id:
            cur.execute("""
                SELECT sa.id, sa.employee_id, u.full_name, sa.shift_id, sa.shift_name,
                       sa.start_date, sa.end_date, sa.notes, sa.created_by, sa.created_at
                FROM shift_allocations sa
                LEFT JOIN users u ON u.employee_id = sa.employee_id
                WHERE sa.employee_id = ?
                ORDER BY sa.start_date DESC, sa.id DESC
            """, (employee_id,))
        else:
            cur.execute("""
                SELECT sa.id, sa.employee_id, u.full_name, sa.shift_id, sa.shift_name,
                       sa.start_date, sa.end_date, sa.notes, sa.created_by, sa.created_at
                FROM shift_allocations sa
                LEFT JOIN users u ON u.employee_id = sa.employee_id
                WHERE sa.id IN (
                    SELECT MAX(id) FROM shift_allocations GROUP BY employee_id
                )
                ORDER BY sa.employee_id
            """)

        rows = cur.fetchall()
        conn.close()
        data = []
        for r in rows:
            data.append({
                'id': r['id'],
                'employee_id': r['employee_id'],
                'employee_name': r['full_name'],
                'shift_id': r['shift_id'],
                'shift_name': r['shift_name'],
                'start_date': str(r['start_date']) if r['start_date'] else None,
                'end_date': str(r['end_date']) if r['end_date'] else None,
                'notes': r['notes'],
                'created_by': r['created_by'],
                'created_at': str(r['created_at']) if r['created_at'] else None,
            })
        return jsonify({'allocations': data, 'count': len(data)}), 200
    except Exception as e:
        logger.error(f"List shift allocations error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/shift-allocations', methods=['POST'])
@jwt_required()
def create_shift_allocation():
    """Create a date-ranged shift assignment. Body:
       {employee_id, shift_id, start_date, end_date|null, notes?}.

       Side effect: if start_date <= today < end_date (or end_date is null),
       updates Employee.nSid and users.shift so legacy single-shift reads
       stay consistent. Also closes any previous open-ended allocation for
       the same employee whose [start_date, NULL] would overlap."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        data = request.get_json() or {}
        emp_id = str(data.get('employee_id', '')).strip()
        shift_id = data.get('shift_id')
        start_s = data.get('start_date')
        end_s = data.get('end_date')
        notes = data.get('notes', '')

        if not emp_id or not shift_id or not start_s:
            return jsonify({'error': 'employee_id, shift_id, start_date are required'}), 400

        try:
            start_d = datetime.strptime(start_s, '%Y-%m-%d').date()
            end_d = datetime.strptime(end_s, '%Y-%m-%d').date() if end_s else None
        except ValueError:
            return jsonify({'error': 'Dates must be YYYY-MM-DD'}), 400

        if end_d and end_d < start_d:
            return jsonify({'error': 'end_date must be >= start_date'}), 400

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        cur.execute("SELECT vShift FROM Shift WHERE nShift_id = ?", (shift_id,))
        sn = cur.fetchone()
        if not sn:
            conn.close()
            return jsonify({'error': f'shift_id {shift_id} not found'}), 404
        shift_name = sn['vShift']

        cur.execute("SELECT 1 AS marker FROM users WHERE employee_id = ?", (emp_id,))
        if not cur.fetchone():
            conn.close()
            return jsonify({'error': f'employee {emp_id} not found'}), 404

        # Close any open-ended row that would overlap the new range.
        cur.execute("""
            UPDATE shift_allocations
            SET end_date = ?, updated_at = GETDATE()
            WHERE employee_id = ? AND end_date IS NULL AND start_date <= ?
        """, ((start_d - timedelta(days=1)).isoformat(), emp_id, start_d.isoformat()))

        # Insert the new allocation. Use OUTPUT INSERTED.id because pyodbc +
        # this SQL Server driver returns NULL from SCOPE_IDENTITY() on a
        # separate execute() — embedding retrieval in the same statement works.
        cur.execute("""
            INSERT INTO shift_allocations
              (employee_id, shift_id, shift_name, start_date, end_date, notes, created_by)
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (emp_id, shift_id, shift_name, start_d.isoformat(),
              end_d.isoformat() if end_d else None, notes, get_jwt_identity()))
        new_id_row = cur.fetchone()
        new_id = new_id_row['id'] if new_id_row else None

        # If new allocation covers today, sync Employee.nSid + users.shift
        today = datetime.now().date()
        if start_d <= today and (end_d is None or end_d >= today):
            cur.execute("UPDATE Employee SET nSid = ? WHERE vEmpNo = ?", (shift_id, emp_id))
            cur.execute("UPDATE users SET shift = ? WHERE employee_id = ?", (shift_id, emp_id))

        conn.commit()
        conn.close()

        audit_log('SHIFT_ALLOCATION_CREATED', get_jwt_identity(), {
            'employee_id': emp_id, 'shift_id': shift_id,
            'start_date': start_d.isoformat(),
            'end_date': end_d.isoformat() if end_d else None,
        })
        return jsonify({'success': True, 'id': new_id,
                        'message': 'Shift allocation created'}), 201

    except Exception as e:
        logger.error(f"Create shift allocation error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/shift-allocations/<int:alloc_id>', methods=['PUT'])
@jwt_required()
def update_shift_allocation(alloc_id):
    """Edit start_date / end_date / notes of an existing allocation.
       shift_id changes require delete+create (refuse here)."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        data = request.get_json() or {}
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        cur.execute("SELECT id, employee_id, shift_id, start_date, end_date FROM shift_allocations WHERE id = ?", (alloc_id,))
        row = cur.fetchone()
        if not row:
            conn.close()
            return jsonify({'error': 'Allocation not found'}), 404

        emp_id = row['employee_id']
        shift_id = row['shift_id']
        cur_start = row['start_date']
        cur_end = row['end_date']

        updates = []
        params = []

        if 'start_date' in data:
            try:
                new_start = datetime.strptime(data['start_date'], '%Y-%m-%d').date()
            except ValueError:
                conn.close()
                return jsonify({'error': 'start_date must be YYYY-MM-DD'}), 400
            updates.append("start_date = ?"); params.append(new_start.isoformat())
            cur_start = new_start

        if 'end_date' in data:
            if data['end_date'] is None or data['end_date'] == '':
                updates.append("end_date = NULL")
                cur_end = None
            else:
                try:
                    new_end = datetime.strptime(data['end_date'], '%Y-%m-%d').date()
                except ValueError:
                    conn.close()
                    return jsonify({'error': 'end_date must be YYYY-MM-DD'}), 400
                updates.append("end_date = ?"); params.append(new_end.isoformat())
                cur_end = new_end

        if 'notes' in data:
            updates.append("notes = ?"); params.append(data['notes'])

        if cur_end is not None and cur_start is not None:
            cs = cur_start.isoformat() if hasattr(cur_start, 'isoformat') else str(cur_start)
            ce = cur_end.isoformat() if hasattr(cur_end, 'isoformat') else str(cur_end)
            if ce < cs:  # ISO YYYY-MM-DD strings sort correctly
                conn.close()
                return jsonify({'error': 'end_date must be >= start_date'}), 400

        if not updates:
            conn.close()
            return jsonify({'error': 'No editable fields supplied'}), 400

        updates.append("updated_at = GETDATE()")
        params.append(alloc_id)
        cur.execute(f"UPDATE shift_allocations SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
        conn.close()
        audit_log('SHIFT_ALLOCATION_UPDATED', get_jwt_identity(), {'id': alloc_id})
        return jsonify({'success': True, 'message': 'Allocation updated'}), 200
    except Exception as e:
        logger.error(f"Update shift allocation error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/shift-allocations/<int:alloc_id>', methods=['DELETE'])
@jwt_required()
def delete_shift_allocation(alloc_id):
    """Delete an allocation (Admin/MD only). Useful for fixing mistakes."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('Admin', 'MD'):
            return jsonify({'error': 'Admin/MD only'}), 403

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("DELETE FROM shift_allocations WHERE id = ?", (alloc_id,))
        deleted = cur.rowcount
        conn.commit(); conn.close()
        if deleted == 0:
            return jsonify({'error': 'Allocation not found'}), 404
        audit_log('SHIFT_ALLOCATION_DELETED', get_jwt_identity(), {'id': alloc_id})
        return jsonify({'success': True, 'message': 'Allocation deleted'}), 200
    except Exception as e:
        logger.error(f"Delete shift allocation error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== BONUS MODULE (FY April–March) ==============

# Statutory bonus % is fixed at 8.33% per HR clarifications (Bonus Act minimum).
BONUS_PCT_FIXED = 0.0833


def _compute_bonus_amounts(earned_gross, bonus_pct, ex_gratia_pct, eligibility_pct):
    """Pure formula — same numbers HR sees in Bonus-2025.xlsx.
       All percentages are ratios (0.0833 = 8.33%)."""
    earned = float(earned_gross or 0)
    bp = float(bonus_pct or 0)
    xp = float(ex_gratia_pct or 0)
    elig = float(eligibility_pct or 0)
    bonus_amount = round(earned * bp, 0)
    ex_gratia_amt = round(earned * xp, 0)
    total_amount = bonus_amount + ex_gratia_amt
    net_amount = round(total_amount * elig, 0)
    return bonus_amount, ex_gratia_amt, total_amount, net_amount


def _sum_earned_gross_for_fy(cursor, employee_id, fy_start_year):
    """SUM(ESalary.nEarned) for the FY months: Apr fy_start_year .. Mar fy_start_year+1."""
    # ESalary joins via nEmp_id (internal) but we know employee by vEmpNo.
    cursor.execute("""
        SELECT ISNULL(SUM(es.nEarned), 0) AS total_earned
        FROM ESalary es
        JOIN Employee e ON e.nEmp_id = es.nEmp_id
        WHERE e.vEmpNo = ?
          AND es.RLive = 1
          AND ((es.nYear = ? AND es.nMonth_id >= 4) OR (es.nYear = ? AND es.nMonth_id <= 3))
    """, (str(employee_id), fy_start_year, fy_start_year + 1))
    row = cursor.fetchone()
    return float(row['total_earned']) if row else 0.0


@app.route('/api/hr/bonus', methods=['GET'])
@jwt_required()
def list_bonus_for_fy():
    """List bonus rows for an FY across the 169 employees.
       Query: ?fy=2025  (means FY 2025-26: Apr 2025 – Mar 2026).
       Returns one entry per active employee — either the persisted bonus_payments
       row OR a live-computed draft (status='New', no id).
    """
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        fy = request.args.get('fy', type=int)
        if not fy:
            fy = datetime.now().year if datetime.now().month >= 4 else datetime.now().year - 1

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        # Load all active employees + denorm fields
        cur.execute("""
            SELECT u.employee_id, u.full_name,
                   u.employee_category AS category,
                   u.department, u.position AS designation
            FROM users u
            WHERE u.role = 'Employee' AND u.is_active = 1
            ORDER BY u.employee_id
        """)
        employees = cur.fetchall()

        # Load persisted bonus rows for this FY into a lookup
        cur.execute("""
            SELECT id, employee_id, fy_start_year, earned_gross, bonus_pct, ex_gratia_pct,
                   bonus_amount, ex_gratia_amt, total_amount, eligibility_pct, net_amount,
                   status, notes, created_by, created_at, updated_at
            FROM bonus_payments WHERE fy_start_year = ?
        """, (fy,))
        persisted = {r['employee_id']: r for r in cur.fetchall()}

        out = []
        sno = 0
        for e in employees:
            sno += 1
            emp_id = e['employee_id']
            row = persisted.get(emp_id)
            if row:
                entry = {
                    'id': row['id'],
                    'sno': sno,
                    'employee_id': emp_id,
                    'name': e['full_name'],
                    'category': e['category'],
                    'department': e['department'],
                    'designation': e['designation'],
                    'earned_gross': float(row['earned_gross']),
                    'bonus_pct': float(row['bonus_pct']),
                    'ex_gratia_pct': float(row['ex_gratia_pct']),
                    'bonus_amount': float(row['bonus_amount']),
                    'ex_gratia_amt': float(row['ex_gratia_amt']),
                    'total_amount': float(row['total_amount']),
                    'eligibility_pct': float(row['eligibility_pct']),
                    'net_amount': float(row['net_amount']),
                    'status': row['status'],
                    'notes': row['notes'],
                }
            else:
                earned = _sum_earned_gross_for_fy(cur, emp_id, fy)
                ba, xa, ta, na = _compute_bonus_amounts(earned, BONUS_PCT_FIXED, 0, 1.0)
                entry = {
                    'id': None,
                    'sno': sno,
                    'employee_id': emp_id,
                    'name': e['full_name'],
                    'category': e['category'],
                    'department': e['department'],
                    'designation': e['designation'],
                    'earned_gross': earned,
                    'bonus_pct': BONUS_PCT_FIXED,
                    'ex_gratia_pct': 0.0,
                    'bonus_amount': ba,
                    'ex_gratia_amt': xa,
                    'total_amount': ta,
                    'eligibility_pct': 1.0,
                    'net_amount': na,
                    'status': 'New',
                    'notes': None,
                }
            out.append(entry)

        conn.close()
        return jsonify({
            'fy_start_year': fy,
            'fy_label': f'FY {fy}-{(fy+1) % 100:02d}',
            'bonus_pct': BONUS_PCT_FIXED,
            'rows': out,
            'count': len(out),
        }), 200

    except Exception as e:
        logger.error(f"List bonus error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/bonus', methods=['POST'])
@jwt_required()
def save_bonus_rows():
    """Upsert one or more bonus_payments rows. Body:
       {fy_start_year: 2025, rows: [{employee_id, ex_gratia_pct, eligibility_pct, status?, notes?}, ...]}
       Server re-computes Earned Gross + all amounts. Frontend never sends amounts."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        data = request.get_json() or {}
        fy = data.get('fy_start_year')
        rows = data.get('rows', [])
        if not fy or not isinstance(rows, list) or not rows:
            return jsonify({'error': 'fy_start_year + non-empty rows[] required'}), 400

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        actor = get_jwt_identity()
        saved = 0
        skipped_locked = 0
        errors = []
        for r in rows:
            try:
                emp_id = str(r.get('employee_id', '')).strip()
                if not emp_id:
                    errors.append({'employee_id': None, 'error': 'employee_id missing'})
                    continue
                xp = float(r.get('ex_gratia_pct', 0))
                elig = float(r.get('eligibility_pct', 1.0))
                status = r.get('status', 'Draft')
                notes = r.get('notes')

                # Reject status that's not allowed
                if status not in ('Draft', 'Paid', 'Cancelled'):
                    errors.append({'employee_id': emp_id, 'error': f'invalid status {status!r}'})
                    continue

                earned = _sum_earned_gross_for_fy(cur, emp_id, fy)
                ba, xa, ta, na = _compute_bonus_amounts(earned, BONUS_PCT_FIXED, xp, elig)

                # Check existing row + lock check
                cur.execute("SELECT id, status FROM bonus_payments WHERE employee_id=? AND fy_start_year=?",
                            (emp_id, fy))
                existing = cur.fetchone()
                if existing and existing['status'] == 'Paid' and status != 'Paid':
                    # Cannot un-pay via this endpoint
                    skipped_locked += 1
                    continue

                if existing:
                    cur.execute("""
                        UPDATE bonus_payments
                        SET earned_gross=?, bonus_pct=?, ex_gratia_pct=?,
                            bonus_amount=?, ex_gratia_amt=?, total_amount=?,
                            eligibility_pct=?, net_amount=?, status=?, notes=?,
                            updated_at=GETDATE()
                        WHERE id=?
                    """, (earned, BONUS_PCT_FIXED, xp, ba, xa, ta, elig, na, status, notes,
                          existing['id']))
                else:
                    cur.execute("""
                        INSERT INTO bonus_payments
                          (employee_id, fy_start_year, earned_gross, bonus_pct, ex_gratia_pct,
                           bonus_amount, ex_gratia_amt, total_amount, eligibility_pct, net_amount,
                           status, notes, created_by)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (emp_id, fy, earned, BONUS_PCT_FIXED, xp, ba, xa, ta, elig, na,
                          status, notes, actor))
                saved += 1
            except Exception as inner:
                errors.append({'employee_id': r.get('employee_id'), 'error': str(inner)})

        conn.commit()
        conn.close()

        audit_log('BONUS_SAVED', actor, {
            'fy_start_year': fy, 'saved': saved,
            'skipped_locked': skipped_locked, 'errors': len(errors),
        })
        return jsonify({
            'success': True,
            'saved': saved,
            'skipped_locked': skipped_locked,
            'errors': errors,
        }), 200

    except Exception as e:
        logger.error(f"Save bonus error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/bonus/<int:bonus_id>/finalize', methods=['POST'])
@jwt_required()
def finalize_bonus(bonus_id):
    """Lock a bonus row (status='Paid'). Once paid, only Admin/MD can reopen."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("UPDATE bonus_payments SET status='Paid', updated_at=GETDATE() WHERE id=?",
                    (bonus_id,))
        if cur.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Bonus row not found'}), 404
        conn.commit(); conn.close()
        audit_log('BONUS_FINALIZED', get_jwt_identity(), {'id': bonus_id})
        return jsonify({'success': True, 'message': 'Bonus finalized'}), 200
    except Exception as e:
        logger.error(f"Finalize bonus error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/bonus/<int:bonus_id>/reopen', methods=['POST'])
@jwt_required()
def reopen_bonus(bonus_id):
    """Re-open a finalised bonus row (Admin/MD only). For mistake recovery."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('Admin', 'MD'):
            return jsonify({'error': 'Admin/MD only'}), 403

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("UPDATE bonus_payments SET status='Draft', updated_at=GETDATE() WHERE id=?",
                    (bonus_id,))
        if cur.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Bonus row not found'}), 404
        conn.commit(); conn.close()
        audit_log('BONUS_REOPENED', get_jwt_identity(), {'id': bonus_id})
        return jsonify({'success': True, 'message': 'Bonus reopened'}), 200
    except Exception as e:
        logger.error(f"Reopen bonus error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== APPRAISAL MODULE ==============

RATING_LABELS = {
    5: 'Outstanding',
    4: 'Exceeds Expectations',
    3: 'Meets Expectations',
    2: 'Below Expectations',
    1: 'Unsatisfactory',
}


@app.route('/api/hr/appraisals', methods=['GET'])
@jwt_required()
def list_appraisals():
    """List appraisals.
       ?employee_id=<id> → all appraisals for one employee (newest first).
       (no filter)       → latest appraisal per employee."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        emp_id = request.args.get('employee_id', '').strip()
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        if emp_id:
            cur.execute("""
                SELECT a.id, a.employee_id, u.full_name, a.review_date, a.reviewer_name,
                       a.rating, a.rating_label, a.appraisal_pct,
                       a.before_salary, a.after_salary, a.comments, a.status,
                       a.created_by, a.created_at
                FROM appraisal_records a
                LEFT JOIN users u ON u.employee_id = a.employee_id
                WHERE a.employee_id = ?
                ORDER BY a.review_date DESC, a.id DESC
            """, (emp_id,))
        else:
            cur.execute("""
                SELECT a.id, a.employee_id, u.full_name, a.review_date, a.reviewer_name,
                       a.rating, a.rating_label, a.appraisal_pct,
                       a.before_salary, a.after_salary, a.comments, a.status,
                       a.created_by, a.created_at
                FROM appraisal_records a
                LEFT JOIN users u ON u.employee_id = a.employee_id
                WHERE a.id IN (SELECT MAX(id) FROM appraisal_records GROUP BY employee_id)
                ORDER BY a.review_date DESC, a.employee_id
            """)
        rows = cur.fetchall()
        conn.close()

        data = [{
            'id': r['id'],
            'employee_id': r['employee_id'],
            'employee_name': r['full_name'],
            'review_date': str(r['review_date']) if r['review_date'] else None,
            'reviewer_name': r['reviewer_name'],
            'rating': r['rating'],
            'rating_label': r['rating_label'],
            'appraisal_pct': float(r['appraisal_pct']) if r['appraisal_pct'] is not None else 0,
            'before_salary': float(r['before_salary']),
            'after_salary': float(r['after_salary']),
            'comments': r['comments'],
            'status': r['status'],
            'created_by': r['created_by'],
            'created_at': str(r['created_at']) if r['created_at'] else None,
        } for r in rows]

        return jsonify({'appraisals': data, 'count': len(data),
                        'rating_labels': RATING_LABELS}), 200
    except Exception as e:
        logger.error(f"List appraisals error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/appraisals', methods=['POST'])
@jwt_required()
def create_appraisal():
    """Create a new appraisal record. Body:
       {employee_id, review_date, reviewer_name, rating (1..5), appraisal_pct,
        before_salary, after_salary?, comments?, status?}
       If after_salary omitted, computed as before_salary * (1 + appraisal_pct)."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        d = request.get_json() or {}
        emp_id = str(d.get('employee_id', '')).strip()
        review_date_s = d.get('review_date')
        reviewer = (d.get('reviewer_name') or '').strip()
        rating = d.get('rating')
        appraisal_pct = d.get('appraisal_pct')
        before_salary = d.get('before_salary')
        after_salary = d.get('after_salary')
        comments = d.get('comments') or None
        status = d.get('status', 'Draft')

        # Validate inputs
        if not emp_id or not review_date_s or not reviewer:
            return jsonify({'error': 'employee_id, review_date, reviewer_name required'}), 400
        try:
            review_date = datetime.strptime(review_date_s, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'review_date must be YYYY-MM-DD'}), 400
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            return jsonify({'error': 'rating must be 1-5'}), 400
        if rating not in RATING_LABELS:
            return jsonify({'error': 'rating must be 1-5'}), 400
        try:
            appraisal_pct = float(appraisal_pct)
            before_salary = float(before_salary)
        except (TypeError, ValueError):
            return jsonify({'error': 'appraisal_pct and before_salary must be numeric'}), 400
        if status not in ('Draft', 'Final'):
            return jsonify({'error': 'status must be Draft or Final'}), 400

        if after_salary is None or after_salary == '':
            after_salary = round(before_salary * (1.0 + appraisal_pct), 2)
        else:
            after_salary = float(after_salary)

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("SELECT 1 AS marker FROM users WHERE employee_id = ?", (emp_id,))
        if not cur.fetchone():
            conn.close()
            return jsonify({'error': f'employee {emp_id} not found'}), 404

        cur.execute("""
            INSERT INTO appraisal_records
              (employee_id, review_date, reviewer_name, rating, rating_label,
               appraisal_pct, before_salary, after_salary, comments, status, created_by)
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (emp_id, review_date.isoformat(), reviewer, rating, RATING_LABELS[rating],
              appraisal_pct, before_salary, after_salary, comments, status, get_jwt_identity()))
        row = cur.fetchone()
        new_id = row['id'] if row else None
        conn.commit(); conn.close()

        audit_log('APPRAISAL_CREATED', get_jwt_identity(), {
            'id': new_id, 'employee_id': emp_id, 'rating': rating, 'status': status,
        })
        return jsonify({'success': True, 'id': new_id,
                        'after_salary': after_salary,
                        'rating_label': RATING_LABELS[rating],
                        'message': 'Appraisal created'}), 201
    except Exception as e:
        logger.error(f"Create appraisal error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/appraisals/<int:appraisal_id>', methods=['PUT'])
@jwt_required()
def update_appraisal(appraisal_id):
    """Edit an appraisal (Draft only). Body: any of review_date, reviewer_name,
       rating, appraisal_pct, before_salary, after_salary, comments."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        d = request.get_json() or {}
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("SELECT id, status, before_salary, appraisal_pct FROM appraisal_records WHERE id = ?", (appraisal_id,))
        row = cur.fetchone()
        if not row:
            conn.close()
            return jsonify({'error': 'Appraisal not found'}), 404
        if row['status'] == 'Final':
            conn.close()
            return jsonify({'error': 'Appraisal is Final; cannot edit. Reopen via Admin first.'}), 409

        updates = []
        params = []
        for field in ('review_date', 'reviewer_name', 'comments'):
            if field in d:
                updates.append(f"{field} = ?")
                params.append(d[field])
        if 'rating' in d:
            try:
                rating = int(d['rating'])
            except (TypeError, ValueError):
                conn.close()
                return jsonify({'error': 'rating must be 1-5'}), 400
            if rating not in RATING_LABELS:
                conn.close()
                return jsonify({'error': 'rating must be 1-5'}), 400
            updates.append("rating = ?"); params.append(rating)
            updates.append("rating_label = ?"); params.append(RATING_LABELS[rating])
        if 'appraisal_pct' in d:
            updates.append("appraisal_pct = ?"); params.append(float(d['appraisal_pct']))
        if 'before_salary' in d:
            updates.append("before_salary = ?"); params.append(float(d['before_salary']))
        if 'after_salary' in d:
            updates.append("after_salary = ?"); params.append(float(d['after_salary']))
        elif 'appraisal_pct' in d or 'before_salary' in d:
            updates.append("after_salary = ?")
            params.append(round(float(d.get('before_salary', row['before_salary'])) * (1 + float(d.get('appraisal_pct', row['appraisal_pct']))), 2))

        if not updates:
            conn.close()
            return jsonify({'error': 'No editable fields supplied'}), 400

        updates.append("updated_at = GETDATE()")
        params.append(appraisal_id)
        cur.execute(f"UPDATE appraisal_records SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit(); conn.close()
        audit_log('APPRAISAL_UPDATED', get_jwt_identity(), {'id': appraisal_id})
        return jsonify({'success': True, 'message': 'Appraisal updated'}), 200
    except Exception as e:
        logger.error(f"Update appraisal error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/appraisals/<int:appraisal_id>/finalize', methods=['POST'])
@jwt_required()
def finalize_appraisal(appraisal_id):
    """Lock an appraisal (status='Final')."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("UPDATE appraisal_records SET status='Final', updated_at=GETDATE() WHERE id=?",
                    (appraisal_id,))
        if cur.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Appraisal not found'}), 404
        conn.commit(); conn.close()
        audit_log('APPRAISAL_FINALIZED', get_jwt_identity(), {'id': appraisal_id})
        return jsonify({'success': True, 'message': 'Appraisal finalized'}), 200
    except Exception as e:
        logger.error(f"Finalize appraisal error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/appraisals/<int:appraisal_id>/reopen', methods=['POST'])
@jwt_required()
def reopen_appraisal(appraisal_id):
    """Re-open a finalised appraisal (Admin/MD only)."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('Admin', 'MD'):
            return jsonify({'error': 'Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("UPDATE appraisal_records SET status='Draft', updated_at=GETDATE() WHERE id=?",
                    (appraisal_id,))
        if cur.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Appraisal not found'}), 404
        conn.commit(); conn.close()
        audit_log('APPRAISAL_REOPENED', get_jwt_identity(), {'id': appraisal_id})
        return jsonify({'success': True, 'message': 'Appraisal reopened'}), 200
    except Exception as e:
        logger.error(f"Reopen appraisal error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/appraisals/<int:appraisal_id>', methods=['DELETE'])
@jwt_required()
def delete_appraisal(appraisal_id):
    """Hard delete an appraisal (Admin/MD only). Use sparingly."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('Admin', 'MD'):
            return jsonify({'error': 'Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("DELETE FROM appraisal_records WHERE id = ?", (appraisal_id,))
        deleted = cur.rowcount
        conn.commit(); conn.close()
        if deleted == 0:
            return jsonify({'error': 'Appraisal not found'}), 404
        audit_log('APPRAISAL_DELETED', get_jwt_identity(), {'id': appraisal_id})
        return jsonify({'success': True, 'message': 'Appraisal deleted'}), 200
    except Exception as e:
        logger.error(f"Delete appraisal error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== FULL & FINAL SETTLEMENT ==============

MONTHLY_SALARY_SQL = """
    SELECT e.vEmpNo AS emp, COALESCE(NULLIF(CAST(ec.nGross AS FLOAT), 0),
        (SELECT TOP 1 CAST(es.nSal AS FLOAT) FROM ESalary es WHERE es.nEmp_id = e.nEmp_id AND es.RLive = 1 AND es.nSal > 0
         ORDER BY es.nYear DESC, es.nMonth_id DESC), 0) AS gross
    FROM Employee e JOIN EmployeeCompany ec ON ec.nEmp_id = e.nEmp_id AND ec.RLive = 1
"""


def _ff_latest_monthly_gross(cursor, employee_id):
    """Full monthly salary: the one on file, else the monthly rate in the last
    payroll. Not the pay of one month, which depends on days worked and overtime."""
    cursor.execute(MONTHLY_SALARY_SQL + " WHERE e.vEmpNo = ?", (str(employee_id),))
    row = cursor.fetchone()
    return float(row['gross'] or 0) if row else 0.0


def _ff_days_worked_in_month(cursor, employee_id, year, month, last_day=None):
    """Days worked in the month up to the last working date, from the punches
    and HR's corrections. Half day = 0.5."""
    import calendar
    first = f'{year}-{month:02d}-01'
    end = str(last_day or f'{year}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}')[:10]
    days = 0.0
    for rec in get_live_attendance_days(first, end, str(employee_id)).values():
        status = str(rec['status'] or '').lower().replace('-', ' ')
        if status == 'half day':
            days += 0.5
        elif status not in ('absent', 'leave'):
            days += 1
    return days


def _ff_bonus_breakdown(cursor, employee_id, hire_date, last_working_date):
    """Build the bonus breakdown across FYs:
       - Each completed FY: full bonus (from bonus_payments if persisted, else live-compute).
       - Current incomplete FY: pro-rated bonus based on months worked.
       Returns (breakdown_list, total_pending_bonus).
    """
    breakdown = []
    total = 0.0

    if not hire_date:
        return breakdown, total

    # Decide which FY each date falls in (FY = Apr-Mar; fy_start_year = April's year).
    def fy_of(d):
        return d.year if d.month >= 4 else d.year - 1

    hire_fy = fy_of(hire_date)
    lwd_fy = fy_of(last_working_date)

    for fy in range(hire_fy, lwd_fy + 1):
        fy_apr1 = datetime(fy, 4, 1).date()
        fy_mar31 = datetime(fy + 1, 3, 31).date()
        # Effective range within this FY for this employee
        start = max(fy_apr1, hire_date)
        end = min(fy_mar31, last_working_date)
        if end < start:
            continue
        is_complete = (fy_apr1 == start and fy_mar31 == end)

        # Did we already record a bonus_payments row for this FY?
        cursor.execute("""
            SELECT id, status, ex_gratia_pct, net_amount, total_amount, earned_gross
            FROM bonus_payments WHERE employee_id = ? AND fy_start_year = ?
        """, (str(employee_id), fy))
        existing = cursor.fetchone()

        if existing and existing['status'] == 'Paid':
            # Already paid - DO NOT include in F&F pending bonus.
            breakdown.append({
                'fy_start_year': fy,
                'fy_label': f"FY {fy}-{(fy+1)%100:02d}",
                'completed_fy': is_complete,
                'months_in_range': _months_between(start, end),
                'earned_gross': float(existing['earned_gross']),
                'ex_gratia_pct': float(existing['ex_gratia_pct']),
                'amount': 0.0,
                'note': 'Already Paid via Bonus Module — excluded',
                'paid': True,
            })
            continue

        # Compute earned_gross for the [start, end] window from ESalary.
        cursor.execute("""
            SELECT ISNULL(SUM(es.nEarned), 0) AS earned
            FROM ESalary es
            JOIN Employee e ON e.nEmp_id = es.nEmp_id
            WHERE e.vEmpNo = ? AND es.RLive = 1
              AND ((es.nYear = ? AND es.nMonth_id >= ?) OR
                   (es.nYear > ? AND es.nYear < ?) OR
                   (es.nYear = ? AND es.nMonth_id <= ?))
        """, (str(employee_id),
              start.year, start.month,
              start.year, end.year,
              end.year, end.month))
        eg_row = cursor.fetchone()
        earned = float(eg_row['earned'] or 0) if eg_row else 0.0

        # Apply Ex Gratia % from persisted draft if any, else 0
        ex_gratia_pct = float(existing['ex_gratia_pct']) if existing else 0.0
        rate = BONUS_PCT_FIXED + ex_gratia_pct
        amount = round(earned * rate, 0)

        months = _months_between(start, end)
        breakdown.append({
            'fy_start_year': fy,
            'fy_label': f"FY {fy}-{(fy+1)%100:02d}",
            'completed_fy': is_complete,
            'months_in_range': months,
            'earned_gross': earned,
            'ex_gratia_pct': ex_gratia_pct,
            'rate_applied': rate,
            'amount': amount,
            'paid': False,
            'note': 'Full year' if is_complete else f"Pro-rated ({months} months)",
        })
        total += amount

    return breakdown, total


def _months_between(d1, d2):
    """Number of whole/partial months between two dates (inclusive).
       Used for pro-ration logging — simple month-count, not day-weighted."""
    if d2 < d1:
        return 0
    months = (d2.year - d1.year) * 12 + (d2.month - d1.month) + 1
    return max(0, months)


def _ff_unused_el(cursor, employee_id, year=None):
    """Read leave_balances.el_available for the latest leave_year for this employee."""
    if year is None:
        year = datetime.now().year
    cursor.execute("""
        SELECT TOP 1 ISNULL(el_available, 0) AS el_available
        FROM leave_balances
        WHERE employee_id = ? AND leave_year <= ?
        ORDER BY leave_year DESC
    """, (str(employee_id), year))
    row = cursor.fetchone()
    return float(row['el_available'] or 0) if row else 0.0


@app.route('/api/hr/settlement/<employee_id>/compute', methods=['GET'])
@jwt_required()
def compute_ff_settlement(employee_id):
    """Compute (preview only — no DB write) a Full & Final settlement for the employee.
       Query params: resignation_date, last_working_date (both YYYY-MM-DD)."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        rd_s = request.args.get('resignation_date')
        lwd_s = request.args.get('last_working_date')
        if not rd_s or not lwd_s:
            return jsonify({'error': 'resignation_date and last_working_date required (YYYY-MM-DD)'}), 400
        try:
            rd = datetime.strptime(rd_s, '%Y-%m-%d').date()
            lwd = datetime.strptime(lwd_s, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Dates must be YYYY-MM-DD'}), 400
        if lwd < rd:
            return jsonify({'error': 'last_working_date must be on or after resignation_date'}), 400

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()

        # Verify employee exists
        cur.execute("""
            SELECT u.employee_id, u.full_name, u.department, u.position AS designation,
                   u.employee_category AS category, u.hire_date,
                   e.Live AS employee_live
            FROM users u
            LEFT JOIN Employee e ON e.vEmpNo = u.employee_id
            WHERE u.employee_id = ?
        """, (str(employee_id),))
        emp = cur.fetchone()
        if not emp:
            conn.close()
            return jsonify({'error': f'employee {employee_id} not found'}), 404

        hire_date = emp['hire_date']
        if isinstance(hire_date, str):
            try: hire_date = datetime.strptime(hire_date, '%Y-%m-%d').date()
            except Exception: hire_date = None

        # 1. Pending Salary
        monthly_gross = _ff_latest_monthly_gross(cur, employee_id)
        days_worked = _ff_days_worked_in_month(cur, employee_id, lwd.year, lwd.month, lwd)
        pending_salary = round((monthly_gross / 26.0) * days_worked, 2) if monthly_gross else 0.0

        # 2. Pending Bonus breakdown
        breakdown, pending_bonus_total = _ff_bonus_breakdown(cur, employee_id, hire_date, lwd)

        # 3. EL Encashment
        unused_el = _ff_unused_el(cur, employee_id)
        el_encashment = round(unused_el * (monthly_gross / 26.0), 2) if monthly_gross else 0.0

        # 4. Deductions (existing values from Employee table, if any)
        cur.execute("""
            SELECT ISNULL(nIDDebit,0) AS id_debit, ISNULL(nUniformDebit,0) AS uni_debit,
                   ISNULL(nOthDebit,0) AS oth_debit, ISNULL(nRefund,0) AS refund
            FROM Employee WHERE vEmpNo = ?
        """, (str(employee_id),))
        debits_row = cur.fetchone()
        id_debit = float(debits_row['id_debit']) if debits_row else 0
        uni_debit = float(debits_row['uni_debit']) if debits_row else 0
        oth_debit = float(debits_row['oth_debit']) if debits_row else 0
        refund = float(debits_row['refund']) if debits_row else 0

        net_payable = round(
            pending_salary + pending_bonus_total + el_encashment
            - id_debit - uni_debit - oth_debit + refund,
            2,
        )

        conn.close()

        return jsonify({
            'employee': {
                'employee_id': emp['employee_id'],
                'full_name': emp['full_name'],
                'department': emp['department'],
                'designation': emp['designation'],
                'category': emp['category'],
                'hire_date': str(hire_date) if hire_date else None,
                'is_live_in_employee_table': bool(emp['employee_live']),
            },
            'resignation_date': rd_s,
            'last_working_date': lwd_s,
            'pending_salary': {
                'monthly_gross': monthly_gross,
                'days_worked': days_worked,
                'amount': pending_salary,
                'formula': '(monthly_gross / 26) * days_worked',
            },
            'pending_bonus': {
                'breakdown': breakdown,
                'total': pending_bonus_total,
            },
            'el_encashment': {
                'unused_days': unused_el,
                'amount': el_encashment,
                'formula': 'unused_el_days * (monthly_gross / 26)',
            },
            'deductions': {
                'id_card_debit': id_debit,
                'uniform_debit': uni_debit,
                'other_debit': oth_debit,
                'refund_amount': refund,
            },
            'net_payable': net_payable,
        }), 200

    except Exception as e:
        logger.error(f"Compute F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement', methods=['POST'])
@jwt_required()
def save_ff_settlement():
    """Save a computed F&F (frozen snapshot). Body mirrors compute response
       plus optional overrides for deductions, refund, and notes."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        d = request.get_json() or {}
        emp_id = str(d.get('employee_id', '')).strip()
        rd_s = d.get('resignation_date')
        lwd_s = d.get('last_working_date')
        if not emp_id or not rd_s or not lwd_s:
            return jsonify({'error': 'employee_id, resignation_date, last_working_date required'}), 400

        monthly_gross = float(d.get('monthly_gross') or 0)
        days_worked = float(d.get('days_worked') or 0)
        pending_salary = float(d.get('pending_salary') or 0)
        bonus_breakdown = d.get('bonus_breakdown') or []
        pending_bonus_total = float(d.get('pending_bonus_total') or 0)
        unused_el = float(d.get('unused_el_days') or 0)
        el_encashment = float(d.get('el_encashment') or 0)
        id_debit = float(d.get('id_card_debit') or 0)
        uni_debit = float(d.get('uniform_debit') or 0)
        oth_debit = float(d.get('other_debit') or 0)
        refund = float(d.get('refund_amount') or 0)
        notes = d.get('notes')

        # Server recomputes net_payable to avoid trusting client math
        net_payable = round(
            pending_salary + pending_bonus_total + el_encashment
            - id_debit - uni_debit - oth_debit + refund,
            2,
        )

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        import json as _json
        cur.execute("""
            INSERT INTO final_settlements
              (employee_id, resignation_date, last_working_date,
               monthly_gross, days_worked, pending_salary,
               bonus_breakdown_json, pending_bonus_total,
               unused_el_days, el_encashment,
               id_card_debit, uniform_debit, other_debit, refund_amount,
               net_payable, status, notes, created_by)
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Draft', ?, ?)
        """, (emp_id, rd_s, lwd_s, monthly_gross, days_worked, pending_salary,
              _json.dumps(bonus_breakdown, default=str), pending_bonus_total,
              unused_el, el_encashment,
              id_debit, uni_debit, oth_debit, refund,
              net_payable, notes, get_jwt_identity()))
        row = cur.fetchone()
        new_id = row['id'] if row else None
        conn.commit(); conn.close()

        audit_log('FF_SAVED', get_jwt_identity(), {
            'id': new_id, 'employee_id': emp_id, 'net_payable': net_payable,
        })
        return jsonify({'success': True, 'id': new_id, 'net_payable': net_payable,
                        'message': 'F&F settlement saved (Draft)'}), 201
    except Exception as e:
        logger.error(f"Save F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement', methods=['GET'])
@jwt_required()
def list_ff_settlements():
    """List saved F&Fs. Filter by ?employee_id=... or ?status=...."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403

        emp_id = request.args.get('employee_id', '').strip()
        status = request.args.get('status', '').strip()
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        clauses = []
        params = []
        if emp_id:
            clauses.append("fs.employee_id = ?"); params.append(emp_id)
        if status:
            clauses.append("fs.status = ?"); params.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        cur.execute(f"""
            SELECT fs.id, fs.employee_id, u.full_name, fs.resignation_date, fs.last_working_date,
                   fs.pending_salary, fs.pending_bonus_total, fs.el_encashment,
                   fs.id_card_debit, fs.uniform_debit, fs.other_debit, fs.refund_amount,
                   fs.net_payable, fs.status, fs.created_by, fs.created_at
            FROM final_settlements fs
            LEFT JOIN users u ON u.employee_id = fs.employee_id
            {where}
            ORDER BY fs.created_at DESC
        """, params)
        rows = cur.fetchall()
        conn.close()
        data = [{
            'id': r['id'],
            'employee_id': r['employee_id'],
            'employee_name': r['full_name'],
            'resignation_date': str(r['resignation_date']) if r['resignation_date'] else None,
            'last_working_date': str(r['last_working_date']) if r['last_working_date'] else None,
            'pending_salary': float(r['pending_salary']),
            'pending_bonus_total': float(r['pending_bonus_total']),
            'el_encashment': float(r['el_encashment']),
            'id_card_debit': float(r['id_card_debit']),
            'uniform_debit': float(r['uniform_debit']),
            'other_debit': float(r['other_debit']),
            'refund_amount': float(r['refund_amount']),
            'net_payable': float(r['net_payable']),
            'status': r['status'],
            'created_by': r['created_by'],
            'created_at': str(r['created_at']) if r['created_at'] else None,
        } for r in rows]
        return jsonify({'settlements': data, 'count': len(data)}), 200
    except Exception as e:
        logger.error(f"List F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement/<int:settlement_id>', methods=['GET'])
@jwt_required()
def get_ff_settlement(settlement_id):
    """Get one settlement with the bonus breakdown JSON expanded."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("""
            SELECT fs.*, u.full_name FROM final_settlements fs
            LEFT JOIN users u ON u.employee_id = fs.employee_id
            WHERE fs.id = ?
        """, (settlement_id,))
        r = cur.fetchone()
        conn.close()
        if not r:
            return jsonify({'error': 'Settlement not found'}), 404
        breakdown = []
        if r['bonus_breakdown_json']:
            import json as _json
            try: breakdown = _json.loads(r['bonus_breakdown_json'])
            except Exception: breakdown = []
        return jsonify({
            'id': r['id'],
            'employee_id': r['employee_id'],
            'employee_name': r['full_name'],
            'resignation_date': str(r['resignation_date']) if r['resignation_date'] else None,
            'last_working_date': str(r['last_working_date']) if r['last_working_date'] else None,
            'monthly_gross': float(r['monthly_gross']),
            'days_worked': float(r['days_worked']),
            'pending_salary': float(r['pending_salary']),
            'bonus_breakdown': breakdown,
            'pending_bonus_total': float(r['pending_bonus_total']),
            'unused_el_days': float(r['unused_el_days']),
            'el_encashment': float(r['el_encashment']),
            'id_card_debit': float(r['id_card_debit']),
            'uniform_debit': float(r['uniform_debit']),
            'other_debit': float(r['other_debit']),
            'refund_amount': float(r['refund_amount']),
            'net_payable': float(r['net_payable']),
            'status': r['status'],
            'notes': r['notes'],
            'created_by': r['created_by'],
            'created_at': str(r['created_at']) if r['created_at'] else None,
        }), 200
    except Exception as e:
        logger.error(f"Get F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement/<int:settlement_id>', methods=['PUT'])
@jwt_required()
def update_ff_settlement(settlement_id):
    """Edit deductions / refund / notes on a Draft F&F. Recomputes net_payable."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403
        d = request.get_json() or {}
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("""
            SELECT status, pending_salary, pending_bonus_total, el_encashment,
                   id_card_debit, uniform_debit, other_debit, refund_amount
            FROM final_settlements WHERE id = ?
        """, (settlement_id,))
        r = cur.fetchone()
        if not r:
            conn.close()
            return jsonify({'error': 'Settlement not found'}), 404
        if r['status'] != 'Draft':
            conn.close()
            return jsonify({'error': f'Cannot edit (status={r["status"]})'}), 409

        id_debit = float(d.get('id_card_debit', r['id_card_debit']))
        uni_debit = float(d.get('uniform_debit', r['uniform_debit']))
        oth_debit = float(d.get('other_debit', r['other_debit']))
        refund = float(d.get('refund_amount', r['refund_amount']))
        notes = d.get('notes', None)

        net = round(
            float(r['pending_salary']) + float(r['pending_bonus_total']) + float(r['el_encashment'])
            - id_debit - uni_debit - oth_debit + refund,
            2,
        )

        cur.execute("""
            UPDATE final_settlements
            SET id_card_debit=?, uniform_debit=?, other_debit=?, refund_amount=?,
                net_payable=?, notes=COALESCE(?, notes), updated_at=GETDATE()
            WHERE id=?
        """, (id_debit, uni_debit, oth_debit, refund, net, notes, settlement_id))
        conn.commit(); conn.close()
        audit_log('FF_UPDATED', get_jwt_identity(), {'id': settlement_id, 'net_payable': net})
        return jsonify({'success': True, 'net_payable': net, 'message': 'Settlement updated'}), 200
    except Exception as e:
        logger.error(f"Update F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement/<int:settlement_id>/approve', methods=['POST'])
@jwt_required()
def approve_ff_settlement(settlement_id):
    """Move Draft -> Approved. Admin/HR/MD."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("UPDATE final_settlements SET status='Approved', updated_at=GETDATE() WHERE id=? AND status='Draft'",
                    (settlement_id,))
        ok = cur.rowcount > 0
        conn.commit(); conn.close()
        if not ok:
            return jsonify({'error': 'Settlement not found or not in Draft status'}), 404
        audit_log('FF_APPROVED', get_jwt_identity(), {'id': settlement_id})
        return jsonify({'success': True, 'message': 'Settlement approved'}), 200
    except Exception as e:
        logger.error(f"Approve F&F error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/settlement/<int:settlement_id>/pay', methods=['POST'])
@jwt_required()
def pay_ff_settlement(settlement_id):
    """Move Approved -> Paid (terminal). Also flips Employee.nFFEli=1."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'HR/Admin/MD only'}), 403
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'DB connection failed'}), 500
        cur = conn.cursor()
        cur.execute("""
            SELECT employee_id, status FROM final_settlements WHERE id=?
        """, (settlement_id,))
        r = cur.fetchone()
        if not r:
            conn.close()
            return jsonify({'error': 'Settlement not found'}), 404
        if r['status'] != 'Approved':
            conn.close()
            return jsonify({'error': f'Must be Approved before Pay (current: {r["status"]})'}), 409

        cur.execute("UPDATE final_settlements SET status='Paid', updated_at=GETDATE() WHERE id=?",
                    (settlement_id,))
        # Mark F&F eligibility on Employee table for downstream reporting
        cur.execute("UPDATE Employee SET nFFEli = 1 WHERE vEmpNo = ?", (r['employee_id'],))
        conn.commit(); conn.close()
        audit_log('FF_PAID', get_jwt_identity(), {'id': settlement_id, 'employee_id': r['employee_id']})
        return jsonify({'success': True, 'message': 'Settlement marked Paid'}), 200
    except Exception as e:
        logger.error(f"Pay F&F error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== PUNCH IN/OUT DATA ENDPOINTS ==============

@app.route('/api/punch-records', methods=['GET'])
@jwt_required()
def get_punch_records():
    """
    Get punch in/out records from etimetracklite1.DeviceLogs_MM_YYYY tables
    Employee: Get own records only
    HR/Admin: Get all records with optional filters
    
    Query Parameters:
    - employee_id: Filter by employee (HR/Admin only)
    - date_from: Start date (YYYY-MM-DD)
    - date_to: End date (YYYY-MM-DD)
    - limit: Number of records to return (default: 50)
    """
    try:
        from datetime import datetime, timedelta
        from engine.Db_connection import get_punch_table_name
        
        current_user = get_jwt_identity()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id, role FROM users WHERE username = ?", (current_user,))
        user_data = cursor.fetchone()
        
        if not user_data:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        user_employee_id = user_data['employee_id']
        user_role = user_data['role']
        
        # Parse query parameters
        filter_employee_id = request.args.get('employee_id')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        limit = request.args.get('limit', 50, type=int)
        
        # Access control: Employees can only see their own records
        if user_role == 'Employee':
            filter_employee_id = user_employee_id
        
        # Connect to etimetracklite1
        checkinout_conn = get_checkinout_db_connection()
        if not checkinout_conn:
            conn.close()
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        checkinout_cursor = checkinout_conn.cursor()
        
        # Determine which month's table to query
        if date_from:
            query_date = datetime.strptime(date_from, '%Y-%m-%d')
        else:
            query_date = datetime.now()
        
        table_name = get_punch_table_name(query_date.year, query_date.month)
        
        # Check if table exists
        checkinout_cursor.execute(f"""
            SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'
        """)
        if not checkinout_cursor.fetchone():
            conn.close()
            checkinout_conn.close()
            return jsonify({'success': True, 'records': [], 'total': 0, 'message': f'No punch data for {query_date.strftime("%B %Y")}'})
        
        # Build query - DeviceLogs columns: UserId, LogDate, Direction
        query = f"""
            SELECT TOP {limit}
                DeviceLogId as id,
                UserId as employee_id,
                LogDate as punch_datetime,
                Direction as direction,
                CAST(LogDate AS DATE) as punch_date,
                CAST(LogDate AS TIME) as punch_time
            FROM [{table_name}]
            WHERE 1=1
        """
        params = []
        
        if filter_employee_id:
            query += " AND UserId = ?"
            params.append(filter_employee_id)
        
        if date_from:
            query += " AND CAST(LogDate AS DATE) >= ?"
            params.append(date_from)
        
        if date_to:
            query += " AND CAST(LogDate AS DATE) <= ?"
            params.append(date_to)
        
        query += " ORDER BY LogDate DESC"
        
        checkinout_cursor.execute(query, params)
        rows = checkinout_cursor.fetchall()
        
        # Get all unique employee IDs to fetch their details
        employee_ids = list(set(str(row['employee_id']) for row in rows))
        employee_details = {}
        
        if employee_ids:
            # Fetch employee details from HR database
            placeholders = ','.join(['?' for _ in employee_ids])
            cursor.execute(f"""
                SELECT employee_id, full_name, department, employee_category 
                FROM users 
                WHERE employee_id IN ({placeholders})
            """, employee_ids)
            emp_rows = cursor.fetchall()
            for emp in emp_rows:
                employee_details[str(emp['employee_id'])] = {
                    'employee_name': emp['full_name'] or 'Unknown',
                    'department': emp['department'] or 'N/A',
                    'employee_category': emp['employee_category'] or 'N/A'
                }
        
        # Process rows - include employee details
        punch_records = []
        for row in rows:
            emp_id = str(row['employee_id'])
            emp_info = employee_details.get(emp_id, {
                'employee_name': 'Unknown',
                'department': 'N/A',
                'employee_category': 'N/A'
            })
            # DeviceLogs stores Direction as int: 0=IN, 1=OUT (same as Deeproots)
            raw_direction = row['direction']
            if raw_direction == 0 or raw_direction == '0' or (isinstance(raw_direction, str) and raw_direction.lower() == 'in'):
                direction = 'in'
            elif raw_direction == 1 or raw_direction == '1' or (isinstance(raw_direction, str) and raw_direction.lower() == 'out'):
                direction = 'out'
            else:
                direction = 'in'  # default to IN if unknown
            punch_records.append({
                'id': row['id'],
                'employee_id': emp_id,
                'punch_date': str(row['punch_date']),
                'punch_time': str(row['punch_time']),
                'direction': direction,
                'column_name': 'Punch In' if direction == 'in' else 'Punch Out',
                'punch_datetime': str(row['punch_datetime']),
                'employee_name': emp_info['employee_name'],
                'department': emp_info['department'],
                'employee_category': emp_info['employee_category']
            })
        
        checkinout_conn.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'records': punch_records,
            'total': len(punch_records),
            'table': table_name
        })
        
    except Exception as e:
        logger.error(f"Fetch punch records error: {e}", extra={'user': current_user, 'ip': get_client_ip(), 'endpoint': '/api/punch-records'})
        return jsonify({'error': str(e)}), 500


@app.route('/api/punch-records/summary', methods=['GET'])
@jwt_required()
def get_punch_summary():
    """
    Get summary statistics of punch records for current user or all employees
    Shows present/absent days, total hours, etc.
    """
    try:
        from datetime import datetime
        from engine.Db_connection import get_punch_table_name
        
        current_user = get_jwt_identity()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id, role FROM users WHERE username = ?", (current_user,))
        user_data = cursor.fetchone()
        
        if not user_data:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        user_employee_id = user_data['employee_id']
        user_role = user_data['role']
        
        # Connect to etimetracklite1
        checkinout_conn = get_checkinout_db_connection()
        if not checkinout_conn:
            conn.close()
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        checkinout_cursor = checkinout_conn.cursor()
        
        # Get current month table
        now = datetime.now()
        table_name = get_punch_table_name(now.year, now.month)
        current_month = now.strftime('%Y-%m')
        
        # Check if table exists
        checkinout_cursor.execute(f"""
            SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'
        """)
        if not checkinout_cursor.fetchone():
            conn.close()
            checkinout_conn.close()
            return jsonify({
                'success': True,
                'summary': {
                    'total_punches': 0,
                    'unique_days': 0,
                    'month': current_month,
                    'message': f'No punch data for {now.strftime("%B %Y")}'
                }
            })
        
        if user_role == 'Employee':
            # Employee sees only their own summary
            checkinout_cursor.execute(f"""
                SELECT 
                    COUNT(*) as total_punches,
                    COUNT(DISTINCT CAST(LogDate AS DATE)) as unique_days,
                    MIN(LogDate) as first_punch,
                    MAX(LogDate) as last_punch
                FROM [{table_name}]
                WHERE UserId = ?
            """, (user_employee_id,))
        else:
            # HR/Admin sees organization summary
            checkinout_cursor.execute(f"""
                SELECT 
                    COUNT(DISTINCT UserId) as total_employees,
                    COUNT(*) as total_punches,
                    COUNT(DISTINCT CAST(LogDate AS DATE)) as unique_days
                FROM [{table_name}]
            """)
        
        result = checkinout_cursor.fetchone()
        
        checkinout_conn.close()
        conn.close()
        
        if user_role == 'Employee':
            summary = {
                'total_punches': result['total_punches'] or 0,
                'unique_days': result['unique_days'] or 0,
                'first_punch': str(result['first_punch']) if result['first_punch'] else None,
                'last_punch': str(result['last_punch']) if result['last_punch'] else None,
                'month': current_month
            }
        else:
            summary = {
                'total_employees': result['total_employees'] or 0,
                'total_punches': result['total_punches'] or 0,
                'unique_days': result['unique_days'] or 0,
                'month': current_month
            }
        
        return jsonify({
            'success': True,
            'summary': summary,
            'table': table_name
        })
        
    except Exception as e:
        logger.error(f"Fetch punch summary error: {e}", extra={'user': current_user, 'ip': get_client_ip(), 'endpoint': '/api/punch-records/summary'})
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/punch-sync', methods=['POST'])
@jwt_required()
def sync_punch_data():
    """
    Sync punch data from etimetracklite1 to local attendance table (Deeproots DayProcess method)
    Calculates OT based on shift hours and thresholds
    
    POST Body:
    - date: Date to sync (YYYY-MM-DD), defaults to yesterday
    - month: Sync entire month (YYYY-MM format)
    """
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized - HR/Admin only'}), 403
        
        from sync_punch_ot import sync_punch_for_date, sync_punch_for_month
        
        data = request.get_json() or {}
        target_date = data.get('date')
        target_month = data.get('month')
        
        if target_month:
            # Sync entire month
            try:
                year, month = map(int, target_month.split('-'))
                results = sync_punch_for_month(year, month)
                
                return jsonify({
                    'success': True,
                    'message': f'Synced {results["processed"]} records for {target_month}',
                    'results': results
                }), 200
            except ValueError:
                return jsonify({'error': 'Invalid month format. Use YYYY-MM'}), 400
        else:
            # Sync single date (defaults to yesterday if not provided)
            results = sync_punch_for_date(target_date)
            
            if 'error' in results:
                return jsonify({'error': results['error']}), 400
            
            return jsonify({
                'success': True,
                'message': f'Synced {results["processed"]} records',
                'results': results
            }), 200
            
    except Exception as e:
        logger.error(f"Punch sync error: {e}")
        return jsonify({'error': f'Sync failed: {str(e)}'}), 500


@app.route('/api/punch-records/checkin', methods=['POST'])
@jwt_required()
def punch_check_in():
    """Employee check-in (punch in)"""
    try:
        current_user = get_jwt_identity()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id, full_name FROM users WHERE username = ?", (current_user,))
        user_data = cursor.fetchone()
        
        if not user_data:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user_data['employee_id']
        employee_name = user_data['full_name']
        
        # Connect to CheckInOut_DB
        checkinout_conn = get_checkinout_db_connection()
        if not checkinout_conn:
            conn.close()
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        checkinout_cursor = checkinout_conn.cursor()
        
        # Check if already checked in today
        from datetime import datetime
        today = datetime.now().strftime('%Y-%m-%d')
        current_time = datetime.now().strftime('%H:%M:%S')
        
        checkinout_cursor.execute("""
            SELECT id, punch_in_time FROM Punch_Tym
            WHERE employee_id = ? AND punch_date = ?
        """, (employee_id, today))
        
        existing = checkinout_cursor.fetchone()
        
        if existing and existing[1]:
            checkinout_conn.close()
            conn.close()
            return jsonify({
                'error': 'Already checked in today',
                'punch_in_time': existing[1]
            }), 400
        
        # Determine if late (assuming 8:30 AM is the cutoff)
        late_entry = 1 if current_time > '08:30:00' else 0
        
        if existing:
            # Update existing record
            checkinout_cursor.execute("""
                UPDATE Punch_Tym
                SET punch_in_time = ?, late_entry = ?, updated_at = ?
                WHERE id = ?
            """, (current_time, late_entry, datetime.now().isoformat(), existing[0]))
        else:
            # Create new record
            checkinout_cursor.execute("""
                INSERT INTO Punch_Tym 
                (employee_id, employee_name, punch_date, punch_in_time, status, late_entry)
                VALUES (?, ?, ?, ?, 'Present', ?)
            """, (employee_id, employee_name, today, current_time, late_entry))
        
        checkinout_conn.commit()
        checkinout_conn.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Checked in successfully',
            'punch_in_time': current_time,
            'late_entry': late_entry == 1,
            'date': today
        }), 200
        
    except Exception as e:
        logger.error(f"Punch check-in error: {e}", extra={'user': current_user, 'ip': get_client_ip(), 'endpoint': '/api/punch-records/checkin'})
        return jsonify({'error': str(e)}), 500


@app.route('/api/punch-records/checkout', methods=['POST'])
@jwt_required()
def punch_check_out():
    """Employee check-out (punch out)"""
    try:
        current_user = get_jwt_identity()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (current_user,))
        user_data = cursor.fetchone()
        
        if not user_data:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user_data['employee_id']
        
        # Connect to CheckInOut_DB
        checkinout_conn = get_checkinout_db_connection()
        if not checkinout_conn:
            conn.close()
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        checkinout_cursor = checkinout_conn.cursor()
        
        # Get today's check-in record
        from datetime import datetime
        today = datetime.now().strftime('%Y-%m-%d')
        current_time = datetime.now().strftime('%H:%M:%S')
        
        checkinout_cursor.execute("""
            SELECT id, punch_in_time, punch_out_time FROM Punch_Tym
            WHERE employee_id = ? AND punch_date = ?
        """, (employee_id, today))
        
        record = checkinout_cursor.fetchone()
        
        if not record:
            checkinout_conn.close()
            conn.close()
            return jsonify({'error': 'No check-in record found for today. Please check in first.'}), 400
        
        if not record[1]:
            checkinout_conn.close()
            conn.close()
            return jsonify({'error': 'No check-in time found. Please check in first.'}), 400
        
        if record[2]:
            checkinout_conn.close()
            conn.close()
            return jsonify({
                'error': 'Already checked out today',
                'punch_out_time': record[2]
            }), 400
        
        # Calculate total hours
        punch_in = datetime.strptime(record[1], '%H:%M:%S')
        punch_out = datetime.strptime(current_time, '%H:%M:%S')
        total_seconds = (punch_out - punch_in).total_seconds()
        total_hours = round(total_seconds / 3600, 2)
        
        # Determine early exit (assuming 5:00 PM is standard)
        early_exit = 1 if current_time < '17:00:00' else 0
        
        # Calculate overtime (if worked more than 9 hours)
        overtime_hours = max(0, total_hours - 9)
        
        # Update record
        checkinout_cursor.execute("""
            UPDATE Punch_Tym
            SET punch_out_time = ?, total_hours = ?, early_exit = ?, 
                overtime_hours = ?, updated_at = ?
            WHERE id = ?
        """, (current_time, total_hours, early_exit, overtime_hours, 
              datetime.now().isoformat(), record[0]))
        
        checkinout_conn.commit()
        checkinout_conn.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Checked out successfully',
            'punch_in_time': record[1],
            'punch_out_time': current_time,
            'total_hours': total_hours,
            'overtime_hours': overtime_hours,
            'early_exit': early_exit == 1,
            'date': today
        }), 200
        
    except Exception as e:
        logger.error(f"Punch check-out error: {e}", extra={'user': current_user, 'ip': get_client_ip(), 'endpoint': '/api/punch-records/checkout'})
        return jsonify({'error': str(e)}), 500


@app.route('/api/punch-records/today', methods=['GET'])
@jwt_required()
def get_today_punch():
    """Get today's punch record for current user"""
    try:
        current_user = get_jwt_identity()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT employee_id FROM users WHERE username = ?", (current_user,))
        user_data = cursor.fetchone()
        
        if not user_data:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        employee_id = user_data['employee_id']
        
        # Connect to CheckInOut_DB
        checkinout_conn = get_checkinout_db_connection()
        if not checkinout_conn:
            conn.close()
            return jsonify({'error': 'Could not connect to punch records database'}), 500
        
        checkinout_cursor = checkinout_conn.cursor()
        
        # Get today's record
        
        today = datetime.now().strftime('%Y-%m-%d')
        
        checkinout_cursor.execute("""
            SELECT * FROM Punch_Tym
            WHERE employee_id = ? AND punch_date = ?
        """, (employee_id, today))
        
        record = checkinout_cursor.fetchone()
        
        checkinout_conn.close()
        conn.close()
        
        if record:
            return jsonify({
                'success': True,
                'record': {
                    'id': record['id'],
                    'employee_id': record['employee_id'],
                    'employee_name': record['employee_name'],
                    'punch_date': record['punch_date'],
                    'punch_in_time': record['punch_in_time'],
                    'punch_out_time': record['punch_out_time'],
                    'total_hours': record['total_hours'],
                    'status': record['status'],
                    'late_entry': record['late_entry'],
                    'early_exit': record['early_exit'],
                    'overtime_hours': record['overtime_hours']
                }
            })
        else:
            return jsonify({
                'success': True,
                'record': None,
                'message': 'No punch record for today'
            })
        
    except Exception as e:
        logger.error(f"Get today punch error: {e}", extra={'user': current_user, 'ip': get_client_ip(), 'endpoint': '/api/punch-records/today'})
        return jsonify({'error': str(e)}), 500


# ============== ATTENDANCE REGULARISATION + OT ENTRY ==============

@app.route('/api/hr/attendance-regularisation/roster', methods=['GET'])
@jwt_required()
def get_regularisation_roster():
    """Roster of ALL active employees for a given date with their current
    attendance row (if any). Lets HR regularise anyone — not just those with
    biometric punches. Optional ?department= and ?search= filters."""
    try:
        claims = get_jwt()
        if claims.get('role') not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        date = request.args.get('date')
        if not date:
            date = datetime.now().strftime('%Y-%m-%d')
        department = request.args.get('department', '').strip()
        search = request.args.get('search', '').strip()

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cur = conn.cursor()

        q = """
            SELECT u.employee_id, u.full_name, u.department, u.position,
                   u.employee_category,
                   a.id AS att_id, a.clock_in, a.clock_out, a.status, a.hours_worked
            FROM users u
            LEFT JOIN attendance a
                   ON a.employee_id = u.employee_id AND a.date = ?
            WHERE u.role = 'Employee' AND u.is_active = 1
        """
        params = [date]
        if department:
            q += " AND u.department = ?"; params.append(department)
        if search:
            q += " AND (u.full_name LIKE ? OR u.employee_id LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%'])
        q += " ORDER BY u.full_name"

        cur.execute(q, params)
        rows = cur.fetchall()
        conn.close()

        live = get_live_attendance_days(date, date)
        roster = []
        for r in rows:
            day = live.get((str(r['employee_id']).strip(), date), {})
            roster.append({
                'employee_id': r['employee_id'],
                'full_name': r['full_name'],
                'department': r['department'] or '',
                'position': r['position'] or '',
                'category': r['employee_category'] or '',
                'attendance_id': r['att_id'],
                'clock_in': day.get('clock_in'),
                'clock_out': day.get('clock_out'),
                'status': day.get('status') or 'No Record',
                'hours_worked': day.get('hours_worked') or None,
            })

        return jsonify({'date': date, 'roster': roster, 'count': len(roster)}), 200
    except Exception as e:
        logger.error(f"Regularisation roster error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/attendance-regularisation', methods=['GET'])
@jwt_required()
def get_attendance_regularisation():
    """List attendance regularisation records"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        employee_id = request.args.get('employee_id')

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()

        query = """
            SELECT ar.*, u.full_name, u.department
            FROM attendance_regularisation ar
            LEFT JOIN users u ON ar.employee_id = u.employee_id
            WHERE 1=1
        """
        params = []

        if date_from:
            query += " AND ar.date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND ar.date <= ?"
            params.append(date_to)
        if employee_id:
            query += " AND ar.employee_id = ?"
            params.append(employee_id)

        query += " ORDER BY ar.created_at DESC"
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        records = []
        for r in rows:
            records.append({
                'id': r['id'],
                'employee_id': r['employee_id'],
                'full_name': r['full_name'] or '',
                'department': r['department'] or '',
                'date': str(r['date']),
                'original_clock_in': str(r['original_clock_in']) if r['original_clock_in'] else None,
                'original_clock_out': str(r['original_clock_out']) if r['original_clock_out'] else None,
                'corrected_clock_in': str(r['corrected_clock_in']) if r['corrected_clock_in'] else None,
                'corrected_clock_out': str(r['corrected_clock_out']) if r['corrected_clock_out'] else None,
                'original_status': r['original_status'],
                'corrected_status': r['corrected_status'],
                'corrected_hours_worked': float(r['corrected_hours_worked']) if r['corrected_hours_worked'] else None,
                'reason': r['reason'],
                'applied_by': r['applied_by'],
                'created_at': str(r['created_at']),
            })

        return jsonify({'success': True, 'records': records}), 200

    except Exception as e:
        logger.error(f"Get attendance regularisation error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/attendance-regularisation', methods=['POST'])
@jwt_required()
def apply_attendance_regularisation():
    """Apply attendance correction and update the attendance table"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        employee_id = data.get('employee_id')
        att_date = data.get('date')
        corrected_clock_in = data.get('corrected_clock_in')
        corrected_clock_out = data.get('corrected_clock_out')
        corrected_status = data.get('corrected_status', 'Present')
        reason = data.get('reason', '').strip()

        if not employee_id or not att_date:
            return jsonify({'error': 'Employee ID and date are required'}), 400
        if not reason:
            return jsonify({'error': 'Reason is required for regularisation'}), 400

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()

        # Fetch current attendance record
        cursor.execute("""
            SELECT id, clock_in, clock_out, status, hours_worked
            FROM attendance WHERE employee_id = ? AND date = ?
        """, (employee_id, att_date))
        existing = cursor.fetchone()

        original_clock_in = existing['clock_in'] if existing else None
        original_clock_out = existing['clock_out'] if existing else None
        original_status = existing['status'] if existing else None

        # Calculate corrected hours worked
        corrected_hours = None
        if corrected_clock_in and corrected_clock_out:
            from datetime import datetime as dt
            try:
                ci = dt.strptime(corrected_clock_in, '%H:%M')
                co = dt.strptime(corrected_clock_out, '%H:%M')
                diff = (co - ci).total_seconds() / 3600
                corrected_hours = round(diff % 24, 2)
            except ValueError:
                pass

        # Log the regularisation
        cursor.execute("""
            INSERT INTO attendance_regularisation
            (employee_id, date, original_clock_in, original_clock_out,
             corrected_clock_in, corrected_clock_out, original_status,
             corrected_status, corrected_hours_worked, reason, applied_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (employee_id, att_date, 
              str(original_clock_in) if original_clock_in else None,
              str(original_clock_out) if original_clock_out else None,
              corrected_clock_in, corrected_clock_out,
              original_status, corrected_status, corrected_hours, reason, username))

        # Update or insert attendance record
        if existing:
            update_parts = ["status = ?", "updated_at = GETDATE()"]
            update_params = [corrected_status]
            if corrected_clock_in:
                update_parts.append("clock_in = ?")
                update_params.append(corrected_clock_in)
            if corrected_clock_out:
                update_parts.append("clock_out = ?")
                update_params.append(corrected_clock_out)
            if corrected_hours is not None:
                update_parts.append("hours_worked = ?")
                update_params.append(corrected_hours)

            update_params.extend([employee_id, att_date])
            cursor.execute(f"""
                UPDATE attendance SET {', '.join(update_parts)}
                WHERE employee_id = ? AND date = ?
            """, update_params)
        else:
            # No existing attendance → create one
            cursor.execute("""
                INSERT INTO attendance (employee_id, date, clock_in, clock_out, status, hours_worked, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, GETDATE())
            """, (employee_id, att_date, corrected_clock_in, corrected_clock_out,
                  corrected_status, corrected_hours or 0, f'Regularised by {username}: {reason}'))

        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'message': f'Attendance regularised for {employee_id} on {att_date}'
        }), 200

    except Exception as e:
        logger.error(f"Apply attendance regularisation error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/ot-entry', methods=['GET'])
@jwt_required()
def get_ot_entries():
    """Get manual OT entries with optional filters"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        employee_id = request.args.get('employee_id')

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()

        query = """
            SELECT ot.*, u.full_name, u.department, u.employee_category
            FROM ot_entries ot
            LEFT JOIN users u ON ot.employee_id = u.employee_id
            WHERE 1=1
        """
        params = []

        if date_from:
            query += " AND ot.date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND ot.date <= ?"
            params.append(date_to)
        if employee_id:
            query += " AND ot.employee_id = ?"
            params.append(employee_id)

        query += " ORDER BY ot.date DESC, u.full_name"
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        entries = []
        for r in rows:
            entries.append({
                'id': r['id'],
                'employee_id': r['employee_id'],
                'full_name': r['full_name'] or '',
                'department': r['department'] or '',
                'category': r['employee_category'] or '',
                'date': str(r['date']),
                'ot_hours': float(r['ot_hours'] or 0),
                'holiday_ot_hours': float(r['holiday_ot_hours'] or 0),
                'shift_name': r['shift_name'] or '',
                'entered_by': r['entered_by'],
                'created_at': str(r['created_at']),
            })

        return jsonify({'success': True, 'entries': entries}), 200

    except Exception as e:
        logger.error(f"Get OT entries error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/ot-entry', methods=['POST'])
@jwt_required()
def save_ot_entries():
    """Save manual OT entries for employees (bulk or single)"""
    try:
        username = get_jwt_identity()
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        data = request.get_json()
        entries = data.get('entries', [])
        ot_date = data.get('date')

        if not ot_date:
            return jsonify({'error': 'Date is required'}), 400
        if not entries:
            return jsonify({'error': 'No OT entries provided'}), 400

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()

        saved = 0
        for entry in entries:
            emp_id = entry.get('employee_id')
            ot_hours = float(entry.get('ot_hours', 0))
            holiday_ot_hours = float(entry.get('holiday_ot_hours', 0))
            shift_name = entry.get('shift_name', '')

            if not emp_id or (ot_hours <= 0 and holiday_ot_hours <= 0):
                continue

            # Upsert: if entry exists for this employee+date, update it
            cursor.execute("""
                MERGE INTO ot_entries AS target
                USING (SELECT ? AS employee_id, ? AS date) AS source
                ON target.employee_id = source.employee_id AND target.date = source.date
                WHEN MATCHED THEN
                    UPDATE SET ot_hours = ?, holiday_ot_hours = ?, shift_name = ?,
                              entered_by = ?, created_at = GETDATE()
                WHEN NOT MATCHED THEN
                    INSERT (employee_id, date, ot_hours, holiday_ot_hours, shift_name, entered_by)
                    VALUES (?, ?, ?, ?, ?, ?);
            """, (emp_id, ot_date,
                  ot_hours, holiday_ot_hours, shift_name, username,
                  emp_id, ot_date, ot_hours, holiday_ot_hours, shift_name, username))
            saved += 1

        conn.commit()
        conn.close()

        # ============================================================
        # SYNC OT ENTRIES TO eHR EOvertime TABLE (for Deeproots salary calc)
        # ============================================================
        ehr_synced = 0
        try:
            ehr_conn = get_ehr_db_connection()
            if ehr_conn:
                ehr_cursor = ehr_conn.cursor()
                for entry in entries:
                    emp_id = entry.get('employee_id')
                    ot_hours = float(entry.get('ot_hours', 0))
                    holiday_ot_hours = float(entry.get('holiday_ot_hours', 0))

                    if not emp_id:
                        continue

                    # EOvertime links by the internal nEmp_id
                    ehr_cursor.execute("SELECT nEmp_id FROM Employee WHERE vEmpNo = ?", (str(emp_id),))
                    ehr_emp = ehr_cursor.fetchone()
                    if not ehr_emp:
                        continue
                    nEmpNo = ehr_emp[0]

                    if ot_hours > 0 or holiday_ot_hours > 0:
                        # UPSERT into EOvertime (same logic as SaveOTEntry @Opt=2)
                        ehr_cursor.execute(
                            "SELECT nEovertime_id FROM EOvertime WHERE nEmp_id = ? AND DOT = ?",
                            (nEmpNo, ot_date)
                        )
                        if ehr_cursor.fetchone():
                            ehr_cursor.execute("""
                                UPDATE EOvertime SET nHrs = ?, nAOThrs = ?, D = GETDATE()
                                WHERE nEmp_id = ? AND DOT = ?
                            """, (str(ot_hours), holiday_ot_hours, nEmpNo, ot_date))
                        else:
                            ehr_cursor.execute("""
                                INSERT INTO EOvertime (nEmp_id, DOT, nHrs, nAOThrs, vremark, D, Live, U)
                                VALUES (?, ?, ?, ?, 'HRMS Manual', GETDATE(), 1, 0)
                            """, (nEmpNo, ot_date, str(ot_hours), holiday_ot_hours))
                        ehr_synced += 1
                    elif ot_hours == 0 and holiday_ot_hours == 0:
                        # Delete if both are zero (same as SaveOTEntry)
                        ehr_cursor.execute(
                            "DELETE FROM EOvertime WHERE nEmp_id = ? AND DOT = ?",
                            (nEmpNo, ot_date)
                        )

                ehr_conn.commit()
                ehr_conn.close()
                logger.info(f"OT entries synced to eHR EOvertime: {ehr_synced} records")
        except Exception as ehr_err:
            logger.warning(f"eHR OT sync failed (local save OK): {ehr_err}")

        return jsonify({
            'success': True,
            'message': f'{saved} OT entries saved for {ot_date}',
            'ehr_synced': ehr_synced
        }), 200

    except Exception as e:
        logger.error(f"Save OT entries error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/hr/ot-entry/<int:entry_id>', methods=['DELETE'])
@jwt_required()
def delete_ot_entry(entry_id):
    """Delete an OT entry"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()

        cursor.execute("DELETE FROM ot_entries WHERE id = ?", (entry_id,))
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'OT entry not found'}), 404

        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'OT entry deleted'}), 200

    except Exception as e:
        logger.error(f"Delete OT entry error: {e}")
        return jsonify({'error': str(e)}), 500


# ============== CANTEEN / MEAL TOKEN ENDPOINTS ==============

@app.route('/api/canteen/history', methods=['GET'])
@jwt_required()
def get_canteen_history():
    """Get canteen meal logs for HR Dashboard - Meal Reports tab.
    Includes amount, is_ot_meal, employee_category for the updated meal system."""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized - HR access required'}), 403

        employee_id = request.args.get('employee_id', '').strip()
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()

        query = """
            SELECT c.id, c.employee_id,
                   COALESCE(c.employee_name, u.full_name, 'Unknown') AS full_name,
                   c.date, c.time, c.shift, c.meal_type, c.status,
                   c.rejection_reason,
                   ISNULL(c.amount, 0) AS amount,
                   ISNULL(c.is_ot_meal, 0) AS is_ot_meal,
                   COALESCE(c.employee_category, u.employee_category, '') AS employee_category,
                   c.created_at
            FROM canteen_logs c
            LEFT JOIN users u ON c.employee_id = u.employee_id
            WHERE 1=1
        """
        params = []

        if employee_id:
            query += " AND c.employee_id = ?"
            params.append(employee_id)
        if date_from:
            query += " AND c.date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND c.date <= ?"
            params.append(date_to)

        query += " ORDER BY c.date DESC, c.time DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()

        records = []
        total_approved = 0
        total_rejected = 0
        breakfast_count = 0
        lunch_count = 0
        dinner_count = 0
        total_amount = 0.0
        ot_meal_count = 0

        for row in rows:
            amt = float(row['amount']) if row['amount'] else 0
            is_ot = bool(row['is_ot_meal'])
            record = {
                'id': row['id'],
                'employee_id': row['employee_id'],
                'full_name': row['full_name'] or 'Unknown',
                'date': str(row['date']) if row['date'] else '',
                'time': str(row['time']) if row['time'] else '',
                'shift': row['shift'] or '',
                'meal_type': row['meal_type'] or '',
                'status': row['status'] or '',
                'rejection_reason': row['rejection_reason'] or '',
                'amount': amt,
                'is_ot_meal': is_ot,
                'employee_category': row['employee_category'] or '',
            }
            records.append(record)

            if row['status'] == 'Approved':
                total_approved += 1
                total_amount += amt
                if is_ot:
                    ot_meal_count += 1
                if row['meal_type'] == 'Breakfast':
                    breakfast_count += 1
                elif row['meal_type'] == 'Lunch':
                    lunch_count += 1
                elif row['meal_type'] == 'Dinner':
                    dinner_count += 1
            elif row['status'] == 'Rejected':
                total_rejected += 1

        conn.close()

        return jsonify({
            'records': records,
            'summary': {
                'total': len(records),
                'approved': total_approved,
                'rejected': total_rejected,
                'breakfast': breakfast_count,
                'lunch': lunch_count,
                'dinner': dinner_count,
                'total_amount': round(total_amount, 2),
                'ot_meals': ot_meal_count,
            }
        }), 200

    except Exception as e:
        logger.error(f"Canteen history error: {e}")
        return jsonify({'error': 'Failed to fetch canteen history'}), 500


@app.route('/api/meal-tokens/today', methods=['GET'])
@jwt_required()
def get_today_meal_token():
    """Get today's meal token(s) for the logged-in employee."""
    try:
        current_user = get_jwt_identity()
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()

        # Get employee_id from username
        cursor.execute("SELECT employee_id, employee_category FROM users WHERE username = ?",
                        (current_user,))
        user_row = cursor.fetchone()
        if not user_row:
            conn.close()
            return jsonify({'error': 'User not found'}), 404

        emp_id = user_row['employee_id']

        from datetime import date as dt_date
        today = dt_date.today().isoformat()

        cursor.execute("""
            SELECT id, employee_id, date, time, shift, meal_type, status,
                   ISNULL(amount, 0) AS amount, ISNULL(is_ot_meal, 0) AS is_ot_meal
            FROM canteen_logs
            WHERE employee_id = ? AND date = ? AND status = 'Approved'
            ORDER BY time DESC
        """, (emp_id, today))

        rows = cursor.fetchall()
        conn.close()

        tokens = []
        for row in rows:
            tokens.append({
                'id': row['id'],
                'employee_id': row['employee_id'],
                'token_date': str(row['date']),
                'shift': row['shift'] or '',
                'meal_type': row['meal_type'] or '',
                'status': 'Used',
                'amount': float(row['amount']) if row['amount'] else 0,
                'is_ot_meal': bool(row['is_ot_meal']),
                'time': str(row['time']) if row['time'] else '',
            })

        return jsonify({
            'token': tokens[0] if tokens else None,
            'tokens': tokens,
        }), 200

    except Exception as e:
        logger.error(f"Today meal token error: {e}")
        return jsonify({'error': 'Failed to fetch today meal token'}), 500


@app.route('/api/meal-tokens/history', methods=['GET'])
@jwt_required()
def get_meal_token_history():
    """Get meal token history for the logged-in employee."""
    try:
        current_user = get_jwt_identity()
        days = request.args.get('days', 30, type=int)

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()

        # Get employee_id
        cursor.execute("SELECT employee_id FROM users WHERE username = ?",
                        (current_user,))
        user_row = cursor.fetchone()
        if not user_row:
            conn.close()
            return jsonify({'error': 'User not found'}), 404

        emp_id = user_row['employee_id']

        cursor.execute("""
            SELECT id, employee_id, date, time, shift, meal_type, status,
                   ISNULL(amount, 0) AS amount, ISNULL(is_ot_meal, 0) AS is_ot_meal
            FROM canteen_logs
            WHERE employee_id = ? AND date >= DATEADD(day, -?, GETDATE())
            ORDER BY date DESC, time DESC
        """, (emp_id, days))

        rows = cursor.fetchall()
        conn.close()

        tokens = []
        used_count = 0
        total_amount = 0.0
        for row in rows:
            amt = float(row['amount']) if row['amount'] else 0
            status = row['status'] or ''
            tokens.append({
                'id': row['id'],
                'token_date': str(row['date']),
                'shift': row['shift'] or '',
                'meal_type': row['meal_type'] or '',
                'status': status,
                'amount': amt,
                'is_ot_meal': bool(row['is_ot_meal']),
                'generated_at': str(row['time']) if row['time'] else '',
            })
            if status == 'Approved':
                used_count += 1
                total_amount += amt

        return jsonify({
            'tokens': tokens,
            'summary': {
                'issued': len(tokens),
                'used': used_count,
                'cancelled': len([t for t in tokens if t['status'] == 'Rejected']),
                'total_amount': round(total_amount, 2),
            }
        }), 200

    except Exception as e:
        logger.error(f"Meal token history error: {e}")
        return jsonify({'error': 'Failed to fetch meal token history'}), 500


@app.route('/api/canteen/monthly-cost', methods=['GET'])
@jwt_required()
def get_canteen_monthly_cost():
    """Get monthly meal costs per employee for payroll deduction.
    Returns total meal costs grouped by employee for a given month.
    Query params: year, month"""
    try:
        jwt_claims = get_jwt()
        user_role = jwt_claims.get('role', '')
        if user_role not in ('HR', 'Admin', 'MD'):
            return jsonify({'error': 'Unauthorized'}), 403

        year = request.args.get('year', type=int)
        month = request.args.get('month', type=int)

        if not year or not month:
            from datetime import datetime as dt_now
            now = dt_now.now()
            year = year or now.year
            month = month or now.month

        # Calculate date range for the month
        date_from = f"{year}-{month:02d}-01"
        if month == 12:
            date_to = f"{year + 1}-01-01"
        else:
            date_to = f"{year}-{month + 1:02d}-01"

        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500

        cursor = conn.cursor()

        cursor.execute("""
            SELECT c.employee_id,
                   COALESCE(c.employee_name, u.full_name, '') AS full_name,
                   u.department,
                   COALESCE(c.employee_category, u.employee_category, '') AS employee_category,
                   COUNT(*) AS total_meals,
                   SUM(CASE WHEN ISNULL(c.is_ot_meal, 0) = 1 THEN 1 ELSE 0 END) AS ot_meals,
                   SUM(CASE WHEN ISNULL(c.is_ot_meal, 0) = 0 THEN 1 ELSE 0 END) AS regular_meals,
                   SUM(ISNULL(c.amount, 0)) AS total_cost
            FROM canteen_logs c
            LEFT JOIN users u ON c.employee_id = u.employee_id
            WHERE c.status = 'Approved'
              AND c.date >= ? AND c.date < ?
            GROUP BY c.employee_id, c.employee_name, u.full_name, u.department,
                     c.employee_category, u.employee_category
            ORDER BY c.employee_id
        """, (date_from, date_to))

        rows = cursor.fetchall()
        conn.close()

        from decimal import Decimal
        employees = []
        grand_total = 0.0
        for row in rows:
            cost = float(row['total_cost']) if isinstance(row['total_cost'], Decimal) else float(row['total_cost'] or 0)
            employees.append({
                'employee_id': row['employee_id'],
                'full_name': row['full_name'] or '',
                'department': row['department'] or '',
                'employee_category': row['employee_category'] or '',
                'total_meals': row['total_meals'],
                'ot_meals': row['ot_meals'],
                'regular_meals': row['regular_meals'],
                'total_cost': round(cost, 2),
            })
            grand_total += cost

        return jsonify({
            'year': year,
            'month': month,
            'employees': employees,
            'grand_total': round(grand_total, 2),
            'total_employees': len(employees),
        }), 200

    except Exception as e:
        logger.error(f"Canteen monthly cost error: {e}")
        return jsonify({'error': 'Failed to fetch monthly meal costs'}), 500

# ============== END CANTEEN / MEAL TOKEN ENDPOINTS ==============


# ============================================================
# SALARY REPORTS (from Deeproots eHR Database)
# ============================================================

@app.route('/api/salary-reports', methods=['GET'])
@jwt_required()
def get_salary_reports():
    """
    Fetch salary reports from eHR database.
    Query params:
      - report_type: naps|naps_ot|salary|ot_salary|staff_salary|staff_ot|onroll_salary|onroll_ot
      - year: e.g. 2026
      - month: 1-12
    """
    try:
        report_type = request.args.get('report_type', 'salary')
        year = request.args.get('year', type=int)
        month = request.args.get('month', type=int)

        if not year or not month:
            from datetime import datetime as dt_now
            now = dt_now.now()
            year = year or now.year
            month = month or now.month

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Cannot connect to eHR database'}), 500

        cursor = conn.cursor()

        # Category-wise salary reports (HR doc 29-05-2026). Five categories:
        #   Management | NAPS Trainee | Staff | Trainee | WorkMen
        # Each has a Salary report; all except Management also have an OT report.
        CATEGORY_FILTERS = {
            # --- canonical 9 (current UI) ---
            'management_salary': "AND ev.vCategory = 'Management'",
            'naps_salary':       "AND ev.vCategory = 'NAPS Trainee'",
            'naps_ot':           "AND ev.vCategory = 'NAPS Trainee'",
            'staff_salary':      "AND ev.vCategory = 'Staff'",
            'staff_ot':          "AND ev.vCategory = 'Staff'",
            'trainee_salary':    "AND ev.vCategory = 'Trainee'",
            'trainee_ot':        "AND ev.vCategory = 'Trainee'",
            'workmen_salary':    "AND ev.vCategory = 'WorkMen'",
            'workmen_ot':        "AND ev.vCategory = 'WorkMen'",
            # --- legacy aliases (kept so old links/tests keep working) ---
            'naps':              "AND ev.vCategory = 'NAPS Trainee'",
            'salary':            "AND ev.Live = 1",
            'ot_salary':         "AND ev.Live = 1",
            'onroll_salary':     "AND ev.vCategory = 'WorkMen'",
            'onroll_ot':         "AND ev.vCategory = 'WorkMen'",
            'offroll_salary':    "AND ev.vCategory = 'Trainee'",
            'offroll_ot':        "AND ev.vCategory = 'Trainee'",
        }

        cat_filter = CATEGORY_FILTERS.get(report_type, '')

        # OT reports = any report_type ending in '_ot'. (Legacy 'ot_salary' has
        # its own dedicated branch below, so it is intentionally excluded here.)
        is_ot_report = report_type.endswith('_ot')

        # Determine which columns to return based on report type
        if is_ot_report:
            # OT-focused reports - fewer columns
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
                    ev.nEmpNo AS EmpNo,
                    ev.vName AS EmpName,
                    ev.vCategory AS Category,
                    ev.vDepartment AS Department,
                    ISNULL(ed.nOTDays, 0) AS Sunday,
                    ISNULL(es.nOTHours, 0) AS OTHr,
                    ISNULL(es.nOTPay, 0) AS OTPay
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                LEFT JOIN EMonthDays ed ON es.nEmp_id = ed.nEmp_id
                    AND es.nDateLog_id = ed.nDateLog_id
                WHERE es.nMonth_id = ? AND es.nYear = ? AND es.RLive = 1
                {cat_filter}
                ORDER BY ev.nEmpNo
            """
        elif report_type == 'ot_salary':
            # OT Salary - salary component rates + OT
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
                    ev.nEmpNo AS EmpNo,
                    ev.vName AS EmpName,
                    ev.vCategory AS Category,
                    ev.vDepartment AS Department,
                    ISNULL(sp.bas, 0) AS [HBA & DA],
                    ISNULL(sp.hra, 0) AS HHRA,
                    ISNULL(sp.other, 0) AS HOA,
                    ISNULL(sp.spl, 0) AS HWA,
                    ISNULL(ed.nOTDays, 0) AS Sunday,
                    ISNULL(es.nOTHours, 0) AS OTHr,
                    ISNULL(es.nOTPay, 0) AS OTPay
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                LEFT JOIN EMonthDays ed ON es.nEmp_id = ed.nEmp_id
                    AND es.nDateLog_id = ed.nDateLog_id
                LEFT JOIN ESalarySplitup sp ON es.nEmp_id = sp.nemp_id
                    AND es.nDateLog_id = sp.ndatelog_id
                WHERE es.nMonth_id = ? AND es.nYear = ? AND es.RLive = 1
                {cat_filter}
                ORDER BY ev.nEmpNo
            """
        else:
            # Full salary reports (naps, salary, staff_salary, onroll_salary)
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
                    ev.nEmpNo AS EmpNo,
                    ev.vName AS EmpName,
                    ev.vCategory AS Category,
                    ev.vDepartment AS Department,
                    ISNULL(es.nFixedSal, 0) AS [Fixed Salary],
                    ISNULL(sp.bas, 0) AS [BA & DA],
                    ISNULL(sp.hra, 0) AS HRA,
                    ISNULL(sp.other, 0) AS OA,
                    ISNULL(sp.spl, 0) AS WA,
                    ISNULL(ed.nSalDays, 0) AS Mdays,
                    ISNULL(ed.nX, 0) AS Present,
                    ISNULL(ed.nEL, 0) AS EL,
                    ISNULL(ed.nHH, 0) AS HH,
                    ISNULL(es.nLOPDays, 0) AS [LOP Days],
                    ISNULL(ed.nX, 0) + ISNULL(ed.nEL, 0) + ISNULL(ed.nHH, 0) AS [P Days],
                    -- Earned split as per the client's PF Calculation Model (12-12-2026):
                    -- Month Earned = ROUND(Fixed / 26 * P Days); components = ROUND(Earned * 50/25/15/10 %)
                    ROUND(ISNULL(es.nEarned, 0) * 0.50, 0) AS [E BA & DA],
                    ROUND(ISNULL(es.nEarned, 0) * 0.25, 0) AS [E HRA],
                    ROUND(ISNULL(es.nEarned, 0) * 0.15, 0) AS [E OA],
                    ROUND(ISNULL(es.nEarned, 0) * 0.10, 0) AS [E WA],
                    ISNULL(ed.nWO, 0) AS WO,
                    ISNULL(es.nEarned, 0) AS [Month Earned],
                    ISNULL(ed.nOTDays, 0) AS Sunday,
                    ISNULL(es.nOTHours, 0) AS [OT Hr],
                    ISNULL(es.nOTPay, 0) AS OTPay,
                    ISNULL(es.nAllowance, 0) AS [Other Allowance],
                    ISNULL(es.nGrossPay, 0) AS [Tot Earn],
                    ISNULL(es.nPFGrossPay, 0) AS [PF Salary],
                    CASE WHEN ISNULL(es.nPFGrossPay, 0) > {PF_WAGE_CEILING} THEN {PF_WAGE_CEILING}.0
                         ELSE ISNULL(es.nPFGrossPay, 0) END AS [PF Salary (max {PF_WAGE_CEILING})],
                    ROUND(ISNULL(es.nEarned, 0) * 0.50, 0) + ROUND(ISNULL(es.nEarned, 0) * 0.25, 0)
                        + ROUND(ISNULL(es.nEarned, 0) * 0.15, 0) AS [ESI Salary],
                    ISNULL(es.nESIGrossPay, 0) AS [ESI Salary (gross <= {ESI_GROSS_LIMIT})],
                    ISNULL(es.nPF, 0) AS EPF,
                    ISNULL(es.nESI, 0) AS ESI,
                    ISNULL(es.nProTax, 0) AS Ptax,
                    ISNULL(es.nTDS, 0) AS TDS,
                    0 AS LWF,
                    ISNULL(es.nSalAdv, 0) AS SalAdv,
                    ISNULL(es.nMess, 0) AS Canteen,
                    ISNULL(es.nDress, 0) AS Uniform,
                    ISNULL(es.nMastery, 0) AS Room,
                    ISNULL(es.nTotDedtn, 0) AS [Total Ded],
                    ISNULL(es.nNetPay, 0) AS [Net Pay]
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                LEFT JOIN EMonthDays ed ON es.nEmp_id = ed.nEmp_id
                    AND es.nDateLog_id = ed.nDateLog_id
                LEFT JOIN ESalarySplitup sp ON es.nEmp_id = sp.nemp_id
                    AND es.nDateLog_id = sp.ndatelog_id
                WHERE es.nMonth_id = ? AND es.nYear = ? AND es.RLive = 1
                {cat_filter}
                ORDER BY ev.nEmpNo
            """

        cursor.execute(query, (month, year))

        columns = [col[0] for col in cursor.description] if cursor.description else []
        rows = cursor.fetchall()

        # Convert to list of dicts
        data = []
        from decimal import Decimal
        for row in rows:
            record = {}
            for col in columns:
                val = row[col]
                # Convert Decimal/float to Python float for JSON
                if val is None:
                    record[col] = 0
                elif isinstance(val, Decimal):
                    record[col] = round(float(val), 2)
                elif isinstance(val, (int, float)):
                    record[col] = round(float(val), 2) if isinstance(val, float) else val
                else:
                    record[col] = str(val)
            data.append(record)

        conn.close()

        return jsonify({
            'report_type': report_type,
            'year': year,
            'month': month,
            'columns': columns,
            'data': data,
            'total_records': len(data)
        }), 200

    except Exception as e:
        logger.error(f"Salary reports error: {e}")
        return jsonify({'error': f'Failed to fetch salary report: {str(e)}'}), 500


@app.route('/api/salary-reports/available-periods', methods=['GET'])
@jwt_required()
def get_salary_available_periods():
    """Get available year/month combinations that have salary data"""
    try:
        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Cannot connect to eHR database'}), 500

        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT nYear, nMonth_id
            FROM ESalary
            WHERE RLive = 1
            ORDER BY nYear DESC, nMonth_id DESC
        """)
        rows = cursor.fetchall()
        conn.close()

        periods = [{'year': r['nYear'], 'month': r['nMonth_id']} for r in rows]
        return jsonify({'periods': periods}), 200

    except Exception as e:
        logger.error(f"Available periods error: {e}")
        return jsonify({'error': 'Failed to fetch available periods'}), 500


# ============================================================
# STATUTORY REPORTS (PF ECR, ESI Contribution, PF Abstract, ESI Abstract)
# ============================================================
@app.route('/api/statutory-reports', methods=['GET'])
@jwt_required()
def get_statutory_reports():
    """Get statutory reports (PF ECR, ESI, Abstracts) from eHR database"""
    try:
        report_type = request.args.get('report_type', 'pf_ecr')
        year = int(request.args.get('year', 2026))
        month = int(request.args.get('month', 1))

        conn = get_ehr_db_connection()
        if not conn:
            return jsonify({'error': 'Cannot connect to eHR database'}), 500

        cursor = conn.cursor()

        if report_type == 'pf_ecr':
            # PF ECR Report with custom formula for EPS/EPF Cont Remitted
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
                    ISNULL(t.UANNo, '') AS [UAN],
                    ev.nEmpNo AS [Member Id],
                    ev.vName AS [Member Name],
                    ROUND(ISNULL(es.nGrossPay, 0), 0) AS [Gross Wages],
                    ROUND(CASE WHEN ISNULL(es.nPFGrossPay, 0) > {PF_WAGE_CEILING} THEN {PF_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END, 0) AS [EPF Wages],
                    ROUND(CASE WHEN ISNULL(es.nPFGrossPay, 0) > {EPS_WAGE_CEILING} THEN {EPS_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END, 0) AS [EPS Wages],
                    ROUND(ISNULL(es.nPF, 0), 0) AS [EPF Contribution 12pct],
                    ROUND(
                        CASE WHEN ISNULL(es.nPFGrossPay, 0) > {EPS_WAGE_CEILING} THEN {EPS_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END * 0.0833
                    , 0) AS [EPS Cont Remitted],
                    ROUND(ISNULL(es.nPF, 0), 0) AS [EPF Cont Remitted],
                    ROUND(
                        ISNULL(es.nPF, 0) -
                        ROUND(CASE WHEN ISNULL(es.nPFGrossPay, 0) > {EPS_WAGE_CEILING} THEN {EPS_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END * 0.0833, 0)
                    , 0) AS [EPF EPS Diff Remitted],
                    ISNULL(es.nLOPDays, 0) AS [NCP Days],
                    0 AS [Refund of Advances]
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                LEFT JOIN TPFNo t ON es.nEmp_id = t.nemp_id
                WHERE es.nMonth_id = {month} AND es.nYear = {year}
                AND es.RLive = 1 AND es.nPFELi = 2 AND es.nPF > 0
                ORDER BY ev.nEmpNo
            """
        elif report_type == 'esi_contribution':
            # ESI Contribution Report
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
                    ISNULL(ne.nesi, es.ESINO) AS [IP Number],
                    ev.vName AS [IP Name],
                    ev.nEmpNo AS [Emp No],
                    ISNULL(es.nPrDys, 0) AS [No of Days],
                    ROUND(ISNULL(es.nESIGrossPay, 0), 0) AS [Total Wages],
                    ROUND(ISNULL(es.nESI, 0), 0) AS [IP Contribution],
                    ROUND(ISNULL(es.nESI_F, 0), 0) AS [Employer Contribution],
                    ROUND(ISNULL(es.nESI, 0) + ISNULL(es.nESI_F, 0), 0) AS [Total Contribution]
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                LEFT JOIN nesi ne ON es.nEmp_id = ne.nemp_id
                WHERE es.nMonth_id = {month} AND es.nYear = {year}
                AND es.RLive = 1 AND es.nESIEli = 2 AND es.nESI > 0
                ORDER BY ev.nEmpNo
            """
        elif report_type == 'pf_abstract':
            # PF Abstract - summary by category
            query = f"""
                SELECT
                    ev.vCategory AS [Category],
                    COUNT(DISTINCT es.nEmp_id) AS [No of Employees],
                    ROUND(SUM(ISNULL(es.nPFGrossPay, 0)), 0) AS [Total PF Gross],
                    ROUND(SUM(ISNULL(es.nPF, 0)), 0) AS [Employee PF 12pct],
                    ROUND(SUM(ROUND(
                        CASE WHEN ISNULL(es.nPFGrossPay, 0) > {EPS_WAGE_CEILING} THEN {EPS_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END * 0.0833
                    , 0)), 0) AS [EPS 8.33pct],
                    ROUND(SUM(ISNULL(es.nPF, 0) - ROUND(
                        CASE WHEN ISNULL(es.nPFGrossPay, 0) > {EPS_WAGE_CEILING} THEN {EPS_WAGE_CEILING}.0 ELSE ISNULL(es.nPFGrossPay, 0) END * 0.0833
                    , 0)), 0) AS [Employer EPF (12pct - EPS)],
                    ROUND(SUM(ISNULL(es.nPF_A, 0)), 0) AS [PF Admin],
                    ROUND(SUM(ISNULL(es.nPF_E, 0)), 0) AS [EDLI],
                    ROUND(SUM(ISNULL(es.nVPF, 0)), 0) AS [VPF],
                    ROUND(SUM(ISNULL(es.nPF, 0)) * 2, 0) AS [Total PF Contribution]
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                WHERE es.nMonth_id = {month} AND es.nYear = {year}
                AND es.RLive = 1 AND es.nPFELi = 2 AND es.nPF > 0
                GROUP BY ev.vCategory
                ORDER BY ev.vCategory
            """
        elif report_type == 'esi_abstract':
            # ESI Abstract - summary by category
            query = f"""
                SELECT
                    ev.vCategory AS [Category],
                    COUNT(DISTINCT es.nEmp_id) AS [No of Employees],
                    ROUND(SUM(ISNULL(es.nESIGrossPay, 0)), 0) AS [Total ESI Gross],
                    ROUND(SUM(ISNULL(es.nESI, 0)), 0) AS [Employee ESI 0.75pct],
                    ROUND(SUM(ISNULL(es.nESI_F, 0)), 0) AS [Employer ESI 3.25pct],
                    ROUND(SUM(ISNULL(es.nESI, 0)) + SUM(ISNULL(es.nESI_F, 0)), 0) AS [Total ESI Contribution]
                FROM ESalary es
                INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
                WHERE es.nMonth_id = {month} AND es.nYear = {year}
                AND es.RLive = 1 AND es.nESIEli = 2 AND es.nESI > 0
                GROUP BY ev.vCategory
                ORDER BY ev.vCategory
            """
        elif report_type == 'att_incentive':
            # Attendance Incentive Report from AttInc table
            # Rule: If Present Days >= Scheduled Days (full attendance) = Rs.1500, else Rs.0
            query = f"""
                SELECT
                    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS [SNo],
                    ev.nEmpNo AS [Emp No],
                    ev.vName AS [Name],
                    ev.vCategory AS [Category],
                    ev.vDivision AS [Location],
                    ev.vDesignation AS [Designation],
                    ROUND(ISNULL(ai.nPDays, 0), 1) AS [Present Days],
                    ROUND(ISNULL(ai.nSDays, 0), 1) AS [Scheduled Days],
                    CASE
                        WHEN ISNULL(ai.nSDays, 0) > 0 AND ISNULL(ai.nPDays, 0) >= ISNULL(ai.nSDays, 0)
                        THEN 1500
                        ELSE 0
                    END AS [Incentive Amount]
                FROM AttInc ai
                INNER JOIN Eview ev ON ai.nEmp_id = ev.nEmp_id
                WHERE ai.nMonth_id = {month} AND ai.nyear = {year}
                ORDER BY ev.nEmpNo
            """
        else:
            return jsonify({'error': f'Unknown statutory report type: {report_type}'}), 400

        cursor.execute(query)
        rows = cursor.fetchall()
        columns = [col[0] for col in cursor.description]

        # Convert to list of dicts
        data = []
        from decimal import Decimal
        for row in rows:
            record = {}
            for col in columns:
                val = row[col]
                if val is None:
                    record[col] = 0
                elif isinstance(val, Decimal):
                    record[col] = round(float(val), 2)
                elif isinstance(val, (int, float)):
                    record[col] = round(float(val), 2) if isinstance(val, float) else val
                else:
                    record[col] = str(val)
            data.append(record)

        conn.close()

        return jsonify({
            'report_type': report_type,
            'year': year,
            'month': month,
            'columns': columns,
            'data': data,
            'total_records': len(data)
        }), 200

    except Exception as e:
        logger.error(f"Statutory reports error: {e}")
        return jsonify({'error': f'Failed to fetch statutory report: {str(e)}'}), 500


# ============================================================
# CLIENT REVIEW 24-11-2026 — Deductions, EL entitlement, Daily meal
# entry, Exit tracking
# ============================================================
DEFAULT_DEDUCTION_TYPES = [
    # code, name, calc_type, description, sort
    ('PF', 'Provident Fund (PF)', 'auto', '12% of PF salary (Basic & DA, capped at 25,000) when PF is applicable', 1),
    ('ESI', 'ESI', 'auto', '0.75% of ESI salary when gross is up to 21,000 and ESI is applicable', 2),
    ('PT', 'Professional Tax', 'fixed', 'Monthly professional tax', 3),
    ('TDS', 'Income Tax (TDS)', 'fixed', 'Monthly income tax deducted at source', 4),
    ('FOOD', 'Food / Canteen', 'fixed', 'Monthly food / canteen deduction', 5),
    ('ROOM', 'Room Rent', 'fixed', 'Hostel / room rent', 6),
    ('ADVANCE', 'Salary Advance Recovery', 'fixed', 'Monthly recovery of salary advance', 7),
    ('UNIFORM', 'Uniform', 'fixed', 'Uniform cost recovery', 8),
    ('OTHER', 'Other Deductions', 'fixed', 'Any other deduction', 9),
]
EXIT_TYPES = ['Resignation', 'Termination', 'Retirement', 'Absconding', 'Contract End', 'Death', 'Other']
EXIT_REASONS = ['Better Opportunity', 'Higher Studies', 'Personal / Family Reasons', 'Health Reasons',
                'Relocation', 'Salary / Compensation', 'Work Environment', 'Long Working Hours / Shift',
                'Performance Issues', 'Misconduct / Disciplinary', 'Retirement', 'Marriage', 'Other']
MEAL_TYPES = ['Breakfast', 'Lunch', 'Dinner', 'Snacks']
DEFAULT_MEAL_RATES = {'Breakfast': 20, 'Lunch': 30, 'Dinner': 40, 'Snacks': 15}


def ensure_client_review_schema():
    """Create / extend tables used by the 24-11-2026 client review changes."""
    try:
        conn = get_db_connection()
        if not conn:
            return
        cur = conn.cursor()
        stmts = [
            "IF COL_LENGTH('dbo.users','district') IS NULL ALTER TABLE dbo.users ADD district NVARCHAR(100) NULL",
            "IF COL_LENGTH('dbo.users','el_entitlement') IS NULL ALTER TABLE dbo.users ADD el_entitlement DECIMAL(6,1) NULL",
            "IF COL_LENGTH('dbo.users','notice_period_days') IS NULL ALTER TABLE dbo.users ADD notice_period_days INT NULL",
            # columns this code uses that some production databases do not have yet
            "IF COL_LENGTH('dbo.EAddress','LandMark') IS NULL BEGIN ALTER TABLE dbo.EAddress ADD LandMark NVARCHAR(500) NULL; IF COL_LENGTH('dbo.EAddress','vLandMark') IS NOT NULL EXEC('UPDATE dbo.EAddress SET LandMark = vLandMark'); END",
            "IF COL_LENGTH('dbo.EAddress','nState_id') IS NULL BEGIN ALTER TABLE dbo.EAddress ADD nState_id INT NULL; IF COL_LENGTH('dbo.EAddress','nRegion_id') IS NOT NULL EXEC('UPDATE dbo.EAddress SET nState_id = nRegion_id'); END",
            "IF COL_LENGTH('dbo.EAddress','IsHostel') IS NULL ALTER TABLE dbo.EAddress ADD IsHostel INT NULL",
            "IF COL_LENGTH('dbo.EProofNos','D') IS NULL ALTER TABLE dbo.EProofNos ADD D DATETIME NULL DEFAULT GETDATE()",
            "IF COL_LENGTH('dbo.EProofNos','U') IS NULL ALTER TABLE dbo.EProofNos ADD U INT NULL",
            "IF COL_LENGTH('dbo.EContact','D') IS NULL ALTER TABLE dbo.EContact ADD D DATETIME NULL DEFAULT GETDATE()",
            "IF COL_LENGTH('dbo.EContact','U') IS NULL ALTER TABLE dbo.EContact ADD U INT NULL",
            "IF COL_LENGTH('dbo.EAddress','vDistrict') IS NULL ALTER TABLE dbo.EAddress ADD vDistrict NVARCHAR(100) NULL",
            # 12-12-2026 feedback: College / University are typed - allow full names
            "IF COL_LENGTH('dbo.Colleges','vCollege') < 400 ALTER TABLE dbo.Colleges ALTER COLUMN vCollege NVARCHAR(200) NULL",
            "IF COL_LENGTH('dbo.Universities','vUniversity') < 400 ALTER TABLE dbo.Universities ALTER COLUMN vUniversity NVARCHAR(200) NULL",
            "IF COL_LENGTH('dbo.canteen_logs','quantity') IS NULL ALTER TABLE dbo.canteen_logs ADD quantity INT NULL",
            "IF COL_LENGTH('dbo.canteen_logs','remarks') IS NULL ALTER TABLE dbo.canteen_logs ADD remarks NVARCHAR(500) NULL",
            "IF COL_LENGTH('dbo.canteen_logs','entry_source') IS NULL ALTER TABLE dbo.canteen_logs ADD entry_source NVARCHAR(20) NULL",
            "IF COL_LENGTH('dbo.canteen_logs','entered_by') IS NULL ALTER TABLE dbo.canteen_logs ADD entered_by NVARCHAR(100) NULL",
            """IF OBJECT_ID('dbo.deduction_types','U') IS NULL
               CREATE TABLE dbo.deduction_types (
                   id INT IDENTITY(1,1) PRIMARY KEY, code NVARCHAR(30) NOT NULL UNIQUE,
                   name NVARCHAR(100) NOT NULL, calc_type NVARCHAR(20) NOT NULL DEFAULT 'fixed',
                   description NVARCHAR(300) NULL, default_amount DECIMAL(12,2) NOT NULL DEFAULT 0,
                   is_active BIT NOT NULL DEFAULT 1, sort_order INT NOT NULL DEFAULT 99,
                   created_at DATETIME2(0) DEFAULT GETDATE())""",
            """IF OBJECT_ID('dbo.employee_deductions','U') IS NULL
               CREATE TABLE dbo.employee_deductions (
                   id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50) NOT NULL,
                   deduction_code NVARCHAR(30) NOT NULL, is_enabled BIT NOT NULL DEFAULT 0,
                   amount DECIMAL(12,2) NOT NULL DEFAULT 0, updated_by NVARCHAR(100) NULL,
                   updated_at DATETIME2(0) DEFAULT GETDATE(),
                   CONSTRAINT uq_emp_deduction UNIQUE (employee_id, deduction_code))""",
            """IF OBJECT_ID('dbo.payroll_runs','U') IS NULL
               CREATE TABLE dbo.payroll_runs (month NVARCHAR(7) NOT NULL PRIMARY KEY, status NVARCHAR(10) NOT NULL,
                   processed_by NVARCHAR(100) NULL, processed_at DATETIME2(0) NULL, finalized_by NVARCHAR(100) NULL, finalized_at DATETIME2(0) NULL)""",
            """IF OBJECT_ID('dbo.custom_requests','U') IS NULL
               CREATE TABLE dbo.custom_requests (
                   id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50) NOT NULL,
                   request_type NVARCHAR(50) NOT NULL, subject NVARCHAR(200) NOT NULL,
                   description NVARCHAR(MAX) NULL, status NVARCHAR(20) NOT NULL DEFAULT 'Pending',
                   hr_remarks NVARCHAR(500) NULL, reviewed_by NVARCHAR(100) NULL,
                   created_at DATETIME2(0) DEFAULT GETDATE(), updated_at DATETIME2(0) NULL)""",
            """IF OBJECT_ID('dbo.employee_exits','U') IS NULL
               CREATE TABLE dbo.employee_exits (
                   id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50) NOT NULL,
                   exit_type NVARCHAR(50) NOT NULL, exit_reason NVARCHAR(100) NOT NULL,
                   reason_details NVARCHAR(MAX) NULL, resignation_date DATE NULL,
                   last_working_date DATE NULL, notice_period_days INT NULL, notice_served_days INT NULL,
                   exit_interview_done BIT NOT NULL DEFAULT 0, exit_interview_notes NVARCHAR(MAX) NULL,
                   assets_returned BIT NOT NULL DEFAULT 0, ff_status NVARCHAR(20) NOT NULL DEFAULT 'Pending',
                   rehire_eligible BIT NOT NULL DEFAULT 1, remarks NVARCHAR(MAX) NULL,
                   created_by NVARCHAR(100) NULL, created_at DATETIME2(0) DEFAULT GETDATE(),
                   updated_at DATETIME2(0) DEFAULT GETDATE())""",
        ]
        for s in stmts:
            try:
                cur.execute(s)
            except Exception as se:
                logger.error(f'ensure_client_review_schema statement failed: {se} :: {s[:80]}')
        for code, name, calc, desc, sort in DEFAULT_DEDUCTION_TYPES:
            cur.execute("""IF NOT EXISTS (SELECT 1 FROM deduction_types WHERE code = ?)
                           INSERT INTO deduction_types (code, name, calc_type, description, sort_order)
                           VALUES (?, ?, ?, ?, ?)""", (code, code, name, calc, desc, sort))
        for key, value, text in (('payroll_professional_tax', '209', 'Professional tax per month for staff with PF'), ('payroll_lwf', '20', 'Labour welfare fund, December')):
            cur.execute("""IF NOT EXISTS (SELECT 1 FROM system_settings WHERE setting_key = ?)
                           INSERT INTO system_settings (setting_key, setting_value, description) VALUES (?, ?, ?)""", (key, key, value, text))
        for meal, rate in DEFAULT_MEAL_RATES.items():
            key = f"meal_rate_{meal.lower()}"
            cur.execute("""IF NOT EXISTS (SELECT 1 FROM system_settings WHERE setting_key = ?)
                           INSERT INTO system_settings (setting_key, setting_value, description) VALUES (?, ?, ?)""",
                        (key, key, str(rate), f'{meal} rate per meal (Rs.)'))
        conn.commit()
        conn.close()
        logger.info('Client review schema (deductions / EL / meal entry / exits) verified')
    except Exception as e:
        logger.error(f'ensure_client_review_schema error: {e}')


ensure_client_review_schema()


@app.route('/api/admin/audit-logs', methods=['GET'])
@jwt_required()
def list_audit_logs():
    """Recent activity for the admin page"""
    if get_jwt().get('role') not in ('Admin', 'MD'):
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT TOP 50 id, user_id, action, details, timestamp FROM audit_logs ORDER BY id DESC")
        return jsonify({'logs': [{'id': r['id'], 'user': r['user_id'], 'action': r['action'], 'details': (r['details'] or '')[:200],
                                  'timestamp': str(r['timestamp'])[:19],
                                  'level': 'warning' if 'FAILED' in (r['action'] or '') else 'success'} for r in cur.fetchall()]}), 200
    except Exception as e:
        logger.error(f"Audit log list error: {e}")
        return jsonify({'error': 'Failed to load the activity list'}), 500
    finally:
        conn.close()


def _hr_only():
    return get_jwt().get('role', '') in ('HR', 'Admin', 'MD')


CUSTOM_REQUEST_TYPES = ('Equipment Request', 'Software Access', 'Training Request', 'Workspace Change', 'Other')


@app.route('/api/custom-requests', methods=['GET', 'POST'])
@jwt_required()
def my_custom_requests():
    """An employee sends a request to HR and sees the answers"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cur = conn.cursor()
        cur.execute("SELECT employee_id FROM users WHERE username = ?", (get_jwt_identity(),))
        emp = cur.fetchone()['employee_id']
        if request.method == 'POST':
            body = request.get_json(silent=True) or {}
            kind, subject = str(body.get('request_type') or ''), str(body.get('subject') or '').strip()
            if kind not in CUSTOM_REQUEST_TYPES:
                return jsonify({'error': 'Please choose a request type'}), 400
            if not subject or len(subject) > 200:
                return jsonify({'error': 'Please enter a subject of up to 200 characters'}), 400
            cur.execute("INSERT INTO custom_requests (employee_id, request_type, subject, description) VALUES (?, ?, ?, ?)",
                        (emp, kind, subject, str(body.get('description') or '').strip()[:4000]))
            conn.commit()
            return jsonify({'message': 'Request sent to HR'}), 201
        cur.execute("SELECT id, request_type, subject, description, status, hr_remarks, created_at FROM custom_requests WHERE employee_id = ? ORDER BY id DESC", (emp,))
        return jsonify({'requests': [dict(r, created_at=str(r['created_at'])[:16]) for r in cur.fetchall()]}), 200
    except Exception as e:
        logger.error(f"Custom request error: {e}")
        return jsonify({'error': 'Failed to process the request'}), 500
    finally:
        conn.close()


@app.route('/api/hr/custom-requests', methods=['GET'])
@app.route('/api/hr/custom-requests/<int:req_id>', methods=['PUT'])
@jwt_required()
def hr_custom_requests(req_id=None):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cur = conn.cursor()
        if request.method == 'PUT':
            body = request.get_json(silent=True) or {}
            if body.get('status') not in ('Approved', 'Rejected', 'Completed'):
                return jsonify({'error': 'Status must be Approved, Rejected or Completed'}), 400
            cur.execute("UPDATE custom_requests SET status = ?, hr_remarks = ?, reviewed_by = ?, updated_at = GETDATE() OUTPUT INSERTED.id AS id WHERE id = ?",
                        (body['status'], str(body.get('remarks') or '').strip()[:500], get_jwt_identity(), req_id))
            if not cur.fetchone():
                return jsonify({'error': 'Request not found'}), 404
            conn.commit()
            return jsonify({'message': 'Request updated'}), 200
        cur.execute("""SELECT c.id, c.employee_id, u.full_name, u.department, c.request_type, c.subject, c.description,
                              c.status, c.hr_remarks, c.created_at
                       FROM custom_requests c LEFT JOIN users u ON u.employee_id = c.employee_id
                       ORDER BY CASE WHEN c.status = 'Pending' THEN 0 ELSE 1 END, c.id DESC""")
        return jsonify({'requests': [dict(r, created_at=str(r['created_at'])[:16]) for r in cur.fetchall()]}), 200
    except Exception as e:
        logger.error(f"HR custom request error: {e}")
        return jsonify({'error': 'Failed to process the request'}), 500
    finally:
        conn.close()


@app.route('/api/hr/designation-list', methods=['GET', 'POST'])
@app.route('/api/hr/designation-list/<int:desig_id>', methods=['PUT', 'DELETE'])
@jwt_required()
def manage_designations(desig_id=None):
    """Manage Designations screen: the same list the employee form uses"""
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cur = conn.cursor()
        if request.method == 'GET':
            cur.execute("""SELECT d.nDesig_id AS id, d.vDesignation AS name, d.nDept_id AS department_id, p.vDepartment AS department,
                                  (SELECT COUNT(*) FROM Eview e JOIN users u ON u.employee_id = e.vEmpNo AND u.is_active = 1
                                   WHERE e.nDesig_id = d.nDesig_id) AS employees
                           FROM Designation d LEFT JOIN Department p ON p.nDept_id = d.nDept_id
                           WHERE d.Live = 1 ORDER BY p.vDepartment, d.vDesignation""")
            return jsonify({'designations': [dict(r) for r in cur.fetchall()]}), 200
        if desig_id is not None:
            cur.execute("SELECT vDesignation AS name FROM Designation WHERE nDesig_id = ? AND Live = 1", (desig_id,))
            row = cur.fetchone()
            if not row:
                return jsonify({'error': 'Designation not found'}), 404
            if row['name'].strip().lower() == 'others':
                return jsonify({'error': "'Others' is needed by the employee form and cannot be changed"}), 400
        if request.method == 'DELETE':
            cur.execute("SELECT COUNT(*) AS n FROM Eview e JOIN users u ON u.employee_id = e.vEmpNo AND u.is_active = 1 WHERE e.nDesig_id = ?", (desig_id,))
            n = cur.fetchone()['n']
            if n:
                return jsonify({'error': f'{n} employee(s) have this designation. Change them first.'}), 400
            cur.execute("UPDATE Designation SET Live = 0 WHERE nDesig_id = ?", (desig_id,))
            conn.commit()
            return jsonify({'message': 'Designation removed'}), 200
        body = request.get_json(silent=True) or {}
        name = re.sub(r'\s+', ' ', str(body.get('name') or '').strip())
        dept = str(body.get('department_id') or '').strip()
        if not 2 <= len(name) <= 50:
            return jsonify({'error': 'Please enter a designation name of 2 to 50 characters'}), 400
        cur.execute("SELECT nDept_id FROM Department WHERE nDept_id = ? AND Live = 1", (int(dept) if dept.isdigit() else 0,))
        if not cur.fetchone():
            return jsonify({'error': 'Please choose a department'}), 400
        cur.execute("SELECT nDesig_id FROM Designation WHERE Live = 1 AND LOWER(LTRIM(RTRIM(vDesignation))) = LOWER(?) AND nDesig_id <> ?", (name, desig_id or 0))
        if cur.fetchone():
            return jsonify({'error': 'This designation already exists'}), 409
        if request.method == 'POST':
            new_id = _get_or_create_master(cur, 'designation', 'nDesig_id', 'vDesignation', name,
                                           {'vShort': name[:10], 'nLevel': 1, 'nDept_id': int(dept)})
            cur.execute("UPDATE Designation SET nDept_id = ? WHERE nDesig_id = ?", (int(dept), new_id))
            conn.commit()
            return jsonify({'message': 'Designation added', 'id': new_id}), 201
        cur.execute("UPDATE Designation SET vDesignation = ?, nDept_id = ? WHERE nDesig_id = ?", (name, int(dept), desig_id))
        cur.execute("UPDATE users SET position = ? WHERE employee_id IN (SELECT vEmpNo FROM Eview WHERE nDesig_id = ?)", (name, desig_id))
        conn.commit()
        return jsonify({'message': 'Designation updated'}), 200
    except Exception as e:
        logger.error(f"Manage designations error: {e}")
        return jsonify({'error': 'Failed to save the designation'}), 500
    finally:
        conn.close()


def _json_safe(v):
    from decimal import Decimal
    if isinstance(v, Decimal):
        return float(v)
    if hasattr(v, 'isoformat'):
        return v.isoformat()
    return v


def _rows(rows):
    return [{k: _json_safe(v) for k, v in r.items()} for r in rows]


# ---------------- Deductions ----------------
@app.route('/api/hr/deduction-types', methods=['GET'])
@jwt_required()
def list_deduction_types():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    cur = conn.cursor()
    include_all = request.args.get('all') == '1'
    cur.execute("SELECT id, code, name, calc_type, description, default_amount, is_active, sort_order "
                "FROM deduction_types " + ("" if include_all else "WHERE is_active = 1 ") +
                "ORDER BY sort_order, name")
    out = _rows(cur.fetchall())
    conn.close()
    return jsonify({'deduction_types': out}), 200


@app.route('/api/hr/deduction-types', methods=['POST'])
@jwt_required()
def add_deduction_type():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Deduction name is required'}), 400
    code = re.sub(r'[^A-Z0-9]', '', (data.get('code') or name).upper())[:20] or 'DED'
    conn = get_db_connection()
    cur = conn.cursor()
    base, n = code, 1
    while True:
        cur.execute("SELECT 1 FROM deduction_types WHERE code = ?", (code,))
        if not cur.fetchone():
            break
        n += 1
        code = f"{base[:17]}{n}"
    cur.execute("""INSERT INTO deduction_types (code, name, calc_type, description, default_amount, sort_order)
                   VALUES (?, ?, 'fixed', ?, ?, 50)""",
                (code, name, data.get('description') or '', _to_float(data.get('default_amount')) or 0))
    conn.commit()
    conn.close()
    audit_log('DEDUCTION_TYPE_ADDED', get_jwt_identity(), {'code': code, 'name': name})
    return jsonify({'success': True, 'code': code}), 201


@app.route('/api/hr/deduction-types/<int:type_id>', methods=['PUT'])
@jwt_required()
def update_deduction_type(type_id):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json(silent=True) or {}
    sets, params = [], []
    if 'name' in data and str(data['name']).strip():
        sets.append("name = ?"); params.append(str(data['name']).strip())
    if 'is_active' in data:
        sets.append("is_active = ?"); params.append(1 if data['is_active'] else 0)
    if 'default_amount' in data:
        sets.append("default_amount = ?"); params.append(_to_float(data['default_amount']) or 0)
    if 'description' in data:
        sets.append("description = ?"); params.append(data['description'] or '')
    if not sets:
        return jsonify({'error': 'Nothing to update'}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(f"UPDATE deduction_types SET {', '.join(sets)} WHERE id = ?", params + [type_id])
    conn.commit()
    conn.close()
    return jsonify({'success': True}), 200


def _employee_deduction_rows(cur, employee_ids=None):
    """Returns {employee_id: {code: {'enabled', 'amount'}}} for fixed deductions."""
    q = "SELECT employee_id, deduction_code, is_enabled, amount FROM employee_deductions"
    params = []
    if employee_ids is not None:
        if not employee_ids:
            return {}
        q += " WHERE employee_id IN (" + ",".join("?" * len(employee_ids)) + ")"
        params = list(employee_ids)
    cur.execute(q, params)
    out = {}
    for r in cur.fetchall():
        out.setdefault(str(r['employee_id']), {})[r['deduction_code']] = {
            'enabled': bool(r['is_enabled']), 'amount': float(r['amount'] or 0)}
    return out


@app.route('/api/hr/employees/<employee_id>/deductions', methods=['GET'])
@jwt_required()
def get_employee_deductions(employee_id):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT code, name, calc_type, description, default_amount FROM deduction_types "
                "WHERE is_active = 1 ORDER BY sort_order, name")
    types = _rows(cur.fetchall())
    values = _employee_deduction_rows(cur, [str(employee_id)]).get(str(employee_id), {})
    conn.close()
    return jsonify({'deduction_types': types, 'values': values}), 200


@app.route('/api/hr/employees/<employee_id>/deductions', methods=['PUT'])
@jwt_required()
def put_employee_deductions(employee_id):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json(silent=True) or {}
    conn = get_db_connection()
    cur = conn.cursor()
    _save_employee_deductions(cur, str(employee_id), data.get('deductions') or [], get_jwt_identity())
    conn.commit()
    conn.close()
    return jsonify({'success': True}), 200


@app.route('/api/hr/deductions/summary', methods=['GET'])
@jwt_required()
def deductions_summary():
    """Employee-wise monthly deductions (PF/ESI auto from Gross + fixed deductions)."""
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    department = request.args.get('department', '').strip()
    category = request.args.get('category', '').strip()
    search = request.args.get('search', '').strip().lower()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT code, name, calc_type FROM deduction_types WHERE is_active = 1 ORDER BY sort_order, name")
    types = _rows(cur.fetchall())
    q = """SELECT employee_id, full_name, department, employee_category, position,
                  COALESCE(gross_salary, 0) AS gross_salary, pf_applicable, esi_applicable
           FROM users WHERE role = 'Employee' AND is_active = 1"""
    params = []
    if department:
        q += " AND department = ?"; params.append(department)
    if category:
        q += " AND employee_category = ?"; params.append(category)
    q += " ORDER BY TRY_CAST(employee_id AS INT), employee_id"
    cur.execute(q, params)
    emps = cur.fetchall()
    fixed = _employee_deduction_rows(cur)
    cur.execute("SELECT setting_value FROM system_settings WHERE setting_key = 'payroll_professional_tax'")
    pt_row = cur.fetchone()
    pt_default = float(pt_row['setting_value'] or 0) if pt_row else 209.0
    conn.close()
    rows, totals = [], {t['code']: 0.0 for t in types}
    totals.update({'gross': 0.0, 'total': 0.0, 'net': 0.0})
    for e in emps:
        if search and search not in str(e['employee_id']).lower() and search not in (e['full_name'] or '').lower():
            continue
        gross = float(e['gross_salary'] or 0)
        s = compute_salary_from_gross(gross)
        vals = {}
        for t in types:
            code = t['code']
            if code == 'PF':
                vals[code] = float(s['pf_deduction']) if e['pf_applicable'] else 0.0
            elif code == 'ESI':
                vals[code] = float(s['esi_deduction']) if e['esi_applicable'] else 0.0
            else:
                f = fixed.get(str(e['employee_id']), {}).get(code)
                vals[code] = f['amount'] if f and f['enabled'] else (pt_default if code == 'PT' and not f and e['pf_applicable'] else 0.0)
            totals[code] += vals[code]
        total = sum(vals.values())
        totals['gross'] += gross
        totals['total'] += total
        totals['net'] += gross - total
        rows.append({'employee_id': e['employee_id'], 'full_name': e['full_name'],
                     'department': e['department'], 'category': e['employee_category'],
                     'designation': e['position'], 'gross_salary': gross, 'deductions': vals,
                     'total_deductions': round(total, 2), 'net_salary': round(gross - total, 2)})
    return jsonify({'deduction_types': types, 'rows': rows,
                    'totals': {k: round(v, 2) for k, v in totals.items()}, 'count': len(rows)}), 200


# ---------------- Earned Leave entitlement ----------------
@app.route('/api/hr/el-entitlements', methods=['GET'])
@jwt_required()
def list_el_entitlements():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    year = request.args.get('year', datetime.now().year, type=int)
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT u.employee_id, u.full_name, u.department, u.employee_category, u.position, u.hire_date,
               u.el_entitlement, lb.el_total, lb.el_used, lb.el_available, lb.carry_forward_days
        FROM users u
        LEFT JOIN leave_balances lb ON lb.employee_id = u.employee_id AND lb.leave_year = ?
        WHERE u.role = 'Employee' AND u.is_active = 1
        ORDER BY TRY_CAST(u.employee_id AS INT), u.employee_id
    """, (year,))
    rows = _rows(cur.fetchall())
    conn.close()
    for r in rows:
        r['entitlement_set'] = r['el_entitlement'] is not None
    return jsonify({'year': year, 'employees': rows, 'count': len(rows)}), 200


@app.route('/api/hr/el-entitlements', methods=['PUT'])
@jwt_required()
def save_el_entitlements():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json(silent=True) or {}
    year = _to_int(data.get('year')) or datetime.now().year
    items = data.get('items') or []
    conn = get_db_connection()
    cur = conn.cursor()
    saved = 0
    for it in items:
        emp = str(it.get('employee_id') or '').strip()
        ent = _to_float(it.get('el_entitlement'))
        if not emp or ent is None or ent < 0 or ent > 365:
            continue
        cur.execute("UPDATE users SET el_entitlement = ?, leave_balance = ?, updated_at = GETDATE() WHERE employee_id = ?",
                    (ent, int(ent), emp))
        _apply_el_entitlement(cur, emp, year, ent)
        saved += 1
    conn.commit()
    conn.close()
    audit_log('EL_ENTITLEMENT_UPDATED', get_jwt_identity(), {'year': year, 'count': saved})
    return jsonify({'success': True, 'saved': saved}), 200


# ---------------- Daily meal entry ----------------
def _meal_rates(cur):
    rates = dict(DEFAULT_MEAL_RATES)
    cur.execute("SELECT setting_key, setting_value FROM system_settings WHERE setting_key LIKE 'meal_rate_%'")
    for r in cur.fetchall():
        meal = r['setting_key'].replace('meal_rate_', '').capitalize()
        try:
            rates[meal] = float(r['setting_value'])
        except (TypeError, ValueError):
            pass
    return rates


@app.route('/api/hr/meal-entries', methods=['POST'])
@jwt_required()
def add_meal_entry():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json(silent=True) or {}
    emp_id = str(data.get('employee_id') or '').strip()
    meal = (data.get('meal_type') or '').strip().capitalize()
    entry_date = (data.get('date') or datetime.now().strftime('%Y-%m-%d'))[:10]
    qty = _to_int(data.get('quantity')) or 1
    if not emp_id or meal not in MEAL_TYPES:
        return jsonify({'error': 'Employee ID and a valid meal type are required'}), 400
    if qty < 1 or qty > 20:
        return jsonify({'error': 'Quantity must be between 1 and 20'}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT employee_id, full_name, employee_category, shift FROM users WHERE employee_id = ?", (emp_id,))
    u = cur.fetchone()
    if not u:
        conn.close()
        return jsonify({'error': f'Employee {emp_id} not found'}), 404
    shift_name = None
    try:
        ec = get_ehr_db_connection()
        if ec:
            c2 = ec.cursor()
            c2.execute("SELECT s.vShift FROM Eview e LEFT JOIN Shift s ON e.nSid = s.nShift_id WHERE e.vEmpNo = ?", (emp_id,))
            r = c2.fetchone()
            shift_name = r['vShift'] if r else None
            ec.close()
    except Exception:
        pass
    rate = _meal_rates(cur).get(meal, 0)
    amount = _to_float(data.get('amount'))
    if amount is None:
        amount = rate * qty
    entry_time = (data.get('time') or datetime.now().strftime('%H:%M:%S'))[:8]
    cur.execute("""
        INSERT INTO canteen_logs (employee_id, date, time, shift, meal_type, status, rejection_reason,
                                  amount, is_ot_meal, employee_name, employee_category,
                                  quantity, remarks, entry_source, entered_by)
        VALUES (?, ?, ?, ?, ?, 'Approved', NULL, ?, ?, ?, ?, ?, ?, 'Manual', ?)
    """, (emp_id, entry_date, entry_time, shift_name, meal, amount, 1 if data.get('is_ot_meal') else 0,
          u['full_name'], u['employee_category'], qty, (data.get('remarks') or '').strip() or None,
          get_jwt_identity()))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': f'{meal} entry saved for {u["full_name"]}'}), 201


@app.route('/api/hr/meal-entries/<int:entry_id>', methods=['DELETE'])
@jwt_required()
def delete_meal_entry(entry_id):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM canteen_logs WHERE id = ? AND entry_source = 'Manual'", (entry_id,))
    n = cur.rowcount
    conn.commit()
    conn.close()
    if not n:
        return jsonify({'error': 'Only manual entries can be deleted'}), 400
    return jsonify({'success': True}), 200


@app.route('/api/hr/meal-entries/daily', methods=['GET'])
@jwt_required()
def daily_meal_report():
    """Daily meal entry report — employee-wise meals for one date (scanner + manual)."""
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    day = (request.args.get('date') or datetime.now().strftime('%Y-%m-%d'))[:10]
    department = request.args.get('department', '').strip()
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.employee_id, COALESCE(u.full_name, c.employee_name) AS full_name,
               u.department, COALESCE(u.employee_category, c.employee_category) AS category,
               c.time, c.shift, c.meal_type, COALESCE(c.quantity, 1) AS quantity,
               COALESCE(c.amount, 0) AS amount, c.is_ot_meal, c.status, c.rejection_reason,
               COALESCE(c.entry_source, 'Scanner') AS entry_source, c.remarks, c.entered_by
        FROM canteen_logs c
        LEFT JOIN users u ON u.employee_id = c.employee_id
        WHERE c.date = ?
        ORDER BY c.time
    """, (day,))
    entries = _rows(cur.fetchall())
    rates = _meal_rates(cur)
    conn.close()
    if department:
        entries = [e for e in entries if (e.get('department') or '') == department]
    per_emp = {}
    summary = {m.lower(): 0 for m in MEAL_TYPES}
    summary.update({'total_meals': 0, 'total_amount': 0.0, 'ot_meals': 0, 'manual_entries': 0,
                    'scanner_entries': 0, 'rejected': 0, 'employees': 0})
    for e in entries:
        e['time'] = str(e['time'])[:8] if e.get('time') else ''
        if e['entry_source'] == 'Manual':
            summary['manual_entries'] += 1
        else:
            summary['scanner_entries'] += 1
        if e['status'] != 'Approved':
            summary['rejected'] += 1
            continue
        q = int(e['quantity'] or 1)
        key = str(e['employee_id'])
        row = per_emp.setdefault(key, {'employee_id': key, 'full_name': e['full_name'],
                                       'department': e['department'], 'category': e['category'],
                                       'breakfast': 0, 'lunch': 0, 'dinner': 0, 'snacks': 0,
                                       'ot_meals': 0, 'total_meals': 0, 'amount': 0.0})
        mk = (e['meal_type'] or '').lower()
        if mk in row:
            row[mk] += q
            summary[mk] += q
        row['total_meals'] += q
        row['amount'] += float(e['amount'] or 0)
        if e.get('is_ot_meal'):
            row['ot_meals'] += q
            summary['ot_meals'] += q
        summary['total_meals'] += q
        summary['total_amount'] += float(e['amount'] or 0)
    employees = sorted(per_emp.values(), key=lambda r: (_to_int(r['employee_id']) or 0, r['employee_id']))
    summary['employees'] = len(employees)
    summary['total_amount'] = round(summary['total_amount'], 2)
    return jsonify({'date': day, 'rates': rates, 'meal_types': MEAL_TYPES, 'summary': summary,
                    'employees': employees, 'entries': entries}), 200


# ---------------- Exit tracking ----------------
@app.route('/api/hr/exits/options', methods=['GET'])
@jwt_required()
def exit_options():
    return jsonify({'exit_types': EXIT_TYPES, 'exit_reasons': EXIT_REASONS,
                    'ff_statuses': ['Pending', 'Processed', 'Paid']}), 200


@app.route('/api/hr/exits', methods=['GET'])
@jwt_required()
def list_exits():
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    exit_type = request.args.get('exit_type', '').strip()
    reason = request.args.get('reason', '').strip()
    department = request.args.get('department', '').strip()
    search = request.args.get('search', '').strip()
    q = """SELECT x.*, u.full_name, u.department, u.position AS designation, u.employee_category AS category,
                  u.hire_date, u.is_active
           FROM employee_exits x LEFT JOIN users u ON u.employee_id = x.employee_id WHERE 1=1"""
    params = []
    if date_from:
        q += " AND COALESCE(x.last_working_date, x.resignation_date) >= ?"; params.append(date_from)
    if date_to:
        q += " AND COALESCE(x.last_working_date, x.resignation_date) <= ?"; params.append(date_to)
    if exit_type:
        q += " AND x.exit_type = ?"; params.append(exit_type)
    if reason:
        q += " AND x.exit_reason = ?"; params.append(reason)
    if department:
        q += " AND u.department = ?"; params.append(department)
    if search:
        q += " AND (x.employee_id LIKE ? OR u.full_name LIKE ?)"; params.extend([f'%{search}%'] * 2)
    q += " ORDER BY COALESCE(x.last_working_date, x.resignation_date) DESC, x.id DESC"
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(q, params)
    rows = _rows(cur.fetchall())
    conn.close()
    today = datetime.now().date().isoformat()
    by_type, by_reason, by_dept = {}, {}, {}
    serving = 0
    for r in rows:
        lwd = r.get('last_working_date')
        r['status'] = 'Serving Notice' if (lwd and lwd > today) else 'Exited'
        if r['status'] == 'Serving Notice':
            serving += 1
        try:
            doj = datetime.strptime(str(r.get('hire_date'))[:10], '%Y-%m-%d').date()
            end = datetime.strptime((lwd or today)[:10], '%Y-%m-%d').date()
            r['tenure_years'] = round((end - doj).days / 365.25, 1)
        except Exception:
            r['tenure_years'] = None
        by_type[r['exit_type']] = by_type.get(r['exit_type'], 0) + 1
        by_reason[r['exit_reason']] = by_reason.get(r['exit_reason'], 0) + 1
        d = r.get('department') or 'N/A'
        by_dept[d] = by_dept.get(d, 0) + 1
    summary = {
        'total': len(rows), 'serving_notice': serving, 'exited': len(rows) - serving,
        'ff_pending': sum(1 for r in rows if r.get('ff_status') != 'Paid'),
        'interviews_pending': sum(1 for r in rows if not r.get('exit_interview_done')),
        'by_type': sorted(by_type.items(), key=lambda x: -x[1]),
        'by_reason': sorted(by_reason.items(), key=lambda x: -x[1]),
        'by_department': sorted(by_dept.items(), key=lambda x: -x[1]),
    }
    return jsonify({'exits': rows, 'summary': summary}), 200


@app.route('/api/hr/exits', methods=['POST'])
@jwt_required()
def save_exit():
    """Create or update an exit record (id in body = update)."""
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    d = request.get_json(silent=True) or {}
    emp_id = str(d.get('employee_id') or '').strip()
    exit_type = (d.get('exit_type') or '').strip()
    exit_reason = (d.get('exit_reason') or '').strip()
    if not emp_id or not exit_type or not exit_reason:
        return jsonify({'error': 'Employee, Exit Type and Reason for Exit are required'}), 400
    rdate = (d.get('resignation_date') or '')[:10] or None
    lwd = (d.get('last_working_date') or '')[:10] or None
    if rdate and lwd and lwd < rdate:
        return jsonify({'error': 'Last Working Date cannot be before Resignation Date'}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT employee_id, full_name FROM users WHERE employee_id = ?", (emp_id,))
    u = cur.fetchone()
    if not u:
        conn.close()
        return jsonify({'error': f'Employee {emp_id} not found'}), 404
    vals = (exit_type, exit_reason, d.get('reason_details') or None, rdate, lwd,
            _to_int(d.get('notice_period_days')), _to_int(d.get('notice_served_days')),
            1 if d.get('exit_interview_done') else 0, d.get('exit_interview_notes') or None,
            1 if d.get('assets_returned') else 0, d.get('ff_status') or 'Pending',
            1 if d.get('rehire_eligible', True) else 0, d.get('remarks') or None)
    if d.get('id'):
        cur.execute("""UPDATE employee_exits SET exit_type=?, exit_reason=?, reason_details=?, resignation_date=?,
                       last_working_date=?, notice_period_days=?, notice_served_days=?, exit_interview_done=?,
                       exit_interview_notes=?, assets_returned=?, ff_status=?, rehire_eligible=?, remarks=?,
                       updated_at=GETDATE() WHERE id = ?""", vals + (int(d['id']),))
        exit_id = int(d['id'])
    else:
        cur.execute("SELECT id FROM employee_exits WHERE employee_id = ?", (emp_id,))
        if cur.fetchone():
            conn.close()
            return jsonify({'error': 'An exit record already exists for this employee — edit it instead'}), 400
        cur.execute("""INSERT INTO employee_exits (exit_type, exit_reason, reason_details, resignation_date,
                       last_working_date, notice_period_days, notice_served_days, exit_interview_done,
                       exit_interview_notes, assets_returned, ff_status, rehire_eligible, remarks,
                       employee_id, created_by) OUTPUT INSERTED.id VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    vals + (emp_id, get_jwt_identity()))
        exit_id = cur.fetchone()[0]
    # Mirror to employee master
    deactivate = bool(d.get('deactivate')) and lwd and lwd <= datetime.now().strftime('%Y-%m-%d')
    cur.execute(f"""UPDATE users SET resignation_date = ?, date_of_leaving = ?, relieving_date = ?
                    {", is_active = 0, account_status = 'Inactive', left_status = 1" if deactivate else ''},
                    updated_at = GETDATE() WHERE employee_id = ?""", (rdate, lwd, lwd, emp_id))
    conn.commit()
    conn.close()
    try:
        ec = get_ehr_db_connection()
        if ec:
            c2 = ec.cursor()
            c2.execute(f"""UPDATE Employee SET DOLI = ?, RDOL = ?, DOLA = ?, ROL = ?, nNoticeDys = COALESCE(?, nNoticeDys),
                           LRemark = ? {", Live = 0" if deactivate else ''} WHERE vEmpNo = ?""",
                       (rdate, lwd, lwd, exit_reason, _to_int(d.get('notice_period_days')),
                        d.get('reason_details') or exit_reason, emp_id))
            ec.commit()
            ec.close()
    except Exception as e:
        logger.warning(f'Exit eHR sync warning: {e}')
    audit_log('EXIT_SAVED', get_jwt_identity(), {'employee_id': emp_id, 'exit_type': exit_type})
    return jsonify({'success': True, 'id': exit_id, 'deactivated': bool(deactivate)}), 200


@app.route('/api/hr/exits/<int:exit_id>', methods=['DELETE'])
@jwt_required()
def delete_exit(exit_id):
    if not _hr_only():
        return jsonify({'error': 'Unauthorized'}), 403
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM employee_exits WHERE id = ?", (exit_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True}), 200


# ============================================================
# SERVE REACT PRODUCTION BUILD
# ============================================================
# This catch-all route serves the React frontend from the build folder.
# All /api/* routes are handled above, everything else falls through here.

@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_react(path):
    """Serve React production build - enables single-port deployment"""
    if path and os.path.exists(os.path.join(REACT_BUILD_DIR, path)):
        return send_from_directory(REACT_BUILD_DIR, path)
    return send_from_directory(REACT_BUILD_DIR, 'index.html')


if __name__ == '__main__':
    app.run(
        debug=os.environ.get('FLASK_ENV') == 'development',
        host='0.0.0.0',
        port=int(os.environ.get('FLASK_PORT', 5000)),
        threaded=True
    )