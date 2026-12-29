from .pods import identity


def inspect_deployments(items):
    results = []
    for item in items:
        status = item.get("status", {})
        desired = item.get("spec", {}).get("replicas", 1)
        available = status.get("availableReplicas", 0)
        unavailable = status.get("unavailableReplicas", max(0, desired - available))
        conditions = [{key: cond.get(key) for key in ("type", "status", "reason")}
                      for cond in status.get("conditions", [])]
        failed = any((c["type"], c["status"]) in {
            ("Progressing", "False"), ("ReplicaFailure", "True")
        } or c["reason"] == "ProgressDeadlineExceeded" for c in conditions)
        healthy = not failed and not unavailable and available >= desired and not any(
            c["type"] == "Available" and c["status"] == "False" for c in conditions
        )
        results.append({**identity(item), "desired": desired, "available": available,
                        "unavailable": unavailable, "conditions": conditions,
                        "rollout_failed": failed, "healthy": healthy})
    return {"healthy": all(r["healthy"] for r in results), "deployments": results}
