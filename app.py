import json
import os
import pandas as pd
from flask import Flask, jsonify, render_template, request

from config import Config
from database.db import close_db, create_connection, init_db
from database.seed import seed_database
from ml.train_model import train_and_save_model
from routes.anomaly_routes import anomaly_bp
from routes.auth_routes import auth_bp
from routes.consumer_routes import consumer_bp
from routes.dashboard_routes import dashboard_bp
from routes.inspection_routes import inspection_bp
from routes.meter_routes import meter_bp
from routes.report_routes import report_bp
from routes.upload_routes import upload_bp
from services.auth_service import generate_csrf_token, get_current_user, validate_csrf


def _bootstrap_initial_ml(app: Flask):
    """If database has readings but no trained model/anomalies yet, run initial ML pipeline."""
    conn = create_connection(app.config)
    backend = app.config.get("DB_BACKEND", "sqlite").lower()
    ph = "%s" if backend == "mysql" else "?"
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM model_runs")
        model_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM anomalies")
        anomaly_count = cur.fetchone()[0]
        if model_count > 0 and anomaly_count > 0:
            return

        cur.execute(
            """
            SELECT r.meter_id AS db_meter_id, m.meter_code AS meter_id,
                   r.reading_timestamp AS timestamp, r.units_consumed, c.consumer_type
            FROM readings r
            JOIN meters m ON r.meter_id = m.meter_id
            JOIN consumers c ON m.consumer_id = c.consumer_id
            WHERE r.reading_status = 'valid'
            ORDER BY r.meter_id, r.reading_timestamp
            """
        )
        rows = cur.fetchall()
        if not rows:
            return

        df = pd.DataFrame(
            [tuple(r) for r in rows],
            columns=["db_meter_id", "meter_id", "timestamp", "units_consumed", "consumer_type"],
        )

        train_res = train_and_save_model(
            df,
            model_dir=app.config["MODEL_FOLDER"],
            contamination=app.config["DEFAULT_CONTAMINATION"],
            z_threshold=app.config["DEFAULT_ZSCORE_THRESHOLD"],
        )

        if model_count == 0:
            cur.execute(
                f"""INSERT INTO model_runs
                    (model_version, algorithm, parameters, evaluation_metrics, model_location, is_active)
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, 1)""",
                (
                    train_res["model_version"],
                    train_res["algorithm"],
                    json.dumps(train_res["parameters"]),
                    json.dumps(train_res["evaluation_metrics"]),
                    train_res["model_location"],
                ),
            )

        if anomaly_count == 0:
            from ml.predict import run_prediction

            results_df, version = run_prediction(df, train_res["model_location"])
            flagged = (
                results_df[results_df["is_anomaly"]]
                .sort_values("risk_score", ascending=False)
                .drop_duplicates(subset=["db_meter_id", "anomaly_type"], keep="first")
                .head(120)
            )
            records = [
                (
                    int(row.db_meter_id),
                    pd.Timestamp(row.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                    str(row.anomaly_type),
                    float(row.anomaly_score),
                    float(row.z_score),
                    float(row.risk_score),
                    str(row.risk_category),
                    str(row.explanation),
                    version,
                )
                for row in flagged.itertuples(index=False)
            ]
            if records:
                cur.executemany(
                    f"""INSERT INTO anomalies
                        (meter_id, reading_timestamp, anomaly_type, anomaly_score, z_score,
                         risk_score, risk_category, explanation, model_version, status)
                        VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, 'open')""",
                    records,
                )

            # Seed 2 sample inspections for demo visibility
            cur.execute("SELECT user_id FROM users WHERE role = 'inspector' ORDER BY user_id LIMIT 1")
            insp_user = cur.fetchone()
            cur.execute("SELECT anomaly_id FROM anomalies ORDER BY risk_score DESC LIMIT 2")
            top_anoms = cur.fetchall()
            if insp_user and top_anoms:
                for idx, a_row in enumerate(top_anoms):
                    status = "completed" if idx == 1 else "assigned"
                    findings = "Meter seal intact; sudden load drop due to seasonal shutdown." if idx == 1 else None
                    confirmed = 0 if idx == 1 else None
                    cur.execute(
                        f"""INSERT INTO inspections (anomaly_id, inspector_id, inspection_date, findings, confirmed_theft, status)
                            VALUES ({ph}, {ph}, '2026-12-03', {ph}, {ph}, {ph})""",
                        (a_row[0], insp_user[0], findings, confirmed, status),
                    )
                    cur.execute(
                        f"UPDATE anomalies SET status = {ph} WHERE anomaly_id = {ph}",
                        ("closed" if idx == 1 else "under_review", a_row[0]),
                    )

        conn.commit()
    finally:
        conn.close()


def create_app(config_class=Config, bootstrap_data: bool = True) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["PROCESSED_FOLDER"], exist_ok=True)
    os.makedirs(app.config["MODEL_FOLDER"], exist_ok=True)

    app.teardown_appcontext(close_db)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(consumer_bp)
    app.register_blueprint(meter_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(anomaly_bp)
    app.register_blueprint(inspection_bp)
    app.register_blueprint(report_bp)

    @app.before_request
    def check_csrf():
        if not validate_csrf():
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Invalid or missing CSRF token"}), 403
            return render_template("error.html", code=403, message="Invalid or missing CSRF token."), 403

    @app.context_processor
    def inject_globals():
        return {
            "current_user": get_current_user(),
            "csrf_token": generate_csrf_token,
        }

    @app.errorhandler(403)
    def forbidden(e):
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "Forbidden"}), 403
        return render_template("error.html", code=403, message="You do not have permission to access this resource."), 403

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify({"success": False, "error": "Not found"}), 404
        return render_template("error.html", code=404, message="The requested page was not found."), 404

    if bootstrap_data:
        init_db(app.config)
        seed_database(app.config)
        _bootstrap_initial_ml(app)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5000, debug=True)
