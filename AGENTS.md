# Agent instructions

This repository holds edit-skill, the edit checks for skill docs and other rule docs.

## Triggers

On every turn with a real user message, check the trigger table in [`triggers.md`](triggers.md) before replying. When a row's event and condition hold, run its action, reading the linked edit check in [`SKILL.md`](SKILL.md) fresh.

## Triggers and harness setup

Trigger definitions, enforcement points, hooks, where the always-on rules go (`AGENTS.md`, `CLAUDE.md` or Cursor rules), description injection and the safety limits follow [agent-trigger](https://github.com/laipn/agent-trigger): see its [model](https://github.com/laipn/agent-trigger/blob/main/docs/model.md), [prompt hooks](https://github.com/laipn/agent-trigger/blob/main/docs/prompt-hooks.md), [description injection](https://github.com/laipn/agent-trigger/blob/main/docs/description-injection.md) and [safety](https://github.com/laipn/agent-trigger/blob/main/docs/safety.md) docs. Edit-skill does not redefine them; change agent-trigger instead.

## Editing this repository

- Edits to the docs here follow `SKILL.md` itself.
- Run `python3 tools/check.py SKILL.md --root .` and fix every finding before a commit.
- Run `python3 tools/check_triggers.py --table triggers.md --skills . --root .` after you change a trigger.
- Run `python3 -m unittest discover -s tools -p 'test_*.py'` after you change a tool.
- Keep the pinned commit in the `SKILL.md` description at `0000000` in the repository. Installed copies rewrite it.
