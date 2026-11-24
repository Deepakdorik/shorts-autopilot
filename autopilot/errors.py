"""Turns a failed Gemini response into a short message that is safe to log."""
import os


def describe(response) -> str:
    try:
        error = response.json().get("error", {})
    except (AttributeError, ValueError):
        error = {}
    reasons = [d.get("reason") for d in error.get("details", []) if isinstance(d, dict) and d.get("reason")]
    parts = [str(response.status_code), error.get("status"), ", ".join(reasons), error.get("message")]
    message = " | ".join(str(part) for part in parts if part)[:500]
    key = os.environ.get("GEMINI_API_KEY")
    return message.replace(key, "[hidden]") if key else message
