import logging, os
from flask import request

# ============== COMPREHENSIVE FILE LOGGING SYSTEM ==============
# All logs saved to files for debugging and compliance

# Create logs directory
LOGS_DIR = os.path.join(os.path.dirname(__file__), 'logs')
os.makedirs(LOGS_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOGS_DIR, 'app.log')

# Simple formatter
log_formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Single file handler - simple append mode
file_handler = logging.FileHandler(LOG_FILE, mode='a', encoding='utf-8')
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(log_formatter)

# Console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(log_formatter)

# Main logger
logger = logging.getLogger('ves_hrms')
logger.setLevel(logging.INFO)
logger.addHandler(file_handler)
logger.addHandler(console_handler)

# Reuse same logger for all purposes (simple approach)
security_logger = logger
db_logger = logger
access_logger = logger



# Helper function to get client IP
def get_client_ip():
    """Get real client IP even behind proxy"""
    if request.headers.get('X-Forwarded-For'):
        return request.headers.get('X-Forwarded-For').split(',')[0].strip()
    elif request.headers.get('X-Real-IP'):
        return request.headers.get('X-Real-IP')
    return request.remote_addr or 'unknown'

# Helper function to get user agent
def get_user_agent():
    """Get browser/client user agent"""
    return request.headers.get('User-Agent', 'unknown')[:200]



# Simple log helper functions
def log_info(message):
    """Log info message"""
    logger.info(message)

def log_error(message):
    """Log error message"""
    logger.error(message)

def log_security(action, user=None, details=None):
    """Log security events"""
    security_logger.info(action, extra={
        'user': user or '-',
        'ip': get_client_ip() if request else '-',
        'endpoint': str(details) if details else '-'
    })

def log_db(operation, table=None, details=None):
    """Log database operations"""
    db_logger.debug(f"{operation} on {table}: {details}")

logger.info("=== VES HRMS Server Starting ===", extra={'user': 'SYSTEM', 'ip': 'localhost', 'endpoint': 'startup'})
logger.info(f"Logs directory: {LOGS_DIR}", extra={'user': 'SYSTEM', 'ip': 'localhost', 'endpoint': 'startup'})
