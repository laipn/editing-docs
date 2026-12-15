# edit-skill

Edit-skill is a skill for agents that edit skill docs and other rule docs. It holds the edit checks for how a sentence reads, where an idea lives, which checks run on an edit, and what a commit must prove before it is pushed. It comes with a checker, the tools behind the push gate, and tests.

It is for anyone who keeps long instruction docs for agents, such as a `SKILL.md`, an `AGENTS.md` or a rulebook for one workflow, and wants every edit to keep those docs readable and consistent.

## What is in the repository

- `SKILL.md`: the skill. Its description is a short line that agents see on every turn, and its body holds the edit checks.
- `triggers.md`: the triggers of the repository, in the table format of [agent-trigger](https://github.com/laipn/agent-trigger).
- `AGENTS.md`: instructions for an agent working on this repository, and `CLAUDE.md`, which points Claude Code to it.
- `tools/`: the checker (`check.py` and its library `editcheck.py`), the push gate and its checks, the planted-defect check, the similarity tool, the self-update tool and the tests.
- `hooks/pre-commit`: a git hook that runs the checks and the tests.
- `.github/workflows/ci.yml`: the continuous integration workflow. It runs the same checks on every push.

## Install

Copy or clone the repository into the folder your agent reads skills from, under the folder name `edit-skill`.

- **Claude Code:** `~/.claude/skills/edit-skill/` for every project, or `.claude/skills/edit-skill/` inside one project.
- **Cursor:** `.cursor/skills/edit-skill/` inside a project, or the skills folder in your user settings.
- **Codex:** `~/.codex/skills/edit-skill/`.
- **Any other agent:** a skills folder the agent loads, or a path you name in its instructions, such as "Before editing a doc that binds to edit-skill, read `edit-skill/SKILL.md`".

```sh
git clone https://github.com/laipn/edit-skill.git ~/.claude/skills/edit-skill
```

The tools need Python 3 and nothing else, except the similarity tool, which needs its sentence-embedding packages for the meaning score.

## Binding a domain doc

A domain doc is a skill or rule doc about one subject. It binds to edit-skill and keeps only the rules about its own subject. The [binding section](SKILL.md#binding-a-domain-doc) of `SKILL.md` lists the parts. In short:

1. Add one sentence near the doc's editing section: "Edits to this doc follow [edit-skill](https://github.com/laipn/edit-skill/blob/main/SKILL.md)."
2. Add a trigger table for the doc's own events, with a "How to notice" column, linking to edit checks by their anchors, such as `SKILL.md#reader-check`.
3. Name the detector of a hand fix, which is a change to an output that the doc's own rules did not produce.
4. Give the settings the tools read from the doc. They are:
   - the push gate recipe and the review log file;
   - the review timing and the doc's own check ids;
   - the acronyms it allows and the names it keeps in capitals;
   - its tool sections.
5. Give the doc a checker that imports `tools/editcheck.py` and adds the doc's own checks. Load edit-skill from a pinned copy inside the doc's repository, or from a sibling checkout, and say which.

Run the generic checks on any doc:

```sh
python3 tools/check.py path/to/DOC.md --root path/to/repo
```

The check prints one line for each finding and exits with 1 when any finding is left. `--root` also checks the links from other docs into this one.

## Triggers and harness setup

Trigger definitions, enforcement points, hooks, where the always-on rules go (`AGENTS.md`, `CLAUDE.md` or Cursor rules), description injection and the safety limits all follow [agent-trigger](https://github.com/laipn/agent-trigger): its [model](https://github.com/laipn/agent-trigger/blob/main/docs/model.md), [prompt hooks](https://github.com/laipn/agent-trigger/blob/main/docs/prompt-hooks.md), [description injection](https://github.com/laipn/agent-trigger/blob/main/docs/description-injection.md) and [safety](https://github.com/laipn/agent-trigger/blob/main/docs/safety.md) docs. Edit-skill does not redefine them. To change how they work, change agent-trigger.

## Keeping installs current

An installed copy goes stale when the repository moves on. The `SKILL.md` description carries the per-turn check of agent-trigger's [description injection](https://github.com/laipn/agent-trigger/blob/main/docs/description-injection.md) pattern, and the repository keeps the pin `0000000`, so a fresh install syncs on its first check. For the deterministic route, a session-start or prompt hook set up as agent-trigger's [prompt hooks](https://github.com/laipn/agent-trigger/blob/main/docs/prompt-hooks.md) doc says runs:

```sh
python3 ~/.claude/skills/edit-skill/tools/self_update.py
```

`tools/self_update.py` compares the remote head with the pin, refreshes the folder with `git pull --ff-only` in a checkout or a file download in a plain folder, checks that every fetched file hashes to its blob in the commit, and updates the pin. It prints "current" or "updated A→B", and exits with a nonzero code on a mismatch, writing nothing. It pulls only from laipn/edit-skill main and changes only the pin in the description, within the limits of agent-trigger's [safety](https://github.com/laipn/agent-trigger/blob/main/docs/safety.md) doc.

## Development

Run the checks and the tests before a commit, or install the hook:

```sh
cp hooks/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
python3 -m unittest discover -s tools -p 'test_*.py'
```

## History

The edit checks and tools started in a private repository, inside a domain doc, and moved here as their own skill. Their earlier commit history stayed in that repository.

## License

The Massachusetts Institute of Technology (MIT) License, as in [LICENSE](LICENSE).
