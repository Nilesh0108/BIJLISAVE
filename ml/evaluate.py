import time
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score


def build_labelled_validation_dataset(seed: int = 99) -> pd.DataFrame:
    """
    Generate an independent labelled validation dataset covering normal consumption
    (with realistic weekend & seasonal variation) and 5 real-world fraud/fault patterns:
    - sudden drop (meter bypass)
    - sustained partial bypass (45-55% reduction over 2+ weeks)
    - abnormal zero-reading streak
    - unexpected consumption spike (illegal hookup)
    - erratic meter fluctuations
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2026-09-01", periods=60, freq="D")
    rows = []

    scenarios = [
        ("VAL-RES-NORM", "residential", 14.0, "normal"),
        ("VAL-COM-NORM", "commercial", 65.0, "normal"),
        ("VAL-IND-NORM", "industrial", 210.0, "normal"),
        ("VAL-AGR-NORM", "agricultural", 34.0, "normal"),
        ("VAL-RES-DROP", "residential", 16.0, "drop"),
        ("VAL-RES-BYPASS", "residential", 18.0, "partial_bypass"),
        ("VAL-COM-ZERO", "commercial", 70.0, "zero"),
        ("VAL-IND-SPIKE", "industrial", 190.0, "spike"),
        ("VAL-AGR-FLUCT", "agricultural", 32.0, "fluct"),
    ]

    for meter_id, c_type, base, kind in scenarios:
        for i, ts in enumerate(dates):
            weekend_factor = 0.88 if ts.weekday() >= 5 and c_type in ("commercial", "industrial") else 1.02
            seasonal = 1.0 + 0.06 * np.sin(2 * np.pi * i / 30.0)
            units = max(0.5, (base * weekend_factor * seasonal) + rng.normal(0.0, base * 0.06))
            label = 0
            if kind == "drop" and i >= 48:
                units = base * 0.15
                label = 1
            elif kind == "partial_bypass" and i >= 45:
                units = base * 0.42  # sustained 58% drop (partial shunt)
                label = 1
            elif kind == "zero" and 45 <= i <= 52:
                units = 0.0
                label = 1 if i >= 46 else 0  # streak starts on 2nd consecutive zero day
            elif kind == "spike" and i in (50, 54):
                units = base * 3.4
                label = 1
            elif kind == "fluct" and i >= 46:
                units = base * (2.6 if i % 2 == 0 else 0.12)
                label = 1

            rows.append({
                "meter_id": meter_id,
                "timestamp": ts,
                "units_consumed": round(float(units), 3),
                "consumer_type": c_type,
                "true_label": label,
            })

    return pd.DataFrame(rows)


def evaluate_detector(detector, labelled_df: pd.DataFrame | None = None) -> dict:
    """
    Evaluate AnomalyDetector on labelled validation data.
    Returns accuracy, precision, recall, f1_score, false_positive_rate,
    confusion_matrix, detection_latency_ms, and category_metrics.
    """
    if labelled_df is None:
        labelled_df = build_labelled_validation_dataset()

    eval_input = labelled_df.copy()
    eval_input["timestamp"] = pd.to_datetime(eval_input["timestamp"])
    eval_input = eval_input.sort_values(["meter_id", "timestamp"]).reset_index(drop=True)

    t0 = time.perf_counter()
    results = detector.detect(eval_input)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    y_true = eval_input["true_label"].to_numpy(dtype=int)
    y_pred = results["is_anomaly"].astype(int).to_numpy()

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    category_metrics = {}
    for c_type, grp in results.groupby("consumer_type"):
        yt = eval_input.loc[grp.index, "true_label"].to_numpy(dtype=int)
        yp = grp["is_anomaly"].astype(int).to_numpy()
        category_metrics[str(c_type)] = {
            "count": int(len(grp)),
            "accuracy": round(float(accuracy_score(yt, yp)), 4),
            "precision": round(float(precision_score(yt, yp, zero_division=0)), 4),
            "recall": round(float(recall_score(yt, yp, zero_division=0)), 4),
            "f1_score": round(float(f1_score(yt, yp, zero_division=0)), 4),
        }

    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "false_positive_rate": round(fpr, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "detection_latency_ms": latency_ms,
        "total_validation_records": int(len(y_true)),
        "category_metrics": category_metrics,
    }
