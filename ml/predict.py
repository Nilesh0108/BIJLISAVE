import os
import joblib
import pandas as pd


def load_model_artifact(model_path: str) -> dict:
    """Load a persisted joblib model artifact safely."""
    if not model_path or not os.path.exists(model_path):
        raise FileNotFoundError(f"Model artifact not found: {model_path}")
    artifact = joblib.load(model_path)
    if not isinstance(artifact, dict) or "detector" not in artifact:
        raise ValueError("Invalid model artifact format")
    return artifact


def run_prediction(readings_df: pd.DataFrame, model_path: str, z_threshold: float | None = None) -> tuple[pd.DataFrame, str]:
    """Run anomaly detection using a persisted model artifact."""
    artifact = load_model_artifact(model_path)
    detector = artifact["detector"]
    results = detector.detect(readings_df, z_threshold=z_threshold)
    return results, artifact.get("version", "unknown")
