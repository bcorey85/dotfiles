"""Tests for tools/hillclimb_reads.py: list, next, show, quote, moments, steering and check, over synthetic
transcripts."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from toolkit_paths import TOOLS_DIR

SCRIPT = pathlib.Path(os.environ.get("HILLCLIMB_READS_PATH") or TOOLS_DIR / "hillclimb_reads.py")
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
SESSION = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
LANE_ONE = "33333333-3333-4333-8333-333333333333"
LANE_TWO = "44444444-4444-4444-8444-444444444444"
BENCH = "55555555-5555-4555-8555-555555555555"
LONG_LINE = "the quick brown fox jumps over the lazy dog, again and again"
CHANGED_LINE = "a different line of text, long enough to be quoted whole"
SUB_LINE = "the subagent said this long enough line to quote"
EARLY = "2026-01-01T09:00:00.000Z"
PERSISTED = ("<persisted-output>\nOutput too large. Full output saved to: "
             "/home/u/.claude/projects/-proj/S/tool-results/{name}\n</persisted-output>")


def load_script_module():
    spec = importlib.util.spec_from_file_location("hillclimb_reads_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stamp_at(second):
    return f"2026-11-29T10:00:{second:02d}.000Z"


def session_id(number):
    digit = str(number)
    return f"{digit * 8}-{digit * 4}-4{digit * 3}-8{digit * 3}-{digit * 12}"


def user_row(text, stamp="2026-11-29T10:00:00.000Z"):
    return {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text}}


def assistant_row(text, stamp="2026-11-29T10:00:01.000Z"):
    return {"type": "assistant", "timestamp": stamp,
            "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def result_row(text, stamp="2026-11-29T10:00:02.000Z"):
    return {"type": "user", "timestamp": stamp, "message": {
        "role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": text}]}}


def call_row(command, stamp=EARLY):
    return {"type": "assistant", "timestamp": stamp, "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": command}}]}}


def lane_row(branch):
    return {"type": "user", "gitBranch": branch, "timestamp": EARLY,
            "message": {"role": "user", "content": f"lane work on {branch}"}}


def append_row(file, row):
    with open(file, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def child_rows(parent, title=None):
    """The rows of a subprocess child of `parent`; a title that starts `child of ` makes it a worker."""
    session = {"id": parent, "type": "claude_code_session", "started": EARLY, "via": "subprocess"}
    rows = [{"type": "derived-from", "sessions": [session]}]
    if title:
        rows.append({"type": "custom-title", "customTitle": title})
    work_row = user_row("child work", stamp_at(0))
    return [*rows, work_row]


class HillclimbReadsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.config = root / "config"
        self.state = root / "state"
        self.project = self.config / "projects" / "-proj"
        self.project.mkdir(parents=True)
        self.env = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.config), "XDG_CACHE_HOME": str(self.state)}
        self.env.pop(SESSION_ENV, None)

    def write(self, name, rows, raw=None, project=None):
        file = (project or self.project) / name
        file.parent.mkdir(parents=True, exist_ok=True)
        text = raw if raw is not None else "".join(json.dumps(row) + "\n" for row in rows)
        file.write_text(text, encoding="utf-8")
        return file

    def run_script(self, *args, stdin="", env=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env or self.env, input=stdin,
                              capture_output=True, text=True, timeout=60, start_new_session=True)

    def start(self, rows=None, *extra):
        self.write(f"{SESSION}.jsonl", rows or [user_row("hello"), assistant_row(LONG_LINE)])
        result = self.run_script("list", SESSION, *extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.split()[1], result

    def run_dir(self, run):
        return self.state / "hillclimb-reads" / run

    def state_rows(self, run):
        text = (self.run_dir(run) / "reads.jsonl").read_text()
        return [json.loads(line) for line in text.splitlines()]

    def project_files(self):
        return {str(file): file.read_bytes() for file in self.config.rglob("*") if file.is_file()}

    def page_total(self, listed):
        found = re.search(r"(\d+) pages group t1", listed.stdout)
        if found is None:
            self.fail(listed.stdout)
        return int(found.group(1))

    def big_rows(self):
        return [user_row(LONG_LINE), result_row("x" * 60000)]

    def read_all_pages(self, run, group, total):
        """Print and quote every page of a big_rows group with `next`; returns the last output."""
        out = self.run_script("next", run, group)
        for page in range(1, total + 1):
            self.assertIn(f"· page {page} of {total}", out.stdout)
            out = self.run_script("next", run, group, "--quote", LONG_LINE if page == 1 else "x" * 40)
            self.assertEqual(out.returncode, 0, out.stderr)
        return out

    def save_done(self, run, *groups, env=None):
        """Save the done row of each group with no moment, so `check` can pass."""
        for group in groups or ("t1",):
            saved = self.run_script("moments", run, group, "--done", env=env)
            self.assertEqual(saved.returncode, 0, saved.stderr)

    # ---- list -----------------------------------------------------------------------------------------------------

    def test_list_names_each_transcript_with_its_line_and_group(self):
        self.write(f"{SESSION}/subagents/agent-a2.jsonl", [user_row("sub2")])
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub"), assistant_row("done")])
        (self.project / SESSION / "subagents" / "agent-a1.meta.json").write_text('{"agentType": "coder"}')
        result = self.start()[1]
        first, last = "2026-11-29T10:00:00\\.000Z", "2026-11-29T10:00:01\\.000Z"
        expected = [
            rf"^\d+\. {SESSION} {SESSION}\.jsonl top-level {first} \.\. {last} 138 chars 1 pages group t1$",
            rf"^\d+\. \S+ agent-a1\.jsonl coder {first} \.\. {last} \d+ chars 1 pages group s1$",
            rf"^\d+\. \S+ agent-a2\.jsonl unknown agent type {first} \.\. {first} \d+ chars 1 pages group s1$",
            r"^transcripts: 3$", r"^group t1: 1 pages, items 1$", r"^group s1: 2 pages, items 2$",
        ]
        for pattern in expected:
            self.assertRegex(result.stdout, re.compile(pattern, re.MULTILINE))
        self.assertLess(result.stdout.index("agent-a1.jsonl"), result.stdout.index("agent-a2.jsonl"),
                        "subagents are listed in path order, not write order")

    def test_list_without_session_stops(self):
        result = self.run_script("list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("CLAUDE_CODE_SESSION_ID", result.stderr)

    def test_list_unknown_session_stops(self):
        result = self.run_script("list", OTHER)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"session {OTHER} has no transcript under", result.stderr)

    def test_current_session_records_until(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        env = {**self.env, SESSION_ENV: SESSION}
        result = self.run_script("list", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        until_line = (r"^--until \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z "
                      r"\(the time of the first list; this run never reads its own readers\)$")
        self.assertRegex(result.stdout, re.compile(until_line, re.MULTILINE))
        saved = json.loads((self.run_dir(result.stdout.split()[1]) / "run.json").read_text())
        self.assertTrue(saved["until_recorded"])
        self.assertIsNotNone(saved["until_epoch"])
        explicit = self.run_script("list", SESSION)
        self.assertNotIn("--until", explicit.stdout)

    def test_list_with_no_id_and_no_lane_reads_this_session_alone(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello", EARLY), call_row("ls")])
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub")])
        self.write(f"{OTHER}.jsonl", [user_row("unrelated")])
        self.write(f"{BENCH}.jsonl", child_rows(SESSION))
        result = self.run_script("list", env={**self.env, SESSION_ENV: SESSION})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, re.compile(r"^transcripts: 2$", re.MULTILINE))
        self.assertIn("agent-a1.jsonl", result.stdout)
        self.assertNotIn(OTHER, result.stdout)
        self.assertNotIn(BENCH, result.stdout)
        checked = self.run_script("check", result.stdout.split()[1])
        self.assertIn("bench children not read: 1,", checked.stdout)

    def test_list_with_no_id_adds_each_lane_session_and_names_a_lane_with_no_session(self):
        calls = [call_row("herdr-worktree fix/one --prompt 'go'"), call_row("herdr-worktree fix/two"),
                 call_row("herdr-worktree fix/gone")]
        self.write(f"{SESSION}.jsonl", [user_row("hello", EARLY), *calls])
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub")])
        self.write(f"{LANE_ONE}.jsonl", [lane_row("fix/one")])
        self.write(f"{LANE_TWO}.jsonl", [lane_row("fix/two")])
        self.write(f"{OTHER}.jsonl", [lane_row("fix/other")])
        self.write(f"{BENCH}.jsonl", child_rows(SESSION))
        result = self.run_script("list", env={**self.env, SESSION_ENV: SESSION})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, re.compile(r"^transcripts: 4$", re.MULTILINE))
        for lane in (LANE_ONE, LANE_TWO):
            self.assertRegex(result.stdout, re.compile(rf"^\d+\. {lane} {lane}\.jsonl top-level ", re.MULTILINE))
        self.assertIn("agent-a1.jsonl", result.stdout)
        self.assertNotIn(OTHER, result.stdout)
        self.assertNotIn(BENCH, result.stdout)
        self.assertRegex(result.stdout, re.compile(r"^note: lane branch fix/gone: no session found$", re.MULTILINE))
        checked = self.run_script("check", result.stdout.split()[1])
        self.assertIn("bench children not read: 1,", checked.stdout)

    def test_list_prints_a_note_naming_a_session_whose_old_copy_the_lane_search_skipped(self):
        old = self.write(f"{SESSION}.jsonl", [call_row("herdr-worktree fix/one")])
        os.utime(old, (1, 1))
        live_project = self.config / "projects" / "-other"
        self.write(f"{SESSION}.jsonl", [assistant_row(LONG_LINE)], project=live_project)
        self.write(f"{LANE_ONE}.jsonl", [lane_row("fix/one")])
        result = self.run_script("list", "--since", "2026-11-29T10:00:00Z", env={**self.env, SESSION_ENV: SESSION})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, re.compile(rf"^note: session {SESSION} has a transcript last written "
                                                   r"before the window that is not read", re.MULTILINE))

    def test_since_leaves_rows_out(self):
        rows = [user_row("early", "2026-11-29T09:00:00.000Z"), assistant_row(LONG_LINE, "2026-11-29T11:00:00.000Z")]
        result = self.start(rows, "--since", "2026-11-29T10:00:00Z")[1]
        self.assertRegex(result.stdout, re.compile(r"^left out: outside window: 1 rows, \d+ bytes$", re.MULTILINE))
        self.assertIn("2026-11-29T11:00:00.000Z .. 2026-11-29T11:00:00.000Z", result.stdout)

    def test_until_leaves_later_rows_out(self):
        rows = [user_row("early", "2026-11-29T09:00:00.000Z"), assistant_row(LONG_LINE, "2026-11-29T12:00:00.000Z")]
        result = self.start(rows, "--until", "2026-11-29T10:00:00Z")[1]
        self.assertRegex(result.stdout, re.compile(r"^left out: outside window: 1 rows, \d+ bytes$", re.MULTILINE))
        self.assertIn("2026-11-29T09:00:00.000Z .. 2026-11-29T09:00:00.000Z", result.stdout)
        self.assertNotIn("the time of the first list", result.stdout)

    def test_bound_with_no_offset_stops(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        result = self.run_script("list", SESSION, "--since", "2026-11-29T10:00:00")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--since '2026-11-29T10:00:00'", result.stderr)
        self.assertIn("give a time with an offset", result.stderr)

    def test_list_run_reprints_the_run_and_adds_what_appeared(self):
        run, first = self.start()
        self.write(f"{SESSION}/subagents/agent-late.jsonl", [user_row("late")])
        again = self.run_script("list", "--run", run)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertRegex(again.stdout, re.compile(rf"^run {run}$", re.MULTILINE))
        self.assertIn("transcripts: 1\n", first.stdout)
        self.assertIn("transcripts: 2\n", again.stdout)
        self.assertRegex(again.stdout, re.compile(r"agent-late\.jsonl unknown agent type .* group s1$", re.MULTILINE))

    def test_list_run_takes_no_other_arguments(self):
        run, _ = self.start()
        result = self.run_script("list", "--run", run, SESSION)
        self.assertEqual(result.returncode, 2)
        self.assertIn("`list --run` takes no session ids, --since or --until", result.stderr)

    def test_subagent_pages_pack_into_groups_of_at_most_eight_pages(self):
        # Packing follows the first row time, not the file name: agent-c started first, agent-a last.
        for number, letter in enumerate("cba", 1):
            self.write(f"{SESSION}/subagents/agent-{letter}.jsonl", [user_row(letter * 120000, stamp_at(number))])
        result = self.start()[1]
        expected = [r"^group s1: 7 pages, items 1$", r"^group s2: 7 pages, items 1$", r"^group s3: 7 pages, items 1$",
                    r"agent-c\.jsonl unknown agent type .* group s1$",
                    r"agent-b\.jsonl unknown agent type .* group s2$",
                    r"agent-a\.jsonl unknown agent type .* group s3$"]
        for pattern in expected:
            self.assertRegex(result.stdout, re.compile(pattern, re.MULTILINE))

    def test_block_held_by_five_transcripts_prints_once_in_the_shared_group(self):
        run, _saved, sessions = self.shared_run()
        listed = self.run_script("list", "--run", run)
        shared_line = r"^6\. - shared:[0-9a-f]{12} shared block - 600 chars 1 pages group shared1$"
        self.assertRegex(listed.stdout, re.compile(shared_line, re.MULTILINE))
        page = self.run_script("show", run, f"{sessions[0]}.jsonl", "1").stdout
        self.assertEqual(page.count("a shared block line"), 1)
        self.assertIn("[shared block: first line: 'a shared block line'", page)
        self.assertIn("a shared block line\n" * 30, self.run_script("next", run, "shared1").stdout)

    def test_block_held_by_four_transcripts_is_not_shared(self):
        run, saved, sessions = self.shared_run(count=4)
        self.assertNotIn("shared block", {entry["kind"] for entry in saved["items"]})
        page = self.run_script("show", run, f"{sessions[0]}.jsonl", "1").stdout
        self.assertEqual(page.count("a shared block line"), 30)

    def test_a_fifth_holder_after_the_list_does_not_make_a_block_shared(self):
        run, _saved, sessions = self.shared_run(count=4)
        late_rows = [user_row("late text", stamp_at(0)), assistant_row("a shared block line\n" * 30, stamp_at(1))]
        self.write(f"{sessions[0]}/subagents/agent-late.jsonl", late_rows)
        again = self.run_script("list", "--run", run)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertNotIn("group shared1", again.stdout)
        saved = json.loads((self.run_dir(run) / "run.json").read_text())
        self.assertEqual(saved["shared_hashes"], [])
        page = self.run_script("show", run, f"{sessions[0]}.jsonl", "1").stdout
        self.assertEqual(page.count("a shared block line"), 30)

    def shared_run(self, count=5):
        """A run of `count` transcripts that hold one block: (run id, run.json as a dict, the session ids)."""
        block = "a shared block line\n" * 30
        sessions = [session_id(number) for number in range(1, count + 1)]
        for number, session in enumerate(sessions, 1):
            rows = [user_row(f"own text {number}", stamp_at(0)), assistant_row(block, stamp_at(1))]
            self.write(f"{session}.jsonl", rows)
        listed = self.run_script("list", *sessions)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        run = listed.stdout.split()[1]
        saved = json.loads((self.run_dir(run) / "run.json").read_text())
        return run, saved, sessions

    def test_shared_page_prints_without_reading_a_transcript_that_is_no_holder(self):
        run, saved, sessions = self.shared_run()
        shared = [entry for entry in saved["items"] if entry["kind"] == "shared block"]
        self.assertEqual(len(shared), 1)
        holder = shared[0]["holder"]
        self.assertIn(holder, {entry["item"] for entry in saved["items"] if entry["kind"] == "transcript"})
        for session in sessions:
            if holder != f"transcript:-proj/{session}.jsonl":
                file = self.project / f"{session}.jsonl"
                file.unlink()
                os.mkfifo(file)
        shown = self.run_script("next", run, "shared1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("a shared block line\n" * 30, shown.stdout)

    def test_shared_page_renders_the_run_when_the_holder_is_gone(self):
        run, saved, _sessions = self.shared_run()
        for entry in saved["items"]:
            if entry["kind"] == "shared block":
                entry["holder"] = "transcript:-proj/missing.jsonl"
        (self.run_dir(run) / "run.json").write_text(json.dumps(saved))
        shown = self.run_script("next", run, "shared1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("a shared block line\n" * 30, shown.stdout)

    def test_shared_page_renders_the_run_when_the_holder_no_longer_holds_the_block(self):
        run, saved, _sessions = self.shared_run()
        holder = next(entry["holder"] for entry in saved["items"] if entry["kind"] == "shared block")
        self.write(pathlib.Path(holder).name, [user_row("rewritten")])
        shown = self.run_script("next", run, "shared1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("a shared block line\n" * 30, shown.stdout)

    def test_page_one_prints_the_left_out_line_and_no_other_page_does(self):
        rows = [user_row("early", "2026-11-29T09:00:00.000Z"), *self.big_rows()]
        run, listed = self.start(rows, "--since", "2026-11-29T10:00:00Z")
        total = self.page_total(listed)
        self.assertGreater(total, 1)
        first = self.run_script("show", run, f"{SESSION}.jsonl", "1").stdout
        second = self.run_script("show", run, f"{SESSION}.jsonl", "2").stdout
        left_out = r"^left out: \d+ kinds, \d+ rows, \d+ bytes; list gives each kind$"
        self.assertRegex(first, re.compile(left_out, re.MULTILINE))
        self.assertNotIn("left out:", second)

    def test_agent_type_with_escape_and_lone_surrogate_prints_escaped(self):
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub")])
        meta = self.project / SESSION / "subagents" / "agent-a1.meta.json"
        meta.write_text(json.dumps({"agentType": "x\x1b[31m\udc80"}))
        run, result = self.start()
        self.assertIn("agent-a1.jsonl x\\x1b[31m\\udc80 ", result.stdout)
        self.assertNotIn("\x1b", result.stdout)
        checked = self.run_script("check", run)
        self.assertIn("agent-a1.jsonl (x\\x1b[31m\\udc80): unread pages 1 (group s1): not printed", checked.stdout)
        self.assertNotIn("\x1b", checked.stdout)

    def test_stored_file_no_row_names_is_its_own_item_in_each_project_folder(self):
        first = self.project / SESSION / "tool-results" / "orphan.txt"
        second = self.config / "projects" / "-proj2" / SESSION / "tool-results" / "orphan.txt"
        for file, text in ((first, "one text"), (second, "two text")):
            file.parent.mkdir(parents=True)
            file.write_text(text)
        run, result = self.start()
        for project in ("-proj", "-proj2"):
            line = rf"stored:{project}/{SESSION}/orphan\.txt stored result"
            self.assertRegex(result.stdout, re.compile(line))
        page = self.run_script("show", run, f"stored:-proj2/{SESSION}/orphan.txt", "1")
        self.assertEqual(page.returncode, 0, page.stderr)
        self.assertIn("two text", page.stdout)
        self.assertNotIn("one text", page.stdout)

    # ---- show, next, quote ----------------------------------------------------------------------------------------

    def test_big_result_prints_whole(self):
        big = "x" * 100000
        run, result = self.start([user_row("hi"), result_row(big)])
        pages = self.page_total(result)
        shown = "".join(self.run_script("show", run, f"{SESSION}.jsonl", str(n)).stdout for n in range(1, pages + 1))
        body_lines = [line for line in shown.splitlines() if line and set(line) == {"x"}]
        self.assertEqual(sum(len(line) for line in body_lines), 100000)

    def test_four_byte_characters_keep_page_limits(self):
        run, result = self.start([user_row("hi"), assistant_row("\U0001F600" * 30000)])
        pages = self.page_total(result)
        emoji = 0
        for number in range(1, pages + 1):
            shown = self.run_script("show", run, f"{SESSION}.jsonl", str(number)).stdout
            shown_bytes = shown.encode("utf-8")
            self.assertLess(len(shown_bytes), 28500, f"page {number}")
            emoji += shown.count("\U0001F600")
        self.assertEqual(emoji, 30000)

    def test_next_needs_quote_then_done(self):
        run, _ = self.start()
        first = self.run_script("next", run, "t1")
        self.assertEqual(first.returncode, 0)
        self.assertIn(LONG_LINE, first.stdout)
        for quote in ("", "short", "not on this page at all, not at all, never"):
            again = self.run_script("next", run, "t1", "--quote", quote)
            self.assertEqual(again.returncode, 1, quote)
        header = self.run_script("next", run, "t1", "--quote", f"=== run {run} · {SESSION}.jsonl · top-level")
        self.assertEqual(header.returncode, 1)
        good = self.run_script("next", run, "t1", "--quote", "-", stdin=LONG_LINE + "\n")
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn("every page of group t1 was read; no moments list is saved", good.stdout)

    def test_a_refused_quote_prints_no_page_body(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        refused = self.run_script("next", run, "t1", "--quote", "not on this page at all, not at all, never")
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(refused.stdout, "")

    def test_a_waiting_page_prints_again_whole_with_exit_zero(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        again = self.run_script("next", run, "t1")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn(LONG_LINE, again.stdout)
        self.assertEqual([row["kind"] for row in self.state_rows(run)], ["print", "print"])

    def test_a_second_page_in_one_bash_call_is_refused(self):
        run, _ = self.start()
        env = {**self.env, SESSION_ENV: OTHER}
        next_command = f'"{sys.executable}" "{SCRIPT}" next {run} t1'
        result = subprocess.run(["bash", "-c", f"{next_command}; {next_command}"], env=env, capture_output=True,
                                text=True, timeout=60, start_new_session=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.count("=== run "), 1)
        self.assertEqual([row["kind"] for row in self.state_rows(run)], ["print"])

    def test_a_quote_accepted_before_a_refused_page_is_recorded(self):
        run, _ = self.start(self.big_rows())
        env = {**self.env, SESSION_ENV: OTHER}
        next_command = f'"{sys.executable}" "{SCRIPT}" next {run} t1'
        quote_command = f'{next_command} --quote "{LONG_LINE}"'
        result = subprocess.run(["bash", "-c", f"{next_command}; {quote_command}"], env=env, capture_output=True,
                                text=True, timeout=60, start_new_session=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([row["kind"] for row in self.state_rows(run)], ["print", "quote"])

    def test_a_page_above_the_print_limit_is_refused_by_bytes_and_not_recorded(self):
        run, _ = self.start([user_row("hello"), assistant_row("é" * 200)])
        module = load_script_module()
        env = {**self.env, SESSION_ENV: OTHER}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(module.page_print, "PRINT_BYTES", 1), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = module.main(["next", run, "t1"])
        self.assertEqual(code, 1, err.getvalue())
        self.assertEqual(out.getvalue(), "")
        found = re.search(r"page 1 of \S+ is (\d+) bytes", err.getvalue())
        if found is None:
            self.fail(err.getvalue())
        self.assertFalse((self.run_dir(run) / "reads.jsonl").exists())
        printed = self.run_script("next", run, "t1").stdout
        self.assertEqual(int(found.group(1)), len(printed.encode()))

    def test_next_walks_every_page_of_a_group_in_order(self):
        run, listed = self.start(self.big_rows())
        total = self.page_total(listed)
        self.assertEqual(total, 4)
        done = self.read_all_pages(run, "t1", total)
        self.assertTrue(done.stdout.startswith("every page of group t1 was read; no moments list is saved\n"))
        self.save_done(run)
        again = self.run_script("next", run, "t1")
        self.assertEqual(again.stdout, "group t1 is done: every page was printed and quoted\n")
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertTrue(checked.stdout.startswith("read 1 of 1 transcripts, 4 of 4 pages, every read page quoted"))

    def test_quote_is_refused_before_a_print_and_for_a_bad_quote(self):
        run, _ = self.start()
        early = self.run_script("quote", run, f"{SESSION}.jsonl", "1", "--quote", LONG_LINE)
        self.assertEqual(early.returncode, 1)
        stale_message = f"page 1 of {SESSION}.jsonl was not printed as it renders now; `show` it first"
        self.assertIn(stale_message, early.stderr)
        self.run_script("show", run, f"{SESSION}.jsonl", "1")
        cases = {"short": ("short", "the quote is 5 characters; at least 30 are needed"),
                 "absent": ("q" * 40, "the quote is not an exact substring of the page body")}
        for label, (quote, reason) in cases.items():
            with self.subTest(label):
                refused = self.run_script("quote", run, f"{SESSION}.jsonl", "1", "--quote", quote)
                self.assertEqual(refused.returncode, 1)
                self.assertIn(f"quote refused for page 1: {reason}", refused.stderr)
        kinds = [row["kind"] for row in self.state_rows(run)]
        self.assertEqual(kinds, ["print"])

    def test_show_ref_prints_the_repeated_block_whole(self):
        block = "repeated block line\n" * 40
        rows = [user_row("hi"), assistant_row(block), assistant_row(block, "2026-11-29T10:00:05.000Z")]
        run, _ = self.start(rows)
        page = self.run_script("show", run, f"{SESSION}.jsonl", "1").stdout
        pointer = re.search(r"\[repeat: first line: 'repeated block line' · 800 characters · text · "
                            r"ref ([0-9a-f]{12}) · first printed on page 00001\]", page)
        if pointer is None:
            self.fail(page)
        ref = pointer.group(1)
        shown = self.run_script("show", run, ref)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn(block, shown.stdout)
        self.assertIn(f"=== part 1 of 1 of ref {ref}; this print makes no page read ===", shown.stdout)
        unknown = self.run_script("show", run, "0" * 12)
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("is neither a transcript of run", unknown.stderr)

    def test_control_characters_malformed_and_unfinished_rows(self):
        lines = [json.dumps(user_row("a\x07b\r\nc")), "{not json", json.dumps({"type": "brand-new-kind", "value": 1})]
        raw = "\n".join(lines) + "\n" + json.dumps(user_row("last row, cut short"))
        self.write(f"{SESSION}.jsonl", None, raw=raw)
        listed = self.run_script("list", SESSION)
        run = listed.stdout.split()[1]
        page = self.run_script("show", run, f"{SESSION}.jsonl", "1").stdout
        self.assertIn("a\\x07b\\x0d\nc\n", page)
        self.assertNotIn("\x07", page)
        self.assertIn(f"#2 {stamp_at(0)} malformed\n{{not json\n", page)
        self.assertIn(f"#3 {stamp_at(0)} brand-new-kind\n", page)
        self.assertIn(f"#4 {stamp_at(0)} unfinished\n", page)

    def test_page_range_and_bad_run_stop(self):
        run, _ = self.start()
        cases = {
            "page after the last": (("show", run, f"{SESSION}.jsonl", "9"),
                                    f"{SESSION}.jsonl has 1 pages; there is no page 9"),
            "page zero": (("show", run, f"{SESSION}.jsonl", "0"), f"{SESSION}.jsonl has 1 pages; there is no page 0"),
            "bad run id": (("check", "nothex"), "'nothex' is not a run id (12 hex characters)"),
            "unknown group": (("next", run, "t9"), f"run {run} has no group t9; groups: t1"),
        }
        for label, (args, message) in cases.items():
            with self.subTest(label):
                result = self.run_script(*args)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_item_ids_that_start_with_a_dash_work_on_the_command_line(self):
        second = self.config / "projects" / "-other"
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)], project=second)
        run, _ = self.start()
        label = f"transcript:-other/{SESSION}.jsonl"
        shown = self.run_script("show", run, label, "1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn(f"=== run {run} · {label} · top-level · page 1 of 1", shown.stdout)
        self.assertIn(f"quote {run} {label} 1 --quote -", shown.stdout)
        quoted = self.run_script("quote", run, label, "1", "--quote", LONG_LINE)
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.assertEqual(quoted.stdout, f"quote accepted for page 1 of {label}\n")
        ambiguous = self.run_script("show", run, f"{SESSION}.jsonl", "1")
        self.assertEqual(ambiguous.returncode, 1)
        self.assertIn(f"{SESSION}.jsonl names 2 transcripts; give one of: ", ambiguous.stderr)

    # ---- check ----------------------------------------------------------------------------------------------------

    def test_check_walk(self):
        run, _ = self.start()
        nothing = self.run_script("check", run)
        self.assertEqual(nothing.returncode, 1)
        self.assertTrue(nothing.stdout.startswith("INCOMPLETE: read 0 of 1 transcripts, 0 of 1 pages\n"))
        self.assertIn(f"{SESSION}.jsonl (top-level): unread pages 1 (group t1): not printed", nothing.stdout)
        self.run_script("show", run, f"{SESSION}.jsonl", "1")
        unquoted = self.run_script("check", run)
        self.assertIn(f"{SESSION}.jsonl (top-level): unread pages 1 (group t1): no quote", unquoted.stdout)
        quoted = self.run_script("quote", run, f"{SESSION}.jsonl", "1", "--quote", LONG_LINE)
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.save_done(run)
        passed = self.run_script("check", run)
        self.assertEqual(passed.returncode, 0, passed.stdout)
        self.assertTrue(passed.stdout.startswith("read 1 of 1 transcripts, 1 of 1 pages, every read page quoted"))

    def test_check_names_grown_transcript_and_new_subagent(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        row = assistant_row("a later row about something else entirely")
        append_row(self.project / f"{SESSION}.jsonl", row)
        grown = self.run_script("check", run)
        self.assertEqual(grown.returncode, 1)
        self.assertIn(
            f"{SESSION}.jsonl (top-level): unread pages 1 (group t1): changed since it was read",
            grown.stdout,
        )
        self.write(f"{SESSION}/subagents/agent-new.jsonl", [user_row("late")])
        added = self.run_script("check", run)
        self.assertIn(f"agent-new.jsonl (unknown agent type): new since the run's list; `list --run {run}` adds it",
                      added.stdout)

    def test_counts_are_equal_before_and_after_list_run_adds_a_reader_after_until(self):
        env = {**self.env, SESSION_ENV: SESSION}
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)])
        run = self.run_script("list", env=env).stdout.split()[1]
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        self.save_done(run)
        self.write(f"{SESSION}/subagents/agent-reader.jsonl", [user_row("later", "2099-01-01T00:00:00.000Z")])
        before = self.run_script("check", run, env=env).stdout
        listed = self.run_script("list", "--run", run, env=env)
        self.assertIn("transcripts: 1\n", listed.stdout)
        after = self.run_script("check", run, env=env).stdout
        self.assertEqual(after.splitlines()[0], before.splitlines()[0])
        self.assertTrue(after.startswith("read 1 of 1 transcripts, 1 of 1 pages"), after)

    def test_a_run_file_with_malformed_groups_stops_with_the_file_named(self):
        run, _ = self.start()
        saved = json.loads((self.run_dir(run) / "run.json").read_text())
        saved["groups"] = {"t1": [["item", 1]]}
        (self.run_dir(run) / "run.json").write_text(json.dumps(saved))
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1)
        self.assertIn("run.json", checked.stderr)
        self.assertNotIn("Traceback", checked.stderr)

    def test_a_new_transcript_with_no_row_in_the_window_does_not_make_check_incomplete(self):
        run, _ = self.start(None, "--since", "2026-11-29T10:00:00Z")
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        self.write(f"{SESSION}/subagents/agent-old.jsonl", [user_row("before the window", "2026-11-29T09:00:00.000Z")])
        self.save_done(run)
        quiet = self.run_script("check", run)
        self.assertEqual(quiet.returncode, 0, quiet.stdout)
        self.write(f"{SESSION}/subagents/agent-new.jsonl", [user_row("inside the window")])
        loud = self.run_script("check", run)
        self.assertEqual(loud.returncode, 1)
        self.assertIn("agent-new.jsonl (unknown agent type): new since the run's list", loud.stdout)
        self.assertNotIn("agent-old.jsonl", loud.stdout)

    def test_a_row_stamped_after_the_window_is_left_out_of_list_and_list_run(self):
        far = assistant_row("a row from the far future", "2099-01-01T00:00:00.000Z")
        rows = [user_row("now"), assistant_row(LONG_LINE), far]
        run, first = self.start(rows, "--until", "2026-11-29T11:00:00Z")
        again = self.run_script("list", "--run", run)
        for listed in (first, again):
            self.assertRegex(listed.stdout, re.compile(r"^left out: outside window: 1 rows, \d+ bytes$", re.MULTILINE))
        page = self.run_script("show", run, f"{SESSION}.jsonl", "1").stdout
        self.assertNotIn("far future", page)

    def test_since_after_the_end_of_the_window_stops(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        result = self.run_script("list", SESSION, "--since", "2026-11-29T12:00:00Z", "--until", "2026-11-29T10:00:00Z")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--since", result.stderr)

    def test_list_with_a_window_that_holds_no_row_stops_and_writes_no_run(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        result = self.run_script("list", SESSION, "--since", "2030-01-01T00:00:00Z", "--until", "2030-01-02T00:00:00Z")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no row of the run's transcripts is in the window", result.stderr)
        self.assertIn("give another --since/--until", result.stderr)
        self.assertFalse((self.state / "hillclimb-reads").exists())

    def test_list_of_transcripts_with_no_row_and_no_window_stops(self):
        self.write(f"{SESSION}.jsonl", [], raw="")
        result = self.run_script("list", SESSION)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no row of the run's transcripts holds text to read", result.stderr)

    def test_list_of_an_unreadable_transcript_names_it_gone_and_does_not_blame_the_window(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        transcript = self.project / f"{SESSION}.jsonl"
        transcript.chmod(0)
        self.addCleanup(transcript.chmod, 0o644)
        if os.access(transcript, os.R_OK):
            self.skipTest("the file stays readable for this user")
        result = self.run_script("list", SESSION, "--since", "2026-01-01T00:00:00Z")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"{SESSION}.jsonl top-level GONE", result.stdout)
        self.assertNotIn("in the window", result.stderr)
        run = result.stdout.split()[1]
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn(f"{SESSION}.jsonl (top-level): gone from the disk", checked.stdout)

    def test_list_with_one_window_bound_names_only_that_bound(self):
        self.write(f"{SESSION}.jsonl", [user_row("old", "2020-01-01T00:00:00.000Z")])
        since = self.run_script("list", SESSION, "--since", "2021-01-01T00:00:00Z")
        self.assertEqual(since.returncode, 1)
        self.assertIn("in the window from 2021-01-01T00:00:00Z;", since.stderr)
        self.assertNotIn("None", since.stderr)
        self.write(f"{SESSION}.jsonl", [user_row("new", "2030-01-01T00:00:00.000Z")])
        until = self.run_script("list", SESSION, "--until", "2020-01-01T00:00:00Z")
        self.assertEqual(until.returncode, 1)
        self.assertIn("in the window to 2020-01-01T00:00:00Z;", until.stderr)
        self.assertNotIn("None", until.stderr)

    def test_check_of_a_run_with_no_page_is_incomplete(self):
        run, _ = self.start(None, "--since", "2026-11-29T10:00:00Z")
        self.write(f"{SESSION}.jsonl", [user_row("before the window", "2026-11-29T09:00:00.000Z")])
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn("INCOMPLETE: read 0 of 0 transcripts, 0 of 0 pages", checked.stdout)
        self.assertIn("the run has no page to read", checked.stdout)

    def test_a_session_id_with_a_glob_character_stops(self):
        result = self.run_script("list", "*")
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not a session id", result.stderr)

    def test_show_of_something_that_is_neither_a_transcript_nor_a_ref_stops(self):
        run, saved, _sessions = self.shared_run()
        digest = saved["shared_hashes"][0]
        for target in (digest[:1], ""):
            with self.subTest(target):
                result = self.run_script("show", run, target)
                self.assertEqual(result.returncode, 1)
                self.assertIn("is neither a transcript of run", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        full = self.run_script("show", run, digest[:12])
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertIn("a shared block line", full.stdout)

    def test_show_with_a_superscript_digit_is_a_usage_error_not_a_traceback(self):
        run, _ = self.start()
        result = self.run_script("show", run, f"{SESSION}.jsonl", "²")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_long_repeat_shows_in_parts_and_a_ref_print_leaves_check_alone(self):
        block = "r" * 60000
        rows = [user_row("hi"), assistant_row(block), assistant_row(block, "2026-11-29T10:00:05.000Z")]
        run, listed = self.start(rows)
        pages = "".join(self.run_script("show", run, f"{SESSION}.jsonl", str(number)).stdout
                        for number in range(1, self.page_total(listed) + 1))
        pointer = re.search(r"\[repeat: .* ref ([0-9a-f]{12}) ", pages)
        if pointer is None:
            self.fail(pages)
        ref = pointer.group(1)
        before = self.run_script("check", run).stdout
        second = self.run_script("show", run, ref, "2")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn(f"of ref {ref}; this print makes no page read", second.stdout)
        self.assertIn("next part: ", self.run_script("show", run, ref).stdout)
        missing = self.run_script("show", run, ref, "99")
        self.assertEqual(missing.returncode, 1)
        self.assertRegex(missing.stderr, rf"ref {ref} has \d+ parts; there is no part 99")
        self.assertIn(f"ref:{ref}", {row["item"] for row in self.state_rows(run)})
        self.assertEqual(self.run_script("check", run).stdout, before)

    def test_a_new_subagent_after_the_list_gets_its_own_group_and_leaves_the_others_alone(self):
        for number, letter in enumerate("cba", 1):
            self.write(f"{SESSION}/subagents/agent-{letter}.jsonl", [user_row(letter * 120000, stamp_at(number))])
        run, _ = self.start()
        self.write(f"{SESSION}/subagents/agent-d.jsonl", [user_row("d" * 10, stamp_at(4))])
        again = self.run_script("list", "--run", run).stdout
        for name, pages, items in (("s1", 7, 1), ("s2", 7, 1), ("s3", 7, 1), ("s4", 1, 1)):
            self.assertRegex(again, re.compile(rf"^group {name}: {pages} pages, items {items}$", re.MULTILINE))
        self.assertRegex(again, re.compile(r"agent-d\.jsonl unknown agent type .* group s4$", re.MULTILINE))

    def test_check_prints_the_discovery_notes(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello", EARLY), call_row("herdr-worktree fix/gone")])
        listed = self.run_script("list", env={**self.env, SESSION_ENV: SESSION})
        checked = self.run_script("check", listed.stdout.split()[1])
        self.assertRegex(checked.stdout, re.compile(r"^note: lane branch fix/gone: no session found$", re.MULTILINE))

    def test_a_current_session_run_keeps_its_until_when_checked(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)])
        run = self.run_script("list", env={**self.env, SESSION_ENV: SESSION}).stdout.split()[1]
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        late = assistant_row("written after the first list by the current session", "2099-01-01T00:00:00.000Z")
        append_row(self.project / f"{SESSION}.jsonl", late)
        self.save_done(run)
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)

    def test_a_stored_result_of_a_transcript_new_since_the_list_is_named(self):
        run, listed = self.start(None, "--until", "2026-11-29T10:30:00Z")
        self.read_all_pages(run, "t1", self.page_total(listed))
        name = "late.txt"
        late_rows = [user_row("late", "2026-11-29T11:00:00.000Z"),
                     result_row(PERSISTED.format(name=name), "2026-11-29T11:00:01.000Z")]
        self.write(f"{SESSION}/subagents/agent-new.jsonl", late_rows)
        stored = self.project / SESSION / "tool-results" / name
        stored.parent.mkdir(parents=True)
        stored.write_text(LONG_LINE + "\n")
        self.save_done(run)
        named = self.run_script("check", run)
        self.assertEqual(named.returncode, 0, named.stdout)
        unnamed = self.project / SESSION / "tool-results" / "other.txt"
        unnamed.write_text(LONG_LINE + "\n")
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        new_line = r"stored:\S*other\.txt \(stored result\): new since the run's list"
        self.assertRegex(checked.stdout, re.compile(new_line))

    def test_a_worker_that_lists_its_parent_records_until(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)])
        self.write(f"{OTHER}.jsonl", child_rows(SESSION, "child of main (worker)"))
        env = {**self.env, SESSION_ENV: OTHER}
        result = self.run_script("list", SESSION, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("the time of the first list; this run never reads its own readers", result.stdout)
        saved = json.loads((self.run_dir(result.stdout.split()[1]) / "run.json").read_text())
        self.assertTrue(saved["until_recorded"])

    def test_since_after_now_without_until_stops(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        result = self.run_script("list", SESSION, "--since", "2099-01-01T00:00:00Z")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--since", result.stderr)

    def test_show_of_a_ref_with_a_superscript_part_is_a_usage_error(self):
        run, listed = self.start([user_row("hi"), assistant_row("r" * 60000),
                                  assistant_row("r" * 60000, "2026-11-29T10:00:05.000Z")])
        pages = "".join(self.run_script("show", run, f"{SESSION}.jsonl", str(number)).stdout
                        for number in range(1, self.page_total(listed) + 1))
        ref = re.search(r"\[repeat: .* ref ([0-9a-f]{12}) ", pages).group(1)
        result = self.run_script("show", run, ref, "²")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_passing_check_prints_the_discovery_notes(self):
        rows = [user_row("hello", EARLY), assistant_row(LONG_LINE, EARLY), call_row("herdr-worktree fix/gone")]
        self.write(f"{SESSION}.jsonl", rows)
        listed = self.run_script("list", env={**self.env, SESSION_ENV: SESSION})
        run = listed.stdout.split()[1]
        self.read_all_pages(run, "t1", self.page_total(listed))
        self.save_done(run)
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertRegex(checked.stdout, re.compile(r"^note: lane branch fix/gone: no session found$", re.MULTILINE))

    def test_check_names_only_the_last_page_of_a_grown_transcript(self):
        run, listed = self.start(self.big_rows())
        total = self.page_total(listed)
        self.read_all_pages(run, "t1", total)
        row = assistant_row("a later row about something else", stamp_at(9))
        append_row(self.project / f"{SESSION}.jsonl", row)
        grown = self.run_script("check", run)
        self.assertEqual(grown.returncode, 1)
        self.assertTrue(grown.stdout.startswith(f"INCOMPLETE: read 0 of 1 transcripts, {total - 1} of {total} pages\n"))
        self.assertIn(
            f"{SESSION}.jsonl (top-level): unread pages {total} (group t1): changed since it was read",
            grown.stdout,
        )

    def reader_run(self, reader_rows_after_print):
        """A one-page run read by the session OTHER: (run id, the reader's env, the print id). The reader's
        transcript holds the print in a tool_result row, then `reader_rows_after_print`."""
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)])
        env = {**self.env, SESSION_ENV: OTHER}
        run = self.run_script("list", SESSION, env=env).stdout.split()[1]
        printed = self.run_script("next", run, "t1", env=env)
        print_id = re.search(r"print ([0-9a-f]{16})", printed.stdout).group(1)
        self.write(f"{OTHER}.jsonl", [user_row("reader"), result_row(printed.stdout), *reader_rows_after_print])
        self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        return run, env, print_id

    def test_a_reader_that_compacted_after_the_print_leaves_the_page_unread_with_a_lost_row(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp_at(9)}
        run, env, print_id = self.reader_run([boundary])
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertTrue(checked.stdout.startswith("INCOMPLETE: read 0 of 1 transcripts, 0 of 1 pages\n"))
        self.assertIn("unread pages 1 (group t1): its reader compacted after it", checked.stdout)
        lost = [row for row in self.state_rows(run) if row["kind"] == "lost"]
        self.assertEqual([row["print_id"] for row in lost], [print_id])
        self.run_script("check", run, env=env)
        again = [row for row in self.state_rows(run) if row["kind"] == "lost"]
        self.assertEqual(len(again), 1, "a print already marked lost is not looked up again")

    def test_a_lost_page_is_read_again_by_a_new_print_and_quote(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp_at(9)}
        run, env, _print_id = self.reader_run([boundary])
        self.run_script("check", run, env=env)
        printed = self.run_script("next", run, "t1", env=env)
        self.assertEqual(printed.returncode, 0, printed.stdout)
        row = result_row(printed.stdout, stamp_at(10))
        append_row(self.project / f"{OTHER}.jsonl", row)
        self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        self.save_done(run, env=env)
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 0, checked.stdout)

    def test_a_reader_transcript_that_does_not_hold_the_print_leaves_the_page_unread(self):
        run, env, _print_id = self.reader_run([])
        self.write(f"{OTHER}.jsonl", [user_row("reader"), assistant_row("nothing printed here")])
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn("unread pages 1 (group t1): no transcript holds its print", checked.stdout)

    def drop_print_from_reader(self):
        """Rewrite the reader's transcript so that no row holds any print."""
        self.write(f"{OTHER}.jsonl", [user_row("reader"), assistant_row("nothing printed here")])

    def append_to_reader(self, text, second):
        row = result_row(text, stamp_at(second))
        append_row(self.project / f"{OTHER}.jsonl", row)

    def test_next_reprints_a_page_no_transcript_holds_and_a_new_quote_completes_it(self):
        run, env, _print_id = self.reader_run([])
        self.drop_print_from_reader()
        checked = self.run_script("check", run, env=env)
        self.assertIn("no transcript holds its print", checked.stdout)
        printed = self.run_script("next", run, "t1", env=env)
        self.assertEqual(printed.returncode, 0, printed.stdout)
        self.assertNotIn("is done", printed.stdout)
        self.append_to_reader(printed.stdout, 10)
        quoted = self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.save_done(run, env=env)
        again = self.run_script("check", run, env=env)
        self.assertEqual(again.returncode, 0, again.stdout)

    def test_a_quote_of_a_print_no_transcript_holds_is_not_counted_by_a_later_held_print(self):
        run, env, _print_id = self.reader_run([])
        self.drop_print_from_reader()
        shown = self.run_script("show", run, f"{SESSION}.jsonl", "1", env=env)
        self.append_to_reader(shown.stdout, 10)
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn("no quote", checked.stdout)

    def test_a_later_show_that_reaches_no_transcript_leaves_a_held_and_quoted_page_read(self):
        run, env, _print_id = self.reader_run([])
        later = self.run_script("show", run, f"{SESSION}.jsonl", "1", env=env)
        self.assertEqual(later.returncode, 0, later.stderr)
        self.save_done(run, env=env)
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 0, checked.stdout)

    def test_list_run_with_an_empty_id_stops_and_starts_no_run(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(LONG_LINE)])
        env = {**self.env, SESSION_ENV: SESSION}
        result = self.run_script("list", "--run", "", env=env)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("is not a run id", result.stderr)
        self.assertFalse((self.state / "hillclimb-reads").exists())

    def test_next_footer_asks_for_the_whole_body_of_a_short_page(self):
        module = load_script_module()
        short = module.page_print.next_footer("abc", "t1", "a" * 29)
        self.assertIn("the whole body of this page", short)
        long = module.page_print.next_footer("abc", "t1", "a" * 30)
        self.assertIn("at least 30 characters", long)

    def test_show_footer_words_the_quote_by_the_page_body(self):
        module = load_script_module()
        entry = {"item": "t1", "kind": "transcript", "path": "t1.jsonl"}
        short = module.page_print.show_footer("abc", entry, 1, "a" * 29, 2)
        self.assertIn("the whole body of this page", short)
        long = module.page_print.show_footer("abc", entry, 1, "a" * 30, 2)
        self.assertIn("at least 30 characters", long)

    def test_counting_verdict_is_held_when_any_counted_print_was_held(self):
        module = load_script_module()
        body = "x" * 40
        body_hash = module.read_run_store.text_hash(body)
        rows = module.read_run_store.index_rows([
            {"kind": "print", "item": "t1", "page": 1, "hash": body_hash, "print_id": "p1"},
            {"kind": "print", "item": "t1", "page": 1, "hash": body_hash, "print_id": "p2"},
            {"kind": "quote", "item": "t1", "page": 1, "page_hash": body_hash, "offset": 0, "length": 40,
             "hash": body_hash}])
        verdicts = {"p1": module.reader_compaction.NOT_LOOKED_UP, "p2": module.reader_compaction.HELD}
        verdict = module.counting_verdict(rows, "t1", 1, body, verdicts, frozenset())
        self.assertEqual(verdict, module.reader_compaction.HELD)

    def test_pages_whose_reader_was_not_looked_up_count_read_with_one_note_line(self):
        run, listed = self.start()
        self.read_all_pages(run, "t1", self.page_total(listed))
        self.save_done(run)
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertTrue(checked.stdout.startswith("read 1 of 1 transcripts, 1 of 1 pages, every read page quoted\n"))
        notes = [line for line in checked.stdout.splitlines() if "no look at their reader" in line]
        self.assertEqual(len(notes), 1)
        self.assertIn("1 pages counted read", notes[0])

    def test_a_page_in_no_group_is_unread_with_that_reason(self):
        run, _ = self.start()
        saved = json.loads((self.run_dir(run) / "run.json").read_text())
        saved["groups"] = {}
        (self.run_dir(run) / "run.json").write_text(json.dumps(saved))
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn("unread pages 1 (group none): it is in no group", checked.stdout)

    def test_a_page_rewritten_then_reprinted_needs_a_new_quote(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        self.write(f"{SESSION}.jsonl", [user_row("hello"), assistant_row(CHANGED_LINE)])
        changed = self.run_script("check", run)
        self.assertIn("unread pages 1 (group t1): changed since it was read", changed.stdout)
        self.run_script("show", run, f"{SESSION}.jsonl", "1")
        reprinted = self.run_script("check", run)
        self.assertIn("unread pages 1 (group t1): no quote", reprinted.stdout)
        needs = self.run_script("next", run, "t1")
        self.assertEqual(needs.returncode, 0, needs.stderr)
        self.assertIn(CHANGED_LINE, needs.stdout)
        done = self.run_script("next", run, "t1", "--quote", CHANGED_LINE)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("every page of group t1 was read", done.stdout)

    def test_check_with_several_groups_names_the_group_not_read(self):
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub"), assistant_row(SUB_LINE)])
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        partial = self.run_script("check", run)
        self.assertEqual(partial.returncode, 1)
        self.assertTrue(partial.stdout.startswith("INCOMPLETE: read 1 of 2 transcripts, 1 of 2 pages\n"))
        self.assertIn("agent-a1.jsonl (unknown agent type): unread pages 1 (group s1): not printed", partial.stdout)
        self.run_script("next", run, "s1")
        self.run_script("next", run, "s1", "--quote", SUB_LINE)
        self.save_done(run, "t1", "s1")
        done = self.run_script("check", run)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertTrue(done.stdout.startswith("read 2 of 2 transcripts, 2 of 2 pages, every read page quoted"))

    def test_an_edited_quote_row_makes_the_page_changed(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        rows = self.state_rows(run)
        for row in rows:
            if row["kind"] == "quote":
                row["offset"] += 1
        (self.run_dir(run) / "reads.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        edited = self.run_script("check", run)
        self.assertEqual(edited.returncode, 1)
        self.assertIn("unread pages 1 (group t1): changed since it was read", edited.stdout)

    def test_check_names_a_listed_session_whose_top_level_file_is_gone(self):
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub")])
        run, _ = self.start()
        (self.project / f"{SESSION}.jsonl").unlink()
        gone = self.run_script("check", run)
        self.assertEqual(gone.returncode, 1, gone.stderr)
        self.assertTrue(gone.stdout.startswith("INCOMPLETE: "))
        self.assertIn(f"{SESSION}.jsonl (top-level): gone from the disk since it was listed", gone.stdout)
        self.assertIn("agent-a1.jsonl (unknown agent type): unread pages 1 (group s1): not printed", gone.stdout)

    def test_stored_file_that_appears_after_list_is_read_from_the_disk_by_every_verb(self):
        name = "n.txt"
        rows = [user_row("hello"), result_row(PERSISTED.format(name=name))]
        run, _ = self.start(rows)
        stored = self.project / SESSION / "tool-results" / name
        stored.parent.mkdir(parents=True)
        stored.write_text(LONG_LINE + "\n")
        shown = self.run_script("show", run, f"{SESSION}.jsonl", "1")
        self.assertIn(f"[stored result {name}]\n{LONG_LINE}\n", shown.stdout)
        quoted = self.run_script("quote", run, f"{SESSION}.jsonl", "1", "--quote", LONG_LINE)
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.save_done(run)
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertTrue(checked.stdout.startswith("read 1 of 1 transcripts, 1 of 1 pages, every read page quoted"))

    def test_check_names_a_group_with_no_done_row_also_when_the_file_holds_a_mechanical_row(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        mechanical = {"record": "mechanical", "kind": "repeat", "harness": False, "line": "a printed line"}
        (self.run_dir(run) / "moments.jsonl").write_text(json.dumps(mechanical) + "\n")
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 1, checked.stdout)
        self.assertIn("group t1: no moments list is saved", checked.stdout)

    def test_moments_refuses_a_quote_off_its_page_and_saves_nothing(self):
        run, _ = self.start()
        good = self.moment_line()
        lines = good + self.moment_line(quote="q" * 40)
        refused = self.run_script("moments", run, "t1", stdin=lines)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertFalse((self.run_dir(run) / "moments.jsonl").exists())
        saved = self.run_script("moments", run, "t1", stdin=good)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        moments_file = self.run_dir(run) / "moments.jsonl"
        self.assertIn(LONG_LINE, moments_file.read_text())
        self.assertEqual(stat.S_IMODE(moments_file.stat().st_mode), 0o600)

    def moment_line(self, **changes):
        moment = {"kind": "repeat", "file": f"{SESSION}.jsonl", "page": 1, "row": 2, "times": "t", "target": "x",
                  "what": "w", "quote": LONG_LINE, **changes}
        return json.dumps(moment) + "\n"

    def test_a_run_moment_must_match_a_reader_moment_and_takes_no_page_or_done(self):
        run, _ = self.start()
        self.run_script("moments", run, "t1", stdin=self.moment_line())
        moments_file = self.run_dir(run) / "moments.jsonl"
        before = moments_file.read_text()
        for refused_line in (self.moment_line(page=None, quote="other " * 10), self.moment_line()):
            refused = self.run_script("moments", run, "run", stdin=refused_line)
            self.assertEqual(refused.returncode, 1, refused.stdout)
        with_done = self.run_script("moments", run, "run", "--done", stdin=self.moment_line(page=None))
        self.assertEqual(with_done.returncode, 1, with_done.stdout)
        self.assertEqual(moments_file.read_text(), before)
        accepted = self.run_script("moments", run, "run", stdin=self.moment_line(page=None))
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(len(moments_file.read_text().splitlines()), 2)

    def test_a_moment_on_a_page_of_another_group_or_with_a_null_page_is_refused(self):
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub"), assistant_row(SUB_LINE)])
        run, _ = self.start()
        wrong_group = self.run_script("moments", run, "s1", stdin=self.moment_line())
        self.assertEqual(wrong_group.returncode, 1, wrong_group.stdout)
        self.assertIn("group t1", wrong_group.stderr + wrong_group.stdout)
        null_page = self.run_script("moments", run, "t1", stdin=self.moment_line(page=None))
        self.assertEqual(null_page.returncode, 1, null_page.stdout)
        self.assertFalse((self.run_dir(run) / "moments.jsonl").exists())

    def test_done_is_refused_while_the_group_has_an_unread_page(self):
        run, _ = self.start()
        refused = self.run_script("moments", run, "t1", "--done")
        self.assertEqual(refused.returncode, 1, refused.stdout)
        moments_file = self.run_dir(run) / "moments.jsonl"
        self.assertFalse(moments_file.exists() and moments_file.read_text().strip())

    def test_check_prints_the_moments_and_kinds_lines_and_refuses_a_corrupt_file(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        self.run_script("moments", run, "t1", "--done", stdin=self.moment_line())
        self.run_script("moments", run, "run", stdin=self.moment_line(page=None))
        moments_file = self.run_dir(run) / "moments.jsonl"
        for harness in (False, True):
            mechanical = {"record": "mechanical", "kind": "repeat", "harness": harness, "line": "a line"}
            with moments_file.open("a") as handle:
                handle.write(json.dumps(mechanical) + "\n")
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertIn(f"moments: {moments_file}: t1 1, run 1", checked.stdout)
        self.assertIn("kinds: repeat 2 (+1 mechanical); harness 1", checked.stdout)
        with moments_file.open("a") as handle:
            handle.write(json.dumps({"record": "bogus"}) + "\n")
        corrupt = self.run_script("check", run)
        self.assertNotEqual(corrupt.returncode, 0)
        self.assertIn(f"{moments_file} line 6", corrupt.stdout + corrupt.stderr)

    def test_check_lists_toolkit_steering_files_and_steering_holds_an_answer_for_each_long_one(self):
        home = pathlib.Path(self.tmp.name) / "home"
        skill_dir = home / "dotfiles" / "claude" / ".claude" / "skills" / "demo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("line\n" * 5)
        (home / "dotfiles" / "CLAUDE.md").write_text("line\n" * 160)
        agents_dir = home / "dotfiles" / "claude" / ".claude" / "agents"
        agents_dir.mkdir()
        (agents_dir / "demo.md").write_text("line\n" * 3)
        (home / "proj").mkdir()
        (home / "proj" / "CLAUDE.md").write_text("line\n" * 160)
        stamp = "2026-11-29T10:00:00.000Z"
        attachments = [
            {"type": "attachment", "timestamp": stamp, "attachment": {
                "type": "invoked_skills",
                "skills": [{"name": "demo", "path": "userSettings:demo",
                            "content": f"Base directory for this skill: {skill_dir}\nbody"}]}},
            {"type": "attachment", "timestamp": stamp, "attachment": {
                "type": "nested_memory", "path": str(home / "dotfiles-x" / "CLAUDE.md")}},
            {"type": "attachment", "timestamp": stamp, "attachment": {
                "type": "instructions", "files": [{"path": str(home / "proj" / "CLAUDE.md")},
                                          {"path": str(agents_dir / "demo.md")}]}},
        ]
        env = {**self.env, "HOME": str(home)}
        run, _ = self.start([*attachments, user_row(LONG_LINE)])
        before_check = self.run_script("steering", run, env=env)
        self.assertEqual(before_check.returncode, 1, before_check.stdout)
        self.assertIn(f"check {run}", before_check.stderr + before_check.stdout)
        unread = self.run_script("check", run, env=env)
        self.assertEqual(unread.returncode, 1, unread.stdout)
        self.assertNotIn("steering files loaded", unread.stdout)
        self.assertFalse((self.run_dir(run) / "steering.json").exists())
        self.run_script("next", run, "t1", env=env)
        self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        self.save_done(run, env=env)
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertIn("steering files loaded: 3, 1 over 150 lines", checked.stdout)
        self.assertIn(f"{agents_dir / 'demo.md'}: 3 lines", checked.stdout)
        self.assertIn(f"{home / 'dotfiles' / 'CLAUDE.md'}: 160 lines, OVER 150", checked.stdout)
        self.assertIn(f"{skill_dir / 'SKILL.md'}: 5 lines", checked.stdout)
        self.assertNotIn(str(home / "proj"), checked.stdout)
        target = str(home / "dotfiles" / "CLAUDE.md")
        short = self.run_script("steering", run, env=env)
        self.assertEqual(short.returncode, 1, short.stdout)
        self.assertIn("0 of 1 marked files answered", short.stdout)
        past_end = json.dumps({"file": target, "check_lines": [161], "no_op_lines": []})
        refused = self.run_script("steering", run, stdin=past_end + "\n", env=env)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("161", refused.stderr + refused.stdout)
        self.assertIn("160", refused.stderr + refused.stdout)
        still_short = self.run_script("steering", run, env=env)
        self.assertIn("0 of 1 marked files answered", still_short.stdout)
        answer = json.dumps({"file": target, "check_lines": [12, 40], "no_op_lines": [88]})
        saved = self.run_script("steering", run, stdin=answer + "\n", env=env)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertIn("1 of 1 marked files answered", saved.stdout)
        self.assertIn(f"{target}: check lines 12, 40; no-ops 88", saved.stdout)
        last_line = json.dumps({"file": target, "check_lines": [160], "no_op_lines": []})
        self.run_script("steering", run, stdin=last_line + "\n", env=env)
        (home / "dotfiles" / "CLAUDE.md").write_text("line\n" * 155)
        edited = self.run_script("steering", run, env=env)
        self.assertEqual(edited.returncode, 1, edited.stdout)
        self.assertIn("0 of 1 marked files answered", edited.stdout)

    def test_steering_refuses_a_partial_or_malformed_answer_and_saves_nothing(self):
        home = pathlib.Path(self.tmp.name) / "home"
        (home / "dotfiles").mkdir(parents=True)
        target = home / "dotfiles" / "CLAUDE.md"
        target.write_text("line\n" * 160)
        row = {"type": "attachment", "timestamp": "2026-11-29T10:00:00.000Z",
               "attachment": {"type": "nested_memory", "path": str(target)}}
        env = {**self.env, "HOME": str(home)}
        run, _ = self.start([row, user_row(LONG_LINE)])
        self.run_script("next", run, "t1", env=env)
        self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        self.save_done(run, env=env)
        self.run_script("check", run, env=env)
        good = {"file": str(target), "check_lines": [12]}
        refusals = {
            "unknown key": json.dumps({"file": str(target), "check_line": [12], "no_op_lines": [3]}),
            "file not text": json.dumps({"file": [str(target)], "none": True}),
            "none not boolean": json.dumps({"file": str(target), "none": "yes", "check_lines": [1]}),
            "file twice": json.dumps(good) + "\n" + json.dumps(good),
        }
        for name, stdin in refusals.items():
            with self.subTest(name):
                refused = self.run_script("steering", run, stdin=stdin + "\n", env=env)
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertNotIn("Traceback", refused.stderr)
        empty = self.run_script("steering", run, env=env)
        self.assertIn("0 of 1 marked files answered", empty.stdout)

    def test_a_moment_saved_twice_is_written_once(self):
        run, _ = self.start()
        self.run_script("moments", run, "t1", stdin=self.moment_line())
        self.run_script("moments", run, "t1", stdin=self.moment_line())
        moments_file = self.run_dir(run) / "moments.jsonl"
        self.assertEqual(len(moments_file.read_text().splitlines()), 1)

    # ---- state and output ----------------------------------------------------------------------------------------

    def test_closed_stdout_records_no_print(self):
        run, _ = self.start()
        closed = subprocess.run(f'"{sys.executable}" "{SCRIPT}" next {run} t1 >&-', shell=True, env=self.env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(closed.returncode, 1)
        self.assertIn("stdout could not be written; the print is not recorded", closed.stderr)
        reads = self.run_dir(run) / "reads.jsonl"
        self.assertFalse(reads.exists() and reads.read_text().strip())

    def test_closed_stdout_on_list_says_so_and_saves_the_run(self):
        self.write(f"{SESSION}.jsonl", [user_row("hello")])
        closed = subprocess.run(f'"{sys.executable}" "{SCRIPT}" list {SESSION} >&-', shell=True, env=self.env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(closed.returncode, 1)
        self.assertIn("stdout could not be written; the list is not shown (the run is saved)", closed.stderr)
        saved = list((self.state / "hillclimb-reads").iterdir())
        self.assertEqual(len(saved), 1)
        self.assertTrue((saved[0] / "run.json").exists())

    def test_state_holds_hashes_and_offsets_never_text(self):
        run, _ = self.start()
        self.run_script("next", run, "t1")
        self.run_script("next", run, "t1", "--quote", LONG_LINE)
        for file in self.run_dir(run).iterdir():
            self.assertNotIn(LONG_LINE, file.read_text())
        printed, quoted = self.state_rows(run)
        item = f"transcript:-proj/{SESSION}.jsonl"
        self.assertEqual((printed["kind"], printed["item"], printed["page"]), ("print", item, 1))
        self.assertRegex(printed["hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(set(quoted), {"kind", "item", "page", "page_hash", "offset", "length", "hash"})
        self.assertEqual(quoted["page_hash"], printed["hash"])
        self.assertEqual(quoted["length"], len(LONG_LINE))
        self.assertEqual(quoted["hash"], hashlib.sha256(LONG_LINE.encode()).hexdigest())
        self.assertGreater(quoted["offset"], 0)

    def test_help_states_what_a_read_shows(self):
        text = self.run_script("--help").stdout
        self.assertIn("reached a reader, not that it was understood", text)

    def test_projects_folder_unchanged_by_every_verb(self):
        self.write(f"{SESSION}/subagents/agent-a1.jsonl", [user_row("sub")])
        before = self.project_files()
        run, _ = self.start()
        before[str(self.project / f"{SESSION}.jsonl")] = (self.project / f"{SESSION}.jsonl").read_bytes()
        verbs = [("list", "--run", run), ("next", run, "t1"), ("next", run, "t1", "--quote", LONG_LINE),
                 ("show", run, f"{SESSION}.jsonl", "1"), ("quote", run, f"{SESSION}.jsonl", "1", "--quote", LONG_LINE),
                 ("check", run)]
        for verb in verbs:
            self.run_script(*verb)
            self.assertEqual(self.project_files(), before, f"after {verb[0]}")

    def test_mid_transcript_group_prints_earlier_pages_header_line(self):
        # 10 pages (~25k chars per turn across 10 turns) splits across t1 and t2.
        rows = []
        for turn in range(1, 11):
            body = f"turn-{turn:02d}-" + ("x" * 100 + "\n") * 230
            rows.append(user_row(f"prompt {turn} " + body, stamp=f"2026-11-29T10:{turn:02d}:00.000Z"))
        run, listed = self.start(rows)
        self.assertIn("group t2:", listed.stdout)
        second = self.run_script("next", run, "t2")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("mid-transcript group: starts at page ", second.stdout)
        self.assertIn("earlier pages 1-", second.stdout)

    def test_check_passes_without_opening_shared_group(self):
        run, saved, _sessions = self.shared_run()
        self.assertIn("shared1", saved["groups"])
        for group, ranges in saved["groups"].items():
            if group.startswith("shared"):
                continue
            pages = sum(last - first + 1 for _item, first, last in ranges)
            shown = self.run_script("next", run, group)
            for _page in range(pages):
                body_lines = [line for line in shown.stdout.splitlines() if not line.startswith("===")]
                shown = self.run_script("next", run, group, "--quote", body_lines[-1][-40:])
                self.assertEqual(shown.returncode, 0, shown.stderr)
            self.save_done(run, group)
        checked = self.run_script("check", run)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_next_prints_group_done_only_after_last_page_and_check_flags_unprinted(self):
        rows = [user_row(f"page-marker-{index}-" + ("y" * 100 + "\n") * 230, stamp=stamp_at(index))
                for index in range(1, 5)]
        run, listed = self.start(rows)
        total = self.page_total(listed)
        self.assertGreaterEqual(total, 4)
        shown = self.run_script("next", run, "t1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        for _page_number in range(1, total):
            self.assertNotIn("was read", shown.stdout)
            self.assertNotIn("is done", shown.stdout)
            checked = self.run_script("check", run)
            self.assertEqual(checked.returncode, 1)
            self.assertIn("not printed", checked.stdout)
            body_lines = [line for line in shown.stdout.splitlines() if line and not line.startswith("===")]
            shown = self.run_script("next", run, "t1", "--quote", body_lines[-1][-40:])
            self.assertEqual(shown.returncode, 0, shown.stderr)
        final_lines = [line for line in shown.stdout.splitlines() if line and not line.startswith("===")]
        done = self.run_script("next", run, "t1", "--quote", final_lines[-1][-40:])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("every page of group t1 was read", done.stdout)

    def test_base64_blob_row_renders_as_quotable_placeholder(self):
        import base64

        payload = base64.b64encode(bytes(range(256)) * 20).decode("ascii")
        rows = [user_row("render screenshot"), result_row(payload, stamp_at(1))]
        run, _listed = self.start(rows)
        shown = self.run_script("next", run, "t1")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertNotIn(payload[:100], shown.stdout)
        placeholder = re.search(r"\[base64 payload, \d+ bytes, not printed\]", shown.stdout)
        self.assertIsNotNone(placeholder, shown.stdout)
        quoted = self.run_script("next", run, "t1", "--quote", placeholder.group(0))
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.assertIn("every page of group t1 was read", quoted.stdout)

    def test_agy_check_lists_steering_files_and_verifies_generic_reader_prints(self):
        root = pathlib.Path(self.tmp.name)
        fake_home = root / "agy-home"
        skill_file = fake_home / "dotfiles" / "claude" / ".claude" / "skills" / "hillclimb" / "SKILL.md"
        tao_file = fake_home / "agent-evals" / "TAO.md"
        proposal_file = fake_home / "agent-evals" / "proposals" / "design.md"
        for path, lines in ((skill_file, 10), (tao_file, 12), (proposal_file, 200)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("line\n" * lines)

        brain = root / "agy-brain"
        main_id = "f98582d6-431f-4729-9c98-ed1043644b55"
        reader_id = "aaaaaaaa-1111-4111-8111-111111111111"
        main_log = brain / main_id / ".system_generated" / "logs" / "transcript.jsonl"
        reader_log = brain / reader_id / ".system_generated" / "logs" / "transcript.jsonl"
        main_log.parent.mkdir(parents=True, exist_ok=True)
        reader_log.parent.mkdir(parents=True, exist_ok=True)

        main_log.write_text("\n".join(json.dumps(row) for row in (
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-12-07T01:00:00Z",
             "content": f"The path to the skill file is:\n{skill_file}\nHere are its contents:\n{LONG_LINE}"},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-07T01:01:00Z",
             "model": "gemini-4-neon", "input_tokens": 10, "cache_read_tokens": 0, "output_tokens": 5,
             "tool_calls": [
                 {"name": "read_file", "args": {"Path": json.dumps(str(tao_file))}},
                 {"name": "read_file", "args": {"Path": json.dumps(str(proposal_file))}},
                 {"name": "invoke_subagent", "args": {"Role": '"Reader t1"'}},
             ]},
            {"step_index": 2, "type": "GENERIC", "created_at": "2026-12-07T01:01:05Z",
             "content": f'Created the following subagent: {{"conversationId": "{reader_id}"}}'},
        )) + "\n")

        env = {**self.env, "HOME": str(fake_home), "AGY_BRAIN_DIR": str(brain)}
        listed = self.run_script("list", main_id, "--until", "2026-12-07T01:01:30Z", env=env)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        run = listed.stdout.split()[1]
        shown = self.run_script("next", run, "t1", env=env)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        print_match = re.search(r"print ([0-9a-f]+)", shown.stdout)
        self.assertIsNotNone(print_match, shown.stdout)
        reader_log.write_text(json.dumps({
            "step_index": 0, "type": "GENERIC", "created_at": "2026-12-07T01:02:00Z",
            "content": f"=== page 1 of 1 (print {print_match.group(1)}) ===",
        }) + "\n")

        quoted = self.run_script("next", run, "t1", "--quote", LONG_LINE, env=env)
        self.assertEqual(quoted.returncode, 0, quoted.stderr)
        self.save_done(run, "t1", env=env)
        checked = self.run_script("check", run, env=env)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("steering files loaded: 2, 0 over 150 lines", checked.stdout)
        self.assertIn(str(skill_file.resolve()), checked.stdout)
        self.assertIn(str(tao_file.resolve()), checked.stdout)
        self.assertNotIn(str(proposal_file.resolve()), checked.stdout)
        self.assertNotIn("no look at their reader", checked.stdout)


if __name__ == "__main__":
    unittest.main()
