import json
import subprocess
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.history import authenticate
from app.kubernetes.pods import inspect_pods

from app.core.config import settings
api = TestClient(app)
meta = {"namespace": "default", "name": "payments", "creationTimestamp": "2020-01-01T00:00:00Z"}


def pod(reason):
    state = "terminated" if reason in ("OOMKilled", "Error") else "waiting"
    return {"metadata": meta, "status": {"phase": "Running", "containerStatuses": [{
        "name": "worker", "state": {state: {"reason": reason}},
        "lastState": {"terminated": {"reason": "OOMKilled"}},
    }]}}


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(app.dependency_overrides, {authenticate: lambda: {}}))
        self.enterContext(patch("app.services.history.History.write", return_value=True))
        self.enterContext(patch.object(settings, "openrouter_model", ""))

    def test_statuses(self):
        for reason in ("OOMKilled", "CrashLoopBackOff", "Error", "ImagePullBackOff", "ContainerCreating"):
            self.assertEqual(inspect_pods([pod(reason)])["problematic_pods"][0]["status"], reason)
        self.assertTrue(inspect_pods([{"metadata": meta, "status": {"phase": "Succeeded"}}])["healthy"])
        self.assertFalse(inspect_pods([{"metadata": meta, "status": {"phase": "Pending"}}])["healthy"])

    @patch("app.kubernetes.executor.subprocess.run")
    def test_evidence(self, run):
        resources = {
            "pods": [pod("CrashLoopBackOff")],
            "events": [{"metadata": meta, "reason": "FailedMount", "count": 4}],
            "deployments": [{"metadata": meta, "status": {"conditions": [
                {"type": "Progressing", "status": "False", "reason": "ProgressDeadlineExceeded"}]}}],
            "services": [{"metadata": meta, "spec": {"selector": {"app": "payments"}}}],
            "endpointslices.discovery.k8s.io": [],
        }

        def fake(cmd, **kwargs):
            self.assertFalse(kwargs.get("shell"))
            if "logs" in cmd:
                self.assertIn("--previous", cmd)
                data = "error password=hidden\nlookup db: no such host"
            else:
                data = json.dumps({"items": resources[cmd[cmd.index("get") + 1]]})
            return subprocess.CompletedProcess(cmd, 0, data, "")

        run.side_effect = fake
        result = api.post("/investigate").json()
        self.assertEqual(result["status"], "success")
        report = result["investigation"]
        self.assertNotIn("hidden", str(report))
        self.assertEqual(report["events"]["counts"]["FailedMount"], 4)
        self.assertTrue(report["deployments"]["deployments"][0]["rollout_failed"])
        self.assertTrue(report["network"]["dns_logs"])
        self.assertEqual(report["network"]["services"][0]["issues"], ["SelectorMismatch", "NoReadyEndpoints"])

    @patch("app.kubernetes.executor.subprocess.run")
    def test_partial(self, run):
        ok = subprocess.CompletedProcess([], 0, '{"items":[]}', "")
        run.side_effect = [ok, subprocess.CompletedProcess([], 1, "", "Forbidden private"), ok, ok, ok]
        result = api.post("/investigate").json()
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["investigation"]["events"])
        self.assertNotIn("private", str(result))

    @patch("app.kubernetes.executor.subprocess.run")
    def test_unreachable(self, run):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("kubectl", 8)):
            run.side_effect = error
            result = api.post("/investigate")
            self.assertEqual(result.status_code, 503)
            self.assertIsNone(result.json()["investigation"]["pods"])
        self.assertEqual(api.get("/health").status_code, 200)

    @patch("app.kubernetes.executor.Kubectl.items")
    def test_health_requires_complete_clean_evidence(self, items):
        running = {"metadata": meta, "status": {"phase": "Running", "containerStatuses": [
            {"name": "worker", "ready": True, "state": {"running": {"startedAt": "now"}}}]}}
        items.side_effect = [[running], [], [], [], []]
        self.assertTrue(api.post("/investigate").json()["healthy"])
        items.side_effect = [[running], [], [], [{"metadata": meta, "spec": {"selector": {"app": "wrong"}}}], []]
        self.assertFalse(api.post("/investigate").json()["healthy"])
