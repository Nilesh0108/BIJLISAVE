import os
from datetime import datetime, timezone
import joblib
import pandas as pd

from ml.evaluate import evaluate_detector
from services.anomaly_detector import AnomalyDetector
from services.feature_engineering import engineer_features


def train_and_save_model(
    readings_df: pd.DataFrame,
    model_dir: str,
    contamination: float = 0.05,
    z_threshold: float = 2.5,
    version_tag: str | None = None,
) -> dict:
    """
    Train Isolation Forest AnomalyDetector on historical readings,
    evaluate on independent labelled validation scenarios, and persist model artifact.
    """
    if readings_df is None or readings_df.empty:
        raise ValueError("Cannot train model: no consumption readings available.")

    feat_df = engineer_features(readings_df)
    detector = AnomalyDetector(
        contamination=contamination,
        random_state=42,
        z_threshold=z_threshold,
    )
    detector.fit(feat_df)

    eval_metrics = evaluate_detector(detector)

    os.makedirs(model_dir, exist_ok=True)
    if not version_tag:
        version_tag = "v" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    model_filename = f"isolation_forest_{version_tag}.joblib"
    model_path = os.path.join(model_dir, model_filename)

    artifact = {
        "version": version_tag,
        "algorithm": "IsolationForest + Z-Score",
        "detector": detector,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_rows": len(feat_df),
        "parameters": {
            "n_estimators": 150,
            "contamination": contamination,
            "z_threshold": z_threshold,
            "random_state": 42,
        },
        "evaluation_metrics": eval_metrics,
    }
    joblib.dump(artifact, model_path)

    return {
        "model_version": version_tag,
        "algorithm": "IsolationForest + Z-Score",
        "model_location": model_path,
        "parameters": artifact["parameters"],
        "evaluation_metrics": eval_metrics,
        "training_rows": len(feat_df),
    }
