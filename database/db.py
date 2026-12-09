import os
import sqlite3
from contextlib import contextmanager
from flask import current_app, g


SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'officer', 'inspector')) DEFAULT 'officer',
    status TEXT NOT NULL CHECK(status IN ('active', 'inactive')) DEFAULT 'active',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS areas (
    area_id INTEGER PRIMARY KEY AUTOINCREMENT,
    area_name TEXT NOT NULL UNIQUE,
    district TEXT NOT NULL,
    latitude REAL,
    longitude REAL
);

CREATE TABLE IF NOT EXISTS feeders (
    feeder_id INTEGER PRIMARY KEY AUTOINCREMENT,
    feeder_code TEXT NOT NULL UNIQUE,
    area_id INTEGER NOT NULL,
    feeder_capacity REAL,
    FOREIGN KEY (area_id) REFERENCES areas(area_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS consumers (
    consumer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    consumer_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    consumer_type TEXT NOT NULL CHECK(consumer_type IN ('residential', 'commercial', 'industrial', 'agricultural')) DEFAULT 'residential',
    area_id INTEGER NOT NULL,
    sanctioned_load_kw REAL NOT NULL DEFAULT 2.0,
    FOREIGN KEY (area_id) REFERENCES areas(area_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS meters (
    meter_id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_code TEXT NOT NULL UNIQUE,
    consumer_id INTEGER NOT NULL,
    feeder_id INTEGER NOT NULL,
    meter_type TEXT NOT NULL CHECK(meter_type IN ('smart', 'conventional')) DEFAULT 'smart',
    meter_status TEXT NOT NULL CHECK(meter_status IN ('active', 'inactive', 'faulty')) DEFAULT 'active',
    installation_date TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    FOREIGN KEY (consumer_id) REFERENCES consumers(consumer_id) ON DELETE CASCADE,
    FOREIGN KEY (feeder_id) REFERENCES feeders(feeder_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_id INTEGER NOT NULL,
    reading_timestamp TEXT NOT NULL,
    units_consumed REAL NOT NULL,
    voltage REAL,
    current REAL,
    power_factor REAL,
    reading_status TEXT NOT NULL CHECK(reading_status IN ('valid', 'missing', 'invalid')) DEFAULT 'valid',
    batch_id INTEGER,
    UNIQUE (meter_id, reading_timestamp),
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_readings_timestamp ON readings(reading_timestamp);
CREATE INDEX IF NOT EXISTS idx_readings_meter_status ON readings(meter_id, reading_status);

CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_id INTEGER NOT NULL,
    reading_timestamp TEXT,
    anomaly_type TEXT NOT NULL,
    anomaly_score REAL NOT NULL,
    z_score REAL,
    risk_score REAL NOT NULL,
    risk_category TEXT NOT NULL CHECK(risk_category IN ('Low', 'Moderate', 'High', 'Critical')) DEFAULT 'Low',
    explanation TEXT,
    model_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open', 'under_review', 'closed', 'escalated')) DEFAULT 'open',
    detected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_anomalies_meter ON anomalies(meter_id);
CREATE INDEX IF NOT EXISTS idx_anomalies_risk ON anomalies(risk_category, status);

CREATE TABLE IF NOT EXISTS inspections (
    inspection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    anomaly_id INTEGER NOT NULL,
    inspector_id INTEGER NOT NULL,
    inspection_date TEXT,
    findings TEXT,
    confirmed_theft INTEGER,
    status TEXT NOT NULL CHECK(status IN ('pending', 'assigned', 'completed', 'inconclusive')) DEFAULT 'assigned',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (anomaly_id) REFERENCES anomalies(anomaly_id) ON DELETE CASCADE,
    FOREIGN KEY (inspector_id) REFERENCES users(user_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS model_runs (
    model_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_version TEXT NOT NULL UNIQUE,
    algorithm TEXT NOT NULL,
    training_date TEXT DEFAULT CURRENT_TIMESTAMP,
    parameters TEXT,
    evaluation_metrics TEXT,
    model_location TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS upload_batches (
    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    uploaded_by INTEGER NOT NULL,
    filename TEXT NOT NULL,
    upload_timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    total_records INTEGER NOT NULL DEFAULT 0,
    valid_records INTEGER NOT NULL DEFAULT 0,
    invalid_records INTEGER NOT NULL DEFAULT 0,
    processing_status TEXT NOT NULL CHECK(processing_status IN ('uploaded', 'validated', 'processed', 'failed')) DEFAULT 'uploaded',
    validation_report TEXT,
    FOREIGN KEY (uploaded_by) REFERENCES users(user_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    details TEXT,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp);
"""


def _get_backend():
    return current_app.config.get("DB_BACKEND", "sqlite").lower()


def _adapt_query(query: str, backend: str) -> str:
    """Convert '?' placeholders to '%s' when executing against MySQL."""
    if backend == "mysql":
        return query.replace("?", "%s")
    return query


def create_connection(config=None):
    """Create a standalone database connection (outside or inside Flask request)."""
    cfg = config or current_app.config
    backend = cfg.get("DB_BACKEND", "sqlite").lower()

    if backend == "mysql":
        import mysql.connector

        conn = mysql.connector.connect(
            host=cfg["MYSQL_HOST"],
            port=cfg["MYSQL_PORT"],
            user=cfg["MYSQL_USER"],
            password=cfg["MYSQL_PASSWORD"],
            database=cfg["MYSQL_DATABASE"],
            autocommit=False,
        )
        return conn

    db_path = cfg["SQLITE_DB_PATH"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db():
    """Return a request-scoped database connection."""
    if "db_conn" not in g:
        g.db_conn = create_connection()
    return g.db_conn


def close_db(e=None):
    """Close request-scoped database connection."""
    conn = g.pop("db_conn", None)
    if conn is not None:
        conn.close()


def init_db(config=None):
    """Initialize database schema (for SQLite; MySQL uses schema.sql)."""
    cfg = config or current_app.config
    backend = cfg.get("DB_BACKEND", "sqlite").lower()
    if backend == "sqlite":
        conn = create_connection(cfg)
        try:
            conn.executescript(SQLITE_SCHEMA)
            conn.commit()
        finally:
            conn.close()


@contextmanager
def db_transaction():
    """Context manager for atomic database transactions."""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def query_all(sql: str, params=()):
    """Execute a SELECT query and return a list of dicts."""
    backend = _get_backend()
    conn = get_db()
    adapted = _adapt_query(sql, backend)
    if backend == "mysql":
        cur = conn.cursor(dictionary=True)
        cur.execute(adapted, params)
        rows = cur.fetchall()
        cur.close()
        return rows
    cur = conn.execute(adapted, params)
    return [dict(r) for r in cur.fetchall()]


def query_one(sql: str, params=()):
    """Execute a SELECT query and return a single dict or None."""
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute_write(sql: str, params=(), commit: bool = True):
    """Execute an INSERT/UPDATE/DELETE statement and return lastrowid."""
    backend = _get_backend()
    conn = get_db()
    adapted = _adapt_query(sql, backend)
    if backend == "mysql":
        cur = conn.cursor()
        cur.execute(adapted, params)
        last_id = cur.lastrowid
        cur.close()
    else:
        cur = conn.execute(adapted, params)
        last_id = cur.lastrowid
    if commit:
        conn.commit()
    return last_id


def execute_many(sql: str, seq_of_params, commit: bool = True):
    """Execute a batch INSERT/UPDATE statement."""
    backend = _get_backend()
    conn = get_db()
    adapted = _adapt_query(sql, backend)
    if backend == "mysql":
        cur = conn.cursor()
        cur.executemany(adapted, seq_of_params)
        cur.close()
    else:
        conn.executemany(adapted, seq_of_params)
    if commit:
        conn.commit()
