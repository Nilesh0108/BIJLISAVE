import pandas as pd
import numpy as np


def clean_readings_dataframe(df: pd.DataFrame, known_meter_codes=None) -> tuple[pd.DataFrame, dict]:
    """
    Clean and standardize electricity consumption records without mutating input df.
    Returns (cleaned_df, summary_stats).
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["meter_id", "timestamp", "units_consumed", "voltage", "current", "power_factor", "reading_status"]), {
            "input_rows": 0,
            "cleaned_rows": 0,
            "dropped_rows": 0,
            "duplicates_removed": 0,
            "negative_removed": 0,
        }

    work = df.copy()
    work.columns = [str(c).strip().lower() for c in work.columns]
    input_rows = len(work)

    # Standardize meter_id
    work["meter_id"] = work["meter_id"].astype(str).str.strip()
    work = work[work["meter_id"] != ""]
    work = work[work["meter_id"].str.lower() != "nan"]

    if known_meter_codes is not None:
        known_set = set(known_meter_codes)
        work = work[work["meter_id"].isin(known_set)]

    # Standardize timestamp
    work["timestamp"] = pd.to_datetime(work["timestamp"], errors="coerce")
    work = work.dropna(subset=["timestamp"])

    # Standardize numerical units_consumed
    work["units_consumed"] = pd.to_numeric(work["units_consumed"], errors="coerce")
    work = work.dropna(subset=["units_consumed"])
    neg_count = int((work["units_consumed"] < 0).sum())
    work = work[work["units_consumed"] >= 0]

    # Deduplicate (meter_id, timestamp)
    before_dedup = len(work)
    work = work.sort_values(["meter_id", "timestamp"]).drop_duplicates(
        subset=["meter_id", "timestamp"], keep="first"
    )
    duplicates_removed = before_dedup - len(work)

    # Optional fields
    for col, default_val in [("voltage", 230.0), ("current", np.nan), ("power_factor", 0.92)]:
        if col not in work.columns:
            work[col] = default_val
        else:
            work[col] = pd.to_numeric(work[col], errors="coerce")
            if col == "voltage":
                work[col] = work[col].fillna(230.0)
            elif col == "power_factor":
                work[col] = work[col].fillna(0.92).clip(0.1, 1.0)

    if "reading_status" not in work.columns:
        work["reading_status"] = "valid"
    else:
        work["reading_status"] = work["reading_status"].fillna("valid").astype(str).str.lower()
        work.loc[~work["reading_status"].isin(["valid", "missing", "invalid"]), "reading_status"] = "valid"

    work["timestamp_str"] = work["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    work = work.reset_index(drop=True)

    summary = {
        "input_rows": input_rows,
        "cleaned_rows": len(work),
        "dropped_rows": input_rows - len(work),
        "duplicates_removed": duplicates_removed,
        "negative_removed": neg_count,
    }
    return work, summary
