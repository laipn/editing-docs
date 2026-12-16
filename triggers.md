# Triggers

This file lists the triggers of this repository, in the table format of [agent-trigger](https://github.com/laipn/agent-trigger/blob/main/docs/model.md).

`tools/check_triggers.py` confirms that every row resolves and that the skill claims only these triggers. The rules each doc event runs are listed in the [trigger index](SKILL.md#triggers) of `SKILL.md`. In the Enforcement column, a VCS hook is a hook of the version control system (VCS), such as a git hook or a continuous integration job.

| Trigger | Event | Condition | Action | Enforcement |
| --- | --- | --- | --- | --- |
| every-edit | File edit | The edited file is a doc that binds to edit-skill | `SKILL.md#triggers` | prompt only, VCS hook |
| new-check | File edit | The edit adds a rule, recipe or check | `SKILL.md#merge-first-check` | prompt only |
| correction | User message | The owner says the doc or its output is wrong, or asks to change, redo, move, remove or restore something | `SKILL.md#missed-check` | prompt only |
| hand-fix | Tool call | The agent changes an output that the doc's own rules did not produce, or the doc's hand-fix detector reports one | `SKILL.md#missed-check` | prompt only |
| full-review | Commit | The review timing recipe says a full review is due | `SKILL.md#full-review` | prompt only, VCS hook |
| before-push | Push or pull request | A commit changes a doc that binds to edit-skill | `SKILL.md#push-gate` | prompt only, VCS hook |
| missed-check | File edit | An edit check finds a defect an earlier check covers | `SKILL.md#missed-check` | prompt only |
| criteria-change | File change | A bound doc changes while a run that reads it is under way | `SKILL.md#criteria-changes` | prompt only |
| fix-confirm | User message or file edit | A process or doc change is meant to fix a concrete defect, and the agent is about to treat that fix as done or push it | `SKILL.md#missed-check` | prompt only |
| self-update | User message | A real user message arrives while edit-skill applies | `SKILL.md#self-update` | prompt only, tool hook |
