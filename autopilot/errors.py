"""Turns a failed Gemini response into a short message that is safe to log,
and tries the free models in turn, waiting and retrying while they are busy."""
import json
import os
import time

from . import config

BUSY = {429, 500, 503}  # try another model, then wait and retry
MISSING = {404}  # model not offered: skip it for the rest of the run


def call_models(post, models, label: str):
    """Calls post(model) for each model until one works. label names the step in error messages."""
    missing, last = set(), "no response"
    for wait in config.RETRY_WAITS:
        if len(missing) == len(models):
            break
        if wait:
            print(f"All free {label} models are busy, waiting {wait}s and trying again")
            time.sleep(wait)
        for model in models:
            if model in missing:
                continue
            response = post(model)
            if response.status_code in BUSY | MISSING:
                last = describe(response)
                print(f"{model} unavailable ({last}), trying the next free model")
                if response.status_code in MISSING:
                    missing.add(model)
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"{label} request failed: {describe(response)}")
            return response
    raise RuntimeError(f"All free {label} models are unavailable (last: {last})")


def _error_part(body):
    """Finds the error object whether Google sends a dict, a list or a bare string."""
    if isinstance(body, list):
        body = next((item for item in body if isinstance(item, dict)), {})
    if not isinstance(body, dict):
        return {}
    error = body.get("error", body)
    if isinstance(error, str):
        return {"message": error}
    return error if isinstance(error, dict) else {}


def describe(response) -> str:
    try:
        body = response.json()
    except (AttributeError, ValueError):
        body = None
    error = _error_part(body)
    details = error.get("details") if isinstance(error.get("details"), list) else []
    reasons = [d.get("reason") for d in details if isinstance(d, dict) and d.get("reason")]
    parts = [str(response.status_code), error.get("status"), error.get("code"), ", ".join(reasons), error.get("message")]
    message = " | ".join(str(part) for part in parts if part)
    if message == str(response.status_code):
        # Unknown shape: show Google's raw reply so the cause is visible.
        raw = json.dumps(body) if body is not None else getattr(response, "text", "")
        message += f" | raw reply: {' '.join(str(raw).split()) or '(empty)'}"
    message = message[:800]
    key = os.environ.get("GEMINI_API_KEY")
    return message.replace(key, "[hidden]") if key else message
