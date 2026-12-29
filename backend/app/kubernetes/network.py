from collections import Counter, defaultdict

from .events import DNS
from .pods import identity


def inspect_network(services, pods, slices, events, logs):
    labels = defaultdict(list)
    for pod in pods or []:
        meta = pod["metadata"]
        labels[meta["namespace"]].append(meta.get("labels", {}))
    ready = Counter()
    for group in slices or []:
        meta = group["metadata"]
        service = meta.get("labels", {}).get("kubernetes.io/service-name")
        for endpoint in group.get("endpoints") or []:
            if endpoint.get("addresses") and endpoint.get("conditions", {}).get("ready") is not False:
                ready[meta["namespace"], service] += 1

    results = []
    for service in services or []:
        info = identity(service)
        ns = info["namespace"]
        spec = service.get("spec", {})
        selector = spec.get("selector")
        issues = []
        count = None
        if spec.get("type") != "ExternalName":
            if pods is not None and selector and not any(
                selector.items() <= label.items() for label in labels[ns]
            ):
                issues.append("SelectorMismatch")
            if slices is not None:
                count = ready[ns, info["name"]]
                if not count:
                    issues.append("NoReadyEndpoints")
        results.append({**info, "ready_endpoints": count, "issues": issues})
    dns_logs = [{**entry, "lines": [line for line in entry["lines"] if DNS.search(line)]}
                for entry in logs.get("entries", []) if any(DNS.search(s) for s in entry["lines"])]
    return {"services": results if services is not None else None,
            "services_exist": bool(services) if services is not None else None,
            "dns_events": events.get("dns_events"), "dns_logs": dns_logs}
