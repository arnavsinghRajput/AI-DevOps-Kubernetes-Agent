from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class Health(BaseModel):
    status: str = "healthy"
    service: str = "ai-kubernetes-agent"


@router.get("/health")
def health() -> Health:
    return Health()
