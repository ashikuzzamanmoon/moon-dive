"""Configuration load/save for Moon Dive.

The real config lives in config.json next to main.py. It contains the
user's own API keys, so it must never be shared or committed anywhere.
config.example.json shows the shape with empty keys.
"""

from __future__ import annotations

import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_PATH = os.path.join(LOG_DIR, "moon-dive.log")

DEFAULTS = {
    "provider": "gemini",  # "gemini" or "openrouter"
    "gemini_api_key": "",
    "gemini_model": "gemini-3.5-flash-lite",
    "openrouter_api_key": "",
    "openrouter_model": "google/gemma-4-31b-it:free",
    "send_screenshot": True,
    "screenshot_max_width": 1280,
    "screenshot_jpeg_quality": 70,
    "max_steps": 25,
    "dry_run": False,
    "debug_save_screenshots": False,
    "step_delay_seconds": 0.8,
    # Voice commands: "auto" (Bangla first, then English), "bn-BD", "en-US"
    "voice_language": "auto",
}


# Model names that used to be defaults but no longer work on the free
# tiers. If an old config.json still carries one, swap in the current
# default automatically so an update does not need manual Settings edits.
STALE_MODELS = {
    "gemini_model": {"gemini-2.5-flash", "gemini-2.5-flash-lite",
                     "gemini-2.0-flash", ""},
    "openrouter_model": {"qwen/qwen2.5-vl-72b-instruct:free", ""},
}


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
        except (OSError, json.JSONDecodeError):
            pass
    for field, stale in STALE_MODELS.items():
        if str(cfg.get(field, "")).strip() in stale:
            cfg[field] = DEFAULTS[field]
    return cfg


def save_config(cfg: dict) -> None:
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in cfg.items() if k in DEFAULTS})
    with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
    # Best effort: restrict permissions where the OS supports it.
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


def has_any_key(cfg: dict) -> bool:
    return bool(cfg.get("gemini_api_key") or cfg.get("openrouter_api_key"))
