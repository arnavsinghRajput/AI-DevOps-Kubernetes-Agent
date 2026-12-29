import re
from collections import Counter

from .logs import excerpt

DNS = re.compile(r"no such host|dns|name resolution|could not resolve|unknownhostexception|enotfound", re.I)


def analyze_events(items):
    findings = []
    counts = Counter()
    for event in items:
        reason = event.get("reason", "")
        message = event.get("message", "")
        if reason == "Failed" and "pull" in message.lower():
            reason = "FailedPull"
        dns = bool(DNS.search(reason + " " + message))
        if not dns and reason not in {
            "FailedScheduling", "BackOff", "FailedMount", "FailedPull",
            "ErrImagePull", "Unhealthy", "ImagePullBackOff",
        } and "ErrImagePull" not in message:
            continue
        obj = event.get("involvedObject") or event.get("regarding") or {}
        count = event.get("series", {}).get("count") or event.get("count") or 1
        counts[reason] += count
        findings.append({"namespace": event["metadata"]["namespace"], "name": obj.get("name"),
                         "reason": reason, "message": excerpt(message), "count": count,
                         "dns": dns, "time": event.get("lastTimestamp") or
                         event.get("eventTime") or event["metadata"].get("creationTimestamp", "")})
    findings.sort(key=lambda f: f["time"], reverse=True)
    return {"counts": counts, "findings": findings[:50], "truncated": len(findings) > 50,
            "dns_events": [f for f in findings if f["dns"]][:10]}
