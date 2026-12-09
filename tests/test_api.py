import io
import os
import unittest
from app import create_app
from config import TestConfig


class EndToEndAPITestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(TestConfig.SQLITE_DB_PATH):
            os.remove(TestConfig.SQLITE_DB_PATH)
        cls.app = create_app(TestConfig, bootstrap_data=True)
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(TestConfig.SQLITE_DB_PATH):
            os.remove(TestConfig.SQLITE_DB_PATH)

    def _login_as(self, email, password):
        resp = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        self.assertEqual(resp.status_code, 200)

    def test_dashboard_and_analytics_endpoints(self):
        self._login_as("officer@bijlisave.in", "Officer@123")
        summary = self.client.get("/api/v1/dashboard/summary")
        self.assertEqual(summary.status_code, 200)
        s_data = summary.get_json()["data"]
        self.assertGreaterEqual(s_data["total_consumers"], 40)
        self.assertGreaterEqual(s_data["total_readings"], 3000)

        cons = self.client.get("/api/v1/dashboard/consumption?days=30")
        self.assertEqual(cons.status_code, 200)
        self.assertTrue(len(cons.get_json()["data"]["daily"]) > 0)

        areas = self.client.get("/api/v1/dashboard/areas")
        self.assertEqual(areas.status_code, 200)
        self.assertTrue(len(areas.get_json()["data"]["areas"]) >= 5)

    def test_csv_upload_and_process_pipeline(self):
        self._login_as("admin@bijlisave.in", "Admin@123")
        csv_content = b"meter_id,timestamp,units_consumed,voltage,power_factor\nMTR-1001,2026-12-04 00:00:00,19.5,231.0,0.95\n"
        resp = self.client.post(
            "/api/v1/data/upload",
            data={"file": (io.BytesIO(csv_content), "test_batch.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 201)
        batch_id = resp.get_json()["batch_id"]

        proc = self.client.post(f"/api/v1/data/process/{batch_id}", json={})
        self.assertEqual(proc.status_code, 200)
        self.assertEqual(proc.get_json()["inserted_count"], 1)

    def test_inspection_workflow_and_reports(self):
        self._login_as("officer@bijlisave.in", "Officer@123")
        anoms = self.client.get("/api/v1/anomalies/high-risk").get_json()["data"]
        self.assertTrue(len(anoms) > 0)
        anomaly_id = anoms[0]["anomaly_id"]

        inspectors = self.client.get("/api/v1/users").status_code
        self.assertEqual(inspectors, 403)  # officer cannot list all users

        # Assign to inspector user_id=3
        assign = self.client.post("/api/v1/inspections", json={
            "anomaly_id": anomaly_id,
            "inspector_id": 3,
            "inspection_date": "2026-12-06",
        })
        self.assertEqual(assign.status_code, 201)
        insp_id = assign.get_json()["inspection_id"]

        # Export PDF & Excel
        pdf_resp = self.client.get("/api/v1/reports/export/pdf?type=all")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.data.startswith(b"%PDF"))

        xlsx_resp = self.client.get("/api/v1/reports/export/excel?type=all")
        self.assertEqual(xlsx_resp.status_code, 200)
        self.assertTrue(xlsx_resp.data.startswith(b"PK"))

        # Inspector updates findings
        self._login_as("inspector@bijlisave.in", "Inspector@123")
        upd = self.client.patch(f"/api/v1/inspections/{insp_id}", json={
            "status": "completed",
            "findings": "Verified meter bypass at service pole.",
            "confirmed_theft": True,
        })
        self.assertEqual(upd.status_code, 200)


if __name__ == "__main__":
    unittest.main()
