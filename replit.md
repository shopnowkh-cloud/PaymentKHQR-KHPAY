# Bakong Payment Telegram Bot

A Telegram bot that lets users generate Bakong KHQR payment QR codes and automatically notifies them when payment is confirmed.

## Run & Operate

- `python3 bot.py` — run the Telegram bot directly (or use the "Bakong Telegram Bot" workflow)
- `pnpm --filter @workspace/api-server run dev` — run the API server (port 5000)
- `pnpm run typecheck` — full typecheck across all packages
- Required secrets: `TELEGRAM_BOT_TOKEN`, `KHPAY_API_KEY`

## Stack

- Python 3.11 + python-telegram-bot 22 (async polling)
- qrcode + Pillow for QR image generation
- requests for Bakong KHQR API calls (khpay.site)
- pnpm workspaces, Node.js 24, TypeScript 5.9
- API: Express 5
- DB: PostgreSQL + Drizzle ORM

## Where things live

- `bot.py` — main Telegram bot (entry point)
- `artifacts/api-server/` — Express API server
- `lib/api-spec/openapi.yaml` — OpenAPI contract

## Architecture decisions

- Bot uses ConversationHandler for multi-step payment flow (ask amount → generate QR → poll)
- Payment polling runs as a background async task per transaction (5s interval, 6 min max)
- QR image is generated locally from the KHQR string using the `qrcode` library
- Bot responds in Khmer language (ភាសាខ្មែរ) with English labels for commands

## Product

- Users send /pay, enter a USD amount, receive a Bakong KHQR image + payment link
- Bot polls KHPAY API every 5 seconds and sends a confirmation message when paid
- If payment expires (6 minutes), bot notifies user to try again

## User preferences

_Populate as you build — explicit user instructions worth remembering across sessions._

## Gotchas

- KHPAY API requires `currency: "USD"` — other currencies may return errors
- `per_message=False` must be set on ConversationHandler to avoid PTBUserWarning
- Bot token must never be logged or printed
- `telegram==0.0.1` (PyPI stub) conflicts with `python-telegram-bot` — both own the `telegram/` namespace. `pyproject.toml` has `[tool.uv] override-dependencies = ["telegram>=22.7"]` to block the stub. If bot fails with `ImportError: cannot import name 'Update'`, run: `uv pip install --reinstall python-telegram-bot`
- Never use `installLanguagePackages` to reinstall `python-telegram-bot` — the tool appends `telegram` as alias and re-triggers the conflict. Use bash `uv pip install --reinstall python-telegram-bot` directly.

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
