"""Probe configuration, current container status and retained failure events."""
import re

from .pods import identity

FAILURE = re.compile(r"\b(liveness|readiness) probe (?:failed|errored)\b", re.I)
FIELD = re.compile(r"spec\.(?:containers|initContainers)\{([^}]+)\}")


def configuration(probe):
    if probe is None:
        return {"configured": False}
    kind = next((k for k in ("httpGet", "tcpSocket", "grpc", "exec") if k in probe), None)
    # Avoid returning commands, HTTP headers or other sensitive probe parameters.
    return {
        "configured": True,
        "type": kind,
        "period_seconds": probe.get("periodSeconds", 10),
        "timeout_seconds": probe.get("timeoutSeconds", 1),
        "failure_threshold": probe.get("failureThreshold", 3),
    }


def inspect_probes(pods, events):
    containers = []
    active = {}
    for pod in pods:
        status = pod.get("status", {})
        if status.get("phase") in ("Succeeded", "Failed"):
            continue
        info = identity(pod)
        active[info["namespace"], info["name"]] = pod["metadata"].get("uid")
        spec = pod.get("spec", {})
        sidecars = [c for c in spec.get("initContainers", []) if c.get("restartPolicy") == "Always"]
        states = {c["name"]: c for c in
                  status.get("containerStatuses", []) + status.get("initContainerStatuses", [])}
        for c in spec.get("containers", []) + sidecars:
            state = states.get(c["name"], {})
            containers.append({
                **info, "container": c["name"], "ready": state.get("ready"),
                "restart_count": state.get("restartCount"),
                "liveness": configuration(c.get("livenessProbe")),
                "readiness": configuration(c.get("readinessProbe")),
            })

    failures = []
    for event in events or []:
        obj = event.get("involvedObject") or event.get("regarding") or {}
        key = (event["metadata"]["namespace"], obj.get("name"))
        if obj.get("kind") != "Pod" or key not in active:
            continue
        if obj.get("uid") and active[key] and obj["uid"] != active[key]:
            continue
        match = FAILURE.search(event.get("message") or event.get("note") or "")
        if not match or event.get("reason") not in ("Unhealthy", "ProbeWarning"):
            continue
        field = FIELD.fullmatch(obj.get("fieldPath") or "")
        series = event.get("series") or {}
        failures.append({
            "namespace": key[0], "name": key[1],
            "container": field.group(1) if field else None,
            "probe": match.group(1).lower(),
            "count": series.get("count") or event.get("count") or 1,
            "last_seen": series.get("lastObservedTime") or event.get("lastTimestamp")
            or event.get("eventTime") or event["metadata"].get("creationTimestamp"),
        })
    failures.sort(key=lambda f: f["last_seen"] or "", reverse=True)
    return {"containers": containers, "failure_events": failures[:50] if events is not None else None,
            "truncated": len(failures) > 50}
