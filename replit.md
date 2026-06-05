# Bakong Payment Telegram Bot

A Telegram bot that lets users generate Bakong KHQR payment QR codes and automatically notifies them when payment is confirmed.

## Run & Operate

- `python3 main.py` — run the Telegram bot (or use the "Bakong Telegram Bot" workflow)
- Required secrets: `TELEGRAM_BOT_TOKEN`, `KHPAY_API_KEY`

## Stack

- Python 3.11 + python-telegram-bot 22 (async polling)
- bakong-khqr[image] for official NBC-branded KHQR image generation
- requests for Bakong KHQR API calls (khpay.site)

## Where things live

- `main.py` — Telegram bot (only entry point)
- `pyproject.toml` — Python dependencies
- `uv.lock` — locked Python dependency versions

## Architecture decisions

- Bot uses ConversationHandler for multi-step payment flow (ask amount → generate QR → poll)
- Payment polling: 3s fast interval for first 30s, 5s thereafter, 6 min max timeout
- QR image generated via bakong-khqr SDK (official NBC-branded image)
- Bot responds in Khmer language (ភាសាខ្មែរ)

## Product

- Users send /pay, enter a USD amount, receive a Bakong KHQR image + payment link
- Bot polls KHPAY API every few seconds and sends a confirmation message when paid
- If payment expires (6 minutes), bot notifies user to try again

## User preferences

- Entry point must be `main.py` only

## Gotchas

- KHPAY API requires `currency: "USD"` — other currencies may return errors
- `per_message=False` must be set on ConversationHandler to avoid PTBUserWarning
- Bot token must never be logged or printed
- `telegram==0.0.1` (PyPI stub) conflicts with `python-telegram-bot` — both own the `telegram/` namespace. `pyproject.toml` has `[tool.uv] override-dependencies = ["telegram>=22.7"]` to block the stub. If bot fails with `ImportError: cannot import name 'Update'`, run: `uv pip install --reinstall python-telegram-bot`
- Never use `installLanguagePackages` to reinstall `python-telegram-bot` — the tool appends `telegram` as alias and re-triggers the conflict. Use bash `uv pip install --reinstall python-telegram-bot` directly.
