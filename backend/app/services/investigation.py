from app.kubernetes.deployments import inspect_deployments
from app.kubernetes.events import analyze_events
from app.kubernetes.executor import Kubectl
from app.kubernetes.logs import collect_logs
from app.kubernetes.network import inspect_network
from app.kubernetes.pods import inspect_pods
from app.kubernetes.probes import inspect_probes


def investigate(progress=lambda stage: None, context=None):
    client = Kubectl(context)
    pods = client.items("pods")
    pod_report = inspect_pods(pods) if pods is not None else None
    progress(1)
    logs = collect_logs(client, pod_report["problematic_pods"]) if pod_report else None
    progress(2)
    events = client.items("events")
    event_report = analyze_events(events) if events is not None else None
    progress(3)
    deployments = client.items("deployments")
    progress(4)
    services = client.items("services")
    slices = client.items("endpointslices.discovery.k8s.io")
    network = inspect_network(services, pods, slices, event_report or {}, logs or {})
    deployment_report = inspect_deployments(deployments) if deployments is not None else None
    status = "success"
    if client.errors:
        status = "partial" if any(x is not None for x in
                                  (pods, events, deployments, services)) else "error"
    return {
        "status": status,
        "healthy": (status == "success" and pod_report["checked"] > 0
                    and pod_report["healthy"] and deployments is not None
                    and deployment_report["healthy"]
                    and not any(s["issues"] for s in network["services"])
                    and not event_report["findings"]),
        "errors": client.errors,
        "investigation": {
            "pods": pod_report,
            "probes": inspect_probes(pods, events) if pods is not None else None,
            "logs": logs,
            "events": event_report,
            "deployments": deployment_report,
            "network": network,
        },
    }
