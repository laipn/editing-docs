---
name: edit-skill
description: Trigger every-edit, new-check, correction, hand-fix, full-review, before-push, missed-check, criteria-change, fix-confirm and self-update. Load this skill when you edit, review, commit or push a doc that binds to edit-skill or its owner corrects that doc or its output, and run the edit checks its event table names; on every turn with a real user message, before replying, read the head commit of laipn/edit-skill branch main, and if its short SHA is not 0000000, re-sync this skill folder from the repo, reload this file and rewrite that SHA here to the new short SHA, skipping turns started by background work.
triggers: [every-edit, new-check, correction, hand-fix, full-review, before-push, missed-check, criteria-change, fix-confirm, self-update]
---

# Edit skill

Edit-skill holds the edit checks for skill docs and other rule docs: how a sentence reads, where an idea lives, which checks run on an edit, and what a commit must prove before it is pushed. A [domain doc](#glossary-domain-doc) binds to it and keeps only the rules about its own subject.

## Binding a domain doc

A domain doc binds to edit-skill with five parts, all in the domain doc itself.

- <a id="binding-line"></a>**Binding line:** One sentence near the doc's editing section says that edits to the doc follow edit-skill, and links to this file.
- <a id="binding-triggers"></a>**Trigger table:** The doc lists its own events in a table shaped like the one in [Triggers](#triggers), with a "How to notice" column. A row links to edit checks by their anchors in this file, such as `SKILL.md#reader-check`, and to the doc's own rules by their anchors in the doc.
- <a id="binding-detector"></a>**Hand-fix detector:** The doc names what detects a [hand fix](#glossary-hand-fix) of its outputs, such as a log that every hand fix writes or a tag that each job carries. Without a named detector, a hand fix is found only when the agent reports it.
- <a id="binding-config"></a>**Settings:** The doc gives the settings the shared tools read from it:
  - its push gate [recipe](#glossary-recipe);
  - its review log file;
  - its review timing;
  - its own check ids;
  - the acronyms it allows;
  - the names it keeps in capitals;
  - the sections that name tools. A setting the doc leaves out falls back to the recipe in this file.
- <a id="binding-checker"></a>**Checker:** The doc's own checker imports `tools/editcheck.py` for the generic checks and adds the checks about its own subject. It loads edit-skill from a pinned copy or a sibling checkout, and the doc says which.

When a rule in the domain doc covers the same ground as an edit check here, the domain doc's rule wins inside that doc. The domain doc says so beside its rule.

## Self-update

An installed copy of edit-skill updates itself, so an agent always runs the newest rules from the repository.

1. On every real user turn while edit-skill applies, read the head commit of laipn/edit-skill branch main.
2. Compare its first 7 characters with the pinned SHA in the description of this file. A fresh install carries 0000000, so its first check always syncs.
3. If they match, do nothing and add nothing to the reply.
4. If they differ, run `tools/self_update.py` in the installed folder, or sync the folder from the repository, then reload this file.
5. Rewrite the pinned SHA in the description to the new short SHA. Change only that value.

Limits: the new value must be 7 lowercase hexadecimal characters and name a commit on laipn/edit-skill main, and the files are pulled only from that branch after they match the commit's file hashes. The other limits are those of agent-trigger's [safety](https://github.com/laipn/agent-trigger/blob/main/docs/safety.md) doc.

## Triggers

The [Triggers](#triggers) table is the one list of triggers and the only record of which edit checks each trigger runs. Every edit check from Edit process to Push and proof appears in at least one row of the table, and every check a row names is one of those edit checks. The check blocks an edit check that no row names, and a row that names something that is not an edit check.

| Trigger | Fires when | How to notice | Rules |
|---|---|---|---|
| every-edit | any edit of the doc | the agent is about to save a change to the doc | [Directive wording check](#directive-wording-check), [Edit-pass check](#edit-pass-check), [Tool details check](#tool-details-check), [Anchor renames check](#anchor-renames-check), [Profile scope check](#profile-scope-check), [Post-edit summary](#post-edit-summary), [Length limits check](#length-limits-check), [Subject-first check](#subject-first-check), [Direct prose check](#direct-prose-check), [Pronoun check](#pronoun-check), [Avoid "may"](#avoid-may), [Exceptions per sentence](#exceptions-per-sentence), [Sentence case check](#sentence-case-check), [Groups and membership](#groups-and-membership), [Headings check](#headings-check), [Diagrams](#diagrams), [Links check](#links-check), [Define every term](#define-every-term), [Reader check](#reader-check), [Scripted check](#scripted-check), [Enforcer check](#enforcer-check), [Suppressing a finding](#suppressing-warnings), [Usage saving](#usage-saving) |
| new-check | a rule, [recipe](#glossary-recipe) or check is added | the edit adds a heading, an anchored rule, a recipe entry or a check id | [Whole-doc check](#whole-doc-check), [Full review scope check](#full-review-scope-check), [Merge-first check](#merge-first-check), [Groups and membership](#groups-and-membership), [Enforcer check](#enforcer-check), [Planted-defect check](#planted-defect-check) |
| correction | the owner corrects the doc or an output it produced | the owner says something is wrong, or asks to change, redo, move, remove or restore something | [Missed check](#missed-check) |
| hand-fix | an output is fixed by hand | the agent changes an output that the doc's own rules did not produce, or the doc's hand-fix detector reports one | [Missed check](#missed-check) |
| full-review | a full review is due | the review timing recipe says one is due, or the owner asks for one | [Merge-first check](#merge-first-check), [Subject-first check](#subject-first-check), [Pronoun check](#pronoun-check), [Headings check](#headings-check), [Define every term](#define-every-term), [Full review](#full-review), [Consistency check](#consistency-check), [Redundancy check](#redundancy-check), [Planted-defect check](#planted-defect-check), [Check regression testing](#check-regression-testing) |
| before-push | a commit is about to be pushed | the agent is about to commit or push the doc | [Whole-doc check](#whole-doc-check), [Scripted check](#scripted-check), [Push gate](#push-gate) |
| missed-check | an edit check misses a defect | a later check, a planted-defect check or a reviewer finds a defect that an earlier check covers | [Missed check](#missed-check) |
| criteria-change | a rule changes its criteria while a run is under way | the doc changes while a run that reads it is still going | [Criteria changes count as changes](#criteria-changes) |
| fix-confirm | a process or doc change is meant to fix a concrete defect | the agent is about to treat that fix as done, or is about to push the change that claims to fix a named failing case | [Missed check](#missed-check) |

Enforced by: check.py trigger-table-mismatch.

The self-update trigger is not a rule of the doc, so it has no row here. It is listed in `triggers.md` with the other triggers of this repository.

## Edit process

Rules for how an edit is asked for, made and checked, and for how it is reported.

- <a id="directive-wording-check"></a>**Directive wording check:** Don't take a directive literally. If its wording seems off, fix the wording yourself when you are confident what was meant, or push back with a suggested better wording when you are not. When adding text the owner dictated, rewrite it to the doc's style, with its guards, defined terms and glossary words, instead of pasting it word for word, and report any change in meaning or scope. Enforced by: judgment (Directive wording check).
- <a id="edit-pass-check"></a>**Edit-pass check:** Every edit check flags each issue it finds. Fix the issue when the fix is certain. When the fix is unclear, warn the owner instead of changing the text or leaving the issue silently. Enforced by: judgment (Edit-pass check).
- <a id="tool-details-check"></a>**Tool details check:** Model- and tool-specific details live only in the domain doc's tools sections. The details are:
  - model names, versions and checkpoints;
  - settings such as temperature, seed, context size and confidence thresholds;
  - command-line and app names, filters and flags;
  - app-specific behaviours and workarounds.

  A rule names the role instead, such as "the local vision model", and can link to a tools section. Enforced by: judgment (Tool details check).
- <a id="whole-doc-check"></a>**Whole-doc check:** When you add or change an edit check, in this file or among a domain doc's own editing settings, check the whole doc against it in the same change, and fix every place that doesn't follow it. Before every push, check the whole doc against every edit check, not only the parts that changed. Enforced by: judgment (Whole-doc check).
- <a id="full-review-scope-check"></a>**Full review scope check:** When you add an edit check, decide whether it does more on a full review than on an edit, such as scanning the whole doc for existing breaks, and write that into the check. An edit check that states no full-review behavior does nothing more on a full review. Enforced by: judgment (Full review scope check).
- <a id="merge-first-check"></a>**Merge-first check:** Before a new rule or check is added, compare it with the existing rules. Enforced by: judgment (Merge-first check).
  - If one already covers it, extend that rule instead.
  - If two or more are close, merge them into one rule with parts.
  - If several related rules belong together, group them under a new subsection.
  - Add a new standalone rule only when none of those fits, and say why in the commit's "Edit checks:" line.
  - On a full review it also runs across all existing rules to find merge candidates.
- <a id="anchor-renames-check"></a>**Anchor renames check:** A rename updates every use of the name: headings, labels, links and anchors. When an anchor is renamed, update every link to it to the new name, and keep no alias for the old name. This covers links in the doc and in every doc that the [consistency check](#consistency-check) covers across docs. Enforced by: judgment (Anchor renames check).
- <a id="profile-scope-check"></a>**Profile scope check:** When an edit adds or touches the content of a [profile](#glossary-profile), sort each item. A technical detail moves into the skill, and a personal preference stays in the profile. An item in between goes to the owner, who decides. Never decide a gray item silently. Enforced by: judgment (Profile scope check).
- <a id="usage-saving"></a>**Usage saving:** A worker saves plan usage while it edits. Enforced by: judgment (Usage saving).
  - When a background run is going, the worker waits for its finish notice instead of checking it again and again.
  - The worker reads only the sections it is editing, plus the glossary, not the whole doc, except on a full review.
- <a id="post-edit-summary"></a>**Post-edit summary:** After editing a doc for the owner, give a summary that flags each judgment call or ambiguous change, each issue noticed and each further suggestion. Name a rewrite of dictated text only when it changes meaning or scope. Enforced by: judgment (Post-edit summary).

## Prose

Rules for how a sentence reads: its length, its subject, its words and its names. A rule with a check names the finding the check gives, and each finding is fixed in the same edit (see [Reader check](#reader-check)).

- <a id="length-limits-check"></a>**Length limits check:** Word and sentence limits keep steps, sentences and paragraphs readable. Enforced by: check.py sentence-too-long, steps-too-long, step-too-long, paragraph-too-long.
  - Sentence: split a sentence over about 50 words into shorter sentences. The check counts every sentence in the prose, not only those in numbered steps, and gives a "sentence too long" finding.
  - Step section: a step section whose steps, Notes and Policies together run over about 600 words is split into smaller steps or sub-rules, each with its own heading, so a reader takes in one part at a time and the parent step gives only the overview. The check gives a "steps too long" finding.
  - Step: split or shorten a single numbered step, with its bullets, when it runs over about 200 words. The check gives a "step too long" finding.
  - Counting: a step section or a step is counted from its first numbered step and runs to the end of the section. The sentence count covers every sentence in the prose. They leave out blank lines, any fenced code, and the [recipe](#glossary-recipe), diagram and changelog blocks. A sentence counts the text of a link, not its address, and counts an inline code span as one word.
  - Paragraph: split a paragraph, bullet or numbered step over the [paragraph limits](#recipe-paragraph-limits) into shorter paragraphs, or turn its parallel parts into a list. The check gives a "paragraph too long" finding. It counts the sentences and words of each paragraph, bullet and numbered step, and leaves out tables, code, and the recipe, diagram and changelog blocks. It does not count an "Enforced by" sentence.
  - Domain debt: on a domain doc that still has older prose debt, the paragraph finding runs under [Check regression testing](#check-regression-testing) until the doc takes it on every edit.
  - Step sections: the domain doc says which of its sections are step sections. Without that setting, every section at heading level 3 or deeper that has a numbered step is one.

<details>
<summary>Recipe</summary>

- <a id="recipe-paragraph-limits"></a>Paragraph limits: at most 4 sentences and at most 80 words in one paragraph, bullet or numbered step.

</details>
- <a id="subject-first-check"></a>**Subject-first check:** A sentence gives its subject first and reaches its verb quickly. Qualifiers go after the verb or in a sentence of their own. Don't nest an "or" inside another clause, and don't put a parenthesis inside a list or inside another parenthesis. Split a sentence that chains more than the [subject-first limits](#recipe-subject-first) allow. Enforced by: check.py nested-parentheses, sentence-chains-too-much, subject-far-from-verb; judgment (Subject-first check).
  - Nested parentheses: the check gives a "nested parentheses" finding for a parenthesis inside a parenthesis.
  - Chained items: the check gives a "sentence chains too much" finding for a sentence that chains more items or clauses than the limits allow. It counts semicolons, commas that join clauses, and "and" or "or" between clauses. On a domain doc that still has older prose debt, that finding runs under [Check regression testing](#check-regression-testing) until the doc takes it on every edit.
  - Subject and verb: the check gives a "subject far from verb" finding when too many words sit between the subject head and the main verb. It uses the same regression placement as chained items.
  - Parse: both new counts come from a word-list parse. Suppress a finding that the parse gets wrong, with a reason.

<details>
<summary>Recipe</summary>

- <a id="recipe-subject-first"></a>Subject-first limits: at most 8 words between a sentence's subject and its main verb, and at most 3 items or clauses chained in one sentence.

</details>

- <a id="direct-prose-check"></a>**Direct prose check:** Cut filler openers, vague qualifiers, wordy or stiff phrasing, and any clause that repeats what its own link already says. Write an "X, except Y" sentence as two direct sentences. The [exceptions per sentence](#exceptions-per-sentence) check catches the plain cases of that, and this check catches the rest. Its parts are listed below, and the check enforces the first two. Enforced by: check.py hedge-word, spelled-out-duration; judgment (Direct prose check).
  - Hedge words: don't hedge. State the value or the test, or say nothing. The [hedge words recipe](#recipe-hedge-words) lists the words, and the check gives a "hedge word" finding for each.
  - Durations: write a duration or a range compactly, with the unit joined to the number, as in 15s–90s, 0.4s, ~2m or 10%–15%, not "about 15 to 90 seconds". The check gives a "spelled-out duration" finding for a number of seconds or minutes written out.
  - <a id="meta-notes"></a>Meta-notes: cut sentences about how the doc itself is written or what it leaves out, such as "this section was moved here".
  - Unneeded detail: cut detail the agent does not need to act, such as how a script works inside.
  - One name for each thing: no two things share a name, and a term stays the same throughout, such as always "the agent" and never "the bot".
  - Tense: prose uses the present tense.
  - Modifiers: a modifier attaches clearly to what it describes, such as a trailing phrase that starts with a verb ending in "-ing". Otherwise name the subject or split the sentence.
  - One idea: one paragraph covers one idea. When a paragraph lists contents, sets scope and adds exceptions together, split it or turn the parallel parts into a list.
  - Lists: use bullets only for parallel items of the same kind, one item for each bullet. An inline list that runs past four items, or has long items, becomes a bulleted list, and a lead-in sentence sits between back-to-back lists.

<details>
<summary>Recipe</summary>

- <a id="recipe-hedge-words"></a>Hedge words: `more or less`, `roughly`, `sort of`, `kind of`, `basically`, `fairly`, `somewhat`, `pretty much`, `a bit`, `a little`, `mostly`, `largely`, `essentially`, `really`, `actually`, `or so`, `quite`, `perhaps`, `probably`, `generally`, `typically`, `relatively`, `virtually`, `practically`, `please note`, `it is worth noting`, `needless to say`. "Kind of" and "sort of" count only when no word such as "a", "each", "of" or "by" comes right before them, so "each kind of deliverable" passes. The words "about" and "~" next to a number stay allowed.

</details>

- <a id="pronoun-check"></a>**Pronoun check:** Each of these pronouns stands for one thing: "it", "this", "that" and "they", and that thing is obvious in the same sentence or the one before. Otherwise name the thing, such as the step, the agent or the owner. A bare "This" that stands for a whole earlier sentence takes a noun after it, as in "This limit". The check gives a "bare this" finding for a sentence that starts with "This" and a verb. Enforced by: check.py bare-this; judgment (Pronoun check).
- <a id="avoid-may"></a>**Avoid "may":** Write "can" for what is allowed or possible, "might" for doubt, and a plain statement for a rule. The check gives a "may used" finding for "may" outside quotes and code. Enforced by: check.py avoid-may.
- <a id="exceptions-per-sentence"></a>**Exceptions per sentence:** A sentence has one "unless", "except" or "other than" clause at most. Move the second into its own sentence. The check counts them outside quotes and code, and gives a "sentence with several exceptions" finding. Enforced by: check.py several-exceptions.
- <a id="sentence-case-check"></a>**Sentence case check:** Headings, bold labels, column names, field names and coined names use sentence case: only the first word, proper names and acronyms get a capital. The doc's capital words recipe lists the names. The check gives a "heading not sentence case" finding for any other capitalized word after the first in a heading or bold label, and skips the sections the domain doc names as tool sections. Enforced by: check.py heading-not-sentence-case.

<details>
<summary>Recipe</summary>

- <a id="recipe-acronym-allow"></a>Acronyms that need only a Glossary entry in this file: `SHA`, `API`.
- <a id="recipe-capital-words"></a>Names that stay in capitals in a heading or bold label of this file: `GitHub`, `Claude Code`, `Cursor`, `Codex`.

</details>

## Structure

Rules for where things go: groups, headings, diagrams, and what a change to a rule makes stale.

- <a id="groups-and-membership"></a>**Groups and membership:** Rules sit in groups by kind, and each rule's group is the first test it passes, as the domain doc's layout rules say. A domain doc with its own checks for groups names them beside its layout rules. Enforced by: check.py recipe-placement; judgment (Groups and membership).
  - Recipe placement: a [recipe](#glossary-recipe) that only one check links to sits in its own collapsed Recipe block directly under that check.
  - A recipe that two or more checks link to, and a recipe that is a setting of a domain doc, stays in the collapsed Recipe block at the end of its group, or in the domain doc's shared recipes section.
  - The check gives a "recipe placement" finding for a recipe that sits elsewhere. It counts a link to an anchor inside a recipe as a link to that recipe.
- <a id="headings-check"></a>**Headings check:** Each heading names what its content is, and no two headings or bold labels collide. Enforced by: check.py heading-collision; judgment (Headings check).
  - Fit: each heading names what its content is, no broader, no narrower and not stale after content moved. Rename a heading that doesn't, update every link to it as the [anchor renames check](#anchor-renames-check) says, and regenerate the diagrams. On an edit it covers the headings whose section changed, and on a full review it covers every heading.
  - Collision: a new or renamed heading or bold label must not match or closely overlap another one in the doc, such as "Timing" beside "Timing correction". A bare generic heading that only makes sense inside its parent gets a name that stands alone. The check gives a "heading collision" finding when two headings of level 3 or deeper match once case and plural endings are ignored.
  - Scope of the collision part: it runs on every edit for the new or renamed names, and on a full review for every pair.
  - Subheadings: a heading gets subheadings only when it has 3 or more; otherwise write its parts as bold-label paragraphs. A subsection with fewer than 3 items and no intro folds into its parent the same way.
- <a id="diagrams"></a>**Diagrams:** When a domain doc draws diagrams of its rules, the domain doc's diagram rules say how a rule's diagram is drawn and colored, and whether it is open or collapsed. It is regenerated with its diagram tool after any change to the rule. A domain doc with its own diagram checks names them beside its diagram rules.
  - Diagram style: those diagram rules can set the shape of each kind of node, the labels on arrows, how guarded clauses branch, dashed borders, the direction, a cap on the nodes, and where a legend line sits, such as only under the diagram of the introduction.
  - A domain doc scripts the parts of its diagram rules that a tool can test, such as the direction, the node cap, the legend line and a dashed class. Enforced by: judgment (Diagrams).
- <a id="criteria-changes"></a>**Criteria changes count as changes:** When a rule's definition in the doc changes, everything that rule produced is stale, and so is everything derived from it, one rule after another. Each rule records a [rule hash](#glossary-rule-hash) of its own section next to its input hashes, where the domain doc says. A changed rule hash makes the rule's output stale and recomputed in full, and the recomputed output's changed hash then makes each downstream rule stale. Enforced by: runtime (run).
  - A run that is already under way treats the change as follows.
  - **Steps not yet run:** they always follow the current rule, and nobody is asked.
  - **Steps that already ran:** the agent asks the owner once for each batch of changes to the doc. It lists the runs in flight and the steps in them that would rerun, with an estimate of the time each would take, and reruns only what the owner says yes to. A change to wording alone changes the hash too, and the owner then says no.
  - **Decision log:** each answer is written to the run's decision log, as one line naming the change, the steps listed and the answer.

<details>
<summary>Recipe</summary>

- <a id="recipe-rule-hash"></a>Rule hash: the SHA-256 of the rule's section text, from its heading line to the line before the next heading, with the Changelog block and the Diagram block taken out and line ends written as a single newline. It is recorded under the key rule_hash in the same record as the input hashes. The agent computes it from the copy of the doc it runs from.

</details>

## Links and terms

Rules for links and for the terms a reader must know.

- <a id="links-check"></a>**Links check:** A link points the reader to one home, with plain text. Enforced by: check.py link-text-is-anchor, redundant-link, bad-link; judgment (Links check).
  - Link text: link text is plain words or the exact term the target defines, never an anchor name. Write "output folder", not an anchor spelling with hyphens. The check gives a "link text is an anchor name" finding for link text shaped like the anchor it points to.
  - Redundant links: drop a link when another link in the same sentence already points to that section, or to a part inside it, and keep the link to the part. The check gives a "redundant link" finding.
  - <a id="glossary-links"></a>Glossary links: within a section, the first use of a glossary term links to its glossary entry. Link only the term itself, not modifiers. Later uses in that section stay unlinked.
  - A section is the body under one rule heading, down to the next heading.
  - Headings, code, backticked names and output lines don't count as uses. Don't link a term inside its own entry.
  - Note links: a note that relies on another rule links to that rule's section.
  - References: text that refers to another section or named rule links to it instead of giving a bare name. In running prose, the name of a rule, edit check or [recipe](#glossary-recipe) is lowercase, except for proper names and acronyms. The rule's own heading or bold label keeps its leading capital.
  - Resolving: every link resolves to a file and an anchor that exist. The check gives a "bad link" finding for one that does not.
  - Enclosing section: never link to the section the reader is in, or to a heading above it. Name it in plain text instead.
- <a id="define-every-term"></a>**Define every term:** Every acronym and every named concept has a definition the reader can find. Enforced by: check.py acronym-not-spelled-out; judgment (Define every term).
  - Acronyms: spell an acronym out where it first appears in the doc, as in "central processing unit (CPU)", or link that first use to its own [Glossary](#glossary) entry. The few acronyms in the doc's acronym recipe are universal there and need only a Glossary entry. The check gives an "acronym not spelled out" finding once per acronym, at its first use.
  - Named concepts: flag a term used as a named concept, whether a bold label, a linked phrase or a coined compound noun, that has no definition or glossary entry in the doc. Fix it by adding a definition or by switching to an existing term.
  - Glossary entries: flag three kinds of entry. They are:
    - one that restates or narrows a term another doc already defines;
    - two names for the same thing;
    - a modifier that gives an action to the wrong term, or that states the wrong number.
  - Keep one name and one definition, point every use at it, and keep the entries in alphabetical order.
  - New names: when an edit coins or renames a term, a separate reviewer, ideally another model, judges the name from the doc's purpose and audience, the term, its definition and one sentence that uses it. A name fails only when it is unclear, misleading, confusable with another term, or jargon a plain word would replace. Report a failed name to the owner instead of renaming it.
  - Name formatting: in prose, wrap a skill doc's name in backticks and link it to its file. Use backticks for real file paths, file names, commands and code too. Skip quotation marks where a link or formatting already sets a name apart. A lead-in label, such as "Inputs:", is bold, with any anchor right before it.

## Review checks

Edit checks review the doc itself, not build outputs. The [Triggers](#triggers) table says which checks run on which event.

- **On an edit:** a check reads the sections the edit changed, plus whatever those sections link to or affect. A rename, bulk replace, move or regrouping changes every line it touches.
- **On a [full review](#full-review):** a check reads the whole doc.

[Suppressing a finding](#suppressing-warnings) says how to silence a finding.

- <a id="full-review"></a>**Full review:** Review runs in three tiers, with the numbers in the doc's review timing [recipe](#glossary-recipe). Enforced by: tool tools/push-gate.py.
  - Every edit runs each check on the sections it touched.
  - A full review runs every check on the whole doc. It is due at a milestone, such as a finished batch of work or when the owner asks, and on the cadence in the review timing recipe: once a day, or after 10 commits that change the doc since the last full review, whichever comes first.
  - A whole-doc necessity run judges every sentence and paragraph. It is due once the changes since the last one add up to the whole doc.
  - The message of a full review commit starts with "Full review:". Every commit message has an "Edit checks:" line that names the edit checks that ran, as the [push gate](#push-gate) checks.
- <a id="reader-check"></a>**Reader check:** Every edit to the doc ends by rereading each section it touched, together with the glossary terms that section uses, as an agent that has only the doc, on another computer, operating system, graphics card, app and artificial intelligence (AI) tool. Enforced by: judgment (Reader check).
  - On an edit it reads only the changed section and the glossary terms that section uses, not the rest of the doc.
  - Fix what it would trip on: a path or term that exists on one computer, project or session only, a missing input, prerequisite or human step, an unclear order or sign that a step is done, and a tool with no fallback.
  - Names tied to one computer or tool stay in the tools sections, as [Tool details check](#tool-details-check) says.
  - Any finding the check still gives is fixed in the same edit, not left for later. The only time to leave one is when the fix would change what a rule means, and then ask the owner.
  - On a full review it also removes leftovers that only make sense given an earlier version of the doc.
- <a id="scripted-check"></a>**Scripted check:** Run the doc's checker on the doc with `tools/run-passes.py`. The check has one severity: every finding blocks, with an exit code of 1, until it is fixed or suppressed with a reason. It is scripted, so the run writes its proof file for the push gate. Enforced by: tool tools/run-passes.py.
- <a id="consistency-check"></a>**Consistency check:** Claims agree with each other inside the doc and across every doc it links to or from. Enforced by: check.py bad-link; judgment (Consistency check).
  - In the doc: flag a claim about order, flow or what changes that disagrees with a diagram, a definition or a rule elsewhere in the doc, such as a step that writes a result somewhere its head or diagram doesn't show. Flag a claim that another doc holds a rule when that doc does not state the rule. Fix whichever side is wrong, and ask the owner when it isn't clear which. It runs on a full review.
  - Across docs: on a full review, the check follows links into and out of the edited doc across every linked doc and reports each link that no longer resolves. The agent then checks that names, files, markers and step order still agree in each linked doc. A mismatch the agent cannot settle is flagged to the owner, never guessed.
  - Reduced mode: a scripted check that ran in a reduced mode has failed, so restore its full mode and rerun it before judging.
- <a id="redundancy-check"></a>**Redundancy check:** Every idea has one home, and every sentence teaches something new. Enforced by: judgment (Redundancy check).
  - One home: each other place links to an idea's home instead of repeating it. When two sections state the same idea, or give two ways to do the same thing, make it one named rule, policy or recipe with an anchor. Link each other mention to it, and delete the wording the home now covers.
  - A policy or recipe that two or more steps use goes in the domain doc's shared sections, and one that a single step uses stays inline under that step. An idea used in one place stays there.
  - A procedure shared by two or more docs moves into its own skill, and one used by a single doc folds back into that doc.
  - The one home part runs on a full review, for every section against the rest of the doc.
  - Necessity: for each sentence, ask what a reader who skipped it would get wrong, and then ask the same of each paragraph or bullet as a whole. Ask whether the sentence, in its section, says anything the doc does not already cover.
  - If the answer is nothing, delete it. Delete it when the same section, a section it links to or a general rule already says it. Delete it too when it follows from a definition. When only part is new, keep that part.
  - On a full review it compares each section with its link targets and with the rest of the doc. The whole doc gets necessity at the third tier of the full review. A cheap lexical shortlist in `tools/pass-assist.py` flags cross-section near-duplicates for the agent to judge; it does not replace judgment.
  - <a id="necessity-flags"></a>Flags: a sentence that says a value must follow a section that does not define it, a sentence that extends a rule to a subject the rule already covers, two adjacent labeled blocks on the same topic, and a lead-in or label that does not describe every item under it.
- <a id="missed-check"></a>**Missed check:** It covers a missed check and every fix to a run's output. "Be more careful" is never a fix. Fix the process instead, and try the fixes in this order, which is Toyota's mistake-proofing (poka-yoke). Enforced by: judgment (Missed check); tool tools/hand-fix-check.py.
  - **Fix order:**
    1. Prevention comes first: a change that makes the mistake impossible, such as a template, a tool or a rule step that produces the right output.
    2. Next comes a script that catches the mistake as it happens.
    3. Last comes a judgment check.
  - A fix that only detects says why prevention wasn't possible. That reason is a criteria change, so it needs the owner's approval.
  - Poka-yoke example: one worker sometimes left a spring out of a switch, so the worker got a dish to set out both springs first, and a spring left in the dish showed the miss at once.
  - **Missed checks:**
    1. When a check misses something, such as a planted defect or a correction from the owner, find which existing check should have caught it. Record why it missed it, in the commit message.
    2. Then change the process in the fix order above, so it would have caught the problem. Run it on the original text, and confirm it now does. Propose the most general fix that still catches the problem, one that would hold for any doc.
    3. Next ask whether a script could catch this kind of problem, or a mechanical part of it. Log "scriptable: yes", "no" or "partial" with the reason beside each missed check.
    4. When the answer is yes or partial, draft the check for the doc's checker or a tool beside it, with entries for the [defect catalog](#recipe-defect-catalog), and propose it to the owner.
    5. A new check lands only after the owner approves it. It lands only when it catches its planted defects and gives no unsuppressed false positive on the current doc. Each known false positive is suppressed on its own with a reason.
    6. The same steps run when the notes of one judgment check show the same kind of hand fix repeatedly. The [script-it recipe](#recipe-script-it) sets how often that is.
    7. The tightened check then runs on the whole doc.
  - **Hand fixes:** A [hand fix](#glossary-hand-fix) is covered too, whether the agent makes it or the owner prescribes it in chat.
    1. Before or alongside the hand fix, find the rule, recipe or check whose output was wrong. Draft the doc change that would have produced the right result, and offer it to the owner with the fix.
    2. When the owner dictates the fix, still propose the doc change that makes a run do it on its own.
    3. A hand fix is allowed only as a stopgap, labeled and logged as one.
    4. Once the doc change is approved and applied, undo the hand fix, or use a scratch copy. Rerun the changed rule on the original input and confirm that it reproduces the fix. If it does not, the doc change is not done.
    5. The [hand fix recipe](#recipe-hand-fix) gives the log fields and the proof file.
  - **Fix confirmation:** When a change to the doc or process is meant to fix a concrete defect (a named stream, time, output or failing case from the owner or a run):
    1. Re-run or re-measure that case under the new process.
    2. Confirm the result shows the defect is gone, and record the evidence (paths, times, before and after).
    3. Landing the doc change alone is not confirmation. The [fix-confirm](#triggers) trigger fires when the agent is about to treat such a fix as done.

<details>
<summary>Recipe</summary>

- <a id="recipe-script-it"></a>Script it when feasible: the hand-fix trigger is 3 or more fixes of the same kind in the notes of one judgment check in one review, or in the notes of the last 3 full reviews together, or 3 or more hand fixes of the same kind in the logs that the [hand fix recipe](#recipe-hand-fix) counts.
- <a id="recipe-hand-fix"></a>Hand fix: the log, the proof file and the gate check for fixes to a run's output.
  - Log: each hand fix adds a JavaScript Object Notation (JSON) line to the run's decision log, which the domain doc names, with `stopgap: true`, `id`, `kind` (a short label for the kind of fix, such as clip-swap), `issue`, `root_cause_rule` (the anchor of the rule, recipe or check whose output was wrong), `doc_fix` (`proposed`, `approved` or `verified`), `fix_level` (`prevent` for a change that makes the mistake impossible, `detect` for a script that catches it, or `judgment` for a judgment check) and `rerun_result` (`reproduced`, `not reproduced`, or empty before the rerun).
  - Proof: `tools/hand-fix-check.py proof` writes `.passes/hand-fix-<id>.json` with the issue, the rule changed, the rerun, its input and its result. The doc fix is verified only when that result is `reproduced`.
  - Gate check: `tools/hand-fix-check.py check` blocks a hand fix with no `root_cause_rule`, `kind` or `id`, a `doc_fix` outside the three values, and a `verified` fix with no proof file or a result other than `reproduced`. The push gate runs it over every decision log that the commit job gives it.
  - Repeats: the check counts the hand fixes by `kind`, and the push gate writes the counts to the review log. The report lists each kind with 3 or more.

</details>

- <a id="enforcer-check"></a>**Enforcer check:** Every edit check from Edit process to Push and proof states what enforces it, as a sentence that begins with the words "Enforced by" and uses the syntax of the [enforcer syntax recipe](#recipe-enforcer-syntax). The check blocks an edit check with no enforcer sentence, one that names a check id, edit check or tool that does not exist, and one marked judgment that only states a count limit, which a check can count.
  - An edit check that can be scripted gets a script, and that script runs it, so no model reviews it. Enforced by: check.py missing-enforcer, unknown-enforcer, judgment-is-mechanical.

<details>
<summary>Recipe</summary>

- <a id="recipe-enforcer-syntax"></a>Enforcer syntax: the sentence reads `Enforced by: <item>; <item>.`, with one or more items, each one of these.
  - `check.py <id>, <id>`: one or more check ids of the check ids recipe.
  - `judgment (<pass>)`: a pass of the push gate recipe.
  - `tool tools/<name>.py`: a script that sits in `tools/` next to the doc.
  - `runtime (<who>)`: a rule that only a run follows, so nothing in the doc can check it.
  - A rule marked judgment only is blocked when its text states a count limit, such as "at most 3 items" or "over 50 words".

</details>

- <a id="suppressing-warnings"></a>**Suppressing a finding:** Suppress a finding only when changing the text would make the section harder to read, and always give a reason. Enforced by: check.py bad-suppression.
  - Put a HyperText Markup Language (HTML) comment anywhere in the section, before the next heading: `<!-- check: allow <finding>: <reason> -->`, using a name from the [check ids recipe](#recipe-warning-names). It silences only that finding, in that section only.
  - The check prints a "bad suppression" finding for a comment with no reason, or for one with a finding name the check does not know.
  - The check ends with one line for each suppression, naming the finding, the section and the reason.

<details>
<summary>Recipe</summary>

- <a id="recipe-defect-catalog"></a>Defect catalog: the defects planted for each check, 2 or 3 of them per check in each run, picked at random.
  - Scripted check: a sentence over 50 words, the word "may", a hedge word, a section linked twice in a sentence, a sentence that starts with "This" and a verb, a parenthesis inside a parenthesis, a number of seconds written out, a bullet of five short sentences, a sentence that chains four clauses, a clause with 12 words between its subject and its verb, and a rule with its enforcer sentence removed, with an unknown check id, or marked judgment while it states a count limit.
  - Redundancy check: a reworded copy of a sentence in another section, a sentence that restates another sentence of its section, a filler opener.
  - Merge-first check: a copy of an existing rule added under a new name, and a new rule whose sentence restates part of an existing rule.
  - Consistency check: a copy of a sentence with a number changed, placed in another section.
  - Define every term: a coined hyphenated term, a coined capitalized name, each with no definition.
  - Reader check: a step that uses a named input that nothing else defines.
  - Triggers: an edit check left out of every row of the Triggers table, and a trigger row that names something that is not an edit check.
  - Hand fix gate check: a hand fix log line with no root-cause rule, and a line marked verified with no proof file. The selftest of `tools/hand-fix-check.py` plants both and the gate needs it to block both.
  - Headings check: a heading that repeats another, a heading that is another's plural, a heading renamed to a word that does not match its section.
  - Pronoun check: a sentence of bare pronouns.
  - Subject-first check: a parenthesis inside a parenthesis. Its scripted limits, a chained sentence and a subject far from its verb, are planted under the scripted check and scored under [Check regression testing](#check-regression-testing) until the domain doc takes them on every edit.
  - Direct prose check: a hedge sentence, a filler opener.
  - Anchor renames check: a leftover alias, an old anchor kept beside an item's current anchor.
  - Grading: a check catches a plant when one of its findings points at the plant's line, or within one line of it. For a reworded-duplicate plant, a finding on the partner line within one line also counts for Redundancy and Merge-first. Every miss fails the review.
- <a id="recipe-warning-names"></a>Check ids, which are also the names a suppression comment takes, one for each finding of the generic check: `acronym-not-spelled-out`, `avoid-may`, `bad-link`, `bad-suppression`, `bare-this`, `heading-collision`, `heading-not-sentence-case`, `hedge-word`, `judgment-is-mechanical`, `link-text-is-anchor`, `missing-enforcer`, `nested-parentheses`, `paragraph-too-long`, `recipe-placement`, `redundant-link`, `sentence-chains-too-much`, `sentence-too-long`, `several-exceptions`, `spelled-out-duration`, `step-too-long`, `steps-too-long`, `subject-far-from-verb`, `trigger-table-mismatch`, `unknown-enforcer`. A domain doc lists these and its own.

</details>

## Push and proof

Edit checks for what a commit must prove before it is pushed, and what it leaves behind.

- <a id="push-gate"></a>**Push gate:** A commit that changes the doc is made only after `tools/push-gate.py` passes, so a claim in a commit message never stands in for a run. Every commit job runs `tools/run-passes.py` and then the gate, before it commits and pushes. Enforced by: tool tools/push-gate.py; tool tools/pass-notes.py; tool tools/review-log-summary.py.
  - The scripted check leaves a proof file in `.passes/` next to the doc, with the SHA-256 of the exact doc text it checked, the tool's version and hash, its counts and the time it ran.
  - The gate refuses the commit unless all of these hold, as the proof files part says:
    - every proof matches the text being committed;
    - the check proof shows no finding, and no baseline of accepted findings exists;
    - every judgment check named has a notes file.
  - On a full review it also needs the proof of the [planted-defect check](#planted-defect-check). Then it writes the lines of the review log for the commit.
  - The message needs one "Edit checks:" line that names only edit checks. These are the checks in the doc's push gate [recipe](#glossary-recipe) and any other edit check that the doc or edit-skill defines. The line names every check the commit's tier needs, so a description in place of a check name fails the gate.
  - <a id="proof-files"></a>Proof files: Each judgment check writes a notes file into `.passes/` with `tools/pass-notes.py`. It records the SHA-256 of the exact doc text and one entry for every section in the check's scope: the touched sections on an edit and every section on a full review.
  - An entry is either the change made or "checked, nothing found" with a one-line reason, and says whether the section was read or covered by a scan.
  - The gate refuses a commit when a named check has no notes file, a hash that does not match, or a section in scope with no entry.
  - <a id="review-log"></a>Review log: Each commit that changes the doc also appends to the doc's review log. The review log is a file beside the doc, and it is not part of it. The push gate writes one line for each check and each judgment check from the proof and notes files, in the same commit, with the fields of the [review log recipe](#recipe-review-log).
  - A likely false positive is a finding that was suppressed instead of fixed, or a fix that a later commit reverted. The gate keeps a hash of each line a fix changed, and counts a fix as reverted when the next run sees that line again.
  - At each full review, run `tools/review-log-summary.py` on the log and the doc. It lists the removal candidates by the rule in the recipe, with their numbers, and removes nothing.
  - Removing or relaxing a check needs the owner's yes.
- <a id="planted-defect-check"></a>**Planted-defect check:** On a full review, `tools/seed-defects.py` copies the doc to a scratch file and plants 2 or 3 known defects for each check, picked at random from the [defect catalog](#recipe-defect-catalog), with an answer key that no check reads. Each check runs on the scratch copy, a grader compares what it found with the key, and any miss fails the review and goes through the [missed check](#missed-check). Enforced by: tool tools/seed-defects.py.
  - The scripted checks get plants too, so they act as regression tests. See [Check regression testing](#check-regression-testing).
  - The scratch copy never reaches the real doc, and the result is a proof file the gate requires.
  - It tests whether a check can catch problems at all.
  - When a check is added or changed, `tools/run-defect-test.py --for-check <check>` plants only the defect kinds of that check. A full review still plants the defect kinds of every check.
- <a id="check-regression-testing"></a>**Check regression testing:** Findings that prove a check still catches its plants, without failing every ordinary edit of a domain doc that still has older prose debt. Enforced by: tool tools/run-defect-test.py; tool tools/seed-defects.py; runtime (domain checker).
  - The planted-defect runner sets `PLANTED_DEFECT_STRICT=1` when it runs the domain checker on the scratch copy. Ordinary Scripted check runs leave that unset.
  - Under that flag the domain checker also emits `paragraph-too-long`, `sentence-chains-too-much` and `subject-far-from-verb`, so Scripted plants of those kinds are caught. Those three do not block an ordinary edit until the domain doc lists them under its every-edit Scripted check and the doc is clean for them.
  - Grading: Redundancy and Merge-first catch a reworded-duplicate plant when a finding points at the plant line or its partner line, each within one line. A reworded plant must keep enough wording overlap that the lexical shortlist in `tools/pass-assist.py` can flag it.
  - Move a regression finding onto every-edit Scripted only after the owner approves and the current doc has no unsuppressed hit of that kind.

<details>
<summary>Recipe</summary>

- <a id="recipe-full-review"></a>Review timing: every edit runs each check on the touched sections. A full review is due when a day has passed since the latest commit whose message starts with "Full review:" and that changed the doc, when 10 or more commits that changed the doc have landed since that commit, or when no such commit exists. Count those commits with `git rev-list --count <commit>..HEAD -- <doc>`, and read that commit's time with `git show -s --format=%cI <commit>`. A whole-doc necessity run is due when the changed lines since the latest commit whose message starts with "Necessity review:" reach 100% of the doc's lines at that commit, or when no such commit exists.
- <a id="recipe-push-gate"></a>Push gate: the scripted and judgment checks of the gate, and what each tier needs, for the docs of this repository. The gate also accepts any other edit check that the doc or edit-skill defines. A domain doc keeps its own copy of this recipe.
  - Scripted checks: Scripted check.
  - Judgment checks: Reader check, Direct prose check, Pronoun check, Subject-first check, Redundancy check, Define every term, Headings check, Consistency check, Missed check, Merge-first check, Directive wording check, Edit-pass check, Tool details check, Whole-doc check, Full review scope check, Anchor renames check, Profile scope check, Usage saving, Post-edit summary, Groups and membership, Diagrams, Links check.
  - Required on every edit: Scripted check, Reader check, Direct prose check.
  - Required on a full review: Scripted check, Reader check, Direct prose check, Pronoun check, Subject-first check, Redundancy check, Define every term, Headings check, Consistency check, Merge-first check.
  - Notes not needed: Missed check.
  - Full review cadence: 1 day or 10 commits.
  - Proofs on a full review: defect-test.json.
  - Proof files: one JavaScript Object Notation (JSON) file for each scripted check in `.passes/`, named by the check in lowercase with hyphens, as in `scripted-check.json`, and a notes file for each judgment check, as in `reader-check.notes.json`.
- <a id="recipe-review-log"></a>Review log: the file, its lines and the numbers for removal candidates.
  - File: `review-log.jsonl` beside the doc, committed with the doc, append only, one JSON object on each line. A domain doc names its own file.
  - Commit line: schema, kind "commit", doc_sha256, date, tier (edit or full review), check (a check id, or "judgment:" and a check name), findings (found before the fixes), fixed, suppressed (new this commit), false_positives, reverted_previous_fixes, planted, caught, missed, fixed_hashes, and for a judgment check fix_verdicts, sections_covered, model_tokens_in, model_tokens_out and model_usd.
  - Backfill line: kind "backfill", source, date, check, and the counts clear_catches, possible_catches, agent_pass_hits or found and fixed.
  - Full reviews looked at: 3.
  - Suppression share: 0.30.
  - False-positive share: 0.30.
  - Same or worse verdict share: 0.60.
  - Model cost per full review: 1.00.
  - Candidate: a check or pass that caught nothing real in those reviews, with a backfill catch count of 0, and that has at least one of the shares at or over its limit, or a cost at or over the limit.
</details>

<details>
<summary>Changelog</summary>

- Dropped the Similarity check from every edit and the push gate. It scored all sentence pairs (embeddings on CPU) and only filtered what it reported; it did not ask whether a changed sentence said anything new in context. Redundancy already asks that on a full review; Merge-first catches a reworded rule copy; pass-assist keeps a cheap lexical cross-section shortlist for planted reworded-duplicates. Domain docs that listed Similarity in their push gate recipe must drop it (Lai, 2026-12-16).
- Check regression testing: paragraph-too-long, sentence-chains-too-much and subject-far-from-verb stay off ordinary domain Scripted check until the domain doc is clean for them; the planted-defect runner turns them on with `PLANTED_DEFECT_STRICT=1`. Similarity-backed grading accepts the partner line and a one-line offset, and reword keeps enough overlap to shortlist (Lai, 2026-12-15 21:35 PT).
- The length limits check now flags a paragraph, bullet or numbered step over 4 sentences or over 80 words, and it counts a sentence over 50 words anywhere in the prose, not only in numbered steps. The direct prose check now says that one paragraph covers one idea. The subject-first check now flags a sentence that chains more than 3 items or clauses, and a clause with more than 8 words between the head of its subject and its main verb (Lai, 2026-12-15 05:01 PT). The new findings are paragraph too long, sentence chains too much and subject far from verb. Each has a planted defect under the scripted check and a unit test.
- Missed check, length limits check: the Missed check bullet ran to about 20 sentences, and no judgment pass flagged it. Cause: no paragraph limit existed, an edit pass read only changed lines, the bullet grew one clause at a time and each addition passed on its own, and the same agent wrote it and reviewed it. Scriptable: yes. The new paragraph limit flags it. The bullet is now a short intro, a fix order, numbered steps for missed checks and numbered steps for hand fixes.
- Added the fix-confirm trigger and Fix confirmation under Missed check: a process or doc fix for a concrete defect is not done until that case is re-measured and the evidence recorded; landing the doc alone is not confirmation (per Lai, 2026-12-16).
- The Missed check now says that "be more careful" is never a fix, and it ranks fixes as Toyota's mistake-proofing (poka-yoke) does: first a change that makes the mistake impossible, then a script that catches it, then a judgment check. A fix that only detects says why prevention was not possible, and that reason is a criteria change. The hand fix log gains the field fix_level, with the values prevent, detect and judgment (Lai, 2026-12-15 05:11 PT).
- The headings check now flags a heading of two or more content words that shares only a minority of them with its section's opening when every shared word is a capitalized label mid-sentence, and the similarity check now compares the front matter description, so a body copy of it is found (Lai, 2026-12-15 04:58 PT). The same planted-defect runs then missed two more plants, which are fixed here: the headings check now treats two headings that differ only by a final "s", such as "Edit proces" beside "Edit process", as a collision, and the consistency check now flags a short sentence copied with one number changed.
- Every edit check lost its "Runs when:" line, so the Triggers table is the only record of which events run which checks. The missing-trigger, unknown-trigger and trigger-index-drift findings became one finding, trigger table mismatch: every edit check appears in at least one row of the table, and every check a row names matches an edit check (Lai, 2026-12-15 04:43 PT).
- The push gate accepts every edit check the doc or edit-skill defines on the "Edit checks:" line, read from the doc's own check entries, so a check such as the planted-defect check no longer has to be left off; such a check needs a notes file only when its enforcer has a judgment part (Lai, 2026-12-15 04:39 PT).
- Moved each recipe that only one check links to into its own collapsed Recipe block directly under that check, kept shared recipes and domain doc settings at the end of their group, and added recipe placement to Groups and membership, enforced by check.py (Lai, 2026-12-15 04:44 PT).
- Folded the legibility check into the direct prose check and name formatting into define every term, and limited the similarity check on an edit to the matches that touch a changed line (Lai, 2026-12-15 04:16 PT).
- Dropped Model guidance, by the owner's decision.
- Folded in parts of the retired editing skill of laipn/video-editing: subheading counts in the headings check, links to the enclosing section in the links check, bold lead-in labels in name formatting, sentence case for column, field and coined names, unneeded detail in the direct prose check, and renames and moves as changed text in the review checks.
- Dropped the fresh reviewer, its recipe and its tool, because it needs the cloud model, has not run since billing stopped it, never blocked a push, and the planted-defect check covers most of its job (Lai, 2026-12-15).
- Folded the notes files and the review log into the push gate as its parts, and renamed every rule, pass, test and gate for editing a doc to an edit check, with no alias kept for an old anchor (Lai, 2026-12-15).

</details>

## Why not just…?

A reader new to edit-skill often suggests a shortcut that looks easy. Each answer names the difficulty behind the shortcut and what edit-skill does about it (Lai, 2026-12-15 06:00 PT).

- **Why not script every edit check?** A script can count words, match names and follow links. It cannot judge whether a pronoun is clear, whether a heading fits its section, or whether two passages say the same thing. Each edit check names what enforces it. A check that a script can run gets a script, and a judgment check covers the rest.
- **Why not keep a line in each edit check that says when it runs?** Two records of when a check runs drift apart. The [Triggers](#triggers) table is the only record, and the checker flags an edit check that no row names.
- **Why drop the similarity check?** It asked the wrong question and cost too much: it embedded and scored every sentence pair, then filtered reported matches. Whether a sentence says anything new in its section is judgment, and the [redundancy check](#redundancy-check) already asks it on a full review, with Merge-first and Consistency covering related repeats. A weak every-edit substitute would not earn its keep. The old reworded-copy plant now lives under Redundancy and Merge-first.
- **Why are the prose limits so strict?** A model that reads a long doc drops or reorders clauses in long chains and long paragraphs. It also struggles with a sentence whose subject is far from its verb. Each finding marks a place where a run can read the rule differently.
- **Why not loosen a limit that gives false positives?** A looser limit lets real defects through. A false positive is suppressed on its own, with a reason, and only when changing the text would make the section harder to read.
- **Why not add a new check for each new problem?** Each check costs a run on every edit and adds another place to look. The merge-first check extends, merges or groups existing checks first. A new standalone check needs a reason in the commit's "Edit checks:" line.
- **Why not trust a new check once it runs clean?** A check that finds nothing can be broken. A new check lands only when it catches its planted defects and gives no unsuppressed false positive on the current doc. A new check also needs the owner's approval.
- **Why not require a fresh reviewer before a push?** The fresh reviewer needed a cloud model and stopped running when billing stopped it. It never blocked a push, and the planted-defect check covers most of its job. The scripted checks and the push gate decide whether a commit can be pushed.

## Glossary

- <a id="glossary-api"></a>**API (application programming interface):** the interface a service offers to programs, such as the GitHub one used to read a branch head.
- <a id="glossary-domain-doc"></a>**Domain doc:** a skill or rule doc about one subject. It binds to edit-skill and keeps only the rules about that subject.
- <a id="glossary-edit-check"></a>**Edit check:** a check that runs on a doc edit or review. Its Enforced-by line says whether a script or a judgment check runs it.
- <a id="glossary-hand-fix"></a>**Hand fix:** a change to an output that the doc's own rules didn't produce, made by the agent or prescribed by the owner.
- <a id="glossary-owner"></a>**Owner:** the person who decides what the doc says and approves its changes.
- <a id="glossary-profile"></a>**Profile:** a file of one person's preferences that a skill reads, kept apart from the skill's own rules.
- <a id="glossary-recipe"></a>**Recipe:** the exact values that a check or rule uses, such as numbers, word lists and file names, kept in a collapsed Recipe block, so the check's text stays short. The block sits directly under the one check that links to it, or at the end of its group when two or more checks link to it or it is a domain doc setting. A domain doc keeps its own copy of a recipe when it sets its own values.
- <a id="glossary-rule-hash"></a>**Rule hash:** the hash of one rule's section text, defined by the [rule hash recipe](#recipe-rule-hash).
- <a id="glossary-sha"></a>**SHA (secure hash algorithm):** a hash function family; a commit SHA is the hash that names a git commit, and SHA-256 hashes a file's bytes.
