# Moon Dive 🌙

**Your PC, your agent. Type or speak a task, it clicks for you.**

Moon Dive is an open-source desktop agent for Windows, inspired by OpenAI Skydive and Freefall. You type or speak a task like "Open Notepad and type Hello", and Moon Dive looks at your screen, plans one step at a time, and clicks, types, scrolls, and opens apps until the job is done.

The difference: **no paid plan needed.** Moon Dive runs on free API tiers, Google Gemini free key first, OpenRouter free models as backup. No subscription, no card, no powerful PC required. The heavy thinking happens in the cloud, your PC only clicks and types.

> Status: v0.2 in progress (voice commands added). It works for simple, everyday tasks. It is not magic yet, and this README is honest about that.

## Why Moon Dive?

- **Free to run.** Gemini free API key from AI Studio (any Google account, no card), OpenRouter free models as fallback with automatic failover.
- **Quota friendly.** Moon Dive reads the Windows UI Automation tree as cheap text context first, and only sends a compressed screenshot when needed. That keeps free-tier usage low.
- **Safety first.** Risky actions (delete, send message, payment, password, OTP) ask for your approval before anything happens. Esc or STOP halts instantly. Dry run mode previews the plan without clicking.
- **Your keys stay yours.** Keys are saved only in a local `config.json` on your PC. Nothing is uploaded anywhere except the model API you choose.
- **Simple and readable.** Small Python codebase you can actually read, fork, and improve.

## How it works

1. You type a task in the Moon Dive window, or press the Voice button / `Ctrl+Shift+V` and speak it in Bangla or English. The words appear in the task box; you check them and press Run. Voice never auto-runs. (`Ctrl+Shift+Space` brings the window up from anywhere.)
2. Moon Dive captures your screen (resized and compressed to save quota) plus the visible UI element text.
3. The model replies with ONE action as JSON: `click`, `double_click`, `right_click`, `type`, `key`, `scroll`, `open_app`, `wait`, `done`, or `ask_user`.
4. Moon Dive executes it, looks at the new screen, and repeats, up to 25 steps.
5. Risky steps pause for your approval. Esc stops everything immediately.

## Install (Windows)

You need Python 3.12. Note: Python 3.13+ and beta builds can miss the tkinter GUI part, so 3.12 is the safe choice.

1. Install Python 3.12 from [python.org](https://www.python.org/downloads/windows/) and tick **"Add python.exe to PATH"** during setup.
2. Download or clone this repo.
3. Open Command Prompt inside the folder and install dependencies:

```bat
py -3.12 -m pip install -r requirements.txt
```

4. Start Moon Dive by double-clicking `run.bat`, or run:

```bat
py -3.12 main.py
```

5. On first launch, the Settings window opens. Paste your free Gemini API key and click Save.

Tip: right-click `run.bat`, choose "Send to", then "Desktop (create shortcut)" for one-click launch from your desktop.

## Get a free API key

### Gemini (recommended)

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with any Google account. No card needed.
2. Click **Create API key**, then **Create project**, name it anything (for example `moon-dive`).
3. Copy the key and paste it into Moon Dive Settings. The default model is `gemini-3.5-flash-lite`.

Do not click "Set up billing". The free tier is enough to start. If you hit the free quota (error 429), wait a minute or switch provider in Settings.

### OpenRouter (optional backup)

1. Create a free account at [openrouter.ai](https://openrouter.ai) and make an API key.
2. Paste it into Moon Dive Settings. The default model ends with `:free` and supports images.
3. If both keys are present, Moon Dive automatically falls back to OpenRouter when Gemini quota runs out.

Never share your keys, and never commit `config.json` to git. It is already in `.gitignore`.

## First task

1. Turn on **Dry run** and type `Open Notepad`, then press Run. Moon Dive shows the first steps of its plan without clicking (dry run stops after 2 steps on purpose, so it does not burn your free quota).
2. Turn Dry run off and Run again. Notepad should open for real.
3. Try small tasks next: open Calculator, create a folder, type a short note.

## Voice commands

Press **Voice** or `Ctrl+Shift+V`, speak one command in Bangla or English, and the text lands in the task box. Read it, fix anything misheard, then press Run. All safety rules (approval dialog, Esc stop, dry run) work exactly as for typed tasks.

How it works, honestly: voice uses the free Google Web Speech service through the `SpeechRecognition` library. No API key, no card, and it runs fine on a weak PC. The tradeoffs: it needs internet, the short audio clip is sent to Google for transcription, and it is an unofficial free service that can rate-limit. Settings has a voice language choice: `auto` (Bangla first, then English), `bn-BD`, or `en-US`.

Offline Whisper was evaluated and not made the default: the model download is 75-150 MB, Bangla accuracy on the small models is weak, and a weak CPU transcribes slowly. It may come later as an offline option.

Recording starts the moment you press Voice; there is no ambient-noise calibration to speak over. The log shows which microphone Moon Dive recorded from and the audio level (speech is usually peak 500+). Real microphones (Realtek/headset) are tried before virtual ones like Camo, even if Windows has a virtual mic set as default, because a virtual mic with nothing feeding it records perfect silence. A device giving digital silence is skipped after 2 seconds, and a device that cannot be opened is logged and skipped without a popup. Some Windows mics record extremely quietly; Moon Dive cleans that audio up (hum removal, gentle noise gate) and amplifies it before sending it for transcription, logging the gain it applied. Settings has a "List microphones" button showing every input device it can see, in the order it tries them.

## Safety

- Approval dialog before risky actions: delete, send, pay, password, OTP, and similar keywords in English and Bangla.
- Esc key and STOP button halt the agent instantly, even mid-wait.
- Dry run mode plans without touching your mouse or keyboard.
- Full action log in the window and in `logs/moon-dive.log`.
- Screenshots are not stored unless you turn on the debug option in Settings.
- pyautogui fail-safe stays on: slam the mouse to a screen corner to abort.

Still, be careful. An agent that can click can also misclick. Watch the first runs, keep important work saved, and do not use it on banking or payment screens.

## Limitations (honest list)

- Windows only for now. macOS and Linux are not supported yet.
- Free models are weaker than paid ones. Expect occasional wrong clicks and failed steps on complex screens.
- It is slow by design: one model call per step, plus a short delay. This is not real-time control.
- Free quotas are limited per minute and per day. Long tasks may pause with error 429.
- Professional video editing, complex forms, and multi-app creative work are beyond this MVP. Simple, mechanical tasks are the sweet spot.
- The GUI is plain tkinter. Functional, not pretty. Contributions welcome.

## Roadmap

- [x] Voice commands in Bangla and English (free Google Web Speech, confirm before Run)
- [ ] System tray polish and start with Windows (autostart)
- [ ] Pick a target app so the agent only sees that window
- [ ] Smarter retries when a step fails, and repeat-action detection
- [ ] Better model presets for Gemini and OpenRouter free tiers
- [ ] macOS and Linux support
- [ ] One-click installer (.exe) so Python setup is not needed

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). If Moon Dive helped you, a star helps other people find it.

## License

MIT. See [LICENSE](LICENSE). Use it, fork it, build on it.


Built by [Ashikuzzaman Moon](https://github.com/ashikuzzamanmoon), full-stack developer from Bangladesh.
