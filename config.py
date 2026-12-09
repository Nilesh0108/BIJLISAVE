import os
import tempfile
from datetime import timedelta


BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Application configuration for BijliSave."""

    SECRET_KEY = os.environ.get("BIJLISAVE_SECRET_KEY", "bijlisave-dev-secret-key-change-in-prod")
    WTF_CSRF_ENABLED = True
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Database configuration: supports 'sqlite' (default local/demo) or 'mysql' (MySQL 8)
    DB_BACKEND = os.environ.get("DB_BACKEND", "sqlite").lower()
    SQLITE_DB_PATH = os.environ.get(
        "SQLITE_DB_PATH", os.path.join(BASE_DIR, "database", "bijlisave.db")
    )

    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "bijlisave_db")

    # File paths
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "dataset", "raw")
    PROCESSED_FOLDER = os.path.join(BASE_DIR, "dataset", "processed")
    MODEL_FOLDER = os.path.join(BASE_DIR, "ml", "saved_models")
    MAX_CONTENT_LENGTH = 32 * 1024 * 1024  # 32 MB upload limit
    ALLOWED_EXTENSIONS = {"csv", "xlsx"}

    # ML & Statistical Anomaly Detection Defaults
    DEFAULT_CONTAMINATION = float(os.environ.get("ML_CONTAMINATION", "0.05"))
    DEFAULT_ZSCORE_THRESHOLD = float(os.environ.get("ZSCORE_THRESHOLD", "2.5"))
    RISK_THRESHOLDS = {
        "Low": 0.0,
        "Moderate": 35.0,
        "High": 60.0,
        "Critical": 80.0,
    }


class TestConfig(Config):
    """Configuration used during automated testing (isolated in temp dir)."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    DB_BACKEND = "sqlite"
    _TEST_DIR = os.path.join(tempfile.gettempdir(), "bijlisave_test")
    SQLITE_DB_PATH = os.path.join(_TEST_DIR, "test_bijlisave.db")
    UPLOAD_FOLDER = os.path.join(_TEST_DIR, "raw")
    PROCESSED_FOLDER = os.path.join(_TEST_DIR, "processed")
    MODEL_FOLDER = os.path.join(_TEST_DIR, "models")
