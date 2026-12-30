from uuid import UUID, uuid4
from threading import Lock

from fastapi import Depends, APIRouter, HTTPException, Request, Response

from app.ai.analyzer import analyze
from app.core.config import settings
from app.services.investigation import investigate

from app.kubernetes.executor import contexts
from app.services.history import History, authenticate

router = APIRouter()
busy = Lock()


@router.post("/investigate")
def collect(request: Request, response: Response, run_id: UUID | None = None,
            context: str | None = None,
            headers: dict = Depends(authenticate)):
    if request.headers.get("origin") not in (None, settings.frontend_origin, str(request.base_url).rstrip("/")):
        raise HTTPException(403, "Unexpected browser origin")
    if context is not None and context not in list_clusters(response, headers)["contexts"]:
        raise HTTPException(400, "Cluster not found. Refresh the cluster list.")
    if not busy.acquire(blocking=False):
        raise HTTPException(429, "Investigation already running")
    try:
        history = History(headers, run_id or uuid4())
        try:
            result = investigate(history.progress, context)
            if result["status"] != "error":
                history.progress(5)
            result.update(analyze(result))
        except Exception:
            history.finish({"status": "error"})
            raise
        result["context"] = context
        result["run_id"] = history.id
        result["history_saved"] = history.finish(result)
        response.headers["Cache-Control"] = "no-store"
        if result["status"] == "error":
            response.status_code = 503
        return result
    finally:
        busy.release()


@router.get("/clusters")
def list_clusters(response: Response, headers: dict = Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    names, errors = contexts()
    if not names:
        reason = errors[0]["message"] if errors else "No Kubernetes contexts found."
        raise HTTPException(503, reason + " Check kubectl and the backend kubeconfig path.")
    return {"contexts": names}
