import os
from dotenv import load_dotenv

load_dotenv()

from datetime import timedelta

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY:
        import warnings
        warnings.warn("SECRET_KEY not set in environment. Using insecure default for development only.")
        SECRET_KEY = "dev_key"

    PERMANENT_SESSION_LIFETIME = timedelta(days=31)
    
    # Upload Configurations
    UPLOAD_FOLDER = os.path.join('static', 'uploads', 'notifications', 'images')
    RESPONSE_UPLOAD_FOLDER = os.path.join('static', 'uploads', 'notifications', 'response')
    USER_UPLOAD_FOLDER = os.path.join('static', 'uploads', 'users', 'profile')
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
    ALLOWED_ATTACHMENT_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'zip'}
    
    # Admin Secret for Registration
    ADMIN_SECRET = os.getenv("ADMIN_SECRET")

    # DB Config (Optional, usually handled separately but good to have handy)
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASS = os.getenv("DB_PASS", "")
    DB_NAME = os.getenv("DB_NAME", "ozify")
    DB_PORT = int(os.getenv("DB_PORT", 3306))

    # VAPID Keys for Push Notifications
    VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY")
    VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY")
    VAPID_CLAIM_EMAIL = os.getenv("VAPID_CLAIM_EMAIL")

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False
