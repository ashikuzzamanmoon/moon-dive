"""Action execution (pyautogui) + risky-action heuristics.

Coordinates from the model are normalized 0-1000 on both axes.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time

RISKY_KEYWORDS = [
    "delete", "remove file", "empty recycle", "format", "uninstall",
    "send", "submit", "post now", "publish", "pay", "payment", "buy",
    "checkout", "purchase", "password", "sign in", "log in", "login",
    "transfer", "bank", "card number", "otp", "verification code",
    "don't save", "dont save", "discard", "close without saving",
    "মুছে", "ডিলিট", "পাঠাও", "পাঠিয়ে", "পেমেন্ট", "কিনো", "পাসওয়ার্ড",
]

# Well-known Windows apps: name -> command
KNOWN_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
    "firefox": "firefox.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "obs": "obs64.exe",
    "vs code": "code",
    "vscode": "code",
    "terminal": "wt.exe",
    "cmd": "cmd.exe",
    "settings": "ms-settings:",
}


def is_risky(action: dict, task: str, context: str) -> str:
    """Return a reason string if the action needs user approval, else ''."""
    blob = " ".join(
        str(action.get(k, "")) for k in ("action", "text", "keys", "name", "reason")
    ).lower()
    task_l = (task or "").lower()
    context_l = (context or "").lower()

    if "password" in context_l and action.get("action") in ("type", "click"):
        return "A password field may be on screen."
    for word in RISKY_KEYWORDS:
        if word in blob:
            return f"The action mentions '{word}'."
    # Typing/sending inside a task that itself is about sending/paying.
    if action.get("action") in ("type", "key") and any(
        w in task_l for w in ("send", "pay", "buy", "delete", "পাঠাও", "পেমেন্ট")
    ):
        return "The task involves sending, paying, buying or deleting."
    if action.get("action") == "key":
        keys = str(action.get("keys", "")).lower()
        if "delete" in keys or keys.strip() in ("del",):
            return "Delete key press."
    return ""


def _pyautogui():
    import pyautogui

    pyautogui.FAILSAFE = True  # slam mouse to top-left corner to abort
    pyautogui.PAUSE = 0.05
    return pyautogui


def _to_pixels(action: dict, screen_w: int, screen_h: int):
    x = float(action.get("x", 500)) / 1000.0 * screen_w
    y = float(action.get("y", 500)) / 1000.0 * screen_h
    return int(max(0, min(screen_w - 1, x))), int(max(0, min(screen_h - 1, y)))


def open_app(name: str) -> str:
    name_l = (name or "").strip().lower()
    target = KNOWN_APPS.get(name_l, name)
    try:
        if sys.platform == "win32":
            if target.endswith(":"):  # ms-settings: style URI
                os.startfile(target)  # noqa: S606 - user-requested app
            else:
                subprocess.Popen([target], shell=False)
        else:
            subprocess.Popen([target], shell=False)
        return f"Opened {name}"
    except Exception as exc:
        # Last resort on Windows: let the shell resolve it (Start menu apps)
        if sys.platform == "win32":
            try:
                os.startfile(name)  # noqa: S606
                return f"Opened {name}"
            except Exception:
                pass
        return f"Could not open '{name}': {exc}"


def execute(action: dict, screen_w: int, screen_h: int,
            stop_event=None) -> str:
    """Execute one action dict. Returns a human-readable result.

    stop_event (threading.Event, optional): checked before and during
    long actions so STOP/Esc halts promptly instead of after the action.
    """
    kind = str(action.get("action", "")).lower()
    if stop_event is not None and stop_event.is_set():
        return "Skipped: stopped by user before executing."

    if kind == "wait":
        secs = min(float(action.get("seconds", 1)), 10)
        waited = 0.0
        while waited < secs:
            if stop_event is not None and stop_event.is_set():
                return f"Wait interrupted by STOP after {waited:.1f}s"
            time.sleep(min(0.1, secs - waited))
            waited += 0.1
        return f"Waited {secs}s"
    if kind == "open_app":
        return open_app(str(action.get("name", "")))
    if kind in ("done", "ask_user"):
        return str(action.get("message") or action.get("question") or kind)

    pag = _pyautogui()
    # Click in pyautogui's own coordinate space. With Windows display
    # scaling (125%/150%) the screenshot size and the click space can
    # differ; normalized 0-1000 coords must map onto the click space.
    try:
        real_w, real_h = pag.size()
        if real_w > 0 and real_h > 0:
            screen_w, screen_h = int(real_w), int(real_h)
    except Exception:
        pass
    if kind in ("click", "double_click", "right_click"):
        x, y = _to_pixels(action, screen_w, screen_h)
        pag.moveTo(x, y, duration=0.25)
        if kind == "click":
            pag.click()
        elif kind == "double_click":
            pag.doubleClick()
        else:
            pag.rightClick()
        return f"{kind} at ({x},{y})"
    if kind == "type":
        text = str(action.get("text", ""))
        # Type in small chunks so STOP can interrupt a long paste.
        typed = 0
        for i in range(0, len(text), 20):
            if stop_event is not None and stop_event.is_set():
                return f"Typing stopped by user after {typed} chars"
            chunk = text[i:i + 20]
            try:
                pag.write(chunk, interval=0.01)
            except Exception:
                for ch in chunk:
                    pag.press(ch)
            typed += len(chunk)
        return f"Typed {len(text)} chars"
    if kind == "key":
        combo = str(action.get("keys", "")).lower()
        keys = [k.strip() for k in re.split(r"[+ ]+", combo) if k.strip()]
        # Normalize common names to pyautogui names
        alias = {"esc": "esc", "escape": "esc", "return": "enter",
                 "ctrl": "ctrl", "control": "ctrl", "alt": "alt",
                 "shift": "shift", "win": "win", "windows": "win",
                 "del": "delete", "spacebar": "space"}
        keys = [alias.get(k, k) for k in keys]
        if len(keys) == 1:
            pag.press(keys[0])
        elif keys:
            pag.hotkey(*keys)
        return f"Key {combo}"
    if kind == "scroll":
        amount = int(action.get("amount", 5))
        direction = str(action.get("direction", "down")).lower()
        clicks = -amount if direction == "down" else amount
        if "x" in action and "y" in action:
            x, y = _to_pixels(action, screen_w, screen_h)
            pag.moveTo(x, y, duration=0.2)
        pag.scroll(clicks * 120)
        return f"Scrolled {direction} {amount}"
    return f"Unknown action: {kind}"
