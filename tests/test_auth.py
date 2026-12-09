import os
import unittest
from app import create_app
from config import TestConfig


class AuthAndRBACTestCase(unittest.TestCase):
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

    def test_unauthenticated_api_rejected(self):
        resp = self.client.get("/api/v1/dashboard/summary")
        self.assertEqual(resp.status_code, 401)

    def test_login_and_profile(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "officer@bijlisave.in",
            "password": "Officer@123",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["role"], "officer")

        prof = self.client.get("/api/v1/auth/profile")
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.get_json()["user"]["email"], "officer@bijlisave.in")

        self.client.post("/api/v1/auth/logout")
        self.assertEqual(self.client.get("/api/v1/auth/profile").status_code, 401)

    def test_rbac_inspector_strict_isolation(self):
        self.client.post("/api/v1/auth/login", json={
            "email": "inspector@bijlisave.in",
            "password": "Inspector@123",
        })
        # Inspector cannot access system-wide dashboard, consumers, meters, uploads, anomalies, reports, users, or ML
        for restricted in (
            "/api/v1/dashboard/summary",
            "/api/v1/dashboard/consumption",
            "/api/v1/consumers",
            "/api/v1/meters",
            "/api/v1/data/uploads",
            "/api/v1/anomalies",
            "/api/v1/reports/anomalies",
            "/api/v1/users",
            "/api/v1/ml/model-info",
            "/consumers",
            "/meters",
            "/upload",
            "/anomalies",
            "/analytics",
            "/map",
            "/reports",
            "/ml-monitoring",
            "/users",
        ):
            self.assertEqual(self.client.get(restricted).status_code, 403, f"Expected 403 on {restricted}")

        self.assertEqual(self.client.post("/api/v1/ml/train", json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/inspections", json={"anomaly_id": 1, "inspector_id": 3}).status_code, 403)

        # Inspector hitting /dashboard is redirected to /inspections
        dash_resp = self.client.get("/dashboard")
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn("/inspections", dash_resp.location)

        # Inspector can view only their assigned inspections
        self.assertEqual(self.client.get("/inspections").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/inspections/assigned").status_code, 200)
        self.client.post("/api/v1/auth/logout")

    def test_rbac_officer_restricted_from_admin_actions(self):
        self.client.post("/api/v1/auth/login", json={
            "email": "officer@bijlisave.in",
            "password": "Officer@123",
        })
        # Officer can view monitoring & reports
        for allowed in ("/dashboard", "/consumers", "/meters", "/anomalies", "/analytics", "/map", "/reports"):
            self.assertEqual(self.client.get(allowed).status_code, 200, f"Expected 200 on {allowed}")

        # Officer cannot access admin-only endpoints
        for admin_only in ("/users", "/upload", "/api/v1/users", "/api/v1/data/uploads"):
            self.assertEqual(self.client.get(admin_only).status_code, 403, f"Expected 403 on {admin_only}")

        self.assertEqual(self.client.post("/api/v1/ml/train", json={}).status_code, 403)
        self.assertEqual(
            self.client.post("/api/v1/consumers", json={
                "consumer_code": "CON-X", "name": "Test", "consumer_type": "residential", "area_id": 1
            }).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/v1/meters", json={
                "meter_code": "MTR-X", "consumer_id": 1, "feeder_id": 1, "installation_date": "2026-01-01"
            }).status_code,
            403,
        )
        self.client.post("/api/v1/auth/logout")


if __name__ == "__main__":
    unittest.main()
