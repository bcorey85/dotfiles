#!/usr/bin/env python3
"""Deterministic driver for eng-spec Phase 2 (goal-blind research).

Replaces the `goal-blind-researcher` LLM wrapper (which busy-waited 186-261 Glob calls per dispatch)
with a synchronous 4-step CLI:
  1. `spec-questions` (ticket path + task dir) -> writes `01-questions.md`
  2. `spec-leak-check` (`01-questions.md` path ONLY) -> returns PASS or FLAGGED
  3. Bounded repair loop (max 2 cycles; final word-for-word rewrite pass if still flagged; stops on
     any flagged item with no rewrite)
  4. `spec-research` (`01-questions.md` path + `exclude:` glob ONLY) -> writes `02-research.md`

Prints the `## Goal-blind research` path/process summary on stdout. Never reads the ticket itself
and never passes ticket text or paths to `spec-leak-check` or `spec-research`.
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

MAX_REPAIR_CYCLES = 2
DEFAULT_TIMEOUT_SECONDS = 900
QUESTION_LINE = re.compile(r"^\s*\d+\.\s+\S")
PASS_LINE = re.compile(r"^\s*PASS\b", re.I | re.M)
FLAGGED_HEADER = re.compile(r"^\s*FLAGGED\b", re.I | re.M)
FLAG_FIELD = re.compile(r"^\s*(Q\d+|Map[^\s:]*)\s+(original|rewrite|leakage)\s*:\s*(.*)$", re.I)


class ResearchError(Exception):
    """A step failed, produced an unparseable verdict, or left its artifact missing."""


def exclude_glob(task_dir, source_ticket=None):
    """Build the `exclude:` glob covering `task_dir` and any non-root folder holding `source_ticket`."""
    norm_task = task_dir.strip().rstrip("/")
    folders = [norm_task]
    if source_ticket:
        parent = pathlib.PurePosixPath(source_ticket.strip().lstrip("./")).parent.as_posix()
        if parent and parent != "." and parent != norm_task:
            folders.append(parent)
    return "exclude: !{" + ",".join(f"{folder}/**" for folder in folders) + "}"


def count_questions(questions_path):
    """Count numbered question lines (`N. ...`) in `01-questions.md`."""
    text = pathlib.Path(questions_path).read_text(encoding="utf-8")
    return sum(1 for line in text.splitlines() if QUESTION_LINE.match(line))


def parse_leak_check(reply):
    """Parse `spec-leak-check` output into `("pass", [])` or `("flagged", [item, ...])`.

    Each flagged item is `{"id": str, "original": str, "rewrite": str, "leakage": str}`.
    Raises ResearchError if the reply matches neither `PASS` nor `FLAGGED`.
    """
    text = (reply or "").strip()
    if PASS_LINE.search(text) and not FLAGGED_HEADER.search(text):
        return "pass", []
    if not FLAGGED_HEADER.search(text):
        raise ResearchError(f"spec-leak-check returned neither PASS nor FLAGGED: {text[:200]!r}")

    items_by_id = {}
    order = []
    for raw_line in text.splitlines():
        match = FLAG_FIELD.match(raw_line)
        if not match:
            continue
        item_id, field, value = match.group(1), match.group(2).lower(), match.group(3).strip()
        if item_id not in items_by_id:
            items_by_id[item_id] = {"id": item_id, "original": "", "rewrite": "", "leakage": ""}
            order.append(item_id)
        items_by_id[item_id][field] = value

    items = [items_by_id[item_id] for item_id in order]
    if not items:
        raise ResearchError("spec-leak-check returned FLAGGED with no parseable Q<n> entries")
    return "flagged", items


def run_agent(agent, prompt, repo, timeout_s=DEFAULT_TIMEOUT_SECONDS, claude_bin=None):
    """Invoke `claude -p --output-format json --permission-mode auto --agent <agent>` with prompt on stdin."""
    binary = claude_bin or os.environ.get("GOAL_BLIND_CLAUDE_BIN") or "claude"
    cmd = [binary, "-p", "--output-format", "json", "--permission-mode", "auto", "--agent", agent]
    try:
        proc = subprocess.run(
            cmd,
            input=prompt,
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except (OSError, subprocess.SubprocessError) as err:
        raise ResearchError(f"{agent} failed to run: {err}") from None

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        raise ResearchError(f"{agent} exited {proc.returncode}: {detail}")

    raw = proc.stdout.strip()
    try:
        data = json.loads(raw)
    except ValueError:
        return raw
    if isinstance(data, dict):
        subtype = data.get("subtype", "success")
        if data.get("is_error") or subtype != "success":
            raise ResearchError(f"{agent} reported {subtype}: {str(data.get('result', ''))[:300]}")
        return str(data.get("result") or "")
    return raw


def _format_summary(questions_rel, question_count, repair_cycles, leak_status, research_rel, repaired_notes):
    lines = [
        "## Goal-blind research",
        "",
        f"**Questions**: {questions_rel} — {question_count} questions, {repair_cycles} repair cycles",
        f"**Leak check**: {leak_status}",
        f"**Research**: {research_rel}",
    ]
    if repaired_notes:
        lines.append("")
        lines.extend(repaired_notes)
    return "\n".join(lines)


def _repair_loop(ticket_path, questions_rel, repo, runner):
    """Run leak-check and up to MAX_REPAIR_CYCLES repairs. Returns (cycles, status, notes, unresolved)."""
    repaired_notes = []
    cycles = 0

    while True:
        leak_reply = runner("spec-leak-check", f"Questions file: {questions_rel}\n", repo)
        verdict, items = parse_leak_check(leak_reply)
        if verdict == "pass":
            return cycles, "clean", repaired_notes, False

        missing_rewrite = [item["id"] for item in items if not item["rewrite"]]
        if missing_rewrite:
            ids = ", ".join(missing_rewrite)
            return cycles, f"UNRESOLVED (missing rewrite) — {ids}", repaired_notes, True

        for item in items:
            note = f"- {item['id']}: {item['leakage'] or 'intent leak repaired'}"
            if note not in repaired_notes:
                repaired_notes.append(note)

        if cycles >= MAX_REPAIR_CYCLES:
            ids = ", ".join(item["id"] for item in items)
            rewrite_prompt = (
                f"Questions file: {questions_rel}\n"
                "Apply the leak-check rewrites below word for word to each flagged question "
                "(replace each flagged question's whole line with the Edit tool, then run questions_check.py).\n\n"
                f"{leak_reply.strip()}\n"
            )
            runner("spec-questions", rewrite_prompt, repo)
            return cycles, f"rewrites applied after {MAX_REPAIR_CYCLES} cycles — {ids}", repaired_notes, False

        cycles += 1
        repair_prompt = (
            f"Ticket path: {ticket_path}\n"
            f"Questions file: {questions_rel}\n"
            "Repair only the flagged questions below (do not regenerate the file), then run questions_check.py.\n\n"
            f"{leak_reply.strip()}\n"
        )
        runner("spec-questions", repair_prompt, repo)


def run_research_chain(ticket, task_dir, *, repo=".", source_ticket=None, timeout_s=DEFAULT_TIMEOUT_SECONDS,
                       claude_bin=None, runner=None):
    """Execute the 4-step goal-blind research chain and return (exit_code, summary_text)."""
    repo_path = pathlib.Path(repo).resolve()
    task_rel = task_dir.strip().rstrip("/")
    questions_rel = f"{task_rel}/01-questions.md"
    research_rel = f"{task_rel}/02-research.md"
    questions_abs = repo_path / questions_rel
    research_abs = repo_path / research_rel

    invoke = runner or (lambda agent, prompt, cwd: run_agent(agent, prompt, cwd, timeout_s, claude_bin))

    # Step 1: spec-questions
    q_prompt = f"Ticket path: {ticket}\nTask directory: {task_rel}/\n"
    invoke("spec-questions", q_prompt, str(repo_path))
    if not questions_abs.is_file():
        raise ResearchError(f"spec-questions finished without writing {questions_rel}")

    # Steps 2 & 3: spec-leak-check + bounded repair loop
    cycles, leak_status, repaired_notes, unresolved = _repair_loop(ticket, questions_rel, str(repo_path), invoke)
    q_count = count_questions(questions_abs)
    if unresolved:
        summary = _format_summary(questions_rel, q_count, cycles, leak_status, "not run (leak unresolved)",
                                  repaired_notes)
        return 1, summary

    # Step 4: spec-research (questions path + exclude glob ONLY — zero ticket context)
    excl = exclude_glob(task_rel, source_ticket)
    r_prompt = f"Questions file: {questions_rel}\n{excl}\n"
    invoke("spec-research", r_prompt, str(repo_path))
    if not research_abs.is_file():
        raise ResearchError(f"spec-research finished without writing {research_rel}")

    summary = _format_summary(questions_rel, q_count, cycles, leak_status, research_rel, repaired_notes)
    return 0, summary


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run eng-spec Phase 2 goal-blind research chain.")
    parser.add_argument("--ticket", required=True, help="Path to 00-ticket.md (forwarded to spec-questions only).")
    parser.add_argument("--task-dir", required=True, help="Task directory under docs/plans/<slug>.")
    parser.add_argument("--source-ticket", help="Optional repo-relative source ticket path to exclude from searches.")
    parser.add_argument("--repo", default=".", help="Repository root directory (default: cwd).")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS, help="Per-agent timeout in seconds.")
    parser.add_argument("--claude-bin", help="Override claude binary path (or set GOAL_BLIND_CLAUDE_BIN).")
    return parser.parse_args(argv)


def main(argv=None):
    args = _parse_args(argv)
    try:
        rc, summary = run_research_chain(
            args.ticket,
            args.task_dir,
            repo=args.repo,
            source_ticket=args.source_ticket,
            timeout_s=args.timeout,
            claude_bin=args.claude_bin,
        )
    except ResearchError as err:
        print(f"goal-blind-research: {err}", file=sys.stderr)
        return 1
    print(summary)
    return rc


if __name__ == "__main__":
    sys.exit(main())
