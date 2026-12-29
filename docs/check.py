"""Run with python3 docs/check.py after starting both services."""
import json
from urllib.request import Request, urlopen

origin = "http://localhost:3000"
request = Request("http://localhost:8000/health", headers={"Origin": origin})
with urlopen(request, timeout=10) as response:
    assert response.status == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert json.load(response) == {
        "status": "healthy",
        "service": "ai-kubernetes-agent",
    }

with urlopen(origin, timeout=10) as response:
    page = response.read().decode()
    for label in ("AI Kubernetes Agent", "Investigate Cluster", "System Status"):
        assert label in page, label

print("Health response, CORS and homepage passed.")
