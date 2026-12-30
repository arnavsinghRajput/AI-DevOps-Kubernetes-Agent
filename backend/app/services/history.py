from uuid import UUID

import httpx
from fastapi import Header, HTTPException
from loguru import logger

from app.core.config import settings


def authenticate(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "Sign in to investigate.")
    if not settings.insforge_url and not (settings.supabase_url and settings.supabase_publishable_key):
        raise HTTPException(503, "Authentication is not configured.")
    headers = {"Authorization": "Bearer " + token}
    if settings.insforge_url:
        endpoint = settings.insforge_url.rstrip("/") + "/api/auth/sessions/current"
    else:
        headers["apikey"] = settings.supabase_publishable_key
        endpoint = settings.supabase_url + "/auth/v1/user"
    try:
        response = httpx.get(endpoint, headers=headers, timeout=6)
        if response.status_code in (401, 403):
            raise HTTPException(401, "Session expired. Sign in again.")
        response.raise_for_status()
        payload = response.json()
        user = payload.get("user") if settings.insforge_url and isinstance(payload, dict) else payload
        if not isinstance(user, dict) or not user.get("id") or user.get("is_anonymous"):
            raise HTTPException(403, "A registered account is required.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Unable to verify sign-in.") from None
    return headers


class History:
    def __init__(self, headers, run_id: UUID):
        self.headers = headers
        self.id = str(run_id)
        base = (settings.insforge_url.rstrip("/") + "/api/database/records"
                if settings.insforge_url else settings.supabase_url + "/rest/v1")
        self.url = base + "/agent_investigations"
        self.active = self.write("POST", {"id": self.id})

    def write(self, method, data):
        try:
            response = httpx.request(
                method, self.url, headers={**self.headers, "Prefer": "return=representation"},
                params={"id": "eq." + self.id} if method == "PATCH" else {},
                json=data, timeout=4,
            )
            response.raise_for_status()
            return bool(response.json())
        except (httpx.HTTPError, ValueError):
            logger.warning("Investigation history {} unavailable", method)
            return False

    def progress(self, stage):
        if self.active:
            self.write("PATCH", {"stage": stage})

    def finish(self, result):
        diagnosis = result.get("diagnosis")
        status = {"error": "failed", "partial": "partial"}.get(
            result["status"], "complete" if diagnosis else "no_ai"
        )
        return self.active and self.write("PATCH", {
            "status": status, "stage": 6 if diagnosis else 5,
            "diagnosis": diagnosis, "confidence": (diagnosis or {}).get("confidence"),
            "root_cause": (diagnosis or {}).get("root_cause"),
        })
