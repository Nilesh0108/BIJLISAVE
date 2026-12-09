# BijliSave — System Architecture, Directory Guide & ML Mathematical Logic

This document explains the internal architecture of **BijliSave**, the purpose of every folder and file, how each feature executes end-to-end, and the exact mathematical & Machine Learning logic used in the backend.

---

## 1. System Architecture Overview

BijliSave uses a **5-layer modular Flask architecture** with dual relational database support (**SQLite** out-of-the-box for local/SIH demos, and **MySQL 8** for production via `DB_BACKEND=mysql`).

```text
+-----------------------------------------------------------------------+
| 1. PRESENTATION LAYER (Bootstrap 5 + Plotly.js + Leaflet.js + JS)     |
|    templates/*.html, static/css/style.css, static/js/charts.js        |
+-----------------------------------+-----------------------------------+
                                    | HTTP / JSON + CSRF Token
+-----------------------------------v-----------------------------------+
| 2. APPLICATION & ROUTING LAYER (Flask Blueprints + RBAC + Audit)      |
|    app.py, routes/*_routes.py, services/auth_service.py               |
+-----------------------------------+-----------------------------------+
                                    |
          +-------------------------+-------------------------+
          |                         |                         |
+---------v---------+     +---------v---------+     +---------v---------+
| 3. DATA PROCESSING|     | 4. ML & RISK      |     | 5. ANALYTICS &    |
|    LAYER          |     |    LAYER          |     |    REPORTING      |
| data_validator.py |     | anomaly_detector  |     | analytics.py      |
| data_cleaner.py   |     | risk_engine.py    |     | report_generator  |
| feature_eng.py    |     | ml/train,predict  |     | audit_service.py  |
+---------+---------+     +---------+---------+     +---------+---------+
          |                         |                         |
          +-------------------------+-------------------------+
                                    | Parameterized SQL (? / %s)
+-----------------------------------v-----------------------------------+
| 6. DATABASE LAYER (database/db.py, database/schema.sql, models/*.py)  |
|    11 Tables: users, areas, feeders, consumers, meters, readings,     |
|    anomalies, inspections, model_runs, upload_batches, audit_logs     |
+-----------------------------------------------------------------------+
```

---

## 2. Complete Directory & File Breakdown

### Root Files
- `app.py`: Flask application factory (`create_app`). Registers all 8 blueprints, enforces `before_request` CSRF validation (`validate_csrf()`), injects `current_user` and `csrf_token` into templates, handles `403`/`404` errors, and runs `_bootstrap_initial_ml()` on first launch to seed data and train the initial model.
- `config.py`: Holds `Config` and `TestConfig` (secret key, session cookie security, `DB_BACKEND`, `SQLITE_DB_PATH`, MySQL connection settings, upload limits, and ML defaults: `DEFAULT_CONTAMINATION=0.05`, `DEFAULT_ZSCORE_THRESHOLD=2.5`).
- `requirements.txt`: Python dependencies (`Flask`, `Werkzeug`, `pandas`, `numpy`, `scikit-learn`, `joblib`, `openpyxl`, `reportlab`, `Flask-Login`, `Flask-WTF`, `folium`, `mysql-connector-python`, `gunicorn`, `pytest`).

### `database/` — Persistence & Seeding
- `database/schema.sql`: Full MySQL 8 DDL creating `bijlisave_db` and all 11 tables with foreign keys, unique constraints (`uq_meter_timestamp`), and performance indexes.
- `database/db.py`: Database abstraction layer supporting both `sqlite3` and `mysql.connector`. Automatically translates `?` placeholders to `%s` for MySQL, manages request-scoped connections (`get_db`, `close_db`), atomic transactions (`db_transaction`), and provides `query_all`, `query_one`, `execute_write`, and `execute_many`.
- `database/seed.py`: Seeds 4 default users, 5 Bengaluru areas with GPS coordinates, 6 feeders, 40 consumers/meters across 4 categories, and generates 90 days of synthetic readings (`dataset/raw/sample_readings.csv`) containing injected real-world fraud patterns.

### `models/` — Data-Access Objects (SQL Queries)
- `models/user.py`: `list_users`, `get_user_by_id`, `update_user_role_status`.
- `models/consumer.py`: `list_consumers` (with search/category/area filters), `get_consumer`, `create_consumer`, `update_consumer`, `delete_consumer`, `list_areas`.
- `models/meter.py`: `list_meters`, `get_meter`, `get_meter_by_code`, `create_meter`, `update_meter_status`, `list_feeders`.
- `models/reading.py`: `get_meter_readings`, `get_all_readings_for_ml` (joins `readings` + `meters` + `consumers`), `bulk_insert_readings` (`INSERT OR IGNORE` / `INSERT IGNORE`).
- `models/anomaly.py`: `list_anomalies`, `get_anomaly`, `update_anomaly_status`, `save_detected_anomalies`.
- `models/inspection.py`: `list_inspections` (supports `inspector_id` scoping), `get_inspection`, `create_inspection`, `update_inspection`.

### `routes/` — HTTP Pages & `/api/v1/` REST Endpoints
- `routes/auth_routes.py`: Login/logout pages, `/users` (Admin), `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/profile`, `/api/v1/users`.
- `routes/dashboard_routes.py`: `/` & `/dashboard` (redirects `inspector` to `/inspections`), `/analytics`, `/map`, and `/api/v1/dashboard/{summary,consumption,anomalies,areas,losses}`.
- `routes/consumer_routes.py`: `/consumers` and `/api/v1/consumers` (`GET` for `admin`/`officer`; `POST`/`PUT`/`DELETE` for `admin` only).
- `routes/meter_routes.py`: `/meters` and `/api/v1/meters` (`POST`/`PATCH` for `admin` only; `/readings` scoped for `inspector` to assigned meters only).
- `routes/upload_routes.py`: `/upload` and `/api/v1/data/{upload,uploads,preview/<id>,process/<id>}` (`admin` only).
- `routes/anomaly_routes.py`: `/anomalies`, `/ml-monitoring`, `/api/v1/anomalies/*`, and `/api/v1/ml/{train,detect,model-info,evaluation}`.
- `routes/inspection_routes.py`: `/inspections` and `/api/v1/inspections/*` (assigning cases for `admin`/`officer`; updating findings for assigned `inspector`).
- `routes/report_routes.py`: `/reports` and `/api/v1/reports/{consumption,anomalies,inspections,export/pdf,export/excel}`.

### `services/` — Core Business Logic & Algorithms
- `services/auth_service.py`: Password verification (`check_password_hash`), user creation (`generate_password_hash`), session lookup, per-session CSRF token generation/verification (`hmac.compare_digest`), and `@login_required` / `@roles_required` decorators.
- `services/audit_service.py`: `log_audit()` and `get_recent_audit_logs()`.
- `services/data_validator.py`: `load_tabular_file()` (CSV + XLSX via `openpyxl` or pure-Python `zipfile`/XML fallback) and `validate_dataset()`.
- `services/data_cleaner.py`: `clean_readings_dataframe()` — standardises timestamps, drops invalid/negative rows, deduplicates `(meter_id, timestamp)`, normalises optional electrical columns.
- `services/feature_engineering.py`: Vectorised rolling feature generator (`engineer_features`).
- `services/anomaly_detector.py`: `AnomalyDetector` class combining Isolation Forest, Z-score, and fraud pattern gates.
- `services/risk_engine.py`: `calculate_risk_score`, `categorize_risk`, and `calculate_risk_scores_vectorized`.
- `services/analytics.py`: SQL aggregations for dashboard KPIs, daily/monthly/category consumption, area/feeder loss summaries, and map hotspots.
- `services/report_generator.py`: Generates `.xlsx` (`openpyxl` or pure-Python OOXML fallback) and `.pdf` (`reportlab` or pure-Python PDF 1.4 writer fallback).

### `ml/` — Model Lifecycle
- `ml/train_model.py`: `train_and_save_model()` fits `AnomalyDetector`, runs validation evaluation, and saves versioned `.joblib` bundles to `ml/saved_models/`.
- `ml/predict.py`: `load_model_artifact()` and `run_prediction()`.
- `ml/evaluate.py`: `build_labelled_validation_dataset()` and `evaluate_detector()`.

### `templates/` & `static/` — Frontend
- `templates/`: `base.html`, `login.html`, `dashboard.html`, `consumers.html`, `meters.html`, `upload.html`, `anomalies.html`, `analytics.html`, `map.html`, `inspections.html`, `reports.html`, `ml_monitoring.html`, `users.html`, `error.html`.
- `static/css/style.css`: Responsive layout, sidebar grouping, KPI cards, risk badges.
- `static/js/charts.js`: `apiFetch()` (automatically injects `X-CSRFToken`), `renderConsumptionLineChart`, `renderAreaBarChart`, `renderCategoryBarChart`, `renderMonthlyBarChart`, `renderRiskDonutChart`.

### `tests/` — Automated Test Suite
- `tests/test_auth.py`: Authentication and strict RBAC tests for `admin`, `officer`, and `inspector`.
- `tests/test_data.py`: Dataset validation, cleaning, and feature engineering tests.
- `tests/test_ml.py`: Risk scoring, real-world fraud evaluation accuracy, and 50,000-row mass dataset performance benchmark.
- `tests/test_api.py`: End-to-end API workflow tests (dashboard, CSV upload/process, inspection lifecycle, PDF/Excel export).

---

## 3. How the ML Model & Backend Calculations Work

### Step 1: Vectorised Feature Engineering (`services/feature_engineering.py`)
Readings are sorted by `(meter_id, timestamp)`. For each meter independently:

1. **Rolling Averages & Volatility:**
   - `avg_7_days` = 7-day rolling mean of `units_consumed`
   - `avg_30_days` = 30-day rolling mean of `units_consumed`
   - `std_30_days` = 30-day rolling standard deviation of `units_consumed`
2. **Shifted Prior Baseline (prevents current anomaly from distorting its own baseline):**
   - `prior_avg_30` = 30-day rolling mean shifted by 1 day (`shift(1)`)
   - `prior_std_30` = 30-day rolling std shifted by 1 day (`shift(1)`)
3. **Scale-Invariant Behavioral Ratios:**
   - $\text{usage\_change} = \text{clip}\left(\frac{\text{units\_consumed} - \text{prior\_avg\_30}}{\max(|\text{prior\_avg\_30}|, 10^{-3})},\ -5.0,\ 10.0\right)$
   - $\text{ratio\_to\_baseline} = \text{clip}\left(\frac{\text{units\_consumed}}{\text{safe\_base}},\ 0.0,\ 10.0\right)$
   - $\text{rolling\_7\_vs\_30\_ratio} = \text{clip}\left(\frac{\text{avg\_7\_days}}{\text{safe\_base}},\ 0.0,\ 10.0\right)$ (detects sustained partial meter bypasses!)
   - $\text{volatility\_ratio} = \text{clip}\left(\frac{\text{std\_30\_days}}{\max(\text{avg\_30\_days}, 1.0)},\ 0.0,\ 5.0\right)$
4. **Zero-Usage Streak:**
   - `zero_usage` = `1` if `units_consumed <= 0.001` else `0`
   - `zero_streak` = vectorised count of consecutive zero-usage days for that meter.

### Step 2: Scale-Invariant Isolation Forest (`services/anomaly_detector.py`)
Instead of feeding raw `units_consumed` (where a normal 250 kWh industrial meter looks like an outlier next to a 15 kWh residential meter), `AnomalyDetector` standardises (`StandardScaler`) and trains `IsolationForest(n_estimators=150, contamination=0.05, random_state=42)` on **6 scale-invariant behavioral features** (`ML_MODEL_FEATURES`):
- `usage_change`, `ratio_to_baseline`, `rolling_7_vs_30_ratio`, `volatility_ratio`, `zero_usage`, `day_of_week`.

The model outputs:
- `is_ml_anomaly`: `True` when `model.predict(X_scaled) == -1`
- `anomaly_score`: `model.decision_function(X_scaled)` (more negative = stronger outlier).

### Step 3: Per-Meter Statistical Z-Score
To avoid division blowups on flat meters, the denominator is floored at 12% of the prior mean (minimum `0.5` kWh):
$$\text{safe\_std} = \max\big(\text{prior\_std\_30},\ \max(\text{prior\_avg\_30} \times 0.12,\ 0.5)\big)$$
$$z = \text{clip}\left(\frac{\text{units\_consumed} - \text{prior\_avg\_30}}{\text{safe\_std}},\ -15.0,\ 15.0\right)$$
`is_stat_anomaly` is `True` when $|z| \ge z\_\text{threshold}$ (default `2.5`).

### Step 4: Real-World Fraud Pattern Gates & Composite Decision
To eliminate false positives from minor normal noise while catching real-world fraud, 5 domain gates are evaluated vectorially:
- **Abnormal Zero-Reading Pattern:** `zero_usage == 1` AND `zero_streak >= 2`
- **Sudden Consumption Reduction (Bypass):** `usage_change <= -0.45`
- **Sustained Partial Bypass (Shunt):** `rolling_7_vs_30_ratio <= 0.65`
- **Unexpected Consumption Spike (Hookup):** `usage_change >= 1.30`
- **Repeated Fluctuations (Tampered/Faulty Meter):** `volatility_ratio >= 0.70` AND `is_ml_anomaly`

A reading is flagged (`is_anomaly = True`) if:
1. Any of the 5 domain pattern gates triggers, **OR**
2. Both `is_ml_anomaly` and `is_stat_anomaly` agree, **OR**
3. $|z| \ge \max(3.2,\ z\_\text{threshold} + 0.5)$.

### Step 5: Vectorised Risk Scoring (`services/risk_engine.py`)
For each flagged reading, a `0–100` inspection priority score is computed from three additive components:

1. **ML Component (0–42 pts):**
   $$\text{ml\_sev} = \text{clip}\left(\frac{-\text{anomaly\_score} + 0.05}{0.30},\ 0,\ 1\right), \quad \text{ml\_pts} = \begin{cases} 42 \cdot \text{ml\_sev} & \text{if ML flagged} \\ 18 \cdot \text{ml\_sev} & \text{otherwise} \end{cases}$$
2. **Statistical Z-Score Component (0–30 pts):**
   $$z\_\text{sev} = \text{clip}\left(\frac{|z|}{5.0},\ 0,\ 1\right), \quad z\_\text{pts} = \begin{cases} 30 \cdot z\_\text{sev} & \text{if Z-flagged} \\ 12 \cdot z\_\text{sev} & \text{otherwise} \end{cases}$$
3. **Domain Pattern Severity (0–28 pts):**
   - Zero streak ($\ge 2$ days): $\min(28,\ 14 + 2.5 \times \text{zero\_streak})$
   - Sudden drop ($\le -45\%$): $\min(28,\ (|\text{usage\_change}| - 0.25) \times 38)$
   - Sustained 7-day drop ($\text{ratio} \le 0.65$): $\min(26,\ (1 - \text{rolling\_7\_vs\_30\_ratio}) \times 100 \times 0.48)$
   - Spike ($\ge +120\%$): $\min(24,\ (\text{usage\_change} - 0.8) \times 12)$

The total is clamped to `[0, 100]` and categorised as:
- **Critical:** $\ge 80$ | **High:** $60\text{–}79.99$ | **Moderate:** $35\text{–}59.99$ | **Low:** $< 35$.

### Step 6: Alert Deduplication & Validation Performance
- When `POST /api/v1/ml/detect` runs on mass datasets, flagged events are sorted by `risk_score` descending and deduplicated per `(db_meter_id, anomaly_type)` (top 300) so every suspicious meter is surfaced without flooding the queue.
- **Observed Validation Benchmark** (`ml/evaluate.py`, 540 labelled records across all 4 consumer types and 5 fraud patterns):
  - **Accuracy:** `98.89%` | **Precision:** `92.31%` | **Recall:** `96.00%` | **F1 Score:** `94.12%` | **FPR:** `0.82%` (`TP=48, FP=4, FN=2, TN=486`, `104.06 ms` latency).
