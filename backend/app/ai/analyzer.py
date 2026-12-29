import re

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.client import ModelUnavailable, complete
from app.ai.prompt import messages
from app.core.config import settings

COMMAND = re.compile(
    r"kubectl (?:get|describe) (?:pods?|deployments?|services?|svc|events?|endpointslices?)"
    r"(?: [a-z0-9][a-z0-9.-]*)?(?: (?:-n|--namespace) [a-z0-9][a-z0-9-]*)?"
)


class Diagnosis(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True,
                              str_min_length=1, str_max_length=2000)
    root_cause: str
    explanation: str
    fix: str
    kubectl_command: str = Field(min_length=0)
    prevention: str
    confidence: int = Field(ge=0, le=100)
    confidence_reason: str


def review(diagnosis, partial):
    # No model output is passed to the executor.
    if not COMMAND.fullmatch(diagnosis.kubectl_command):
        diagnosis.kubectl_command = ""
    if partial and diagnosis.confidence > 60:
        diagnosis.confidence = 60
        diagnosis.confidence_reason += " Capped at 60 because collection was incomplete."
    return diagnosis.model_dump()


def analyze(result):
    if result["status"] == "error":
        return {"ai_status": "no_evidence", "diagnosis": None}
    if not settings.openrouter_api_key.get_secret_value().strip() or not settings.openrouter_model.strip():
        return {"ai_status": "not_configured", "diagnosis": None}
    try:
        output = complete(messages(result))
        if not isinstance(output, str):
            raise ValueError
        diagnosis = Diagnosis.model_validate_json(output)
        return {"ai_status": "success", "diagnosis": review(diagnosis, result["status"] == "partial")}
    except ModelUnavailable:
        return {"ai_status": "unavailable", "diagnosis": None}
    except (ValidationError, ValueError):
        logger.warning("OpenRouter diagnosis failed validation")
        return {"ai_status": "invalid_response", "diagnosis": None}
