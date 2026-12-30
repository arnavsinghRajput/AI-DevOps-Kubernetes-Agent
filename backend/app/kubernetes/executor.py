import json
import subprocess
from pathlib import Path
from time import monotonic

from loguru import logger

from app.core.config import settings


class Kubectl:
    """One request, one time budget. Only internal code supplies arguments."""

    def __init__(self, context=None):
        self.context = context
        self.errors = []
        self.deadline = monotonic() + 60

    def fail(self, step, message):
        logger.warning("kubectl {}: {}", step, message)
        self.errors.append({"step": step, "message": message})

    def run(self, step, *args):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            return self.fail(step, "Investigation time limit reached")
        cmd = ["kubectl", "--request-timeout=6s"]
        if self.context:
            cmd.append("--context=" + self.context)
        if settings.kubeconfig_path:
            cmd.append("--kubeconfig=" + str(Path(settings.kubeconfig_path).expanduser()))
        logger.info("Collecting {}", step)
        try:
            result = subprocess.run(
                [*cmd, *args], capture_output=True, stdin=subprocess.DEVNULL,
                timeout=min(8, remaining), text=True, errors="replace", check=False,
            )
        except subprocess.TimeoutExpired:
            return self.fail(step, "kubectl timed out")
        except OSError:
            return self.fail(step, "Cannot start kubectl")
        if result.returncode:
            # Raw stderr can contain credentials from external login helpers.
            error = result.stderr.lower()
            for token, message in [
                ("forbidden", "Access forbidden"),
                ("unauthorized", "Cluster login required"),
                ("not found", "Resource not found"),
                ("connection refused", "Cluster unreachable. Check kubeconfig and server address"),
                ("no such file", "Kubeconfig or required file missing"),
                ("i/o timeout", "Cluster request timed out"),
                ("x509", "Cluster certificate verification failed"),
            ]:
                if token in error:
                    return self.fail(step, message)
            return self.fail(step, "Request failed. Check kubeconfig, context and connectivity.")
        return result.stdout

    def items(self, resource):
        raw = self.run(resource, "get", resource, "-A", "-o", "json")
        if raw is None:
            return None
        try:
            items = json.loads(raw)["items"]
            if isinstance(items, list):
                return items
        except (ValueError, TypeError, KeyError):
            pass
        return self.fail(resource, "Invalid Kubernetes list response")


def contexts():
    client = Kubectl()
    # Request names only. Never return kubeconfig users, servers or credentials.
    raw = client.run("contexts", "config", "view", "-o",
                     'jsonpath={range .contexts[*]}{.name}{"\\n"}{end}')
    return (raw or "").splitlines(), client.errors
