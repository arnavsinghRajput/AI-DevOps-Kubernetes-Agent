import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.analyzer import analyze
from app.core.config import settings
from app.main import app
from app.services.history import authenticate


def sample():
    return {"status": "success", "investigation": {
        "pods": {"problematic_pods": [{"namespace": "default", "name": "payment",
                                       "status": "CrashLoopBackOff"}]},
        "logs": {"entries": [{"name": "payment", "namespace": "default",
                              "lines": ["DATABASE_URL missing", "password=private"]}]},
        "deployments": {"deployments": []}, "events": {"findings": []},
        "network": {"services": []}, "probes": {"containers": []},
    }}


def response(content, code=200):
    return httpx.Response(code, request=httpx.Request("POST", "https://example.org"),
                          json={"choices": [{"message": {"content": content}}]})


class AITests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(app.dependency_overrides, {authenticate: lambda: {}}))
        self.enterContext(patch("app.services.history.History.write", return_value=True))
        self.enterContext(patch.object(settings, "openrouter_api_key", SecretStr("test")))
        self.enterContext(patch.object(settings, "openrouter_model", "model"))
        self.enterContext(patch("app.ai.client.time.sleep"))
        self.post = self.enterContext(patch("httpx.Client.post"))
        self.answer = dict(root_cause="Missing DATABASE_URL", explanation="Startup failed",
                           confidence=92, confidence_reason="Logs and restarts", prevention="Validate env",
                           fix="Configure DATABASE_URL", kubectl_command="kubectl get pod payment -n default")

    def test_endpoint(self):
        # Mock only the upstream HTTP call, leaving TestClient's request intact.
        self.post.side_effect = [httpx.ReadTimeout("timeout"), response(json.dumps(self.answer))]
        with patch("app.api.investigation.investigate", return_value=sample()):
            data = TestClient(app).request("POST", "/investigate").json()
        self.assertEqual(data["diagnosis"], self.answer)
        self.assertIn("investigation", data)
        prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertNotIn("private", prompt)
        self.assertIn("DATABASE_URL missing", prompt)

    def test_partial(self):
        self.answer["kubectl_command"] = "kubectl delete pod payment"
        self.post.return_value = response(json.dumps(self.answer))
        data = analyze({**sample(), "status": "partial"})["diagnosis"]
        self.assertEqual(data["confidence"], 60)
        self.assertEqual(data["kubectl_command"], "")

    def test_no_call(self):
        self.assertEqual(analyze({"status": "error"})["ai_status"], "no_evidence")
        settings.openrouter_model = ""
        self.assertEqual(analyze(sample())["ai_status"], "not_configured")
        self.post.assert_not_called()

    def test_bad_response(self):
        for text in ("bad json", json.dumps({**self.answer, "confidence": 123})):
            self.post.return_value = response(text)
            self.assertEqual(analyze(sample())["ai_status"], "invalid_response")

    def test_rate_limit(self):
        self.post.return_value = response("", 429)
        self.assertEqual(analyze(sample())["ai_status"], "unavailable")
        self.assertEqual(self.post.call_count, 3)

    def test_no_retry_on_auth_failure(self):
        self.post.return_value = response("", 401)
        self.assertEqual(analyze(sample())["ai_status"], "unavailable")
        self.post.assert_called_once()
