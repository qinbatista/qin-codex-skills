"""One independent, tool-free OpenAI Responses request with structured JSON output."""
from __future__ import annotations

import base64
from collections.abc import Callable
import json
import re
from urllib import error, request

ENDPOINT = "https://api.openai.com/v1/responses"


class VisionError(RuntimeError):
    """Public diagnostics never include prompts, credentials or provider bodies."""


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _load(raw: bytes | str) -> dict:
    def unique(items):
        obj = dict(items)
        if len(obj) != len(items):
            raise ValueError()
        return obj

    try:
        result = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (ValueError, TypeError, RecursionError):
        raise VisionError("The model returned invalid JSON.") from None


def request_json(*, credential: Callable[[], str], model: str, instructions: str, text: str,
                 schema: dict, images: list[bytes]) -> dict:
    """Send a single stateless request. The caller validates the task-specific response."""
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", model):
        raise VisionError("Choose a valid image-capable OpenAI model.")
    if len(images) > 24 or sum(len(raw) for raw in images) > 32 * 1024 * 1024:
        raise VisionError("Limit a batch to 24 images and 32 MiB.")
    content = [{"type": "input_text", "text": text}]
    for raw in images:
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif raw.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        else:
            raise VisionError("Supply JPEG or PNG image bytes.")
        content.append({"type": "input_image", "detail": "high",
                        "image_url": f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")})
    payload = {"model": model, "store": False, "tools": [], "instructions": instructions,
               "input": [{"role": "user", "content": content}], "max_output_tokens": 8000,
               "text": {"format": {"type": "json_schema", "name": "result", "strict": True, "schema": schema}}}
    try:
        key = credential()
        if not isinstance(key, str) or not key or any(c.isspace() for c in key):
            raise ValueError()
    except Exception:
        raise VisionError("The configured API credential is unavailable.") from None
    try:
        req = request.Request(ENDPOINT, data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(),
                              headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        with request.build_opener(NoRedirect).open(req, timeout=180) as response:
            raw = response.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError()
        result = _load(raw)
        messages = [item for item in result["output"] if item["type"] != "reasoning"]
        if (result["status"] != "completed" or len(messages) != 1 or messages[0]["type"] != "message"
                or messages[0]["role"] != "assistant" or messages[0]["status"] != "completed"):
            raise ValueError()
        parts = messages[0]["content"]
        if len(parts) != 1 or parts[0]["type"] != "output_text" or not isinstance(parts[0]["text"], str):
            raise ValueError()
        return _load(parts[0]["text"])
    except error.HTTPError as exc:
        exc.close()
        raise VisionError(f"OpenAI API request stopped with HTTP {exc.code}. Check the model and quota.") from None
    except (OSError, ValueError, TypeError, KeyError):
        raise VisionError("The API response was unavailable, refused or incomplete.") from None
