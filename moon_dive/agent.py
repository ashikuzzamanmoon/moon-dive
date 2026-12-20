"""The agent loop: observe -> ask model -> one JSON action -> execute."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time

from .actions import execute, is_risky
from .config import LOG_DIR, LOG_PATH
from .model_client import ModelError, ask_model
from .screen import capture_screenshot
from .uia import get_uia_context

SYSTEM_PROMPT = """You are Moon Dive, an agent controlling a Windows PC for its owner.
You receive a task, a list of visible UI elements (with pixel coordinates),
sometimes a screenshot, and the history of actions already taken.
Reply with ONE JSON object only, no markdown, no explanation outside JSON.

Coordinates: x and y are normalized 0-1000 (0,0 = top-left of screen,
1000,1000 = bottom-right), based on the screenshot if present. If you use
an element from the UI list, convert its pixel position using the screen
size given.

Allowed actions:
{"action":"click","x":500,"y":500,"reason":"..."}
{"action":"double_click","x":500,"y":500,"reason":"..."}
{"action":"right_click","x":500,"y":500,"reason":"..."}
{"action":"type","text":"hello","reason":"..."}
{"action":"key","keys":"ctrl+s","reason":"..."}
{"action":"scroll","direction":"down","amount":5,"x":500,"y":500,"reason":"..."}
{"action":"open_app","name":"notepad","reason":"..."}
{"action":"wait","seconds":2,"reason":"..."}
{"action":"done","message":"what was accomplished"}
{"action":"ask_user","question":"what you need from the user"}

Rules:
- One action per reply. Prefer open_app over clicking desktop icons.
- Never type passwords, card numbers or OTP codes. Use ask_user instead.
- Before anything destructive or sending/paying, still propose the action;
  the app will ask the user for approval.
- If the task is complete, reply done. If stuck after several tries, ask_user.
- Keep "reason" under 12 words.
"""


def _logger() -> logging.Logger:
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("moon_dive")
    if not logger.handlers:
        handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def parse_action(text: str) -> dict | None:
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) and "action" in data else None


class Agent:
    """Callbacks (all optional):
    on_log(message), on_step(step_no, action_dict),
    approve(action_dict, reason) -> bool, on_finish(status, message)
    """

    def __init__(self, cfg: dict, on_log=None, on_step=None,
                 approve=None, on_finish=None,
                 on_hide=None, on_show=None):
        self.cfg = cfg
        self.on_log = on_log or (lambda msg: None)
        self.on_step = on_step or (lambda n, a: None)
        self.approve = approve or (lambda a, r: False)
        self.on_finish = on_finish or (lambda s, m: None)
        # Hide/show the Moon Dive window itself. While a task runs the
        # window stays hidden so screenshots and clicks see the target
        # app, not Moon Dive. It returns for approval and at the end.
        self.on_hide = on_hide or (lambda: None)
        self.on_show = on_show or (lambda: None)
        self.stop_event = threading.Event()
        self.log = _logger()

    def stop(self) -> None:
        self.stop_event.set()

    def _finish(self, status: str, message: str) -> None:
        try:
            self.on_show()
        except Exception:
            pass
        self.on_finish(status, message)

    def _say(self, msg: str) -> None:
        self.log.info(msg)
        self.on_log(msg)

    def run(self, task: str) -> None:
        self.stop_event.clear()
        max_steps = int(self.cfg.get("max_steps", 25))
        dry_run = bool(self.cfg.get("dry_run"))
        if dry_run:
            # Dry run never changes the screen, so the model would repeat the
            # same first action until max_steps and burn free quota. Cap it.
            max_steps = min(max_steps, 2)
        history: list[str] = []
        self._say(f"Task: {task}" + (" [DRY RUN - no clicks]" if dry_run else ""))
        self._say("Moon Dive window hidden while working so it does not "
                  "cover the target app. Esc stops. Window returns when done.")
        try:
            self.on_hide()
        except Exception:
            pass
        time.sleep(0.35)  # let the window actually leave the screen

        for step in range(1, max_steps + 1):
            if self.stop_event.is_set():
                self._say("Stopped by user.")
                self._finish("stopped", "Stopped by user.")
                return

            jpeg, screen_w, screen_h = (None, 1920, 1080)
            if self.cfg.get("send_screenshot", True):
                jpeg, screen_w, screen_h = capture_screenshot(
                    max_width=int(self.cfg.get("screenshot_max_width", 1280)),
                    jpeg_quality=int(self.cfg.get("screenshot_jpeg_quality", 70)),
                    debug_save=bool(self.cfg.get("debug_save_screenshots")),
                )
                if jpeg is None:
                    self._say("Screenshot failed; continuing with UI text only.")
                    screen_w, screen_h = 1920, 1080

            context = get_uia_context()
            prompt = (
                f"{SYSTEM_PROMPT}\n\nTask: {task}\n"
                f"Screen size: {screen_w}x{screen_h}\n"
                f"Step: {step} of {max_steps}\n"
                f"History:\n" + ("\n".join(history[-10:]) or "(none yet)")
                + f"\n\nVisible UI elements:\n{context or '(unavailable)'}"
            )

            try:
                reply = ask_model(self.cfg, prompt, jpeg)
            except ModelError as exc:
                self._say(f"Model error: {exc}")
                self._finish("error", str(exc))
                return

            # STOP may have been pressed while waiting for the model.
            # Never execute an action that arrived after STOP.
            if self.stop_event.is_set():
                self._say("Stopped by user (action not executed).")
                self._finish("stopped", "Stopped by user.")
                return

            action = parse_action(reply)
            if action is None:
                self._say(f"Could not parse model reply: {reply[:200]}")
                history.append(f"Step {step}: unparsable reply")
                continue

            self.on_step(step, action)
            reason = str(action.get("reason", ""))
            self._say(f"Step {step}: {action.get('action')} {reason}".strip())

            kind = str(action.get("action", "")).lower()
            if kind == "done":
                msg = str(action.get("message", "Done."))
                self._say(f"Done: {msg}")
                self._finish("done", msg)
                return
            if kind == "ask_user":
                question = str(action.get("question", "I need your input."))
                self._say(f"Needs user: {question}")
                self._finish("ask_user", question)
                return

            risky = is_risky(action, task, context)
            if risky and not dry_run:
                self._say(f"Approval needed: {risky}")
                try:
                    self.on_show()  # approval dialog needs the window
                except Exception:
                    pass
                approved = self.approve(action, risky)
                if not approved or self.stop_event.is_set():
                    self._say("User declined the risky action. Stopping.")
                    self._finish("declined", "Risky action declined.")
                    return
                try:
                    self.on_hide()
                except Exception:
                    pass
                time.sleep(0.35)

            if dry_run:
                result = "(dry run, not executed)"
            else:
                try:
                    result = execute(action, screen_w, screen_h,
                                     stop_event=self.stop_event)
                except Exception as exc:  # pyautogui fail-safe etc.
                    self._say(f"Action failed: {exc}")
                    result = f"failed: {exc}"
            self._say(f"  -> {result}")
            history.append(f"Step {step}: {json.dumps(action)[:160]} => {result}")
            if dry_run and step >= max_steps:
                self._say("Dry run preview finished (2 steps max, nothing was clicked). "
                          "Turn Dry run off and Run again to execute for real.")
                self._finish("done", "Dry run preview finished.")
                return

            delay = float(self.cfg.get("step_delay_seconds", 0.8))
            # Interruptible wait so STOP/Esc feels instant.
            waited = 0.0
            while waited < delay and not self.stop_event.is_set():
                time.sleep(min(0.1, delay - waited))
                waited += 0.1

        self._say(f"Reached max steps ({max_steps}).")
        self._finish("max_steps", f"Stopped after {max_steps} steps.")
