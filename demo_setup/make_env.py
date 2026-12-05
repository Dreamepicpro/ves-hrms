"""Create the project's .env from .env.example (with fresh secret keys) if it is missing."""
import os
import secrets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(ROOT, ".env")
example = os.path.join(ROOT, ".env.example")

if os.path.exists(env_path):
    print(".env already exists - kept as is")
else:
    text = open(example, encoding="utf-8").read()
    text = text.replace('PASSWORD = "<sql-password>"', 'PASSWORD = "Ehr@123"')
    text = text.replace('SECRET_KEY = "<change-me>"', f'SECRET_KEY = "{secrets.token_hex(24)}"', 1)
    text = text.replace('JWT_SECRET_KEY = "<change-me>"', f'JWT_SECRET_KEY = "{secrets.token_hex(24)}"', 1)
    open(env_path, "w", encoding="utf-8").write(text)
    print("created .env")
