from datetime import datetime, timezone


def identity(obj):
    meta = obj["metadata"]
    return {"namespace": meta["namespace"], "name": meta["name"]}


def stuck(pod):
    try:
        created = datetime.fromisoformat(pod["metadata"]["creationTimestamp"])
        return (datetime.now(timezone.utc) - created).total_seconds() >= 300
    except (KeyError, ValueError, TypeError):
        return False


def inspect_pods(items):
    problems = []
    for pod in items:
        status = pod.get("status", {})
        phase = status.get("phase", "Unknown")
        if phase == "Succeeded":
            continue
        issues = []
        for c in status.get("initContainerStatuses", []) + status.get("containerStatuses", []):
            state = c.get("state", {})
            current = state.get("waiting") or state.get("terminated") or {}
            reason = current.get("reason")
            if not reason and current.get("exitCode"):
                reason = "Error"
            if reason == "ContainerCreating" and not stuck(pod):
                continue
            previous = c.get("lastState", {}).get("terminated", {}).get("reason")
            if reason and reason != "Completed":
                issues.append({"container": c["name"], "status": reason,
                               "previous_reason": previous, "running": "running" in state})
            elif not c.get("ready") and "running" in state:
                issues.append({"container": c["name"], "status": "NotReady",
                               "previous_reason": previous, "running": True})
        if not issues and phase == "Failed":
            issues = [{"container": c["name"], "status": status.get("reason") or "Error",
                       "previous_reason": None, "running": False}
                      for c in pod.get("spec", {}).get("containers", [])]
        if issues or phase in ("Pending", "Failed", "Unknown"):
            fallback = status.get("reason") or ("Error" if phase == "Failed" else phase)
            problems.append({**identity(pod), "phase": phase, "containers": issues,
                             "status": issues[0]["status"] if issues else fallback})
    return {"healthy": not problems, "checked": len(items), "problematic_pods": problems}
