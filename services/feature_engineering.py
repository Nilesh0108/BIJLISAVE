import numpy as np
import pandas as pd


CONSUMER_TYPE_MAP = {
    "residential": 0,
    "commercial": 1,
    "industrial": 2,
    "agricultural": 3,
}

FEATURE_COLUMNS = [
    "units_consumed",
    "avg_7_days",
    "avg_30_days",
    "std_30_days",
    "usage_change",
    "ratio_to_baseline",
    "rolling_7_vs_30_ratio",
    "volatility_ratio",
    "zero_usage",
    "max_usage",
    "min_usage",
    "consumer_type_code",
    "day_of_week",
]


def engineer_features(readings_df: pd.DataFrame) -> pd.DataFrame:
    """
    Vectorized feature engineering for electricity consumption records.
    Generates meter-normalized and rolling features suitable for mass datasets (100k+ rows).
    """
    if readings_df is None or readings_df.empty:
        return pd.DataFrame()

    df = readings_df.copy()
    if "reading_timestamp" in df.columns and "timestamp" not in df.columns:
        df["timestamp"] = df["reading_timestamp"]

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["units_consumed"] = pd.to_numeric(df["units_consumed"], errors="coerce")
    df = df.dropna(subset=["timestamp", "units_consumed"]).copy()

    if "consumer_type" not in df.columns:
        df["consumer_type"] = "residential"
    df["consumer_type"] = df["consumer_type"].fillna("residential").astype(str).str.lower()
    df["consumer_type_code"] = df["consumer_type"].map(CONSUMER_TYPE_MAP).fillna(0).astype(int)

    df = df.sort_values(["meter_id", "timestamp"]).reset_index(drop=True)
    grouped = df.groupby("meter_id", sort=False)

    # Rolling statistics
    df["avg_7_days"] = grouped["units_consumed"].transform(
        lambda s: s.rolling(window=7, min_periods=1).mean()
    )
    df["avg_30_days"] = grouped["units_consumed"].transform(
        lambda s: s.rolling(window=30, min_periods=1).mean()
    )
    df["std_30_days"] = grouped["units_consumed"].transform(
        lambda s: s.rolling(window=30, min_periods=2).std()
    ).fillna(0.0)

    # Prior 30-day baseline (shifted by 1 day so current reading doesn't pollute its own baseline)
    prior_baseline = grouped["units_consumed"].transform(
        lambda s: s.shift(1).rolling(window=30, min_periods=1).mean()
    ).fillna(df["avg_30_days"])

    df["prior_avg_30"] = prior_baseline
    df["prior_std_30"] = grouped["units_consumed"].transform(
        lambda s: s.shift(1).rolling(window=30, min_periods=2).std()
    ).fillna(df["std_30_days"])

    safe_base = np.where(np.abs(prior_baseline) < 1e-3, 1.0, prior_baseline)
    df["usage_change"] = ((df["units_consumed"] - prior_baseline) / safe_base).clip(-5.0, 10.0)
    df["ratio_to_baseline"] = (df["units_consumed"] / safe_base).clip(0.0, 10.0)
    df["rolling_7_vs_30_ratio"] = (df["avg_7_days"] / safe_base).clip(0.0, 10.0)
    df["volatility_ratio"] = (df["std_30_days"] / np.maximum(df["avg_30_days"], 1.0)).clip(0.0, 5.0)

    is_zero = (df["units_consumed"] <= 0.001).astype(int)
    df["zero_usage"] = is_zero

    # Vectorized consecutive zero-usage streak per meter
    meter_changed = df["meter_id"] != df["meter_id"].shift(1)
    reset_group = (is_zero == 0) | meter_changed
    streak_id = reset_group.cumsum()
    df["zero_streak"] = is_zero.groupby(streak_id).cumsum()

    df["max_usage"] = grouped["units_consumed"].cummax()
    df["min_usage"] = grouped["units_consumed"].cummin()
    df["day_of_week"] = df["timestamp"].dt.dayofweek.astype(int)

    df[FEATURE_COLUMNS] = df[FEATURE_COLUMNS].replace([np.inf, -np.inf], 0.0).fillna(0.0)
    return df
