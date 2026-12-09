import unittest
import pandas as pd
from services.data_cleaner import clean_readings_dataframe
from services.data_validator import validate_dataset
from services.feature_engineering import FEATURE_COLUMNS, engineer_features


class DataProcessingTestCase(unittest.TestCase):
    def test_validation_detects_missing_columns(self):
        df = pd.DataFrame({"meter_id": ["MTR-1001"], "units_consumed": [10.5]})
        report = validate_dataset(df)
        self.assertFalse(report["is_valid"])
        self.assertIn("timestamp", report["missing_columns"])

    def test_validation_and_cleaning_handles_bad_rows(self):
        df = pd.DataFrame({
            "meter_id": ["MTR-1001", "MTR-1001", "MTR-1001", "MTR-9999"],
            "timestamp": ["2026-11-01", "2026-11-01", "2026-11-02", "2026-11-03"],
            "units_consumed": [15.2, 15.2, -5.0, 20.0],
        })
        report = validate_dataset(df, known_meter_codes=["MTR-1001"])
        self.assertEqual(report["total_records"], 4)
        self.assertEqual(report["valid_records"], 1)
        self.assertEqual(report["invalid_records"], 3)

        cleaned, summary = clean_readings_dataframe(df, known_meter_codes=["MTR-1001"])
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(summary["duplicates_removed"], 1)
        self.assertEqual(summary["negative_removed"], 1)

    def test_feature_engineering_outputs_all_required_columns(self):
        dates = pd.date_range("2026-10-01", periods=15, freq="D")
        df = pd.DataFrame({
            "meter_id": ["MTR-1001"] * 15,
            "timestamp": dates,
            "units_consumed": [12.0] * 12 + [0.0, 0.0, 0.0],
            "consumer_type": ["residential"] * 15,
        })
        feat = engineer_features(df)
        for col in FEATURE_COLUMNS:
            self.assertIn(col, feat.columns)
        self.assertEqual(int(feat.iloc[-1]["zero_streak"]), 3)
        self.assertEqual(int(feat.iloc[-1]["zero_usage"]), 1)


if __name__ == "__main__":
    unittest.main()
