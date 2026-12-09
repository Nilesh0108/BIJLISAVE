-- BijliSave MySQL 8 Database Schema
CREATE DATABASE IF NOT EXISTS bijlisave_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE bijlisave_db;

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'officer', 'inspector') NOT NULL DEFAULT 'officer',
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Geographical Areas
CREATE TABLE IF NOT EXISTS areas (
    area_id INT AUTO_INCREMENT PRIMARY KEY,
    area_name VARCHAR(120) NOT NULL UNIQUE,
    district VARCHAR(120) NOT NULL,
    latitude DECIMAL(10, 6) NULL,
    longitude DECIMAL(10, 6) NULL
);

-- 3. Feeders
CREATE TABLE IF NOT EXISTS feeders (
    feeder_id INT AUTO_INCREMENT PRIMARY KEY,
    feeder_code VARCHAR(60) NOT NULL UNIQUE,
    area_id INT NOT NULL,
    feeder_capacity DECIMAL(12, 2) NULL,
    FOREIGN KEY (area_id) REFERENCES areas(area_id) ON DELETE RESTRICT
);

-- 4. Consumers
CREATE TABLE IF NOT EXISTS consumers (
    consumer_id INT AUTO_INCREMENT PRIMARY KEY,
    consumer_code VARCHAR(60) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    consumer_type ENUM('residential', 'commercial', 'industrial', 'agricultural') NOT NULL DEFAULT 'residential',
    area_id INT NOT NULL,
    sanctioned_load_kw DECIMAL(10, 2) NOT NULL DEFAULT 2.00,
    FOREIGN KEY (area_id) REFERENCES areas(area_id) ON DELETE RESTRICT
);

-- 5. Meters
CREATE TABLE IF NOT EXISTS meters (
    meter_id INT AUTO_INCREMENT PRIMARY KEY,
    meter_code VARCHAR(60) NOT NULL UNIQUE,
    consumer_id INT NOT NULL,
    feeder_id INT NOT NULL,
    meter_type ENUM('smart', 'conventional') NOT NULL DEFAULT 'smart',
    meter_status ENUM('active', 'inactive', 'faulty') NOT NULL DEFAULT 'active',
    installation_date DATE NOT NULL,
    latitude DECIMAL(10, 6) NULL,
    longitude DECIMAL(10, 6) NULL,
    FOREIGN KEY (consumer_id) REFERENCES consumers(consumer_id) ON DELETE CASCADE,
    FOREIGN KEY (feeder_id) REFERENCES feeders(feeder_id) ON DELETE RESTRICT
);

-- 6. Readings
CREATE TABLE IF NOT EXISTS readings (
    reading_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    meter_id INT NOT NULL,
    reading_timestamp DATETIME NOT NULL,
    units_consumed DECIMAL(12, 3) NOT NULL,
    voltage DECIMAL(8, 2) NULL,
    current DECIMAL(8, 2) NULL,
    power_factor DECIMAL(5, 3) NULL,
    reading_status ENUM('valid', 'missing', 'invalid') NOT NULL DEFAULT 'valid',
    batch_id INT NULL,
    UNIQUE KEY uq_meter_timestamp (meter_id, reading_timestamp),
    INDEX idx_readings_timestamp (reading_timestamp),
    INDEX idx_readings_meter_status (meter_id, reading_status),
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE CASCADE
);

-- 7. Anomalies
CREATE TABLE IF NOT EXISTS anomalies (
    anomaly_id INT AUTO_INCREMENT PRIMARY KEY,
    meter_id INT NOT NULL,
    reading_timestamp DATETIME NULL,
    anomaly_type VARCHAR(100) NOT NULL,
    anomaly_score DECIMAL(10, 6) NOT NULL,
    z_score DECIMAL(10, 4) NULL,
    risk_score DECIMAL(6, 2) NOT NULL,
    risk_category ENUM('Low', 'Moderate', 'High', 'Critical') NOT NULL DEFAULT 'Low',
    explanation TEXT NULL,
    model_version VARCHAR(60) NOT NULL,
    status ENUM('open', 'under_review', 'closed', 'escalated') NOT NULL DEFAULT 'open',
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_anomalies_meter (meter_id),
    INDEX idx_anomalies_risk (risk_category, status),
    FOREIGN KEY (meter_id) REFERENCES meters(meter_id) ON DELETE CASCADE
);

-- 8. Inspections
CREATE TABLE IF NOT EXISTS inspections (
    inspection_id INT AUTO_INCREMENT PRIMARY KEY,
    anomaly_id INT NOT NULL,
    inspector_id INT NOT NULL,
    inspection_date DATE NULL,
    findings TEXT NULL,
    confirmed_theft BOOLEAN NULL,
    status ENUM('pending', 'assigned', 'completed', 'inconclusive') NOT NULL DEFAULT 'assigned',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (anomaly_id) REFERENCES anomalies(anomaly_id) ON DELETE CASCADE,
    FOREIGN KEY (inspector_id) REFERENCES users(user_id) ON DELETE RESTRICT
);

-- 9. Model Runs
CREATE TABLE IF NOT EXISTS model_runs (
    model_run_id INT AUTO_INCREMENT PRIMARY KEY,
    model_version VARCHAR(60) NOT NULL UNIQUE,
    algorithm VARCHAR(80) NOT NULL,
    training_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    parameters TEXT NULL,
    evaluation_metrics TEXT NULL,
    model_location VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 10. Upload Batches
CREATE TABLE IF NOT EXISTS upload_batches (
    batch_id INT AUTO_INCREMENT PRIMARY KEY,
    uploaded_by INT NOT NULL,
    filename VARCHAR(255) NOT NULL,
    upload_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_records INT NOT NULL DEFAULT 0,
    valid_records INT NOT NULL DEFAULT 0,
    invalid_records INT NOT NULL DEFAULT 0,
    processing_status ENUM('uploaded', 'validated', 'processed', 'failed') NOT NULL DEFAULT 'uploaded',
    validation_report TEXT NULL,
    FOREIGN KEY (uploaded_by) REFERENCES users(user_id) ON DELETE RESTRICT
);

-- 11. Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    action VARCHAR(120) NOT NULL,
    entity_type VARCHAR(80) NULL,
    entity_id VARCHAR(80) NULL,
    details TEXT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_timestamp (timestamp),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);
