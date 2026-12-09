import numpy as np
import pandas as pd


def categorize_risk(risk_score: float) -> str:
    """Categorize a 0-100 risk score into Low, Moderate, High, or Critical."""
    if risk_score >= 80.0:
        return "Critical"
    if risk_score >= 60.0:
        return "High"
    if risk_score >= 35.0:
        return "Moderate"
    return "Low"


def calculate_risk_score(
    ml_anomaly_score: float,
    z_score: float,
    usage_change: float,
    zero_usage: int,
    zero_streak: int,
    is_ml_anomaly: bool,
    is_stat_anomaly: bool,
    rolling_7_vs_30_ratio: float = 1.0,
) -> dict:
    """
    Combine ML and statistical anomaly indicators into a normalized 0-100 risk score
    for inspection prioritization (not a confirmed theft probability).
    """
    ml_severity = max(0.0, min(1.0, (-ml_anomaly_score + 0.05) / 0.30))
    ml_points = ml_severity * 42.0 if is_ml_anomaly else ml_severity * 18.0

    abs_z = abs(float(z_score))
    z_severity = max(0.0, min(1.0, abs_z / 5.0))
    z_points = z_severity * 30.0 if is_stat_anomaly else z_severity * 12.0

    pattern_points = 0.0
    reasons = []

    if is_ml_anomaly:
        reasons.append(f"Isolation Forest flagged behavioral deviation (score={ml_anomaly_score:.3f})")
    if is_stat_anomaly:
        reasons.append(f"Statistical Z-score exceeded threshold (z={z_score:.2f})")

    if zero_usage == 1 and zero_streak >= 2:
        pattern_points += min(28.0, 14.0 + zero_streak * 2.5)
        reasons.append(f"Consecutive zero-reading streak ({int(zero_streak)} days)")
    elif usage_change <= -0.45:
        drop_pct = abs(usage_change) * 100.0
        pattern_points += min(28.0, (abs(usage_change) - 0.25) * 38.0)
        reasons.append(f"Sharp consumption drop of {drop_pct:.1f}% vs 30-day baseline")
    elif rolling_7_vs_30_ratio <= 0.65:
        sustained_drop = (1.0 - rolling_7_vs_30_ratio) * 100.0
        pattern_points += min(26.0, sustained_drop * 0.48)
        reasons.append(f"Sustained 7-day average drop of {sustained_drop:.1f}% vs 30-day baseline")
    elif usage_change >= 1.20:
        spike_pct = usage_change * 100.0
        pattern_points += min(24.0, (usage_change - 0.8) * 12.0)
        reasons.append(f"Unexpected consumption spike of +{spike_pct:.1f}% vs 30-day baseline")

    risk_score = round(max(0.0, min(100.0, ml_points + z_points + pattern_points)), 2)
    category = categorize_risk(risk_score)

    if not reasons:
        reasons.append("Minor consumption variation within monitoring tolerance")

    return {
        "risk_score": risk_score,
        "risk_category": category,
        "explanation": "; ".join(reasons),
    }


def calculate_risk_scores_vectorized(df: pd.DataFrame) -> pd.DataFrame:
    """
    Vectorized risk scoring for mass datasets (100k+ rows in milliseconds).
    Expects columns: is_anomaly, is_ml_anomaly, is_stat_anomaly, anomaly_score,
    z_score, usage_change, zero_usage, zero_streak, rolling_7_vs_30_ratio.
    """
    out = df.copy()
    is_anom = out["is_anomaly"].to_numpy(dtype=bool)
    is_ml = out["is_ml_anomaly"].to_numpy(dtype=bool)
    is_stat = out["is_stat_anomaly"].to_numpy(dtype=bool)
    ml_score = out["anomaly_score"].to_numpy(dtype=float)
    z_val = out["z_score"].to_numpy(dtype=float)
    u_chg = out["usage_change"].to_numpy(dtype=float)
    z_use = out["zero_usage"].to_numpy(dtype=int)
    z_streak = out["zero_streak"].to_numpy(dtype=int)
    r7_30 = out["rolling_7_vs_30_ratio"].to_numpy(dtype=float)

    ml_sev = np.clip((-ml_score + 0.05) / 0.30, 0.0, 1.0)
    ml_pts = np.where(is_ml, ml_sev * 42.0, ml_sev * 18.0)

    z_sev = np.clip(np.abs(z_val) / 5.0, 0.0, 1.0)
    z_pts = np.where(is_stat, z_sev * 30.0, z_sev * 12.0)

    pat_pts = np.zeros(len(out), dtype=float)
    zero_mask = (z_use == 1) & (z_streak >= 2)
    drop_mask = (~zero_mask) & (u_chg <= -0.45)
    sust_mask = (~zero_mask) & (~drop_mask) & (r7_30 <= 0.65)
    spike_mask = (~zero_mask) & (~drop_mask) & (~sust_mask) & (u_chg >= 1.20)

    pat_pts[zero_mask] = np.minimum(28.0, 14.0 + z_streak[zero_mask] * 2.5)
    pat_pts[drop_mask] = np.minimum(28.0, (np.abs(u_chg[drop_mask]) - 0.25) * 38.0)
    pat_pts[sust_mask] = np.minimum(26.0, (1.0 - r7_30[sust_mask]) * 100.0 * 0.48)
    pat_pts[spike_mask] = np.minimum(24.0, (u_chg[spike_mask] - 0.8) * 12.0)

    scores = np.where(is_anom, np.round(np.clip(ml_pts + z_pts + pat_pts, 0.0, 100.0), 2), 0.0)
    out["risk_score"] = scores

    out["risk_category"] = np.select(
        [scores >= 80.0, scores >= 60.0, scores >= 35.0],
        ["Critical", "High", "Moderate"],
        default="Low",
    )

    # Build concise explanations only for flagged rows
    explanations = np.full(len(out), "", dtype=object)
    flagged_idx = np.where(is_anom)[0]
    for idx in flagged_idx:
        parts = []
        if is_ml[idx]:
            parts.append(f"ML behavioral outlier (score={ml_score[idx]:.3f})")
        if is_stat[idx]:
            parts.append(f"Z-score={z_val[idx]:.2f}")
        if zero_mask[idx]:
            parts.append(f"{z_streak[idx]}-day zero-reading streak")
        elif drop_mask[idx]:
            parts.append(f"Sharp {abs(u_chg[idx]) * 100:.0f}% consumption drop")
        elif sust_mask[idx]:
            parts.append(f"Sustained {(1.0 - r7_30[idx]) * 100:.0f}% 7-day baseline drop")
        elif spike_mask[idx]:
            parts.append(f"Consumption spike +{u_chg[idx] * 100:.0f}%")
        explanations[idx] = "; ".join(parts) if parts else "Consumption pattern deviation"

    out["explanation"] = explanations
    return out
