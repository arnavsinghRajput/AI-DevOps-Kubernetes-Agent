#!/bin/sh
# Run only on the local demo Kind cluster. One namespace per case avoids stale events.
set -eu
cd "$(dirname "$0")/../.."
context=kind-kubernetes-demo-cluster
kind get clusters | grep -qx kubernetes-demo-cluster
k() { kubectl --context="$context" --request-timeout=12s "$@"; }
server=$(k config view --minify -o jsonpath='{.clusters[0].cluster.server}')
case "$server" in https://127.0.0.1:*|https://localhost:*) ;; *) exit 1 ;; esac
docker compose exec -T backend kubectl --kubeconfig=/run/kube/config config get-contexts -o name | grep -qx "$context"
cleanup() { k delete namespace "$ns" --wait=false --ignore-not-found; }
failed=0
for scenario in ${*:-crash image memory selector}; do
  restart=Always
  image=busybox:1.37
  case "$scenario" in
    crash) command='test -n "$DATABASE_URL" || { echo "Fatal: missing DATABASE_URL environment variable"; exit 1; }'; expected=CrashLoopBackOff ;;
    image) command='sleep 180'; image=busybox:agent-nonexistent-tag-99999; expected=ImagePullBackOff ;;
    memory) restart=Never; command='dd if=/dev/zero of=/dev/shm/data bs=1M count=48; sleep 60'; expected=OOMKilled ;;
    selector) command='sleep 240'; expected=Running ;;
    *) exit 2 ;;
  esac
  ns=agent-check-$scenario-$$
  k create namespace "$ns"
  trap cleanup EXIT
  trap 'exit 1' INT TERM
  k -n "$ns" create -f - <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: worker
  labels: {app: worker}
spec:
  restartPolicy: $restart
  automountServiceAccountToken: false
  terminationGracePeriodSeconds: 1
  activeDeadlineSeconds: 240
  containers:
  - name: worker
    image: $image
    command: ["sh", "-c"]
    args: ['$command']
    resources:
      limits: {memory: 20Mi, cpu: 100m}
YAML
  if [ "$scenario" = selector ]; then
    k -n "$ns" create service clusterip unmatched --tcp=80:8080
  fi
  tries=0
  until k -n "$ns" get pod worker -o json | jq -r '.status | [.phase,.containerStatuses[0].state.waiting.reason,.containerStatuses[0].state.terminated.reason,.containerStatuses[0].lastState.terminated.reason][]' | grep -qx "$expected"; do
    # Some kubelets retain terminated/Error while emitting BackOff events.
    if [ "$scenario" = crash ] && k -n "$ns" get events --field-selector reason=BackOff -o name | grep -q .; then break; fi
    tries=$((tries+1))
    if [ "$tries" -ge 45 ]; then k -n "$ns" get pods; k -n "$ns" describe pod worker | tail -12; exit 1; fi
    sleep 2
  done
  docker compose exec -T backend python - "$ns" "$scenario" "$context" <<'PY' || failed=1
import sys
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.services.history import authenticate, History
ns, case, context = sys.argv[1:]
# This isolated process has no user session. Do not change the running API.
with patch.dict(app.dependency_overrides, {authenticate: lambda: {}}), \
     patch.object(History, "write", return_value=True) as writes:
    response = TestClient(app).post("/investigate", params={"context": context})
    assert response.status_code == 200, response.status_code
    result = response.json()
    assert result["context"] == context
    assert [c.args[1].get("stage") for c in writes.call_args_list] == [None, 1, 2, 3, 4, 5, 6]
e = result["investigation"]
rows = [p for p in e["pods"]["problematic_pods"] if p["namespace"] == ns]
services = [s for s in e["network"]["services"] if s["namespace"] == ns]
logs = [r for r in e["logs"]["entries"] if r["namespace"] == ns]
assert not result["healthy"]
assert {"crash": rows and ("CrashLoopBackOff" in str(rows) or "BackOff" in e["events"]["counts"]) and "DATABASE_URL" in str(logs),
        "image": "ImagePullBackOff" in str(rows),
        "memory": "OOMKilled" in str(rows),
        "selector": "SelectorMismatch" in str(services)}[case], (case, rows, services)
print(case, "evidence OK", result["status"])
d = result["diagnosis"]
print(result["ai_status"])
if not d:
    sys.exit(1)
print(d["root_cause"], d["fix"])
summary = (d["root_cause"] + " " + d["fix"]).lower()
assert any(term in summary for term in {
    "crash": ["database_url", "environment variable"],
    "image": ["tag", "image not found", "non-existent image"],
    "memory": ["memory", "oomkilled"],
    "selector": ["selector", "labels"],
}[case]), "Review unexpected diagnosis"
PY
  cleanup
  trap - EXIT INT TERM
  while k get namespace "$ns" --ignore-not-found -o name | grep -q .; do sleep 2; done
done
exit "$failed"
