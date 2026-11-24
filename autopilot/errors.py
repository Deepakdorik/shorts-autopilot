"""Turns a failed Gemini response into a short message that is safe to log."""
import json
import os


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
