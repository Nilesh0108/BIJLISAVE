import os
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd


REQUIRED_COLUMNS = {"meter_id", "timestamp", "units_consumed"}
OPTIONAL_COLUMNS = {"voltage", "current", "power_factor", "reading_status"}


def _read_xlsx_fallback(file_path: str) -> pd.DataFrame:
    """Pure-Python XLSX reader fallback when openpyxl is not installed."""
    ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(file_path, "r") as z:
        shared_strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", ns):
                texts = [t.text or "" for t in si.findall(".//main:t", ns)]
                shared_strings.append("".join(texts))

        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in z.namelist():
            sheets = [n for n in z.namelist() if n.startswith("xl/worksheets/sheet")]
            if not sheets:
                raise ValueError("No worksheet found in XLSX file")
            sheet_name = sorted(sheets)[0]

        sheet_root = ET.fromstring(z.read(sheet_name))
        rows = []
        for row_el in sheet_root.findall(".//main:sheetData/main:row", ns):
            row_vals = []
            for cell in row_el.findall("main:c", ns):
                cell_type = cell.attrib.get("t", "")
                v_el = cell.find("main:v", ns)
                is_el = cell.find("main:is/main:t", ns)
                if is_el is not None:
                    val = is_el.text or ""
                elif v_el is None or v_el.text is None:
                    val = ""
                elif cell_type == "s":
                    idx = int(v_el.text)
                    val = shared_strings[idx] if idx < len(shared_strings) else ""
                else:
                    val = v_el.text
                row_vals.append(val)
            rows.append(row_vals)

    if not rows:
        return pd.DataFrame()
    headers = [str(h).strip() for h in rows[0]]
    data = rows[1:]
    return pd.DataFrame(data, columns=headers)


def load_tabular_file(file_path: str) -> pd.DataFrame:
    """Load CSV or XLSX file into a Pandas DataFrame."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(file_path)
    if ext == ".xlsx":
        try:
            return pd.read_excel(file_path, engine="openpyxl")
        except ImportError:
            return _read_xlsx_fallback(file_path)
    raise ValueError(f"Unsupported file extension: {ext}. Only CSV and XLSX are supported.")


def validate_dataset(df: pd.DataFrame, known_meter_codes=None) -> dict:
    """
    Validate uploaded electricity consumption DataFrame.
    Returns a detailed validation report without mutating the raw DataFrame.
    """
    if df is None or df.empty:
        return {
            "is_valid": False,
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "missing_columns": sorted(REQUIRED_COLUMNS),
            "errors": ["Uploaded dataset is empty."],
            "warnings": [],
            "invalid_row_indices": [],
        }

    normalized_cols = {str(c).strip().lower(): c for c in df.columns}
    missing_cols = sorted(REQUIRED_COLUMNS - set(normalized_cols.keys()))
    if missing_cols:
        return {
            "is_valid": False,
            "total_records": len(df),
            "valid_records": 0,
            "invalid_records": len(df),
            "missing_columns": missing_cols,
            "errors": [f"Missing required columns: {', '.join(missing_cols)}"],
            "warnings": [],
            "invalid_row_indices": list(range(len(df))),
        }

    work = df.rename(columns={v: k for k, v in normalized_cols.items()}).copy()
    errors = []
    warnings = []
    invalid_mask = pd.Series(False, index=work.index)

    # 1. Missing required values
    missing_meter = work["meter_id"].isna() | (work["meter_id"].astype(str).str.strip() == "")
    if missing_meter.any():
        errors.append(f"{int(missing_meter.sum())} rows have missing meter_id.")
        invalid_mask |= missing_meter

    parsed_ts = pd.to_datetime(work["timestamp"], errors="coerce")
    bad_ts = parsed_ts.isna()
    if bad_ts.any():
        errors.append(f"{int(bad_ts.sum())} rows have invalid or missing timestamp.")
        invalid_mask |= bad_ts

    # 2. Numerical consumption & negative values
    numeric_units = pd.to_numeric(work["units_consumed"], errors="coerce")
    bad_units = numeric_units.isna()
    if bad_units.any():
        errors.append(f"{int(bad_units.sum())} rows have non-numeric or missing units_consumed.")
        invalid_mask |= bad_units

    negative_units = numeric_units.fillna(0) < 0
    if negative_units.any():
        errors.append(f"{int(negative_units.sum())} rows have negative units_consumed.")
        invalid_mask |= negative_units

    # 3. Duplicate (meter_id, timestamp)
    dup_mask = pd.DataFrame({
        "meter_id": work["meter_id"].astype(str).str.strip(),
        "ts": parsed_ts,
    }).duplicated(keep="first") & (~bad_ts) & (~missing_meter)
    if dup_mask.any():
        warnings.append(f"{int(dup_mask.sum())} duplicate (meter_id, timestamp) records detected and will be deduplicated.")
        invalid_mask |= dup_mask

    # 4. Unknown meters (if registry provided)
    if known_meter_codes is not None:
        known_set = set(known_meter_codes)
        unknown_mask = (~work["meter_id"].astype(str).str.strip().isin(known_set)) & (~missing_meter)
        if unknown_mask.any():
            errors.append(f"{int(unknown_mask.sum())} rows reference unregistered meter_id values.")
            invalid_mask |= unknown_mask

    invalid_count = int(invalid_mask.sum())
    total_count = int(len(work))
    valid_count = total_count - invalid_count

    return {
        "is_valid": valid_count > 0,
        "total_records": total_count,
        "valid_records": valid_count,
        "invalid_records": invalid_count,
        "missing_columns": [],
        "errors": errors,
        "warnings": warnings,
        "invalid_row_indices": [int(i) for i in work.index[invalid_mask].tolist()[:200]],
    }
