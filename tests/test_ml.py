import unittest
from ml.evaluate import build_labelled_validation_dataset, evaluate_detector
from services.anomaly_detector import AnomalyDetector
from services.risk_engine import calculate_risk_score, categorize_risk


class MLAndRiskTestCase(unittest.TestCase):
    def test_risk_categorization_thresholds(self):
        self.assertEqual(categorize_risk(15.0), "Low")
        self.assertEqual(categorize_risk(45.0), "Moderate")
        self.assertEqual(categorize_risk(70.0), "High")
        self.assertEqual(categorize_risk(85.0), "Critical")

    def test_risk_score_bounds_and_explanation(self):
        res = calculate_risk_score(
            ml_anomaly_score=-0.22,
            z_score=-4.2,
            usage_change=-0.85,
            zero_usage=0,
            zero_streak=0,
            is_ml_anomaly=True,
            is_stat_anomaly=True,
        )
        self.assertGreaterEqual(res["risk_score"], 60.0)
        self.assertLessEqual(res["risk_score"], 100.0)
        self.assertIn(res["risk_category"], ("High", "Critical"))
        self.assertIn("Isolation Forest", res["explanation"])

    def test_isolation_forest_and_zscore_evaluation(self):
        labelled_df = build_labelled_validation_dataset(seed=99)
        detector = AnomalyDetector(contamination=0.05, random_state=42, z_threshold=2.5)
        detector.fit(labelled_df)
        metrics = evaluate_detector(detector, labelled_df)
        self.assertGreaterEqual(metrics["accuracy"], 0.90)
        self.assertGreaterEqual(metrics["recall"], 0.80)
        self.assertGreaterEqual(metrics["precision"], 0.80)
        self.assertLessEqual(metrics["false_positive_rate"], 0.05)
        self.assertIn("confusion_matrix", metrics)
        self.assertIn("residential", metrics["category_metrics"])

    def test_mass_dataset_performance(self):
        import time
        import numpy as np
        import pandas as pd

        rng = np.random.default_rng(7)
        num_meters = 500
        num_days = 100  # 50,000 readings
        dates = pd.date_range("2026-08-01", periods=num_days, freq="D")
        meter_ids = np.repeat([f"MTR-{i}" for i in range(num_meters)], num_days)
        timestamps = np.tile(dates, num_meters)
        units = np.maximum(0.5, rng.normal(25.0, 2.5, size=num_meters * num_days))

        mass_df = pd.DataFrame({
            "meter_id": meter_ids,
            "timestamp": timestamps,
            "units_consumed": units,
            "consumer_type": "residential",
        })

        t0 = time.perf_counter()
        detector = AnomalyDetector(contamination=0.05, random_state=42, z_threshold=2.5)
        results = detector.detect(mass_df)
        elapsed = time.perf_counter() - t0
        self.assertEqual(len(results), 50000)
        self.assertLess(elapsed, 8.0)


if __name__ == "__main__":
    unittest.main()
