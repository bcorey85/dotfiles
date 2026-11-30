"""Checks for plan_ban_check.py: each literal `! rg` item of an open phase runs on a copy of the plan's base tree, and
a hit in a file no phase lists fails `plan_check.py check`. Verdicts are read at the command, on real git repos.

Set PLAN_BAN_CHECK_SCRIPT to run against another copy, such as a staged one."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("PLAN_BAN_CHECK_SCRIPT") or toolkit_paths.CODE_DIR / "plan_ban_check.py")
PLAN_CHECK = SCRIPT.parent / "plan_check.py"
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(1, str(toolkit_paths.LIB_DIR))
import plan_ban_check  # noqa: E402
import plan_base  # noqa: E402
import plan_format  # noqa: E402

NOT_RUN = "ban not run on the base tree"
NOT_READ = "base tree not read"
EXPORT_LINE = "export { Thing } from './thing'\n"
BASE_FILES = {
    "src/index.ts": EXPORT_LINE,
    "src/thing.ts": "export const Thing = 1\n",
    "docs/guide.md": "Thing is documented\n",
    "README.md": "Thing readme\n",
    "docs/README.md": "docs readme\n",
    "app/[id]/page.tsx": "Thing page\n",
    "lib/x.py": "Thing = 1\n",
}


def git(repo, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def write_files(repo, files):
    for name, text in files.items():
        target = pathlib.Path(repo) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)


def phase_text(number, title, files, items):
    entry = f"**Files**: {files}\n\n" if files else ""
    item_lines = "".join(f"- [ ] **Check**: item - {item}\n" for item in items)
    return (f"## Phase {number}: {title}\n\n### Changes Required:\n\n{entry}"
            f"#### Automated Verification:\n\n{item_lines}\n")


def plan_text(first, second=("", ()), second_mark=" ", second_title="Second"):
    """A two-phase plan. `first` and `second` are (files text, items); the second phase is open unless
    `second_mark` is x."""
    status = ("## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n"
              f"- [{second_mark}] Phase 2: {second_title} (risk: low)\n\n")
    return status + phase_text(1, "First", *first) + phase_text(2, second_title, *second)


class BanCheckCase(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        root = pathlib.Path(base.name).resolve()
        self.repo = root / "repo"
        self.plan_folder = root / "plan"
        self.scratch = root / "scratch"
        self.marker = root / "marker"
        for folder in (self.repo, self.plan_folder, self.scratch):
            folder.mkdir()
        git(self.repo, "init", "-q")
        self.plan = self.plan_folder / "spec.md"

    def commit_base(self, files=None):
        write_files(self.repo, BASE_FILES if files is None else files)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")

    def check(self, text, env=None, cwd=None, plan=None):
        target = plan or self.plan
        target.write_text(text)
        merged = {**os.environ, **(env or {})}
        return subprocess.run([sys.executable, str(PLAN_CHECK), "check", str(target)], cwd=cwd or self.repo,
                              capture_output=True, text=True, check=False, env=merged)

    def ban_plan(self, command, files="`src/thing.ts`", second=("", ())):
        return plan_text((files, [f"`! rg {command}`"]), second)


class BanHitTest(BanCheckCase):
    def test_a_hit_in_an_unlisted_file_fails_and_names_it(self):
        self.commit_base()

        done = self.check(self.ban_plan("-n Thing src"))

        base_id = git(self.repo, "rev-parse", "HEAD")[:12]
        expected = (f"{self.plan}:14: `rg -n Thing src` matches `src/index.ts` in the base tree ({base_id}), and no "
                    "phase's File entries name them. List each file in the phase that removes the match, or narrow "
                    "the command.\n")
        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertEqual(expected, done.stdout)

    def test_a_hit_in_a_file_some_phase_lists_passes(self):
        self.commit_base()
        wrapped_first = ("`src/thing.ts`,\n`src/index.ts`", ["`! rg -n Thing src`"])
        listed = {
            "an open phase": plan_text(("`src/thing.ts`", ["`! rg -n Thing src`"]), ("`src/index.ts`", ())),
            "a done phase": plan_text(("`src/thing.ts`", ["`! rg -n Thing src`"]), ("`src/index.ts`", ()), "x"),
            "a folder": self.ban_plan("-n Thing src", "`src/`"),
            "a glob": self.ban_plan("-n Thing src", "`src/*.ts`"),
            "a wrapped line": plan_text(wrapped_first),
        }
        for name, text in listed.items():
            with self.subTest(listed_by=name):
                done = self.check(text)

                self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_list_bullet_naming_two_files_lists_both(self):
        self.commit_base()
        bullets = {
            "a comma": "\n- `src/thing.ts`, `src/index.ts`: delete `Thing`",
            "an and": "\n- `src/index.ts` and `src/thing.ts`: delete `Thing`",
            "a wrapped bullet": "\n- `src/thing.ts`,\n  `src/index.ts`: delete `Thing`",
        }
        for name, files in bullets.items():
            with self.subTest(bullet=name):
                done = self.check(self.ban_plan("-n Thing src", files))

                self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_lone_star_in_prose_does_not_list_the_whole_tree(self):
        self.commit_base()
        files = "`src/thing.ts`, and every `*` of it"

        done = self.check(self.ban_plan("-n Thing src", files))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn("`src/index.ts`", done.stdout)

    def test_a_shortened_listing_does_not_name_a_file_of_another_folder(self):
        self.commit_base()

        unlisted = self.check(self.ban_plan("-n Thing README.md", "`docs/README.md`"))
        listed = self.check(self.ban_plan("-n Thing 'app/[id]/page.tsx'", "`app/[id]/page.tsx`"))

        self.assertEqual(1, unlisted.returncode, unlisted.stdout)
        self.assertIn("`README.md`", unlisted.stdout)
        self.assertEqual((0, ""), (listed.returncode, listed.stdout), listed.stderr)

    def test_a_worded_search_ban_with_the_same_hit_prints_nothing(self):
        self.commit_base()
        text = plan_text(("`src/thing.ts`", ["`rg -n Thing src` finds nothing outside the listed files"]))

        done = self.check(text)

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_done_phase_and_a_closing_phase_are_skipped(self):
        self.commit_base()
        ban = "`! rg -n Thing src`"
        done_second = plan_text(("`src/thing.ts`", ()), ("", [ban]), "x")
        closing = plan_text(("`src/thing.ts`", ()), ("", [ban]), " ", "Refactor pass - /refactor cleanup sweep")

        for name, text in (("done", done_second), ("closing", closing)):
            with self.subTest(phase=name):
                finished = self.check(text)

                self.assertEqual((0, ""), (finished.returncode, finished.stdout), finished.stderr)

    def test_a_repo_with_no_item_runs_no_git_and_prints_nothing(self):
        text = plan_text(("`src/thing.ts`", ["`rg -n Thing src` finds nothing"]))

        done = self.check(text)

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)


class BanOptionsTest(BanCheckCase):
    def test_each_option_shape_finds_the_hit(self):
        self.commit_base()
        commands = ["-qn Thing src", "-c Thing src", "-e Thing -e Nope src", "-- Thing src", "Thing",
                    "Thing src # note", "-g '*.ts' Thing src", "--glob '*.ts' Thing src"]
        for command in commands:
            with self.subTest(command=command):
                done = self.check(self.ban_plan(command, "`lib/x.py`"))

                self.assertEqual(1, done.returncode, done.stdout + done.stderr)
                self.assertIn("`src/index.ts`", done.stdout)

    def test_every_allowlisted_option_runs_and_finds_the_hit(self):
        self.commit_base()
        flags = ["-q", "--quiet", "-n", "--line-number", "-N", "--no-line-number", "-i", "--ignore-case", "-s",
                 "--case-sensitive", "-S", "--smart-case", "-w", "--word-regexp", "-F", "--fixed-strings", "-U",
                 "--multiline", "--multiline-dotall", "-P", "--pcre2", "-l", "--files-with-matches", "-c", "--count",
                 "-o", "--only-matching", "-H", "--with-filename", "-I", "--no-filename", "--no-heading",
                 "--hidden", "-."]
        commands = {flag: f"{flag} Thing src" for flag in flags}
        commands.update({"-x": "-x '.*Thing.*' src", "--line-regexp": "--line-regexp '.*Thing.*' src",
                         "-e": "-e Thing src", "--regexp": "--regexp Thing src", "-g": "-g '*.ts' Thing src",
                         "--glob": "--glob '*.ts' Thing src", "--iglob": "--iglob '*.TS' Thing src",
                         "-t": "-t ts Thing src", "--type": "--type ts Thing src",
                         "-T": "-T md Thing src", "--type-not": "--type-not md Thing src"})
        for option, command in commands.items():
            with self.subTest(option=option):
                done = self.check(self.ban_plan(command, "`lib/x.py`"))

                base_id = git(self.repo, "rev-parse", "HEAD")[:12]
                expected = (f"{self.plan}:14: `rg {command}` matches `src/index.ts`, `src/thing.ts` in the base tree "
                            f"({base_id}), and no phase's File entries name them. List each file in the phase that "
                            "removes the match, or narrow the command.\n")
                self.assertEqual(1, done.returncode, done.stdout + done.stderr)
                self.assertEqual(expected, done.stdout)
                self.assertNotIn(NOT_RUN, done.stdout)

    def test_the_same_file_hit_by_two_bans_gives_one_row_per_item_at_its_own_line(self):
        self.commit_base()
        text = plan_text(("`src/thing.ts`", ["`! rg -n Thing src`", "`! rg -n export src`"]))

        done = self.check(text)

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        rows = done.stdout.splitlines()
        self.assertEqual(2, len(rows), done.stdout)
        self.assertTrue(rows[0].startswith(f"{self.plan}:14: `rg -n Thing src` matches `src/index.ts`"), rows[0])
        self.assertTrue(rows[1].startswith(f"{self.plan}:15: `rg -n export src` matches `src/index.ts`"), rows[1])

    def test_an_empty_repo_tree_gives_no_hit_and_no_row(self):
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "base")

        done = self.check(self.ban_plan("-n Thing src"))

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_negated_glob_leaves_a_hit_out_with_or_without_an_equals_sign(self):
        self.commit_base()
        for command in ("-g=!docs Thing", "-g '!docs' Thing"):
            with self.subTest(command=command):
                done = self.check(self.ban_plan(command, "`lib/x.py`"))

                self.assertEqual(1, done.returncode, done.stdout)
                self.assertNotIn("`docs/guide.md`", done.stdout)
                self.assertIn("`src/index.ts`", done.stdout)

    def test_a_glob_with_a_quoted_equals_value_keeps_its_hit(self):
        self.commit_base()

        done = self.check(self.ban_plan("-g='*.py' Thing"))

        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("`lib/x.py`", done.stdout)
        self.assertNotIn("`src/index.ts`", done.stdout)

    def test_a_path_the_plan_creates_gives_no_row(self):
        self.commit_base()

        done = self.check(self.ban_plan("Thing newdir"))

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_path_the_plan_creates_is_dropped_and_the_others_are_searched(self):
        self.commit_base()

        done = self.check(self.ban_plan("Thing src newdir"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn("`src/index.ts`", done.stdout)
        self.assertNotIn("newdir", done.stdout.split("matches", 1)[1])

    def test_a_ban_with_no_match_passes_silently(self):
        self.commit_base()

        done = self.check(self.ban_plan("NoSuchWordAnywhere src"))

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_path_not_in_normal_form_names_the_listed_file(self):
        self.commit_base()
        for command in ("Thing src/.", "Thing src//", "Thing ././src", "Thing src/./index.ts"):
            with self.subTest(command=command):
                done = self.check(self.ban_plan(command, "`src/thing.ts`"))

                self.assertEqual(1, done.returncode, done.stdout + done.stderr)
                lines = done.stdout.splitlines()
                self.assertEqual(1, len(lines), done.stdout)
                self.assertIn("matches `src/index.ts` in the base tree", done.stdout)
                named = done.stdout.split("matches", 1)[1]
                self.assertNotIn("./", named)
                self.assertNotIn("//", named)

    def test_six_unlisted_files_name_five_and_count_the_rest(self):
        many = {f"many/f{number}.txt": "Thing\n" for number in range(6)}
        self.commit_base({**BASE_FILES, **many})

        done = self.check(self.ban_plan("Thing many"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertEqual(5, done.stdout.count("`many/f"), done.stdout)
        self.assertIn("and 1 more", done.stdout)

    def test_a_hit_on_a_command_with_a_control_character_prints_it_escaped(self):
        self.commit_base({**BASE_FILES, "src/esc.txt": "Th\x1bing\n"})

        done = self.check(self.ban_plan("-F 'Th\x1bing' src"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertNotIn("\x1b", done.stdout)
        self.assertIn("Th\\x1bing", done.stdout)

    def test_an_item_tagged_agent_run_or_ci_verified_is_run_like_any_other(self):
        self.commit_base()
        for tag in ("Agent-run", "CI-verified", "human-only"):
            with self.subTest(tag=tag):
                text = plan_text(("`src/thing.ts`", ["in the built image - `! rg Thing src`"]))
                text = text.replace("**Check**: item - ", f"**{tag}**: ")

                done = self.check(text)

                self.assertEqual(1, done.returncode, done.stdout + done.stderr)
                self.assertIn("matches `src/index.ts` in the base tree", done.stdout)

    def test_an_n_a_item_naming_a_ban_is_not_run(self):
        self.commit_base()
        skipped = plan_text(("`src/thing.ts`", ["N/A - `! rg Thing README.md` moved to phase 3"]))
        skipped = skipped.replace("**Check**: item - N/A", "N/A")

        done = self.check(skipped)

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_none_item_naming_a_ban_is_not_run(self):
        self.commit_base()
        skipped = plan_text(("`src/thing.ts`", ["None - `! rg Thing README.md` moved to phase 3"]))
        skipped = skipped.replace("**Check**: item - None", "None")

        done = self.check(skipped)

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_only_a_span_that_starts_with_a_ban_is_taken(self):
        cases = {"- [ ] `ls` then `! rg Thing src`": "rg Thing src", "- [ ] `!rg Thing src`": None,
                 "- [ ] `rg Thing src`": None, "- [ ] `! rg A src` and `! rg B src`": "rg A src"}
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(expected, plan_ban_check.ban_command(line))


class BanNotRunTest(BanCheckCase):
    def setUp(self):
        super().setUp()
        script = f"#!/bin/sh\necho ran > {self.marker}\ncat \"$1\"\n"
        self.commit_base({**BASE_FILES, "pre.sh": script, "pats.txt": "Thing\n"})
        os.symlink("src", self.repo / "link")
        git(self.repo, "add", "link")
        git(self.repo, "commit", "-q", "-m", "link")

    def assert_not_run(self, command, reason):
        done = self.check(self.ban_plan(command))

        lines = done.stdout.splitlines()
        self.assertEqual((0, 1), (done.returncode, len(lines)), done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith(f"{self.plan}:14: "), done.stdout)
        self.assertIn(NOT_RUN, done.stdout)
        self.assertIn(reason, done.stdout)
        self.assertFalse(self.marker.exists(), f"a program ran for {command}")
        return done

    def test_a_not_run_line_is_the_whole_row(self):
        done = self.assert_not_run("--pre ./pre.sh Thing src", "option `--pre` is not on the allowlist")

        expected = (f"{self.plan}:14: ban not run on the base tree: `rg --pre ./pre.sh Thing src`: "
                    "option `--pre` is not on the allowlist\n")
        self.assertEqual(expected, done.stdout)

    def test_a_program_running_or_unlisted_option_is_not_run(self):
        cases = [("--pre ./pre.sh Thing src", "option `--pre` is not on the allowlist"),
                 ("--pre-glob '*.ts' Thing src", "option `--pre-glob` is not on the allowlist"),
                 ("--hostname-bin ./pre.sh Thing src", "option `--hostname-bin` is not on the allowlist"),
                 ("-z Thing src", "option `-z` is not on the allowlist"),
                 ("-f pats.txt src", "option `-f` is not on the allowlist"),
                 ("--files src", "option `--files` is not on the allowlist"),
                 ("--json Thing src", "option `--json` is not on the allowlist"),
                 ("--hidden=x Thing src", "option `--hidden` is not on the allowlist"),
                 ("--search-zip Thing src", "option `--search-zip` is not on the allowlist"),
                 ("Thing src -g", "an option lacks its value"),
                 ("-n", "no pattern")]
        for command, reason in cases:
            with self.subTest(command=command):
                self.assert_not_run(command, reason)

    def test_a_shell_operator_or_expansion_is_not_run(self):
        shell = "a shell operator, redirection, expansion or backslash-escaped operator character"
        cases = ["Thing src | wc -l", f"$(touch {self.marker}) src", "Thing $HOME", "Thing src > out.txt",
                 "Thing src && ls", "'a\\|b' src", "Thing src/*", '"\\$HOME" src', '-F "\\$HOME" src',
                 "Thing src)", "Thing src )", "Thing src }", "Thing src}", "Thing src src}"]
        for command in cases:
            with self.subTest(command=command):
                self.assert_not_run(command, shell)

    def test_a_quoted_parenthesis_or_brace_still_runs(self):
        self.commit_base({**BASE_FILES, "src/quoted.txt": "Thing( Thing)\n"})
        for command in ["-F 'Thing(' src", '-F "Thing)" src', "-F '} from' src"]:
            with self.subTest(command=command):
                done = self.check(self.ban_plan(command))

                self.assertEqual(1, done.returncode, done.stdout + done.stderr)
                self.assertIn("in the base tree", done.stdout)
                self.assertNotIn(NOT_RUN, done.stdout)

    def test_a_backslash_dollar_inside_single_quotes_still_runs(self):
        done = self.check(self.ban_plan("'\\$HOME' src"))

        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)

    def test_a_non_shell_space_after_rg_is_not_run(self):
        text = plan_text(("`src/thing.ts`", ["`! rg\u00a0Thing src README.md`"]))
        done = self.check(text)

        lines = done.stdout.splitlines()
        self.assertEqual((0, 1), (done.returncode, len(lines)), done.stdout + done.stderr)
        self.assertIn(NOT_RUN, done.stdout)

    def test_an_empty_path_is_not_run(self):
        self.assert_not_run('Thing ""', "a path is empty")

    def test_a_nul_character_in_the_command_is_not_run_and_prints_escaped(self):
        done = self.check(self.ban_plan('"a\0b" src'))

        lines = done.stdout.splitlines()
        self.assertEqual((0, 1), (done.returncode, len(lines)), done.stdout + done.stderr)
        self.assertIn(NOT_RUN, done.stdout)
        self.assertNotIn("\0", done.stdout)

    def test_a_path_that_leaves_the_tree_is_not_run(self):
        reason = "is absolute, leaves the tree or names a symlink"
        for command in ("Thing /etc", "Thing ..", "Thing src/../..", "Thing link", "Thing link/index.ts",
                        "Thing '~'", "Thing '~/x'"):
            with self.subTest(command=command):
                self.assert_not_run(command, reason)


class BanDamageTest(BanCheckCase):
    def assert_one_line(self, done, expected, plan=None):
        lines = done.stdout.splitlines()
        self.assertEqual((0, 1), (done.returncode, len(lines)), done.stdout + done.stderr)
        self.assertIn(expected, done.stdout)
        self.assertTrue(done.stdout.startswith(f"{plan or self.plan}:"), done.stdout)

    def test_rg_that_cannot_start_is_one_line_and_no_failure(self):
        self.commit_base()
        bin_folder = self.scratch / "bin"
        bin_folder.mkdir()
        os.symlink(shutil.which("git"), bin_folder / "git")
        # The plan check wants `rg` on PATH; an interpreter that does not exist makes the exec fail like a missing rg.
        broken_rg = bin_folder / "rg"
        broken_rg.write_text("#!/nonexistent/interpreter\n")
        broken_rg.chmod(0o755)

        done = self.check(self.ban_plan("-n Thing src"), env={"PATH": str(bin_folder)})

        self.assert_one_line(done, "cannot run rg")
        self.assertNotIn("matches", done.stdout)

    def test_rg_running_past_its_limit_is_not_run(self):
        timeout = subprocess.TimeoutExpired("rg", plan_ban_check.RG_TIMEOUT_SECONDS)
        with (mock.patch.object(plan_ban_check.script_utils.subprocess, "run", side_effect=timeout),
              self.assertRaises(plan_ban_check.NotRunError) as raised):
            plan_ban_check.search(["rg", "Thing"], str(self.scratch))

        self.assertIn("ran past 10 seconds", str(raised.exception))

    def test_an_rg_error_with_many_stderr_lines_gives_one_reason_line(self):
        self.commit_base()

        with self.assertRaises(plan_ban_check.NotRunError) as raised:
            plan_ban_check.search(["rg", "--no-config", "-e", "a(", "--", "src"], str(self.repo))

        message = str(raised.exception)
        lines = message.splitlines()
        self.assertEqual(1, len(lines), message)
        self.assertIn("failed", message)
        self.assertTrue(message.endswith("failed: rg: regex parse error:"), message)

    def test_a_hit_found_before_a_base_read_error_is_kept(self):
        self.commit_base()
        text = plan_text(("`src/thing.ts`", ["`! rg -n Thing src`", "`! rg -n Thing docs`"]))
        lines = text.splitlines()
        plan = plan_format.parse_plan_with_closing_phases(lines)
        real_search = plan_ban_check.search
        outcomes = [None, plan_ban_check.GitTreeError("base commit vanished")]

        def search_then_fail(argv, folder):
            outcome = outcomes.pop(0)
            if outcome is not None:
                raise outcome
            return real_search(argv, folder)

        with mock.patch.object(plan_ban_check, "search", side_effect=search_then_fail):
            plan_path = str(self.plan)
            base = plan_base.PlanBase(self.repo, plan_path)
            rows = plan_ban_check.ban_rows(lines, plan, plan_path, base)

        self.assertEqual(1, len(rows.failures), rows.failures)
        self.assertIn("`src/index.ts`", rows.failures[0])
        self.assertEqual(1, len(rows.not_read), rows.not_read)
        self.assertIn(NOT_READ, rows.not_read[0])
        self.assertIn("base tree not read: git read of the base: base commit vanished", rows.not_read[0])

    def test_a_failed_removal_of_the_copy_names_the_copy_and_keeps_the_failure_rows(self):
        self.commit_base()
        text = self.ban_plan("-n Thing src")
        lines = text.splitlines()
        plan = plan_format.parse_plan_with_closing_phases(lines)

        with mock.patch.object(tempfile.TemporaryDirectory, "cleanup", side_effect=OSError(16, "busy")):
            plan_path = str(self.plan)
            base = plan_base.PlanBase(self.repo, plan_path)
            rows = plan_ban_check.ban_rows(lines, plan, plan_path, base)

        self.assertEqual(1, len(rows.failures), rows.failures)
        self.assertEqual(1, len(rows.not_read), rows.not_read)
        self.assertIn(NOT_READ, rows.not_read[0])
        self.assertIn("copy of the base tree", rows.not_read[0])
        self.assertNotIn("git read of the base", rows.not_read[0])

    def test_a_bad_regex_is_one_line_and_passes_and_leaves_no_copy(self):
        self.commit_base()
        outer = self.scratch / "tmp"
        outer.mkdir()

        done = self.check(self.ban_plan("'a(' src"), env={"TMPDIR": str(outer)})

        self.assert_one_line(done, "failed: rg: regex parse error:")
        self.assertEqual([], list(outer.iterdir()))

    def test_a_repo_with_no_commit_is_one_line_and_passes(self):
        done = self.check(self.ban_plan("-n Thing src"))

        self.assert_one_line(done, NOT_READ)

    def test_a_plan_added_in_the_root_commit_is_one_line_and_passes(self):
        write_files(self.repo, BASE_FILES)
        committed = self.repo / "docs" / "spec.md"
        committed.write_text(self.ban_plan("-n Thing src"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "root")

        done = self.check(self.ban_plan("-n Thing src"), plan=committed)

        self.assert_one_line(done, NOT_READ, committed)

    def test_a_depth_one_clone_is_one_line_and_passes(self):
        write_files(self.repo, BASE_FILES)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "one")
        (self.repo / "docs" / "spec.md").write_text(self.ban_plan("-n Thing src"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "two")
        clone = self.scratch / "clone"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.repo}", str(clone)], check=True,
                       capture_output=True)

        cloned_plan = clone / "docs" / "spec.md"
        done = self.check(self.ban_plan("-n Thing src"), cwd=clone, plan=cloned_plan)

        self.assert_one_line(done, NOT_READ, cloned_plan)

    def test_a_deleted_blob_object_is_one_line_and_passes(self):
        self.commit_base()
        oid = git(self.repo, "rev-parse", "HEAD:lib/x.py")
        (self.repo / ".git" / "objects" / oid[:2] / oid[2:]).unlink()
        outer = self.scratch / "tmp"
        outer.mkdir()

        done = self.check(self.ban_plan("-n Thing src"), env={"TMPDIR": str(outer)})

        self.assert_one_line(done, NOT_READ)
        self.assertIn("copy of the base tree", done.stdout)
        self.assertEqual([], list(outer.iterdir()))


class BanCopyTest(BanCheckCase):
    def test_the_root_gitignore_applies_and_one_above_the_copy_does_not(self):
        self.commit_base({**BASE_FILES, ".gitignore": "ignored/\n", "ignored/x.txt": "Thing\n"})
        outer = self.scratch / "tmp"
        outer.mkdir()
        git(outer, "init", "-q")
        (outer / ".gitignore").write_text("*\n")

        done = self.check(self.ban_plan("Thing"), env={"TMPDIR": str(outer)})

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn("`src/index.ts`", done.stdout)
        self.assertNotIn("ignored/x.txt", done.stdout)

    def test_a_config_file_naming_a_preprocessor_is_not_read(self):
        script = f"#!/bin/sh\necho ran > {self.marker}\ncat \"$1\"\n"
        self.commit_base({**BASE_FILES, "pre.sh": script})
        config = self.scratch / "rgrc"
        config.write_text("--pre=./pre.sh\n")

        done = self.check(self.ban_plan("-n Thing src"), env={"RIPGREP_CONFIG_PATH": str(config)})

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertFalse(self.marker.exists())

    def test_no_temporary_copy_is_left_and_the_repo_stays_clean(self):
        self.commit_base()
        outer = self.scratch / "tmp"
        outer.mkdir()

        done = self.check(self.ban_plan("-n Thing src"), env={"TMPDIR": str(outer)})

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        left = list(outer.iterdir())
        self.assertEqual([], left)
        self.assertEqual("", git(self.repo, "status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
