import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings

api = TestClient(app)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(settings, "insforge_url", ""))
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

    @patch("app.api.investigation.analyze", return_value={"diagnosis": None})
    @patch("app.kubernetes.executor.Kubectl.items", return_value=[])
    def test_insforge_session_and_history(self, items, analyze):
        settings.insforge_url = "https://forge.test/"
        self.get.return_value = httpx.Response(
            200, json={"user": {"id": "owner"}},
            request=httpx.Request("GET", "https://forge.test"),
        )
        result = api.post("/investigate", headers=self.headers)
        self.assertTrue(result.json()["history_saved"])
        self.get.assert_called_once_with("https://forge.test/api/auth/sessions/current",
                                         headers=self.headers, timeout=6)
        for call in self.write.call_args_list:
            self.assertEqual(call.args[1], "https://forge.test/api/database/records/agent_investigations")
            self.assertNotIn("apikey", call.kwargs["headers"])
            self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer example")
        self.assertEqual(self.write.call_args.kwargs["params"], {"id": "eq." + result.json()["run_id"]})

    @patch("app.api.investigation.investigate")
    def test_insforge_rejects_missing_user(self, investigate):
        settings.insforge_url = "https://forge.test"
        self.assertEqual(api.post("/investigate", headers=self.headers).status_code, 403)
        investigate.assert_not_called()
        self.write.assert_not_called()

    @patch("app.kubernetes.executor.subprocess.run")
    def test_context_is_authenticated_validated_and_pinned(self, run):
        import subprocess
        self.assertEqual(api.get("/clusters").status_code, 401)
        run.assert_not_called()

        def respond(cmd, **options):
            if "config" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "east\nwest\n", "")
            self.assertIn("--context=west", cmd)
            return subprocess.CompletedProcess(cmd, 0, '{"items":[]}', "")

        run.side_effect = respond
        self.assertEqual(api.get("/clusters", headers=self.headers).json()["contexts"], ["east", "west"])
        self.assertEqual(api.post("/investigate?context=unknown", headers=self.headers).status_code, 400)
        self.write.assert_not_called()
        with patch.object(settings, "openrouter_model", ""):
            result = api.post("/investigate?context=west", headers=self.headers).json()
        self.assertEqual(result["context"], "west")
        self.assertFalse(result["healthy"])
        self.assertEqual(run.call_count, 8)

    @patch("app.kubernetes.executor.subprocess.run", side_effect=FileNotFoundError())
    def test_missing_kubectl(self, run):
        result = api.get("/clusters", headers=self.headers)
        self.assertEqual(result.status_code, 503)
        self.assertIn("kubeconfig", result.json()["detail"])
