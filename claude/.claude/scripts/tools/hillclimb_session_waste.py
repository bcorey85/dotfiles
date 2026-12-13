#!/usr/bin/env python3
"""hillclimb_session_waste.py: total recurring toolkit context waste across sessions on this machine.

  hillclimb_session_waste.py [--days N] [--top K] [--projects-dir DIR] [--include-bench] [--json]

Reads transcripts under the machine's Claude projects folder modified within the last N days (default 7) and totals
per toolkit source: startup tokens (instructions, nested memory, skill listing, agent listing), hook text, skill and
agent loads, repeated identical tool calls, and refused calls. Each source is counted once per assistant request it is
in context, with fresh tokens apart from cache-read tokens, by model and session count. Bench project folders
(`-dev-evals-`) are skipped unless `--include-bench` is passed. Exit codes: 0 done, 1 stop, 2 bad arguments."""

import argparse
import collections
import datetime
import json
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import code_context
import reader_compaction
import script_utils
import session_registry
import steering_files
import transcript_lines

SCRIPT = "hillclimb_session_waste.py"
DEFAULT_DAYS = 7
DEFAULT_TOP = 20
BENCH_FOLDER_MARKER = "-dev-evals-"
GATE_NAME_RE = re.compile(r"\b([a-z0-9]+(?:[-_][a-z0-9]+)*[-_]gate)\b", re.IGNORECASE)
HOOK_ATTACHMENTS = ("hook_additional_context", "hook_system_message", "hook_blocking_error", "hook_success")


class SourceEntry(NamedTuple):
    """One context entry active in a transcript segment until compaction."""

    source: str
    tokens: int
    cached: bool = False


class ToolCallMeta(NamedTuple):
    """Metadata of an assistant tool_use block until its tool_result arrives."""

    name: str
    input_chars: int
    is_repeat: bool
    load_source: str | None


def tokens_of(text):
    """Estimated token count from character length (ceil(chars / 4)), 0 for empty."""
    if not text:
        return 0
    return (len(text) + 3) // 4


def rendered_text(row):
    """Combined rendered text attached to a transcript attachment row."""
    parts = []
    for key in ("rendered", "renderedInHumanTurn"):
        items = row.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("content"), str):
                parts.append(item["content"])
            elif isinstance(item, str):
                parts.append(item)
    return "\n".join(parts)


def instruction_label(raw_path):
    """Safe source label for an instructions or nested_memory file: toolkit relative path or project-claude-md."""
    if not isinstance(raw_path, str) or not raw_path:
        return "unknown"
    mapped = steering_files.map_name(raw_path)
    if mapped is not None:
        home = pathlib.Path.home().resolve()
        try:
            return mapped.relative_to(home).as_posix()
        except ValueError:
            return mapped.name
    return "project-claude-md"


def attachment_sources(row):
    """[(source_key, tokens)] introduced into context by one attachment row."""
    attachment = row.get("attachment")
    if not isinstance(attachment, dict):
        return []
    kind = attachment.get("type")
    if kind == "instructions":
        return _instructions_sources(attachment, row)
    if kind == "nested_memory":
        text = rendered_text(row) or json.dumps(attachment.get("content", ""), ensure_ascii=False)
        return [(f"startup:nested_memory:{instruction_label(attachment.get('path'))}", tokens_of(text))]
    if kind == "skill_listing":
        text = rendered_text(row) or str(attachment.get("content") or "")
        return [("startup:skill_listing", tokens_of(text))]
    if kind == "agent_listing_delta" and attachment.get("isInitial"):
        lines = attachment.get("addedLines")
        fallback = "\n".join(lines) if isinstance(lines, list) else ""
        return [("startup:agent_listing", tokens_of(rendered_text(row) or fallback))]
    if kind == "invoked_skills":
        return _invoked_skill_sources(attachment)
    if kind in HOOK_ATTACHMENTS:
        return _hook_sources(kind, attachment, row)
    return []


def _instructions_sources(attachment, row):
    files = attachment.get("files")
    if not isinstance(files, list) or not files:
        tok = tokens_of(rendered_text(row))
        return [("startup:instructions", tok)] if tok else []
    found = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        content = entry.get("content") if isinstance(entry.get("content"), str) else ""
        tok = tokens_of(content)
        if tok:
            found.append((f"startup:instructions:{instruction_label(entry.get('path'))}", tok))
    if not found:
        tok = tokens_of(rendered_text(row))
        if tok:
            found.append(("startup:instructions", tok))
    return found


def _invoked_skill_sources(attachment):
    skills = attachment.get("skills")
    if not isinstance(skills, list):
        return []
    found = []
    for skill in skills:
        if not isinstance(skill, dict):
            continue
        name = skill.get("name") or "unknown"
        content = skill.get("content") if isinstance(skill.get("content"), str) else ""
        tok = tokens_of(content)
        if tok:
            found.append((f"skill:{name}", tok))
    return found


def _hook_sources(kind, attachment, row):
    text = rendered_text(row)
    if not text:
        content = attachment.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "\n".join(str(item) for item in content if item)
    tok = tokens_of(text)
    if not tok:
        return []
    name = attachment.get("hookName") or attachment.get("hookEvent") or kind
    return [(f"hook:{name}", tok)]


def tool_result_text(block):
    """Plain text size of a tool_result block."""
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    return ""


def refused_label(tool_name, text):
    """Label for a refused tool call: the toolkit gate name if present, else the tool name."""
    match = GATE_NAME_RE.search(text)
    if match:
        return f"refused:{match.group(1).lower()}"
    return f"refused:{tool_name}"


def load_source_of_tool(name, tool_input):
    """`skill:<name>` or `agent:<type>` for Skill/Agent tool calls; None for other tools."""
    if name == "Skill":
        skill = tool_input.get("skill") if isinstance(tool_input, dict) else None
        return f"skill:{skill or 'unknown'}"
    if name == "Agent":
        agent = tool_input.get("subagent_type") if isinstance(tool_input, dict) else None
        return f"agent:{agent or 'general-purpose'}"
    return None


def session_id_of_file(path):
    """Session id owning transcript `path` (parent folder for subagents, stem for top-level)."""
    if path.parent.name == "subagents":
        return path.parent.parent.name
    return path.stem


class TranscriptScanner:
    """Scans one transcript file into per-source, per-model fresh and cache-read token totals."""

    def __init__(self, totals, sessions_by_source):
        self.totals = totals
        self.sessions_by_source = sessions_by_source
        self.active = []
        self.seen_calls = set()
        self.pending_tools = {}
        self.seen_messages = set()

    def reset_segment(self):
        self.active = []
        self.seen_calls = set()
        self.pending_tools = {}

    def add_source(self, source, tokens):
        if tokens > 0:
            self.active.append(SourceEntry(source, tokens, False))

    def charge_request(self, model, session_id):
        updated = []
        for entry in self.active:
            bucket = self.totals[entry.source][model]
            if entry.cached:
                bucket["cache_read"] += entry.tokens
                updated.append(entry)
            else:
                bucket["fresh"] += entry.tokens
                updated.append(SourceEntry(entry.source, entry.tokens, True))
            self.sessions_by_source[entry.source].add(session_id)
        self.active = updated

    def handle_assistant(self, row, session_id):
        message = row.get("message")
        if not isinstance(message, dict):
            return
        model = message.get("model")
        msg_id = message.get("id")
        if model == code_context.SYNTHETIC_MODEL or not isinstance(model, str):
            return
        if isinstance(msg_id, str) and msg_id not in self.seen_messages:
            self.seen_messages.add(msg_id)
            self.charge_request(model, session_id)
        for block in script_utils.record_blocks(row, "tool_use"):
            self._record_tool_use(block)

    def _record_tool_use(self, block):
        tool_id = block.get("id")
        name = block.get("name")
        if not isinstance(tool_id, str) or not isinstance(name, str) or tool_id in self.pending_tools:
            return
        tool_input = block.get("input")
        canonical = json.dumps(tool_input, sort_keys=True, ensure_ascii=False)
        sig = (name, canonical)
        is_repeat = sig in self.seen_calls
        self.seen_calls.add(sig)
        load_source = load_source_of_tool(name, tool_input)
        self.pending_tools[tool_id] = ToolCallMeta(name, len(canonical), is_repeat, load_source)

    def handle_user(self, row):
        for block in script_utils.record_blocks(row, "tool_result"):
            tool_id = block.get("tool_use_id")
            meta = self.pending_tools.pop(tool_id, None) if isinstance(tool_id, str) else None
            text = tool_result_text(block)
            total_chars = len(text) + (meta.input_chars if meta else 0)
            tok = (total_chars + 3) // 4 if total_chars else 0
            if block.get("is_error") is True:
                self.add_source(refused_label(meta.name if meta else "unknown", text), tok)
            if meta is not None and meta.is_repeat:
                self.add_source(f"repeat:{meta.name}", tok)
            if meta is not None and meta.load_source is not None:
                self.add_source(meta.load_source, tok)

    def scan_file(self, path):
        session_id = session_id_of_file(path)
        try:
            raw = path.read_bytes()
        except OSError:
            return False
        for line in raw.split(b"\n"):
            if not line.strip():
                continue
            row = transcript_lines.parse_object(line)
            if row is None:
                continue
            if reader_compaction.is_compaction_row(row):
                self.reset_segment()
                continue
            kind = row.get("type")
            if kind == "attachment":
                for source, tok in attachment_sources(row):
                    self.add_source(source, tok)
            elif kind == "assistant":
                self.handle_assistant(row, session_id)
            elif kind == "user":
                self.handle_user(row)
        return True


def collect_transcripts(projects_dir, cutoff_epoch, include_bench):
    """All `.jsonl` transcripts under `projects_dir` modified at or after `cutoff_epoch`."""
    if not projects_dir.is_dir():
        return []
    found = []
    for path in sorted(projects_dir.rglob("*.jsonl")):
        if not include_bench and BENCH_FOLDER_MARKER in path.as_posix():
            continue
        try:
            if path.stat().st_mtime < cutoff_epoch:
                continue
        except OSError:
            continue
        found.append(path)
    return found


def scan_projects(projects_dir, days, include_bench=False, now=None):
    """Scan transcripts in the last `days` days and return ranked summary rows and file/session counts."""
    now_epoch = now if now is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
    cutoff = now_epoch - days * 86400
    files = collect_transcripts(projects_dir, cutoff, include_bench)
    totals = collections.defaultdict(lambda: collections.defaultdict(lambda: {"fresh": 0, "cache_read": 0}))
    sessions_by_source = collections.defaultdict(set)
    scanned_sessions = set()
    scanned_files = 0
    for path in files:
        scanner = TranscriptScanner(totals, sessions_by_source)
        if scanner.scan_file(path):
            scanned_files += 1
            scanned_sessions.add(session_id_of_file(path))
    rows = []
    for source, per_model in totals.items():
        models = {model: dict(counts) for model, counts in sorted(per_model.items())}
        total_tok = sum(counts["fresh"] + counts["cache_read"] for counts in models.values())
        rows.append(
            {
                "source": source,
                "sessions": len(sessions_by_source[source]),
                "tokens": total_tok,
                "models": models,
            }
        )
    rows.sort(key=lambda item: (-item["tokens"], item["source"]))
    return {"days": days, "files": scanned_files, "sessions": len(scanned_sessions), "sources": rows}


def format_waste_models(models):
    parts = []
    ordered = sorted(models.items(), key=lambda pair: (-(pair[1]["fresh"] + pair[1]["cache_read"]), pair[0]))
    for model, counts in ordered:
        parts.append(f"{model} {counts['fresh']:,} fresh / {counts['cache_read']:,} cache read")
    return " · ".join(parts)


def format_report(summary, top):
    lines = [f"session waste ({summary['days']}d · {summary['sessions']} sessions · {summary['files']} transcripts)"]
    shown = summary["sources"][:top] if top > 0 else summary["sources"]
    if not shown:
        lines.append("none")
        return "\n".join(lines)
    for rank, item in enumerate(shown, 1):
        lines.append(
            f"{rank}. {item['source']} · {item['sessions']} sessions · {item['tokens']:,} tokens"
            f" · {format_waste_models(item['models'])}"
        )
    return "\n".join(lines)


def waste_parser():
    parser = argparse.ArgumentParser(prog=SCRIPT, description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=float, default=DEFAULT_DAYS, help="window in days (default 7)")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP, help="max sources to print (0 = all, default 20)")
    parser.add_argument("--projects-dir", type=pathlib.Path, help="override Claude projects directory")
    parser.add_argument("--include-bench", action="store_true", help="include -dev-evals- bench project folders")
    parser.add_argument("--json", action="store_true", help="print JSON output")
    return parser


def main(argv=None):
    parser = waste_parser()
    args = parser.parse_args(argv)
    if args.days <= 0:
        parser.error("--days must be > 0")
    projects_dir = args.projects_dir or session_registry.projects_dir()
    summary = scan_projects(projects_dir, args.days, include_bench=args.include_bench)
    if args.json:
        if args.top > 0:
            summary = {**summary, "sources": summary["sources"][: args.top]}
        print(json.dumps(summary, indent=2))
    else:
        print(format_report(summary, args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
