#!/usr/bin/env python3
"""Thin dual-harness shell over scripts/review_core.py for Claude Code and Antigravity (agy).

Both harnesses share the same headless interface:
  <claude|agy> -p <prompt> --output-format json [--json-schema <schema>] [--model <model>] [--effort <effort>]

This shell holds zero loop state of its own; review_core.py owns all state transitions, guards, and round caps.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "review_core.py")
DEFAULT_AGENTS_DIR = os.path.expanduser("~/.claude/agents")

HARNESS_BIN = {
    "claude": "claude",
    "agy": "agy",
}

HARNESS_PROTECTED_FILES = {
    "claude": ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "settings.json"),
    "agy": ("AGENTS.md", "GEMINI.md"),
}

# Match the live toolkit's per-role model split (code/smell reviewers on opus, test-reviewer/coder on sonnet).
DEFAULT_ROLE_MODELS = {
    "code-reviewer": "opus",
    "smell-reviewer": "opus",
    "test-reviewer": "sonnet",
    "coder": "sonnet",
}


HARNESS_REVIEW_FLAGS = {
    "agy": ("--mode", "plan"),
}

RULINGS_SCHEMA = {
    "type": "object",
    "required": ["rulings"],
    "additionalProperties": False,
    "properties": {
        "rulings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "decision", "reason"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "decision": {"type": "string", "enum": ["accept", "reject"]},
                    "reason": {"type": "string", "minLength": 1},
                },
            },
        }
    },
}


def load_role_tools(agents_dir, role):
    if not agents_dir:
        return None
    path = os.path.join(agents_dir, f"{role}.md")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("tools:"):
            names = [part.strip() for part in line.split(":", 1)[1].split(",") if part.strip()]
            return ",".join(names) if names else None
    return None


def run_core(*args):
    proc = subprocess.run([sys.executable, CORE, *args], capture_output=True, text=True)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"review_core.py {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.returncode, json.loads(proc.stdout)


def invoke_harness(
    harness,
    repo,
    prompt,
    schema_json=None,
    model=None,
    effort=None,
    tools=None,
    skip_permissions=False,
    read_only=False,
):
    binary = HARNESS_BIN[harness]
    cmd = [binary, "-p", prompt, "--output-format", "json"]
    if schema_json:
        cmd += ["--json-schema", schema_json]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    if harness == "claude" and tools:
        cmd += ["--tools", tools]
    if read_only:
        cmd += list(HARNESS_REVIEW_FLAGS.get(harness, ()))
    if skip_permissions:
        cmd += ["--dangerously-skip-permissions"]
    proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{binary} failed (rc={proc.returncode}): {proc.stderr.strip()}")
    raw = json.loads(proc.stdout)
    if isinstance(raw, dict) and isinstance(raw.get("structured_output"), dict):
        return raw["structured_output"]
    if isinstance(raw, dict) and isinstance(raw.get("result"), str):
        try:
            return json.loads(raw["result"])
        except json.JSONDecodeError:
            return {"text": raw["result"]}
    return raw


def strip_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "\n".join(lines[idx + 1 :]).lstrip("\n")
    return text


def strip_output_format(text):
    kept = []
    skipping = False
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            if not skipping:
                kept.append(line)
            continue
        if not in_fence and line.startswith("## "):
            heading = line[3:].strip().lower()
            skipping = heading.startswith(("output format", "report format", "hand-back", "handoff"))
        if not skipping:
            kept.append(line)
    return "\n".join(kept).strip()


def load_role_instructions(agents_dir, role):
    if not agents_dir:
        return ""
    path = os.path.join(agents_dir, f"{role}.md")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        raw = handle.read()
    return strip_output_format(strip_frontmatter(raw))


def base_role(role):
    return role.split("@", 1)[0]


def load_reviewer_instructions(agents_dir, role):
    """The whole role file but its frontmatter: its Output Format section holds the defect bar."""
    if not agents_dir:
        return ""
    path = os.path.join(agents_dir, f"{role}.md")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        return strip_frontmatter(handle.read())


def review_prompt(role, files, base_commit, notes=None, agents_dir=None, lens=None):
    file_list = ", ".join(files)
    note_line = f"\nCaller notes: {notes}\n" if notes else ""
    lens_line = f"\n{lens}\n" if lens else ""
    agent = base_role(role)
    instructions = load_reviewer_instructions(agents_dir, agent)
    prefix = f"{instructions}\n\n---\n\n" if instructions else f"You are {agent}. "
    return (
        f"{prefix}Inspect git diff {base_commit} and read any untracked new files in: {file_list}."
        f"{note_line}{lens_line}"
        "\nYou are read-only: do NOT edit any files and do NOT spawn subagents."
        "\nReturn ONLY JSON matching the enforced schema (ignore any prose report format). "
        "Severity mapping: 'fix' for verified defects with a clear correction, 'ask' when a premise is unconfirmed "
        "or multiple corrections are defensible, 'advisory' for minor nits. "
        "Return an empty findings list if there are no issues."
    )


def fix_prompt(fixes, notes=None, agents_dir=None):
    bullets = "\n".join(f"- [{f['id']}] {f['file']}:{f['line']} {f['title']}: {f['detail']}" for f in fixes)
    note_line = f"\nCaller notes: {notes}\n" if notes else ""
    instructions = load_role_instructions(agents_dir, "coder")
    prefix = f"{instructions}\n\n---\n\n" if instructions else ""
    return f"{prefix}Fix these verified review findings with minimal, clean edits:{note_line}\n{bullets}\n"


def model_for_role(role, opts):
    if opts.get("model"):
        return opts["model"]
    if role == "coder" and opts.get("fix_model"):
        return opts["fix_model"]
    if role != "coder" and opts.get("review_model"):
        return opts["review_model"]
    return DEFAULT_ROLE_MODELS.get(role)


def run_review_step(harness, repo, action, schema_json, opts, tmpdir, state_path):
    combined = []
    for role in action["reviewers"]:
        prompt = review_prompt(
            role,
            action["files"],
            action["base_commit"],
            notes=action.get("notes"),
            agents_dir=opts.get("agents_dir"),
            lens=action.get("lenses", {}).get(role),
        )
        agent = base_role(role)
        reply = invoke_harness(
            harness,
            repo,
            prompt,
            schema_json=schema_json,
            model=model_for_role(agent, opts),
            effort=opts["effort"],
            tools=load_role_tools(opts.get("agents_dir"), agent),
            skip_permissions=opts["skip_permissions"],
            read_only=True,
        )
        for item in reply.get("findings", []):
            item.setdefault("reviewer", role)
            combined.append(item)
    findings_file = os.path.join(tmpdir, f"round-{action['round']}.json")
    with open(findings_file, "w", encoding="utf-8") as handle:
        json.dump({"findings": combined}, handle)
    _, rec = run_core("record", "--state", state_path, "--in", findings_file)
    return rec["next"]


def rule_asks_prompt(asks, notes=None):
    bullets = "\n".join(f"- [{a['id']}] {a['file']}:{a['line']} {a['title']}: {a['detail']}" for a in asks)
    note_line = f"\nCaller notes: {notes}\n" if notes else ""
    return (
        "Nobody is at the keyboard: decide each review ask on its own merits from the codebase and diff."
        f"{note_line}\nYou are read-only: do NOT edit files and do NOT spawn subagents.\n"
        "Return ONLY JSON matching the schema with decision 'accept' (fix it) or 'reject' (leave as is) "
        f"and a short reason for each id:\n{bullets}\n"
    )


def run_rule_asks_step(harness, repo, action, opts, state_path):
    schema_json = json.dumps(RULINGS_SCHEMA, separators=(",", ":"))
    reply = invoke_harness(
        harness,
        repo,
        rule_asks_prompt(action["asks"], notes=action.get("notes")),
        schema_json=schema_json,
        model=model_for_role("coder", opts),
        effort=opts["effort"],
        tools="Read,Glob,Grep",
        skip_permissions=opts["skip_permissions"],
        read_only=True,
    )
    by_id = {r["id"]: r for r in reply.get("rulings", []) if isinstance(r, dict) and "id" in r}
    last_next = action
    for ask in action["asks"]:
        ruling = by_id.get(ask["id"])
        decision = ruling["decision"] if ruling and ruling.get("decision") in ("accept", "reject") else "reject"
        reason = ruling["reason"] if ruling and ruling.get("reason") else "no ruling returned"
        _, res = run_core(
            "rule", "--state", state_path, "--id", ask["id"], "--decision", decision, "--reason", reason
        )
        last_next = res["next"]
    return last_next


def run_loop(
    harness,
    repo,
    base_ref,
    state_path,
    check_cmd=None,
    notes=None,
    max_rounds=2,
    model=None,
    review_model=None,
    fix_model=None,
    effort=None,
    agents_dir=DEFAULT_AGENTS_DIR,
    skip_permissions=False,
    rule_asks=False,
    resume=False,
):
    if resume and os.path.isfile(state_path):
        _, step = run_core("status", "--state", state_path)
    else:
        start_args = [
            "start",
            "--repo",
            repo,
            "--base",
            base_ref,
            "--state",
            state_path,
            "--max-rounds",
            str(max_rounds),
        ]
        if check_cmd:
            start_args += ["--check", check_cmd]
        if notes:
            start_args += ["--notes", notes]
        protected = HARNESS_PROTECTED_FILES.get(harness, ())
        if protected:
            start_args += ["--protected-files", *protected]
        _, step = run_core(*start_args)
    action = step["next"]
    opts = {
        "model": model,
        "review_model": review_model,
        "fix_model": fix_model,
        "effort": effort,
        "agents_dir": agents_dir,
        "skip_permissions": skip_permissions,
    }
    coder_opts = {
        "model": model_for_role("coder", opts),
        "effort": effort,
        "tools": load_role_tools(agents_dir, "coder"),
        "skip_permissions": skip_permissions,
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        _, schema_obj = run_core("schema")
        schema_json = json.dumps(schema_obj, separators=(",", ":"))

        while action["action"] != "done":
            kind = action["action"]
            if kind == "review":
                action = run_review_step(harness, repo, action, schema_json, opts, tmpdir, state_path)
            elif kind == "ask":
                if not rule_asks:
                    return action
                action = run_rule_asks_step(harness, repo, action, opts, state_path)
            elif kind == "fix":
                prompt = fix_prompt(action["fixes"], notes=action.get("notes"), agents_dir=agents_dir)
                invoke_harness(harness, repo, prompt, **coder_opts)
                _, ver = run_core("verify", "--state", state_path)
                action = ver["next"]
            elif kind == "fix_checks":
                err = action["check"]["tail"]
                invoke_harness(harness, repo, f"Fix the failing check command output:\n{err}\n", **coder_opts)
                _, ver = run_core("verify", "--state", state_path)
                action = ver["next"]
            else:
                raise RuntimeError(f"unexpected action: {kind}")

    return action


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--harness", required=True, choices=sorted(HARNESS_BIN))
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--state", required=True)
    parser.add_argument("--check", default=None)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--model", default=None, help="override model for all roles")
    parser.add_argument("--review-model", default=None, help="override model for reviewer roles")
    parser.add_argument("--fix-model", default=None, help="override model for coder fix passes")
    parser.add_argument("--effort", default=None)
    parser.add_argument(
        "--agents-dir",
        default=DEFAULT_AGENTS_DIR,
        help="directory of <role>.md prompt files (frontmatter stripped; Output Format also stripped for the coder)",
    )
    parser.add_argument("--skip-permissions", action="store_true")
    parser.add_argument(
        "--rule-asks",
        action="store_true",
        help="headless mode: rule each ask on its merits via the session model instead of pausing",
    )
    parser.add_argument("--resume", action="store_true", help="resume an existing state file without restarting")
    args = parser.parse_args(argv)
    result = run_loop(
        args.harness,
        os.path.abspath(args.repo),
        args.base,
        os.path.abspath(args.state),
        check_cmd=args.check,
        notes=args.notes,
        max_rounds=args.max_rounds,
        model=args.model,
        review_model=args.review_model,
        fix_model=args.fix_model,
        effort=args.effort,
        agents_dir=args.agents_dir,
        skip_permissions=args.skip_permissions,
        rule_asks=args.rule_asks,
        resume=args.resume,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
