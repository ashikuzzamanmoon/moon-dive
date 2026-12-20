# Moon Dive 🌙

**Your PC, your agent. Talk to it in text, it clicks for you.**

Moon Dive is an open-source desktop agent for Windows, inspired by OpenAI Skydive and Freefall. You type a task like "Open Notepad and type Hello", and Moon Dive looks at your screen, plans one step at a time, and clicks, types, scrolls, and opens apps until the job is done.

The difference: **no paid plan needed.** Moon Dive runs on free API tiers, Google Gemini free key first, OpenRouter free models as backup. No subscription, no card, no powerful PC required. The heavy thinking happens in the cloud, your PC only clicks and types.

> Status: MVP (v0.1). It works for simple, everyday tasks. It is not magic yet, and this README is honest about that.

## Why Moon Dive?

- **Free to run.** Gemini free API key from AI Studio (any Google account, no card), OpenRouter free models as fallback with automatic failover.
- **Quota friendly.** Moon Dive reads the Windows UI Automation tree as cheap text context first, and only sends a compressed screenshot when needed. That keeps free-tier usage low.
- **Safety first.** Risky actions (delete, send message, payment, password, OTP) ask for your approval before anything happens. Esc or STOP halts instantly. Dry run mode previews the plan without clicking.
- **Your keys stay yours.** Keys are saved only in a local `config.json` on your PC. Nothing is uploaded anywhere except the model API you choose.
- **Simple and readable.** Small Python codebase you can actually read, fork, and improve.

## How it works

1. You type a task in the Moon Dive window (or press `Ctrl+Shift+Space` from anywhere to bring it up).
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

- [ ] Voice commands in Bangla and English (phase 2)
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


Built by [Ashikuzzaman Moon](https://github.com/ashikuzzamanmoon), full-stack developer and ICT teacher from Sirajganj, Bangladesh.
