import smtplib, secrets
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from engine.Db_connection import *
from engine.logger_engine import *

def get_system_setting(key, default=None):
    """Get a system setting from the database"""
    try:
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT setting_value FROM system_settings WHERE setting_key = ?", (key,))
            result = cursor.fetchone()
            conn.close()
            return result['setting_value'] if result else default
    except Exception as e:
        logger.error(f"Error getting setting {key}: {e}")
    return default

def get_email_config():
    """Get email configuration from database"""
    return {
        'SMTP_SERVER': get_system_setting('smtp_server', 'smtp.gmail.com'),
        'SMTP_PORT': int(get_system_setting('smtp_port', '587')),
        'SMTP_EMAIL': get_system_setting('smtp_email', ''),
        'SMTP_PASSWORD': get_system_setting('smtp_password', ''),
        'COMPANY_NAME': get_system_setting('company_name', 'VES HRMS'),
        'FRONTEND_URL': get_system_setting('frontend_url', 'http://localhost:3000')
    }
    
def send_email(to_email, subject, html_content):
    """Send email using SMTP - config loaded from database"""
    try:
        config = get_email_config()
        
        if not config['SMTP_EMAIL'] or not config['SMTP_PASSWORD']:
            logger.warning(f"Email not configured. Would send to {to_email}: {subject}")
            # For development, just log the email
            print(f"\n📧 EMAIL (not sent - SMTP not configured):")
            print(f"   To: {to_email}")
            print(f"   Subject: {subject}")
            print(f"   Body: {html_content[:200]}...")
            return True 
        
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = f"{config['COMPANY_NAME']} <{config['SMTP_EMAIL']}>"
        msg['To'] = to_email
        
        html_part = MIMEText(html_content, 'html')
        msg.attach(html_part)
        
        with smtplib.SMTP(config['SMTP_SERVER'], config['SMTP_PORT']) as server:
            server.starttls()
            server.login(config['SMTP_EMAIL'], config['SMTP_PASSWORD'])
            server.sendmail(config['SMTP_EMAIL'], to_email, msg.as_string())
        
        logger.info(f"Email sent to {to_email}: {subject}")
        return True
    except Exception as e:
        logger.error(f"Email send error: {e}")
        return False

def send_welcome_email(employee_email, employee_name, username, temp_password):
    """Send welcome email with login credentials to new employee"""
    config = get_email_config()
    frontend_url = config['FRONTEND_URL']
    company_name = config['COMPANY_NAME']
    
    subject = f"Welcome to {company_name} HRMS - Your Login Credentials"
    html_content = f"""
    <html>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 30px;">
            <div style="text-align: center; margin-bottom: 30px;">
                <h1 style="color: #A020F0;">{company_name}</h1>
                <p style="color: #666;">HR Management System</p>
            </div>
            
            <h2 style="color: #333;">Welcome, {employee_name}! 🎉</h2>
            
            <p>Your HRMS account has been created. Here are your login credentials:</p>
            
            <div style="background: #f5f5f5; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <p><strong>🔗 Login URL:</strong> <a href="{frontend_url}">{frontend_url}</a></p>
                <p><strong>👤 Username:</strong> <code style="background: #e0e0e0; padding: 3px 8px; border-radius: 4px;">{username}</code></p>
                <p><strong>🔑 Temporary Password:</strong> <code style="background: #e0e0e0; padding: 3px 8px; border-radius: 4px;">{temp_password}</code></p>
            </div>
            
            <p style="color: #d32f2f; font-weight: bold;">⚠️ Important: You will be asked to change your password on first login.</p>
            
            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
            
            <p style="color: #888; font-size: 12px;">
                This is an automated message from {company_name} HRMS. Please do not reply to this email.
                If you did not expect this email, please contact HR immediately.
            </p>
        </div>
    </body>
    </html>
    """
    return send_email(employee_email, subject, html_content)

def send_password_reset_email(employee_email, employee_name, username, new_password):
    """Send password reset email with new credentials"""
    config = get_email_config()
    company_name = config['COMPANY_NAME']
    
    subject = f"{company_name} HRMS - Password Reset Successful"
    html_content = f"""
    <html>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 30px;">
            <div style="text-align: center; margin-bottom: 30px;">
                <h1 style="color: #A020F0;">{company_name}</h1>
                <p style="color: #666;">Password Reset</p>
            </div>
            
            <h2 style="color: #333;">Hello, {employee_name}</h2>
            
            <p>Your password has been reset successfully. Here are your new login credentials:</p>
            
            <div style="background: #f5f5f5; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <p><strong>👤 Username:</strong> <code style="background: #e0e0e0; padding: 3px 8px; border-radius: 4px;">{username}</code></p>
                <p><strong>🔑 New Password:</strong> <code style="background: #e0e0e0; padding: 3px 8px; border-radius: 4px;">{new_password}</code></p>
            </div>
            
            <p style="color: #d32f2f; font-weight: bold;">⚠️ Please change your password after logging in.</p>
            
            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
            
            <p style="color: #888; font-size: 12px;">
                If you did not request this password reset, please contact HR immediately.
            </p>
        </div>
    </body>
    </html>
    """
    return send_email(employee_email, subject, html_content)

def send_password_reset_link_email(employee_email, employee_name, reset_token):
    """Send password reset link email"""
    config = get_email_config()
    frontend_url = config['FRONTEND_URL']
    company_name = config['COMPANY_NAME']
    
    reset_link = f"{frontend_url}/reset-password?token={reset_token}"
    subject = f"{company_name} HRMS - Password Reset Request"
    html_content = f"""
    <html>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 30px;">
            <div style="text-align: center; margin-bottom: 30px;">
                <h1 style="color: #A020F0;">{company_name}</h1>
                <p style="color: #666;">Password Reset Request</p>
            </div>
            
            <h2 style="color: #333;">Hello, {employee_name}</h2>
            
            <p>We received a request to reset your password for your {company_name} HRMS account.</p>
            
            <p>Click the button below to reset your password:</p>
            
            <div style="text-align: center; margin: 30px 0;">
                <a href="{reset_link}" style="background: linear-gradient(to right, #A020F0, #4169E1); color: white; padding: 15px 40px; text-decoration: none; border-radius: 8px; font-weight: bold; display: inline-block;">
                    Reset Password
                </a>
            </div>
            
            <p style="color: #666; font-size: 14px;">Or copy and paste this link in your browser:</p>
            <p style="background: #f5f5f5; padding: 10px; border-radius: 5px; word-break: break-all; font-size: 12px;">{reset_link}</p>
            
            <p style="color: #d32f2f; font-weight: bold;">⚠️ This link will expire in 1 hour.</p>
            
            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
            
            <p style="color: #888; font-size: 12px;">
                If you did not request this password reset, please ignore this email or contact HR if you have concerns.
            </p>
        </div>
    </body>
    </html>
    """
    return send_email(employee_email, subject, html_content)

def generate_temp_password(length=8):
    """Generate a temporary password"""
    return secrets.token_urlsafe(length)[:length]