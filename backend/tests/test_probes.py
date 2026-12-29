import unittest

from app.kubernetes.probes import inspect_probes


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.pod = {
            "metadata": {"namespace": "demo", "name": "web", "uid": "new"},
            "spec": {"containers": [{"name": "api", "livenessProbe": {"exec": {"command": ["private"]}},
                                     "readinessProbe": {"httpGet": {}, "failureThreshold": 5}},
                                    {"name": "worker"}]},
            "status": {"containerStatuses": [{"name": "api", "ready": True, "restartCount": 2}]},
        }

    def test_configuration_and_unknown_events(self):
        result = inspect_probes([self.pod], None)
        api, worker = result["containers"]
        self.assertIsNone(result["failure_events"])
        self.assertEqual(api["readiness"]["failure_threshold"], 5)
        self.assertEqual(api["liveness"]["type"], "exec")
        self.assertNotIn("private", str(result))
        self.assertFalse(worker["readiness"]["configured"])
        self.assertIsNone(worker["ready"])

    def test_recovered_and_replaced_pods(self):
        def event(probe, uid):
            return {"metadata": {"namespace": "demo"}, "reason": "Unhealthy",
                    "message": probe + " probe failed: timeout", "count": 4,
                    "involvedObject": {"kind": "Pod", "name": "web", "uid": uid,
                                       "fieldPath": "spec.containers{api}"}}
        result = inspect_probes([self.pod], [event("Liveness", "old"), event("Readiness", "new"),
                                             event("Liveness", "new")])
        self.assertTrue(result["containers"][0]["ready"])
        failures = result["failure_events"]
        self.assertEqual([e["probe"] for e in failures], ["readiness", "liveness"])
        self.assertEqual(failures[0]["container"], "api")
        self.assertEqual(failures[0]["count"], 4)
