import time

import httpx
from loguru import logger

from app.core.config import settings

URL = "https://openrouter.ai/api/v1/chat/completions"


class ModelUnavailable(Exception):
    pass


def complete(messages):
    payload = {
        "model": settings.openrouter_model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": 900,
        "response_format": {"type": "json_object"},
    }
    key = settings.openrouter_api_key.get_secret_value()
    with httpx.Client(timeout=httpx.Timeout(25, connect=5), trust_env=False) as client:
        for attempt in range(3):
            try:
                response = client.post(URL, json=payload, headers={"Authorization": "Bearer " + key})
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"]
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                logger.warning("OpenRouter HTTP {} on attempt {}", code, attempt + 1)
                if code not in (408, 429, 500, 502, 503, 504):
                    break
            except httpx.TransportError as exc:
                logger.warning("OpenRouter {} on attempt {}", type(exc).__name__, attempt + 1)
            except (ValueError, KeyError, IndexError, TypeError):
                logger.warning("Unexpected OpenRouter response structure")
                break
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise ModelUnavailable
