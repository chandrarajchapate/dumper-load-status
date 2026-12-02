import os
import sys
import tempfile
import unittest

TEST_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
os.environ["PRJ292_DB_PATH"] = TEST_DB
os.environ["PRJ292_SECRET"] = "test-secret"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database
from werkzeug.security import generate_password_hash
import app as app_module


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database.init_db()
        database.create_user_if_missing("operator", generate_password_hash("operator123"), "shovel_operator")
        database.create_user_if_missing("supervisor", generate_password_hash("supervisor123"), "supervisor")
        database.upsert_dumper("DMP-TEST", 60000)
        database.insert_reading("DMP-TEST", 45000, 80, "OPTIMAL", 0.97, connected=1)
        database.insert_alert("DMP-TEST", "critical", "DMP-TEST OVERLOADED — 99% capacity")
        cls.client = app_module.app.test_client()

    @classmethod
    def tearDownClass(cls):
        try:
            os.remove(TEST_DB)
        except OSError:
            pass

    def _login(self, username, password):
        res = self.client.post("/api/login", json={"username": username, "password": password})
        return res

    def test_health_no_auth_needed(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)

    def test_dumpers_requires_auth(self):
        res = self.client.get("/api/dumpers")
        self.assertEqual(res.status_code, 401)

    def test_login_wrong_password(self):
        res = self._login("operator", "wrong")
        self.assertEqual(res.status_code, 401)

    def test_login_success_and_authenticated_request(self):
        res = self._login("operator", "operator123")
        self.assertEqual(res.status_code, 200)
        token = res.get_json()["token"]

        res2 = self.client.get("/api/dumpers", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res2.status_code, 200)
        data = res2.get_json()
        self.assertTrue(any(d["dumper_id"] == "DMP-TEST" for d in data))

    def test_operator_cannot_acknowledge_alert(self):
        token = self._login("operator", "operator123").get_json()["token"]
        alerts = self.client.get("/api/alerts", headers={"Authorization": f"Bearer {token}"}).get_json()
        alert_id = alerts[0]["id"]

        res = self.client.patch(
            f"/api/alerts/{alert_id}/ack", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(res.status_code, 403)

    def test_supervisor_can_acknowledge_alert(self):
        token = self._login("supervisor", "supervisor123").get_json()["token"]
        alerts = self.client.get("/api/alerts", headers={"Authorization": f"Bearer {token}"}).get_json()
        alert_id = alerts[0]["id"]

        res = self.client.patch(
            f"/api/alerts/{alert_id}/ack", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["acknowledged"], 1)

    def test_dispatch_recommendation_endpoint(self):
        token = self._login("operator", "operator123").get_json()["token"]
        res = self.client.get("/api/dispatch/recommend", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("next_to_dispatch", res.get_json())

    def test_shift_report_requires_supervisor(self):
        op_token = self._login("operator", "operator123").get_json()["token"]
        res = self.client.get("/api/reports/shift.pdf", headers={"Authorization": f"Bearer {op_token}"})
        self.assertEqual(res.status_code, 403)

        sup_token = self._login("supervisor", "supervisor123").get_json()["token"]
        res2 = self.client.get("/api/reports/shift.pdf", headers={"Authorization": f"Bearer {sup_token}"})
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.mimetype, "application/pdf")


if __name__ == "__main__":
    unittest.main()
