import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings

api = TestClient(app)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(settings, "supabase_url", "https://example.test"))
        self.enterContext(patch.object(settings, "supabase_publishable_key", "public"))
        self.get = self.enterContext(patch("app.services.history.httpx.get"))
        self.write = self.enterContext(patch("app.services.history.httpx.request"))
        self.headers = {"Authorization": "Bearer example"}
        self.get.return_value = httpx.Response(200, json={"id": "owner"},
                                              request=httpx.Request("GET", "https://example.test"))

    @patch("app.api.investigation.investigate")
    def test_rejected(self, investigate):
        self.assertEqual(api.post("/investigate").status_code, 401)
        self.get.return_value = httpx.Response(401)
        self.assertEqual(api.post("/investigate", headers=self.headers).status_code, 401)
        self.write.assert_not_called()
        investigate.assert_not_called()

    @patch("app.api.investigation.analyze")
    @patch("app.kubernetes.executor.Kubectl.items", return_value=[])
    def test_stages_and_storage(self, items, analyze):
        analyze.return_value = {"ai_status": "success", "diagnosis": {"confidence": 85, "root_cause": "Test"}}
        result = api.post("/investigate", headers=self.headers)
        self.assertTrue(result.json()["history_saved"])
        calls = self.write.call_args_list
        self.assertEqual([c.kwargs["json"].get("stage") for c in calls], [None,1,2,3,4,5,6])
        self.assertEqual(calls[-1].kwargs["json"]["status"], "complete")
        self.assertNotIn("investigation", calls[-1].kwargs["json"])
        self.assertEqual(calls[0].kwargs["headers"]["Authorization"], "Bearer example")

    @patch("app.api.investigation.analyze", return_value={"diagnosis": None})
    @patch("app.kubernetes.executor.Kubectl.items", return_value=[])
    def test_history_outage(self, items, analyze):
        self.write.side_effect = httpx.ConnectError("offline")
        result = api.post("/investigate", headers=self.headers)
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["history_saved"])
