import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from services.feature_engineering import FEATURE_COLUMNS, engineer_features
from services.risk_engine import calculate_risk_scores_vectorized


# Scale-invariant behavioral features so residential & industrial meters are evaluated fairly
ML_MODEL_FEATURES = [
    "usage_change",
    "ratio_to_baseline",
    "rolling_7_vs_30_ratio",
    "volatility_ratio",
    "zero_usage",
    "day_of_week",
]


def compute_statistical_zscore(df: pd.DataFrame, z_threshold: float = 2.5) -> pd.DataFrame:
    """Vectorized per-meter Z-score against prior 30-day historical baseline."""
    out = df.copy()
    prior_mean = out["prior_avg_30"] if "prior_avg_30" in out.columns else out["avg_30_days"]
    prior_std = out["prior_std_30"] if "prior_std_30" in out.columns else out["std_30_days"]

    # Floor standard deviation at 12% of prior mean (min 0.5 kWh) to prevent division blowups on flat meters
    safe_std = np.maximum(prior_std.to_numpy(dtype=float), np.maximum(prior_mean.to_numpy(dtype=float) * 0.12, 0.5))
    z_scores = (out["units_consumed"].to_numpy(dtype=float) - prior_mean.to_numpy(dtype=float)) / safe_std
    out["z_score"] = np.clip(z_scores, -15.0, 15.0)
    out["is_stat_anomaly"] = np.abs(out["z_score"]) >= float(z_threshold)
    return out


class AnomalyDetector:
    """
    High-speed, scale-invariant anomaly detector combining:
    1. Isolation Forest on meter-normalized behavioral features
    2. Per-meter Z-score statistical deviation
    3. Real-world fraud pattern indicators (partial bypass, sudden drop, zero streak, spike, erratic)
    """

    def __init__(self, contamination: float = 0.05, random_state: int = 42, z_threshold: float = 2.5):
        self.contamination = float(contamination)
        self.random_state = int(random_state)
        self.z_threshold = float(z_threshold)
        self.scaler = StandardScaler()
        self.model = IsolationForest(
            n_estimators=150,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=1,
        )
        self.is_fitted = False

    def fit(self, features_df: pd.DataFrame):
        """Fit scaler and Isolation Forest on normalized behavioral features."""
        if features_df is None or features_df.empty:
            raise ValueError("Cannot train AnomalyDetector on empty dataset")
        if not all(col in features_df.columns for col in FEATURE_COLUMNS):
            features_df = engineer_features(features_df)
        X = features_df[ML_MODEL_FEATURES].to_numpy(dtype=float)
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled)
        self.is_fitted = True
        return self

    def detect(self, readings_df: pd.DataFrame, z_threshold: float | None = None) -> pd.DataFrame:
        """Vectorized feature engineering, ML inference, statistical Z-score, and risk scoring."""
        if readings_df is None or readings_df.empty:
            return pd.DataFrame()

        thresh = self.z_threshold if z_threshold is None else float(z_threshold)
        feat_df = engineer_features(readings_df)
        if feat_df.empty:
            return pd.DataFrame()

        if not self.is_fitted:
            self.fit(feat_df)

        X = feat_df[ML_MODEL_FEATURES].to_numpy(dtype=float)
        X_scaled = self.scaler.transform(X)

        preds = self.model.predict(X_scaled)  # -1 = anomaly, 1 = normal
        scores = self.model.decision_function(X_scaled)

        feat_df["is_ml_anomaly"] = preds == -1
        feat_df["anomaly_score"] = np.round(scores.astype(float), 6)

        feat_df = compute_statistical_zscore(feat_df, z_threshold=thresh)

        # Real-world fraud pattern gates (prevents false positives on minor normal noise)
        zero_streak_flag = (feat_df["zero_usage"] == 1) & (feat_df["zero_streak"] >= 2)
        sudden_drop_flag = feat_df["usage_change"] <= -0.45
        sustained_bypass_flag = feat_df["rolling_7_vs_30_ratio"] <= 0.65
        spike_flag = feat_df["usage_change"] >= 1.30
        erratic_flag = (feat_df["volatility_ratio"] >= 0.70) & feat_df["is_ml_anomaly"]

        pattern_confirmed = zero_streak_flag | sudden_drop_flag | sustained_bypass_flag | spike_flag | erratic_flag
        # Flag if statistical Z-score & pattern agree, or ML + pattern agree, or extreme Z-score (>= 3.2)
        feat_df["is_anomaly"] = (
            pattern_confirmed
            | (feat_df["is_ml_anomaly"] & feat_df["is_stat_anomaly"])
            | (feat_df["z_score"].abs() >= max(3.2, thresh + 0.5))
        )

        # Vectorized anomaly classification
        feat_df["anomaly_type"] = np.select(
            [
                ~feat_df["is_anomaly"],
                zero_streak_flag,
                sudden_drop_flag,
                sustained_bypass_flag,
                spike_flag,
                erratic_flag,
            ],
            [
                "Normal",
                "Abnormal Zero-Reading Pattern",
                "Sudden Consumption Reduction",
                "Sustained Partial Bypass",
                "Unexpected Consumption Spike",
                "Repeated Fluctuations",
            ],
            default="Multivariate Consumption Anomaly",
        )

        feat_df = calculate_risk_scores_vectorized(feat_df)
        return feat_df
