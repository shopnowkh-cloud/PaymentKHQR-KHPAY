---
name: telegram vs python-telegram-bot conflict
description: bakong-khqr installation pulls in telegram==0.0.1 stub that overwrites python-telegram-bot's telegram/ module, causing ImportError on Update/Bot.
---

# telegram==0.0.1 vs python-telegram-bot conflict

## The Rule
Never let `telegram>=0.0.1` appear as a direct dependency in pyproject.toml alongside `python-telegram-bot`. They share the same `telegram/` namespace and the stub wins when installed last.

**Why:** `telegram==0.0.1` is an empty PyPI stub (`class Telegram: print('coming soon...')`). When uv installs it after `python-telegram-bot`, it overwrites `telegram/__init__.py` with the stub, destroying the real module. When uv later uninstalls the stub, it deletes `telegram/__init__.py` entirely, leaving a broken namespace package.

**How to apply:**
1. Keep `pyproject.toml` with this `[tool.uv]` section to block the stub:
   ```toml
   [tool.uv]
   override-dependencies = ["telegram>=22.7"]
   ```
2. If the conflict happens anyway (bot fails with `ImportError: cannot import name 'Update' from 'telegram'`), fix with:
   ```bash
   uv pip install --reinstall python-telegram-bot
   ```
   This restores `telegram/__init__.py` without re-adding the stub.
3. Never call `installLanguagePackages({ packages: ["python-telegram-bot"] })` — the tool appends `telegram` as an alias, re-triggering the conflict. Use bash `uv pip install` directly instead.
