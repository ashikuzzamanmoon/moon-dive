"""Moon Dive GUI (tkinter). Windows-ready; imports guarded for other OSes.

Voice input: mic button or Ctrl+Shift+V records one Bangla/English
command, transcribes it (see voice.py), and fills the task box.
It never auto-runs; the user checks the text and presses Run.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .agent import Agent
from .config import has_any_key, load_config, save_config
from .voice import VoiceError, list_microphones, listen_once


class MoonDiveApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = load_config()
        self.agent: Agent | None = None
        self.worker: threading.Thread | None = None
        self.ui_queue: queue.Queue = queue.Queue()
        self._approval_event = threading.Event()
        self._approval_result = False
        self._visibility_event = threading.Event()
        self._listening = False

        root.title("Moon Dive - your PC agent")
        root.geometry("680x560")
        root.minsize(520, 420)

        self._build_widgets()
        self._register_hotkeys()
        self._start_tray()
        self.root.after(100, self._poll_queue)
        self.root.bind("<Escape>", lambda _e: self.stop_agent())
        self.root.bind("<Control-Shift-V>", lambda _e: self.start_voice_input())
        self.root.bind("<Control-Shift-v>", lambda _e: self.start_voice_input())

        if not has_any_key(self.cfg):
            self.log("Welcome! Add a free Gemini API key in Settings to begin.")
            self.open_settings(first_run=True)
        else:
            self.log("Ready. Type a task, or press Voice / Ctrl+Shift+V and speak " 
                     "(Bangla or English). Ctrl+Shift+Space focuses here.")

    # ---------- UI construction ----------
    def _build_widgets(self) -> None:
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="🌙 Moon Dive", font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Button(top, text="⚙ Settings", command=self.open_settings).pack(side="right")

        cmd_frame = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        cmd_frame.pack(fill="x")
        ttk.Label(cmd_frame, text="Task / নির্দেশ:").pack(anchor="w")
        self.command = tk.Text(cmd_frame, height=3, font=("Segoe UI", 11), wrap="word")
        self.command.pack(fill="x", pady=4)
        self.command.focus_set()

        btns = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        btns.pack(fill="x")
        self.run_btn = ttk.Button(btns, text="▶ Run", command=self.run_task)
        self.run_btn.pack(side="left", padx=(0, 6))
        self.stop_btn = ttk.Button(btns, text="■ STOP (Esc)", command=self.stop_agent,
                                   state="disabled")
        self.stop_btn.pack(side="left", padx=(0, 12))
        self.voice_btn = ttk.Button(btns, text="🎙 Voice (Ctrl+Shift+V)",
                                    command=self.start_voice_input)
        self.voice_btn.pack(side="left")

        self.dry_var = tk.BooleanVar(value=bool(self.cfg.get("dry_run")))
        ttk.Checkbutton(btns, text="Dry run (plan only, no clicks)",
                        variable=self.dry_var).pack(side="right")

        log_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        log_frame.pack(fill="both", expand=True)
        ttk.Label(log_frame, text="Log:").pack(anchor="w")
        self.log_box = tk.Text(log_frame, font=("Consolas", 10), wrap="word",
                               state="disabled", bg="#0d1117", fg="#d6e4f0")
        self.log_box.pack(fill="both", expand=True, pady=4)

        self.status = ttk.Label(self.root, text="Idle", padding=(10, 0, 10, 8))
        self.status.pack(anchor="w")

    # ---------- Hotkeys / tray (optional, guarded) ----------
    def _register_hotkeys(self) -> None:
        try:
            import keyboard

            keyboard.add_hotkey("ctrl+shift+space", self._focus_command)
            keyboard.add_hotkey("ctrl+shift+v",
                                lambda: self.ui_queue.put(("voice", None)))
            keyboard.add_hotkey("esc", self.stop_agent)
        except Exception:
            self.log("Global hotkey unavailable (keyboard module). "
                     "Window must be focused for Esc.")

    def _focus_command(self) -> None:
        self.ui_queue.put(("focus", None))

    def _start_tray(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw

            img = Image.new("RGB", (64, 64), (13, 17, 23))
            draw = ImageDraw.Draw(img)
            draw.ellipse((14, 10, 54, 54), fill=(255, 217, 77))
            draw.ellipse((30, 6, 62, 50), fill=(13, 17, 23))
            menu = pystray.Menu(
                pystray.MenuItem("Show Moon Dive",
                                 lambda: self.ui_queue.put(("focus", None))),
                pystray.MenuItem("Stop agent", lambda: self.stop_agent()),
                pystray.MenuItem("Quit", lambda: self.ui_queue.put(("quit", None))),
            )
            icon = pystray.Icon("moon_dive", img, "Moon Dive", menu)
            threading.Thread(target=icon.run, daemon=True).start()
        except Exception:
            pass  # tray is optional

    # ---------- Logging / queue ----------
    def log(self, msg: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "focus":
                    self.root.deiconify()
                    self.root.lift()
                    self.root.focus_force()
                    self.command.focus_set()
                elif kind == "quit":
                    self.stop_agent()
                    self.root.destroy()
                    return
                elif kind == "hide":
                    self.root.withdraw()
                    self._visibility_event.set()
                elif kind == "show":
                    self.root.deiconify()
                    self.root.lift()
                    self._visibility_event.set()
                elif kind == "approve":
                    action, reason = payload
                    answer = messagebox.askyesno(
                        "Moon Dive - approval needed",
                        f"{reason}\n\nProposed action:\n{action}\n\nAllow it?",
                        parent=self.root,
                    )
                    self._approval_result = bool(answer)
                    self._approval_event.set()
                elif kind == "voice":
                    self.root.deiconify()
                    self.root.lift()
                    self.start_voice_input()
                elif kind == "voice_state":
                    labels = {
                        "listening": "🎙 Listening... speak now (Bangla or English)",
                        "transcribing": "🎙 Understanding your words...",
                    }
                    self.status.configure(text=labels.get(payload, payload))
                    self.voice_btn.configure(text="🎙 Listening...",
                                             state="disabled")
                elif kind == "voice_text":
                    self._listening = False
                    self.voice_btn.configure(text="🎙 Voice (Ctrl+Shift+V)",
                                             state="normal")
                    self.command.delete("1.0", "end")
                    self.command.insert("1.0", payload)
                    self.command.focus_set()
                    self.log(f"Heard: {payload}")
                    self.status.configure(
                        text="Check the task text, edit if needed, then press Run.")
                elif kind == "voice_error":
                    self._listening = False
                    self.voice_btn.configure(text="🎙 Voice (Ctrl+Shift+V)",
                                             state="normal")
                    self.status.configure(text="Voice failed. Type the task instead.")
                    self.log(f"Voice: {payload}")
                    messagebox.showinfo("Moon Dive voice", payload)
                elif kind == "finish":
                    status, message = payload
                    self.status.configure(text=f"{status}: {message}")
                    self.run_btn.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    # ---------- Agent control ----------
    def run_task(self) -> None:
        task = self.command.get("1.0", "end").strip()
        if not task:
            messagebox.showinfo("Moon Dive", "Type a task first.")
            return
        if not has_any_key(self.cfg):
            self.open_settings(first_run=True)
            return
        self.cfg["dry_run"] = bool(self.dry_var.get())
        save_config(self.cfg)

        self.agent = Agent(
            self.cfg,
            on_log=lambda m: self.ui_queue.put(("log", m)),
            approve=self._approve_blocking,
            on_finish=lambda s, m: self.ui_queue.put(("finish", (s, m))),
            on_hide=lambda: self._set_visibility("hide"),
            on_show=lambda: self._set_visibility("show"),
        )
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status.configure(text="Running... press Esc or STOP to halt.")
        self.worker = threading.Thread(
            target=self.agent.run, args=(task,), daemon=True
        )
        self.worker.start()

    def _set_visibility(self, kind: str) -> None:
        """Called from worker thread; hide/show window on the UI thread
        and wait until it has actually happened (so the next screenshot
        is taken after the window left the screen)."""
        self._visibility_event.clear()
        self.ui_queue.put((kind, None))
        self._visibility_event.wait(timeout=3)

    def _approve_blocking(self, action: dict, reason: str) -> bool:
        """Called from worker thread; shows dialog on the UI thread.

        Timeout counts as No. The result is reset before every request
        so a late click on an old dialog can never approve a new action.
        """
        self._approval_result = False
        self._approval_event.clear()
        self.ui_queue.put(("approve", (action, reason)))
        answered = self._approval_event.wait(timeout=300)
        if not answered:
            return False
        return self._approval_result

    def stop_agent(self) -> None:
        if self.agent is not None:
            self.agent.stop()
            # Unblock a waiting approval as No.
            self._approval_result = False
            self._approval_event.set()
            self.ui_queue.put(("log", "STOP pressed."))

    def start_voice_input(self) -> None:
        """Record one spoken command and fill the task box.

        Never auto-runs: the user reads the transcribed text and
        presses Run. All existing safety (approval, Esc, dry run)
        applies exactly as for a typed task.
        """
        if self._listening:
            return
        if self.worker is not None and self.worker.is_alive():
            self.log("Agent is running. Press Esc/STOP before voice input.")
            return
        self._listening = True
        self.voice_btn.configure(text="🎙 Listening...", state="disabled")
        self.status.configure(text="🎙 Getting ready...")

        def work():
            try:
                text = listen_once(
                    self.cfg.get("voice_language", "auto"),
                    on_state=lambda s: self.ui_queue.put(("voice_state", s)),
                    on_log=lambda m: self.ui_queue.put(("log", m)),
                )
                self.ui_queue.put(("voice_text", text))
            except VoiceError as exc:
                self.ui_queue.put(("voice_error", str(exc)))
            except Exception as exc:  # never crash the GUI on voice
                self.ui_queue.put(("voice_error", f"Voice failed: {exc}"))

        threading.Thread(target=work, daemon=True).start()

    # ---------- Settings ----------
    def open_settings(self, first_run: bool = False) -> None:
        win = tk.Toplevel(self.root)
        win.title("Moon Dive Settings")
        win.geometry("560x520")
        win.transient(self.root)
        win.grab_set()

        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)

        if first_run:
            ttk.Label(
                frame,
                text="প্রথমবার setup: free Gemini API key বসাও।\n"
                     "Get a free key (any Google account, no card):\n"
                     "https://aistudio.google.com/apikey",
                justify="left",
            ).pack(anchor="w", pady=(0, 10))

        fields = {}

        def add_field(label, key, show=None):
            ttk.Label(frame, text=label).pack(anchor="w", pady=(8, 2))
            var = tk.StringVar(value=str(self.cfg.get(key, "")))
            entry = ttk.Entry(frame, textvariable=var, show=show or "")
            entry.pack(fill="x")
            fields[key] = var
            return var

        ttk.Label(frame, text="Provider:").pack(anchor="w")
        provider_var = tk.StringVar(value=self.cfg.get("provider", "gemini"))
        ttk.Combobox(frame, textvariable=provider_var,
                     values=["gemini", "openrouter"], state="readonly").pack(fill="x")

        add_field("Gemini API key (free, from AI Studio):", "gemini_api_key", show="•")
        add_field("Gemini model:", "gemini_model")
        add_field("OpenRouter API key (optional, free models):",
                  "openrouter_api_key", show="•")
        add_field("OpenRouter model (must support images, ends with :free):",
                  "openrouter_model")
        add_field("Max steps per task:", "max_steps")

        ttk.Label(frame, text="Voice language:").pack(anchor="w", pady=(8, 2))
        voice_var = tk.StringVar(value=self.cfg.get("voice_language", "auto"))
        ttk.Combobox(frame, textvariable=voice_var,
                     values=["auto", "bn-BD", "en-US"],
                     state="readonly").pack(fill="x")
        ttk.Label(frame, text="auto = Bangla first, then English",
                  font=("Segoe UI", 8)).pack(anchor="w")

        def show_microphones():
            lines = list_microphones()
            for line in lines:
                self.log(f"Microphone: {line}")
            messagebox.showinfo(
                "Moon Dive microphones",
                "Input devices Moon Dive can see, in the order it "
                "tries them:\n\n" + "\n".join(lines)
                + "\n\nVoice tries real microphones (Realtek/headset) "
                "before virtual ones like Camo, amplifies quiet "
                "recordings before transcribing, and logs the device, "
                "audio level and gain for every attempt.",
                parent=win)

        ttk.Button(frame, text="🎙 List microphones (mic test)",
                   command=show_microphones).pack(anchor="w", pady=(8, 2))

        shot_var = tk.BooleanVar(value=bool(self.cfg.get("send_screenshot", True)))
        ttk.Checkbutton(
            frame,
            text="Send screenshot each step (off = UI text only, saves quota, less accurate)",
            variable=shot_var,
        ).pack(anchor="w", pady=(12, 2))
        debug_var = tk.BooleanVar(value=bool(self.cfg.get("debug_save_screenshots")))
        ttk.Checkbutton(
            frame,
            text="Debug: save screenshots to logs folder (off by default)",
            variable=debug_var,
        ).pack(anchor="w")

        def save():
            self.cfg["provider"] = provider_var.get()
            for key, var in fields.items():
                value = var.get().strip()
                if key == "max_steps":
                    try:
                        value = max(1, min(60, int(value)))
                    except ValueError:
                        value = 25
                self.cfg[key] = value
            self.cfg["voice_language"] = voice_var.get()
            self.cfg["send_screenshot"] = bool(shot_var.get())
            self.cfg["debug_save_screenshots"] = bool(debug_var.get())
            save_config(self.cfg)
            self.log("Settings saved to config.json (keys stay on this PC only).")
            win.destroy()

        ttk.Button(frame, text="Save", command=save).pack(pady=16)


def _enable_dpi_awareness() -> None:
    """Windows display scaling (125%/150%) otherwise makes screenshot
    pixels and click coordinates disagree, so clicks land offset."""
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass  # not Windows, or already set


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    MoonDiveApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
