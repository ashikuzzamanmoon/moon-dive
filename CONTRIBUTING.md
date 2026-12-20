# Contributing to Moon Dive

Thanks for your interest. Moon Dive is a small, readable Python project, and contributions of all sizes are welcome.

## Good first contributions

- Bug reports with clear steps to reproduce (task text, model used, log output with keys removed)
- Better prompts or action parsing in `moon_dive/model_client.py` and `moon_dive/agent.py`
- GUI polish in `moon_dive/app.py`
- Voice input (phase 2), tray and autostart improvements
- Docs fixes and translations

## How to contribute

1. Fork the repo and create a branch, for example `fix/dry-run-loop`.
2. Keep changes small and focused. One fix or feature per pull request.
3. Test on Windows with Python 3.12 if your change touches GUI, clicking, or UI Automation.
4. Never commit `config.json` or any API key. It is in `.gitignore`, keep it that way.
5. Open a pull request with a short description of what changed and how you tested it.

## Safety rules

- Do not remove or weaken the approval dialog for risky actions, the Esc/STOP halt, or dry run mode.
- Do not add telemetry, tracking, or screenshot uploads.
- New features that can click, type, or delete must keep the user in control.

## Reporting security issues

If you find a way Moon Dive could leak keys or act without approval, please open a private security advisory on GitHub instead of a public issue.
