# edit-skill

Edit-skill is a skill for agents that edit skill docs and other rule docs. It holds the rules for how a sentence reads, where an idea lives, which review passes run on an edit, and what a commit must prove before it is pushed. It comes with a checker, the tools behind the push gate, and tests.

It is for anyone who keeps long instruction docs for agents, such as a `SKILL.md`, an `AGENTS.md` or a rulebook for one workflow, and wants every edit to keep those docs readable and consistent.

## What is in the repository

- `SKILL.md`: the skill. Its description is a short line that agents see on every turn, and its body holds the full rules.
- `triggers.md`: the triggers of the repository, in the table format of [agent-trigger](https://github.com/laipn/agent-trigger).
- `AGENTS.md`: instructions for an agent working on this repository.
- `tools/`: the checker (`check.py` and its library `editcheck.py`), the push gate and its passes, the planted-defect test, the similarity tool, the self-update tool and the tests.
- `hooks/pre-commit`: a git hook that runs the checks and the tests.
- `.github/workflows/ci.yml`: continuous integration that runs the same checks on every push.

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
2. Add a trigger table for the doc's own events, with a "How to notice" column, linking to edit-skill rules by their anchors, such as `SKILL.md#reader-pass`.
3. Name the detector of a hand fix, which is a change to an output that the doc's own rules did not produce.
4. Give the settings the tools read from the doc: the push gate recipe, the review log file, the review timing, the doc's own check ids, the acronyms it allows, the names it keeps in capitals and its tool sections.
5. Give the doc a checker that imports `tools/editcheck.py` and adds the doc's own checks. Load edit-skill from a pinned copy inside the doc's repository, or from a sibling checkout, and say which.

Run the generic checks on any doc:

```sh
python3 tools/check.py path/to/DOC.md --root path/to/repo
```

The check prints one line for each finding and exits with 1 when any finding is left. `--root` also checks the links from other docs into this one.

## Keeping installs current

An installed copy goes stale when the repository moves on. Two routes keep it current.

**Per-turn description check, the portable route.** The description of `SKILL.md` tells the agent to read the head commit of laipn/edit-skill main on every real user turn, with `git ls-remote`, the GitHub application programming interface (API) or a connector. When the head does not start with the pinned value, the agent re-syncs the folder, reloads `SKILL.md` and rewrites the pin. The repository carries the pin `0000000`, so a fresh install syncs on its first check. The pattern is described in agent-trigger's [description injection](https://github.com/laipn/agent-trigger/blob/main/docs/description-injection.md) doc. It works in any agent that shows skill descriptions, and it depends on the agent acting on the line.

**Hook, the deterministic route.** In Claude Code and Cursor, a session-start or prompt hook can run the update without the model deciding to:

```sh
python3 ~/.claude/skills/edit-skill/tools/self_update.py
```

`tools/self_update.py` compares the remote head with the pin, refreshes the folder with `git pull --ff-only` in a checkout or a file download in a plain folder, checks that every fetched file hashes to its blob in the commit, and updates the pin. It prints "current" or "updated A→B", and exits with a nonzero code on a mismatch, writing nothing. See agent-trigger's [prompt hooks](https://github.com/laipn/agent-trigger/blob/main/docs/prompt-hooks.md) doc for the hook settings of each tool.

**Safety limits.** The update pulls only from laipn/edit-skill main. It writes files only after every one matches its hash in the commit. The self-rewrite of the description changes only the pin, and only to a 7-character hexadecimal secure hash algorithm (SHA) prefix of a commit on main. No other text from the repository, a commit message or a fetched file is copied into the description. See agent-trigger's [safety](https://github.com/laipn/agent-trigger/blob/main/docs/safety.md) doc for why the rewrite is limited this way.

## Development

Run the checks and the tests before a commit, or install the hook:

```sh
cp hooks/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
python3 -m unittest discover -s tools -p 'test_*.py'
```

## History

The rules and tools started in a private repository, inside a domain doc, and moved here as their own skill. Their earlier commit history stayed in that repository.

## License

The Massachusetts Institute of Technology (MIT) License, as in [LICENSE](LICENSE).
