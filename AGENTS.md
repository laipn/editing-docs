# Agent instructions

This repository holds edit-skill, the rules for editing skill docs and other rule docs.

## Triggers

On every turn with a real user message, check the trigger table in [`triggers.md`](triggers.md) before replying. When a row's event and condition hold, run its action, reading the linked rule in [`SKILL.md`](SKILL.md) fresh.

## Editing this repository

- Edits to the docs here follow `SKILL.md` itself.
- Run `python3 tools/check.py SKILL.md --root .` and fix every finding before a commit.
- Run `python3 tools/check_triggers.py --table triggers.md --skills . --root .` after you change a trigger.
- Run `python3 -m unittest discover -s tools -p 'test_*.py'` after you change a tool.
- Keep the pinned commit in the `SKILL.md` description at `0000000` in the repository. Installed copies rewrite it.
