---
name: cc
description: Read the inline review comments left from Neovim (`<leader>cc`) and hunk review sessions, answer the questions, hand the change requests to `/review findings=`, then clear them.
disable-model-invocation: true
allowed-tools: [Bash, Read, Glob, Grep, Skill]
---

# Read & Apply Claude Comments

The user's comments come from two readers, Neovim and hunk. Both are explicit user-written requests (highest-priority feedback, not heuristic findings). This skill merges them into ONE queue, drives each to a terminal state, then clears handled ones through their owning reader.

## Modifiers

- `+fast` / `+deep` — per `~/.claude/skills/_shared/modifiers.md`; pass through to `/review` unchanged.
- `+show` — read and present the comments, then stop (step 4).

## Instructions

**End the turn only where a step below says stop.** Everywhere else, take the next reversible step that follows from the comments (a hand-off to `/review findings=`, a re-run, a read, an edit in scope) and report it afterward. Never end the turn to ask leave for such a step or only to report progress. Ask only before a step that cannot be undone or that leaves this machine, or when two readings of a comment are both defensible.

1. **Parse modifiers** (`+fast` / `+deep` / `+show`). Strip them from the prompt; hold `+fast`/`+deep` to pass through to `/review` in step 5.

2. **Resolve the repo root.** Run `git rev-parse --show-toplevel`. **If it fails (not inside a git repo)**, tell the user `/cc` must be run from within a git repo (comments are scoped per-repo) and stop. Hold the root for the script calls below.

3. **List in-scope entries from BOTH readers.** Use the bundled scripts for ALL reading — do NOT parse or rewrite `claude-comments.md` or hunk's JSONL by hand:

   ```bash
   bash "${CLAUDE_SKILL_DIR}/claude-comments-consume" list "<repo-root>"
   bash "${CLAUDE_SKILL_DIR}/hunk-comments-consume" list "<repo-root>"
   ```

   Stale entries are counted on stderr — sum for the summary.

   **Tag each entry with its source** (`nvim`/`hunk`) — it routes the resolve. Merge into one queue ordered by `timestamp`.

   - **If the merged list is empty**, tell the user there are no fresh comments for this repo from either reader (mention the stale count if any) and stop. Do not invoke `/review`.

4. **Present the entries and triage each one.** Group by file, show each `path:line` with its comment body and its source, so the user can see what is about to be acted on. **Record every `id` + source now** — step 6's resolve needs the exact list, surviving `/review`'s loop.

   Sort every entry into exactly one bucket. Do this as you present, so the user can correct a misread before any coder is dispatched:

   | Bucket       | Test                                                                | Handled by                         |
   | ------------ | ------------------------------------------------------------------- | ---------------------------------- |
   | **change**   | asks for the code to be different                                   | `/review findings=` (step 5)       |
   | **question** | asks you to explain existing code; a correct answer changes no file | answered in conversation (step 5a) |
   | **skip**     | false positive, intentional, or out of scope                        | nothing; note the reason           |
   | **defer**    | needs `/eng-spec`, or blocked on the user                           | nothing; stays queued              |

   When a comment does both ("why is this a dict — should be a list"), treat it as **change** and answer the question in the same reply. When it is genuinely ambiguous, ask — do not guess, and do not silently upgrade a question into a refactor.

   - **If `+show` was passed**, stop here. Do not answer, do not hand off to `/review`, do not resolve.

5. **Hand off the `change` entries to `/review findings=`.** Skip when the bucket is empty — an all-questions queue never invokes `/review`. Invoke the `/review` skill via the Skill tool (`skill: "review"`) with `args` containing:
   - `findings=` followed by the `change` entries — each with `path`, `line`, `body`, and its `id`. Never pass a `question` entry to `/review`; a coder handed a question will answer it with a diff.
   - Note these are **user-authored review comments** (explicit requests, not suggestions). Never pass source to `/review` or let it rank work.
   - Any `+fast` / `+deep` modifier parsed in step 1.

   Let `/review` run its full pipeline.

5a. **Answer the `question` entries in conversation.** Answer at the depth asked. An answer that sends the user to the docs has not handled the comment. This is the whole handling for those entries; nothing is dispatched and no file changes.


6. **Resolve handled entries.** Fire when **every entry is terminal** (`change` fixed, `question` answered, `skip` triaged) — even if `/review` still runs, even if it never ran. Never wait on a `/review` handoff.

   Using the ids and sources recorded in step 4, call each script with ONLY its own source's ids:

   ```bash
   bash "${CLAUDE_SKILL_DIR}/claude-comments-consume" resolve "<repo-root>" <nvim-id>...
   bash "${CLAUDE_SKILL_DIR}/hunk-comments-consume" resolve "<repo-root>" <hunk-id>...
   ```

   Skip a call entirely when that source has no ids. Pass the `id` of every entry that was **fixed**, **answered**, or **skipped after triage** (note skip reasons in the summary). Do **NOT** pass ids of **deferred** entries — they stay in the queue for next time.
7. **Log escapes.** Every comment that resulted in a real fix is ground truth: the human caught something the automated gates blessed. For each entry **fixed** (not answered, not skipped-as-FP, not deferred), log one line. A run with no `change` entries logs nothing here.

   ```bash
   ~/.claude/scripts/telemetry/log-escape stage_found=cc gate_missed=review class=<bug|smell|duplication|plan-drift|test-gap|docs|other> level=<must-fix|should-fix|nit> [rule_id=<pack>:<rule>] lane=<eng-spec|code|other> guard=<...> miss_reason=<...> desc="<comment gist>" file=<path>
   ```

   `class`: a comment that says a comment, doc or description is false or stale about the code is `docs`, never `smell` or `other`. `guard` is the ratchet rung and `miss_reason` the label; before you pick either, read `~/.claude/skills/_shared/escape-ratchet.md` (batch `guard` by `class` across the resolved comments); surface the proposed guard in step 8's summary and apply it on approval.

   `stage_found=cc` for BOTH sources — same stage, different reader. Classify `class` from the comment body, and when unsure, `other`. `lane` from planning artifacts (eng-spec doc → `eng-spec`, else `code`); ask only when genuinely ambiguous. Do NOT log comments that were new requirements or changed direction — a gate can't miss information it never had.

8. **Summarize** for the user: which comments were fixed, which were answered, which were skipped (with reasons), which were deferred and why, and the stale-dropped count (if any). State that the resolve happened.
