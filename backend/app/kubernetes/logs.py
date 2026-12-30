import re

FAILURE = re.compile(
    r"error|exception|fatal|panic|fail|refused|timed? ?out|missing|not set|"
    r"not found|undefined|backoff|no such host|unreachable|resolve|oomkilled|dns|name resolution|unknownhostexception|enotfound", re.I
)
SENSITIVE = re.compile(
    r"password|secret|token|authorization|api[_ -]?key|bearer|private key|://[^/ ]+@", re.I
)


def excerpt(line):
    return "[sensitive line omitted]" if SENSITIVE.search(line) else line[:300]


def collect_logs(client, pods):
    entries = []
    for pod in pods:
        for c in pod["containers"]:
            if c["status"] in ("ImagePullBackOff", "ErrImagePull") and not c["previous_reason"]:
                continue  # No container ever started, so there are no logs.
            if len(entries) >= 8:
                return {"entries": entries, "truncated": True}
            name, ns = pod["name"], pod["namespace"]
            args = ["logs", name, "-n", ns, "-c", c["container"], "--tail=100", "--limit-bytes=16384"]
            previous = bool(c["previous_reason"] and not c["running"] and
                            c["status"] not in ("Error", "OOMKilled"))
            if previous:
                args.append("--previous")
            raw = client.run(f"logs/{ns}/{name}/{c['container']}", *args)
            lines = [excerpt(line) for line in (raw or "").splitlines() if FAILURE.search(line)]
            entries.append({"name": name, "namespace": ns, "container": c["container"],
                            "previous": previous, "available": raw is not None, "lines": lines[-5:]})
    return {"entries": entries, "truncated": False}
