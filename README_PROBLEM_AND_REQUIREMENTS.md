# BijliSave — Problem Statement, Requirements & Functional Specification

**Project:** BijliSave — Intelligent Electricity Theft & Consumption Anomaly Detection System  
**Category:** Smart Energy / Artificial Intelligence / Machine Learning  
**Context:** Smart India Hackathon (SIH)  
**Primary Stack:** Python 3.12+, Flask, Pandas, NumPy, Scikit-learn, MySQL 8 / SQLite, Bootstrap 5, Plotly.js, Leaflet.js

---

## 1. Problem Statement

Electricity distribution companies (DISCOMs) monitor tens of thousands to millions of residential, commercial, industrial, and agricultural connections. A major share of Aggregate Technical & Commercial (AT&C) losses arises from **non-technical losses** and **meter irregularities**, including:

1. **Unauthorised Connections & Meter Tampering:** Partial meter bypass (shunting), magnetic/mechanical interference, or direct hooking.
2. **Unexplained Consumption Drops or Spikes:** Sudden or sustained reductions in billed kWh without corresponding seasonal or operational changes, or sudden surges from illegal tap-ins.
3. **Faulty or Stuck Meters:** Meters reporting repeated zero-usage days or erratic/corrupted readings that go unnoticed between manual billing cycles.
4. **Manual & Disconnected Analysis:** Traditional monitoring relies on manual spreadsheet comparisons and delayed billing audits, which cannot scale across thousands of daily smart-meter or conventional readings.
5. **Unprioritised Field Inspections:** Without risk scoring, field inspection teams waste time on low-probability leads instead of high-risk feeders and consumers.
6. **Limited Geographical Visibility:** Authorities lack area-wise and feeder-wise hotspot views to pinpoint clusters of abnormal consumption.

### Decision-Support Principle
BijliSave acts strictly as an **intelligent decision-support platform**. An anomaly flag or high risk score indicates a statistically/behaviorally unusual pattern requiring physical field verification — it **never** independently confirms electricity theft or triggers automated disconnection/enforcement.

---

## 2. Product Vision & Objectives

- **Vision:** Build a transparent, data-driven electricity monitoring platform that helps DISCOMs detect abnormal consumption patterns early, prioritise field inspections, and track investigation outcomes.
- **Core Objectives:**
  - Automate ingestion, validation, and cleaning of CSV/Excel electricity consumption datasets.
  - Engineer rolling historical features and run combined Machine Learning (`Isolation Forest`) + Statistical (`Z-score`) anomaly detection.
  - Assign explainable, normalised `0–100` risk scores (`Low`, `Moderate`, `High`, `Critical`) to prioritise field inspections.
  - Enforce strict Role-Based Access Control (RBAC) across Administrators, Electricity Officers, and Field Inspectors.
  - Provide interactive dashboards, area/feeder analytics, geographic hotspot maps, and downloadable PDF/Excel reports.
  - Maintain a complete audit trail of logins, uploads, model training, alert reviews, and inspection outcomes.

---

## 3. Target Users & Role-Based Access Control (RBAC)

BijliSave enforces strict separation of duties at both the UI (sidebar/buttons) and REST API layers:

| Role | Responsibilities | Permitted Modules | Restricted (HTTP 403) |
|---|---|---|---|
| **Super Administrator (`admin`)** | User/role management, consumer & meter registry, dataset uploads, ML model training/versioning, full monitoring & audit logs | All pages & APIs (`/users`, `/upload`, `/ml-monitoring`, `/dashboard`, `/consumers`, `/meters`, `/anomalies`, `/analytics`, `/map`, `/inspections`, `/reports`) | None |
| **Electricity Officer (`officer`)** | Monitor dashboards & trends, review anomalies, run detection, assign field inspections, monitor progress, export PDF/Excel reports | `/dashboard`, `/anomalies`, `/analytics`, `/map`, `/inspections`, `/consumers` (read-only), `/meters` (read-only), `/reports`, `/ml-monitoring` (read-only) | User management (`/users`), Dataset upload (`/upload`), ML retraining (`POST /api/v1/ml/train`), Creating/editing/deleting consumers & meters |
| **Field Inspector (`inspector`)** | View only their assigned inspection cases, inspect meter readings for assigned meters, record physical findings and theft verification outcome | `/inspections` (assigned cases only), `GET /api/v1/inspections/assigned`, `PATCH /api/v1/inspections/<id>` (own cases), `GET /api/v1/meters/<id>/readings` (assigned meters only) | System-wide Dashboard, Consumers, Meters (unassigned), Uploads, Anomalies, Analytics, Map, Reports, ML Monitoring, Users |

---

## 4. Detailed Functional Requirements

| ID | Requirement | Detailed Behaviour Implemented |
|---|---|---|
| **FR-01** | **User Authentication** | Email/password login (`POST /login`, `POST /api/v1/auth/login`) with Werkzeug PBKDF2 password hashing, HTTP-only `Lax` session cookies, 8-hour session lifetime, and logout. |
| **FR-02** | **Role-Based Access Control** | `@login_required` and `@roles_required(...)` decorators enforce role permissions on every HTML route and `/api/v1/*` endpoint. |
| **FR-03** | **Consumer Management** | Register, search (by code or name), filter (by category: `residential`, `commercial`, `industrial`, `agricultural`, or area), edit, and delete consumers with `sanctioned_load_kw`. |
| **FR-04** | **Meter Management** | Register `smart` or `conventional` meters, map to consumers and feeders, track `active`/`inactive`/`faulty` status, installation date, and GPS coordinates (`latitude`, `longitude`). |
| **FR-05** | **Electricity Data Upload** | Upload `.csv` or `.xlsx` files up to 32 MB. Validates required columns (`meter_id`, `timestamp`, `units_consumed`), detects missing values, non-numeric/negative consumption, duplicate `(meter_id, timestamp)` pairs, and unregistered `meter_id`s. Returns preview rows and validation report. |
| **FR-06** | **Data Preprocessing** | Standardises timestamps (`YYYY-MM-DD HH:MM:SS`), removes duplicates and negative/invalid rows, fills optional `voltage` (230V) and `power_factor` (0.92), preserves raw uploaded files untouched in `dataset/raw/`, and writes cleaned copies to `dataset/processed/`. |
| **FR-07** | **Consumption Analysis** | Computes daily trends, monthly totals, averages, max/min, and consumer-category comparisons via `/api/v1/dashboard/consumption`. |
| **FR-08** | **ML Anomaly Detection** | Runs `IsolationForest` on meter-normalised behavioral features to detect sudden drops, sustained partial bypasses, zero-reading streaks, spikes, and erratic fluctuations. Supports model retraining and version history. |
| **FR-09** | **Statistical Detection** | Computes per-meter `Z-score` against each meter's shifted 30-day historical mean and standard deviation with configurable threshold (default `2.5`). |
| **FR-10** | **Risk Scoring & Prioritisation** | Combines ML score, Z-score magnitude, and domain pattern severity into a `0–100` risk score categorised into `Low` (<35), `Moderate` (35–59.99), `High` (60–79.99), and `Critical` (80–100), with plain-English explanations. |
| **FR-11** | **Anomaly Alert Management** | Stores unique anomaly records (`anomaly_id`, `meter_id`, `anomaly_type`, `anomaly_score`, `z_score`, `risk_score`, `risk_category`, `explanation`, `model_version`, `status`) and supports status updates (`open`, `under_review`, `escalated`, `closed`). |
| **FR-12** | **Geographic Hotspot Map** | Interactive Leaflet.js map + area/feeder tables showing meter coordinates colour-coded by `risk_category` (`Critical/High` red, `Moderate` amber, `Low` green) with category filtering. |
| **FR-13** | **Inspection Management** | End-to-end field workflow: officers assign anomalies to inspectors (`assigned`), inspectors record `inspection_date`, `findings`, `confirmed_theft` (`True`/`False`/`Pending`), and update status (`completed`/`inconclusive`), automatically updating the linked anomaly status. |
| **FR-14** | **Dashboard & Analytics** | KPI cards (Consumers, Meters, Readings, Total kWh, Open Anomalies, Inspections), 30-day Daily Consumption Trend chart, Area Anomalies bar chart, Risk Breakdown donut chart, and Top Priority Anomaly Alerts table. |
| **FR-15** | **Report Generation** | Downloadable **PDF** and **Excel (`.xlsx`)** reports across `all`, `anomalies`, `inspections`, and `areas` scopes (`/api/v1/reports/export/pdf`, `/api/v1/reports/export/excel`). |
| **FR-16** | **ML Model Monitoring** | Displays active model version, algorithm, training date, hyperparameters, evaluation metrics (`Accuracy`, `Precision`, `Recall`, `F1`, `FPR`, `Confusion Matrix`, `Latency`), and version history, plus Admin-triggered retraining. |
| **FR-17** | **Audit Logging** | Logs logins, logouts, user creation/updates, consumer/meter changes, dataset uploads/processing, ML training/detection runs, inspection assignments/updates, and report exports in `audit_logs`. |

---

## 5. Non-Functional Requirements & Business Rules

- **Performance (NFR-01):** Vectorised feature engineering, ML inference, and risk scoring process **50,000+ readings in seconds** (designed to scale to 365,000+ daily readings), with indexed `readings(reading_timestamp)`, `readings(meter_id, reading_status)`, `anomalies(meter_id)`, and `anomalies(risk_category, status)`.
- **Security (NFR-03):** PBKDF2 password hashing, parameterised SQL queries (`?` / `%s`), CSRF token validation on state-changing requests, file extension allowlisting (`csv`, `xlsx`), and strict RBAC.
- **Reliability (NFR-04):** Invalid datasets are caught during validation without crashing; database writes use transactions; original raw uploads are never overwritten.
- **Key Business Rules:**
  1. Every meter must belong to a valid consumer and feeder; every consumer must belong to a registered area.
  2. Duplicate `(meter_id, reading_timestamp)` readings are deduplicated/rejected by unique constraint.
  3. Anomaly scores are investigation priorities, never automatic proof of theft.
  4. Physical inspection outcomes (`confirmed_theft`) are stored separately from ML predictions.
