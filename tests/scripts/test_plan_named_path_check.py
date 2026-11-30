"""Checks for plan_named_path_check.py: a path an open phase marks `(new` that the plan's base tree holds fails
`plan_check.py check`, unless an earlier phase lists it. Verdicts are read at the command, on real git repos.

Set PLAN_NAMED_PATH_CHECK_SCRIPT to run against another copy, such as a staged one."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("PLAN_NAMED_PATH_CHECK_SCRIPT")
                      or toolkit_paths.CODE_DIR / "plan_named_path_check.py")
PLAN_CHECK = SCRIPT.parent / "plan_check.py"
NOT_READ = "base tree not read"
BASE_FILES = {"src/widget.ts": "export const widget = 1\n", "other/thing.ts": "export const thing = 1\n"}


def git(repo, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def phase_text(number, title, files, body=""):
    entry = f"**Files**: {files}\n\n" if files else ""
    return f"## Phase {number}: {title}\n\n### Changes Required:\n\n{entry}{body}\n"


def plan_text(first, second=("", ""), second_mark=" ", first_mark=" "):
    """A two-phase plan. `first` and `second` are (files text, body); a phase is open unless its mark is x."""
    status = (f"## Phase Status\n\n- [{first_mark}] Phase 1: First (risk: low)\n"
              f"- [{second_mark}] Phase 2: Second (risk: low)\n\n")
    return status + phase_text(1, "First", *first) + phase_text(2, "Second", *second)


class NamedPathCase(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        root = pathlib.Path(base.name).resolve()
        self.repo = root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        self.plan = self.repo / "docs" / "spec.md"
        self.plan.parent.mkdir()

    def commit(self, files, message="base"):
        for name, text in files.items():
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def check(self, text):
        self.plan.write_text(text)
        return subprocess.run([sys.executable, str(PLAN_CHECK), "check", str(self.plan)], cwd=self.repo,
                              capture_output=True, text=True, check=False)

    def marked(self, mark, path="src/widget.ts", files="`src/other.ts`", second=("", "")):
        return plan_text((files, f"Add `{path}` {mark} for the widget.\n"), second)

    def assert_passes(self, done):
        self.assertEqual((0, ""), (done.returncode, done.stdout), done.stderr)


class MarkedNewPathTest(NamedPathCase):
    def test_an_existing_component_marked_new_fails_with_its_row(self):
        self.commit(BASE_FILES)

        done = self.check(self.marked("(new)"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertEqual(1, len(done.stdout.splitlines()), done.stdout)
        base_id = git(self.repo, "rev-parse", "HEAD")[:12]
        expected = (f"{self.plan}:12: `src/widget.ts` is marked (new) and exists in the base tree ({base_id}). "
                    "Remove the mark, or name the new file.\n")
        self.assertEqual(expected, done.stdout)

    def test_a_leading_dot_slash_is_cut_before_the_match(self):
        self.commit(BASE_FILES)

        done = self.check(self.marked("(new)", "./src/widget.ts"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn("`src/widget.ts` is marked (new)", done.stdout)

    def test_an_absent_path_marked_new_passes(self):
        self.commit(BASE_FILES)

        self.assert_passes(self.check(self.marked("(new)", "src/fresh.ts")))

    def test_each_looser_mark_on_an_existing_file_passes(self):
        self.commit(BASE_FILES)
        for mark in ("- new", "(create)", "(new copy)", "(new `Widget`)", "new"):
            with self.subTest(mark=mark):
                self.assert_passes(self.check(self.marked(mark)))

    def test_a_symbol_mark_in_an_existing_file_passes(self):
        self.commit(BASE_FILES)
        text = plan_text(("`src/widget.ts`", "Add `makeWidget` (new) to `src/widget.ts`.\n"))

        self.assert_passes(self.check(text))

    def test_the_same_basename_elsewhere_passes(self):
        self.commit(BASE_FILES)

        self.assert_passes(self.check(self.marked("(new)", "lib/widget.ts")))

    def test_a_mark_in_a_fence_a_done_phase_or_outside_a_phase_passes(self):
        self.commit(BASE_FILES)
        mark = "`src/widget.ts` (new)"
        fenced = plan_text(("`src/other.ts`", f"```\n{mark}\n```\n"))
        done_phase = plan_text(("`src/other.ts`", ""), ("`src/other.ts`", f"Add {mark}.\n"), "x")
        outside = f"Intro: {mark}.\n\n" + plan_text(("`src/other.ts`", ""))
        for name, text in (("fence", fenced), ("done phase", done_phase), ("outside", outside)):
            with self.subTest(place=name):
                self.assert_passes(self.check(text))

    def test_a_file_that_lands_after_the_plans_commit_passes(self):
        self.commit(BASE_FILES)
        text = self.marked("(new)", "src/fresh.ts")
        self.plan.write_text(text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "plan")
        self.commit({"src/fresh.ts": "export const fresh = 1\n"}, "lands")

        self.assert_passes(self.check(text))

    def test_a_plan_not_committed_is_compared_with_head(self):
        self.commit(BASE_FILES)
        self.commit({"src/fresh.ts": "export const fresh = 1\n"}, "head")

        done = self.check(self.marked("(new)", "src/fresh.ts"))

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)
        self.assertIn("`src/fresh.ts` is marked (new)", done.stdout)

    def test_a_mark_on_a_path_an_earlier_phase_names_passes_and_a_later_one_fails(self):
        self.commit({**BASE_FILES, "src/fresh.ts": "export const fresh = 1\n"})
        mark = "Add `src/fresh.ts` (new).\n"
        earlier = plan_text(("`src/fresh.ts`", ""), ("", mark))
        later = plan_text(("", mark), ("`src/fresh.ts`", ""))

        self.assert_passes(self.check(earlier))
        done = self.check(later)

        self.assertEqual(1, done.returncode, done.stdout + done.stderr)

    def test_a_done_earlier_phase_that_names_the_path_excuses_the_mark(self):
        self.commit({**BASE_FILES, "src/fresh.ts": "export const fresh = 1\n"})
        text = plan_text(("`src/fresh.ts`", ""), ("", "Add `src/fresh.ts` (new).\n"), first_mark="x")

        self.assert_passes(self.check(text))

    def test_a_closing_phase_mark_on_an_existing_file_passes(self):
        self.commit(BASE_FILES)
        text = ("## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n"
                "- [ ] Phase 2: Refactor pass - /refactor cleanup sweep (risk: low)\n\n"
                + phase_text(1, "First", "`src/other.ts`")
                + phase_text(2, "Refactor pass", "", "Add `src/widget.ts` (new).\n"))

        self.assert_passes(self.check(text))

    def test_a_plan_with_no_mark_reads_no_base_tree(self):
        text = plan_text(("`src/other.ts`", "Edit it.\n"))

        self.assert_passes(self.check(text))


class MarkedNewDamageTest(NamedPathCase):
    def test_a_plan_added_in_the_root_commit_prints_one_line_and_passes(self):
        text = self.marked("(new)")
        self.plan.write_text(text)
        self.commit(BASE_FILES, "root")

        done = self.check(text)

        self.assertEqual((0, 1), (done.returncode, len(done.stdout.splitlines())), done.stdout + done.stderr)
        self.assertIn(NOT_READ, done.stdout)
        self.assertTrue(done.stdout.startswith(f"{self.plan}:"), done.stdout)

    def test_a_plan_with_a_ban_and_a_mark_prints_the_unreadable_line_once(self):
        text = plan_text(("`src/other.ts`", "Add `src/widget.ts` (new).\n\n#### Automated Verification:\n\n"
                                            "- [ ] **Check**: ban - `! rg -n widget src`\n"))

        done = self.check(text)

        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual(1, done.stdout.count(NOT_READ), done.stdout)


if __name__ == "__main__":
    unittest.main()
