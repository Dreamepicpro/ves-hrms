from ..logger_engine import *
from ..Db_connection import get_db_connection
from datetime import datetime

def audit_log(action, user_id=None, details=None):
    """Log user actions for security audit - saves to DB and security log file"""
    try:
        # Get IP and user agent
        ip_address = get_client_ip() if request else 'system'
        user_agent = get_user_agent() if request else 'system'
        
        # Save to database with IP and user agent
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO audit_logs (user_id, action, details, ip_address, user_agent, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, action, str(details), ip_address, user_agent, datetime.now().isoformat())
            )
            conn.commit()
            conn.close()
            log_db('INSERT', 'audit_logs', f"action={action}, user={user_id}")
        
        # Also write to security log file
        log_security(action, user_id, details)
        
    except Exception as e:
        logger.error(f"Audit log error: {e}", extra={'user': user_id or '-', 'ip': '-', 'endpoint': action})
