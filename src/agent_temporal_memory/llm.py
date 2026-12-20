"""Live LLM synthesis via the Gemini API (stdlib only, no SDK needed).

The deterministic engine resolves the answer first; the model only
phrases it with provenance. Output is validated against the structured
result (guardrails.validate_llm_text) before it is shown. Set
TEMPORAL_LIVE_LLM=1 and GEMINI_API_KEY to enable; TEMPORAL_MODEL
overrides the default model id.
"""
from __future__ import annotations
import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def live_enabled() -> bool:
    return (os.environ.get("TEMPORAL_LIVE_LLM") == "1"
            and bool(os.environ.get("GEMINI_API_KEY")
                     or os.environ.get("GOOGLE_API_KEY")))


def model_name() -> str:
    return os.environ.get("TEMPORAL_MODEL", DEFAULT_MODEL)


def synthesize(system_prompt: str, user_text: str) -> str:
    model = model_name()
    key = os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"]
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    body = json.dumps({
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400},
    }).encode()
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode())
            break
        except urllib.error.HTTPError as exc:
            body = exc.read().decode(errors="replace")[:500]
            if exc.code == 429 and attempt < 2:
                time.sleep(30 * (attempt + 1))
                continue
            raise RuntimeError(f"Gemini API HTTP {exc.code}: {body}") from exc
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts).strip()
