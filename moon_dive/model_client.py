"""Model providers: Google Gemini (free AI Studio key) primary,
OpenRouter free models fallback. Plain HTTPS via requests, no SDKs.
Keys come from the user's own config; nothing is hardcoded.
"""

from __future__ import annotations

import requests

from .screen import to_base64

TIMEOUT = 90


class ModelError(Exception):
    pass


def _call_gemini(cfg: dict, prompt: str, jpeg: bytes | None) -> str:
    key = (cfg.get("gemini_api_key") or "").strip()
    if not key:
        raise ModelError("Gemini API key is empty. Add it in Settings.")
    model = (cfg.get("gemini_model") or "gemini-3.5-flash-lite").strip()
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )
    parts = [{"text": prompt}]
    if jpeg:
        parts.append(
            {"inline_data": {"mime_type": "image/jpeg", "data": to_base64(jpeg)}}
        )
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 512},
    }
    resp = requests.post(
        url, json=body, headers={"x-goog-api-key": key}, timeout=TIMEOUT
    )
    if resp.status_code == 429:
        raise ModelError(
            "Gemini free quota hit (429). Wait a minute, or switch provider "
            "to OpenRouter in Settings."
        )
    if not resp.ok:
        raise ModelError(f"Gemini error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise ModelError(f"Unexpected Gemini response: {str(data)[:300]}")


def _call_openrouter(cfg: dict, prompt: str, jpeg: bytes | None) -> str:
    key = (cfg.get("openrouter_api_key") or "").strip()
    if not key:
        raise ModelError("OpenRouter API key is empty. Add it in Settings.")
    model = (cfg.get("openrouter_model") or "").strip()
    # Hard free-only guard: never call a paid OpenRouter model, even if
    # Settings was edited by mistake. This runs before any request.
    if not (model.endswith(":free") or model == "openrouter/free"):
        raise ModelError(
            f"OpenRouter model '{model}' is not a free model. "
            "Use a model name ending in :free (Settings) so nothing "
            "can be charged."
        )
    content = [{"type": "text", "text": prompt}]
    if jpeg:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + to_base64(jpeg)},
            }
        )
    body = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.1,
        "max_tokens": 512,
    }
    resp = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        json=body,
        headers={
            "Authorization": f"Bearer {key}",
            "X-Title": "Moon Dive",
        },
        timeout=TIMEOUT,
    )
    if resp.status_code == 429:
        raise ModelError(
            "OpenRouter free quota hit (429). Wait, or switch provider "
            "to Gemini in Settings."
        )
    if not resp.ok:
        raise ModelError(f"OpenRouter error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ModelError(f"Unexpected OpenRouter response: {str(data)[:300]}")


def ask_model(cfg: dict, prompt: str, jpeg: bytes | None) -> str:
    """Ask the configured provider; on failure, try the other if keyed."""
    provider = (cfg.get("provider") or "gemini").lower()
    order = [provider] + [p for p in ("gemini", "openrouter") if p != provider]
    errors = []
    for name in order:
        key_field = f"{name}_api_key"
        if not (cfg.get(key_field) or "").strip():
            continue
        try:
            if name == "gemini":
                return _call_gemini(cfg, prompt, jpeg)
            return _call_openrouter(cfg, prompt, jpeg)
        except ModelError as exc:
            errors.append(f"{name}: {exc}")
        except requests.RequestException as exc:
            errors.append(f"{name}: network error ({exc})")
    raise ModelError(" | ".join(errors) or "No API key configured.")
