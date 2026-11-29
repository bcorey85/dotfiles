"""Checks for the scoped-run deny of gates/inline_interpreter_hint.py: a full-suite Bash call is denied while the
uncommitted change of a toolkit checkout is one script and its test file, with the scoped run in the text, and every
doubt lets the call pass. The real hook runs by subprocess over a real temporary git repo."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import memory_cap_scope
from merge_fixtures import git
from stubs import write_stub
from test_memory_cap_scope import RUN_WITH_SCOPE

HOOK = pathlib.Path(os.environ.get("ONE_SCRIPT_CHANGE_HOOK") or toolkit_paths.GATES_DIR / "inline_interpreter_hint.py")
SCRIPTS = "claude/.claude/scripts"
SCRIPT = f"{SCRIPTS}/tools/foo-bar.py"
TEST = "tests/scripts/test_foo_bar.py"
OTHER = f"{SCRIPTS}/tools/other.py"
OTHER_TEST = "tests/scripts/test_other.py"
LIB_SCRIPT = f"{SCRIPTS}/lib/libmod.py"
LIB_TEST = "tests/scripts/test_libmod.py"
ODD = f"{SCRIPTS}/tools/odd.py"
ODD_TEST = "tests/scripts/test_other_name.py"
CLASH = f"{SCRIPTS}/tools/clash-one.py"
CLASH_TEST = "tests/scripts/test_clash_one.py"
CHECKOUT_PATHS = ("tests/run.sh", "tests/parallel_tests.py", "tests/lint.sh", SCRIPTS)
COMMITTED = {
    "tests/run.sh": "#!/bin/bash\n", "tests/parallel_tests.py": "x = 1\n", "tests/lint.sh": "#!/bin/bash\n",
    SCRIPT: "x = 1\n", TEST: "x = 1\n", OTHER: "x = 1\n", OTHER_TEST: "x = 1\n", LIB_SCRIPT: "x = 1\n",
    LIB_TEST: "x = 1\n", ODD: "x = 1\n", ODD_TEST: "x = 1\n", "README.md": "readme\n", "docs/a.md": "notes\n",
}
# Text only the scoped deny holds.
SCOPED_MARKER = "a full test suite is not needed"
BACKTICKED = re.compile(r"`([^`]+)`")


def write_file(repo, name, text):
    target = pathlib.Path(repo, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def edit(repo, name):
    target = pathlib.Path(repo, name)
    target.write_text(target.read_text() + "# edit\n")


def make_repo(folder):
    """A repo with the four checkout paths and the committed scripts and tests, on branch trunk, with a branch `side`
    that adds a script the trunk adds differently."""
    repo = pathlib.Path(folder)
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "trunk")
    for name, text in COMMITTED.items():
        write_file(repo, name, text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "side")
    write_file(repo, CLASH, "side = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "side")
    git(repo, "checkout", "-q", "trunk")
    write_file(repo, CLASH, "trunk = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "trunk")
    return repo


def reset_repo(repo):
    subprocess.run(["git", "-C", str(repo), "merge", "--abort"], capture_output=True, check=False)
    git(repo, "reset", "-q", "--hard")
    git(repo, "clean", "-fdq")


def change_pair(repo):
    edit(repo, SCRIPT)
    edit(repo, TEST)


def hook_payload(command, cwd, **extra):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, **extra}
    if cwd is not None:
        payload["cwd"] = str(cwd)
    return payload


def run_hook(payload, env=None, cap_forced=False):
    argv = [sys.executable, str(HOOK)]
    if cap_forced:
        argv = [sys.executable, "-c", RUN_WITH_SCOPE, str(toolkit_paths.LIB_DIR), str(HOOK)]
    return subprocess.run(argv, input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                          env=env or os.environ)


def reason_of(result):
    """The deny reason of a hook result, or "" when it printed no decision."""
    if not result.stdout:
        return ""
    decision = json.loads(result.stdout)["hookSpecificOutput"]
    return decision.get("permissionDecisionReason", "")


class OneScriptChangeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.repo = make_repo(self.folder / "repo")
        self.outside = self.folder / "outside"
        self.outside.mkdir()

    def reason(self, command, cwd=None, **kwargs):
        env = kwargs.pop("env", None)
        cap_forced = kwargs.pop("cap_forced", False)
        payload = hook_payload(command, cwd or self.repo, **kwargs)
        result = run_hook(payload, env=env, cap_forced=cap_forced)
        self.assertEqual(result.returncode, 0, result.stderr)
        return reason_of(result)

    def assert_denied(self, command, cwd=None, **kwargs):
        reason = self.reason(command, cwd, **kwargs)
        self.assertIn(SCOPED_MARKER, reason, command)
        return reason

    def assert_not_scoped(self, command, cwd=None, **kwargs):
        reason = self.reason(command, cwd, **kwargs)
        self.assertNotIn(SCOPED_MARKER, reason, command)
        return reason

    def test_a_full_suite_is_denied_with_the_scoped_run_named(self):
        change_pair(self.repo)
        reason = self.assert_denied("bash tests/run.sh")
        self.assertIn("parallel_tests.py", reason)
        self.assertIn("test_foo_bar.py", reason)
        self.assertRegex(reason, r"parallel_tests\.py'? test_foo_bar\.py")
        lint_call = next(call for call in BACKTICKED.findall(reason) if "lint.sh" in call)
        self.assertIn(str(self.repo / SCRIPT), lint_call)
        self.assertIn(str(self.repo / TEST), lint_call)
        self.assertLess(reason.index("parallel_tests.py"), reason.index("lint.sh"))

    def test_each_way_to_start_the_suite_is_denied(self):
        change_pair(self.repo)
        repo = self.repo
        commands = {
            "run_sh": ("bash tests/run.sh", self.repo),
            "runner_script": ("python3 tests/parallel_tests.py", self.repo),
            "timeout": ("timeout 60 bash tests/run.sh", self.repo),
            "unittest_discover": ("python3 -m unittest discover", self.repo),
            "absolute_run_sh_from_outside": (f"bash {repo}/tests/run.sh", self.outside),
            "cd_into_the_repo": (f"cd {repo} && bash tests/run.sh", self.outside),
            "second_step": ("echo start && bash tests/run.sh", self.repo),
            "capped_prefix": (f"{memory_cap_scope.CAPPED_PREFIX} bash tests/run.sh", self.repo),
            "nohup_env_timeout_redirect": ("nohup env A=1 timeout 5 bash tests/run.sh > /tmp/x.log 2>&1", self.repo),
            "inside_if": ("if bash tests/run.sh; then echo; fi", self.repo),
            "unittest_start_folder": ("python3 -m unittest discover -s tests/scripts -v", self.repo),
            "bare_pytest": ("pytest", self.repo),
        }
        for name, (command, cwd) in commands.items():
            with self.subTest(name):
                self.assert_denied(command, cwd)

    def test_background_subagent_and_forced_cap_calls_are_denied_too(self):
        change_pair(self.repo)
        background = hook_payload("bash tests/run.sh", self.repo)
        background["tool_input"]["run_in_background"] = True
        background_result = run_hook(background)
        self.assertEqual(background_result.returncode, 0, background_result.stderr)
        self.assertIn(SCOPED_MARKER, reason_of(background_result))
        self.assert_denied("bash tests/run.sh", agent_id="coder-1")
        self.assert_denied("bash tests/run.sh", cap_forced=True)

    def test_a_host_with_no_scope_is_denied_too(self):
        change_pair(self.repo)
        tools = self.folder / "tools"
        tools.mkdir()
        for name in ("git", "grep"):
            (tools / name).symlink_to(shutil.which(name))
        env = {"PATH": str(tools), "HOME": os.environ.get("HOME", "/")}
        reason = self.assert_denied("bash tests/run.sh", env=env)
        self.assertNotIn("systemd-run", reason)

    def test_the_scoped_deny_replaces_the_foreground_text(self):
        change_pair(self.repo)
        reason = self.assert_denied("bash tests/run.sh")
        self.assertNotIn("completion notice", reason)

    def test_other_shapes_of_the_pair_are_denied(self):
        def untracked_pair(repo):
            write_file(repo, f"{SCRIPTS}/tools/new-one.py", "x = 1\n")
            write_file(repo, "tests/scripts/test_new_one.py", "x = 1\n")

        def staged_pair(repo):
            change_pair(repo)
            git(repo, "add", "-A")

        def with_docs_plan_and_note(repo):
            change_pair(repo)
            write_file(repo, "docs/plans/x/spec.md", "plan\n")
            write_file(repo, "docs/changes/note.md", "note\n")

        def with_docs_rename(repo):
            change_pair(repo)
            git(repo, "mv", "docs/a.md", "docs/b.md")

        shapes = {"untracked": untracked_pair, "staged": staged_pair, "docs_beside": with_docs_plan_and_note,
                  "docs_rename_beside": with_docs_rename}
        for name, shape in shapes.items():
            with self.subTest(name):
                reset_repo(self.repo)
                shape(self.repo)
                self.assert_denied("bash tests/run.sh")

    def test_each_command_in_the_reason_passes_the_hook(self):
        for repo in (self.repo, make_repo(self.folder / "a b" / "repo")):
            with self.subTest(str(repo)):
                change_pair(repo)
                reason = self.assert_denied("bash tests/run.sh", cwd=repo)
                backticked = BACKTICKED.findall(reason)
                calls = [call for call in backticked if "parallel_tests.py" in call or "lint.sh" in call]
                self.assertEqual(len(calls), 2, reason)
                for call in calls:
                    result = run_hook(hook_payload(call, repo))
                    self.assertEqual((result.returncode, result.stdout), (0, ""), call)

    def test_the_reason_tells_each_reader_what_to_do_and_names_no_opt_out(self):
        change_pair(self.repo)
        reason = self.assert_denied("bash tests/run.sh")
        self.assertIn("subagent or lane session reports that to its caller", reason)
        self.assertIn("only the main session gives the user the command", reason)
        for word in ("flag", "variable", "skip", "override", "commit first", "CLAUDE_SKIP_HOOKS"):
            self.assertNotIn(word, reason)

    def test_a_change_that_is_not_the_pair_passes(self):
        def second_script(repo):
            change_pair(repo)
            edit(repo, OTHER)

        def test_of_another_script(repo):
            edit(repo, SCRIPT)
            edit(repo, OTHER_TEST)

        def other_untracked_file(repo):
            change_pair(repo)
            write_file(repo, f"{SCRIPTS}/tools/new.py", "x = 1\n")

        def readme_beside(repo):
            change_pair(repo)
            edit(repo, "README.md")

        def lib_script(repo):
            edit(repo, LIB_SCRIPT)
            edit(repo, LIB_TEST)

        def other_test_name(repo):
            edit(repo, ODD)
            edit(repo, ODD_TEST)

        def deleted_test(repo):
            edit(repo, SCRIPT)
            pathlib.Path(repo, TEST).unlink()

        def renamed_script(repo):
            git(repo, "mv", SCRIPT, f"{SCRIPTS}/tools/renamed.py")
            edit(repo, TEST)

        def renamed_out_of_docs(repo):
            change_pair(repo)
            git(repo, "mv", "docs/a.md", "notes.md")

        def conflict(repo):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "merge",
                            "side"], capture_output=True, check=False)
            write_file(repo, CLASH_TEST, "x = 1\n")

        cases = {
            "script_only": lambda repo: edit(repo, SCRIPT),
            "test_only": lambda repo: edit(repo, TEST),
            "clean_tree": lambda repo: None,
            "second_script": second_script,
            "test_of_another_script": test_of_another_script,
            "other_untracked_toolkit_file": other_untracked_file,
            "root_readme": readme_beside,
            "lib_script_with_test": lib_script,
            "test_with_another_name": other_test_name,
            "deleted_test": deleted_test,
            "renamed_script": renamed_script,
            "renamed_out_of_docs": renamed_out_of_docs,
            "add_add_conflict": conflict,
        }
        for name, case in cases.items():
            with self.subTest(name):
                reset_repo(self.repo)
                case(self.repo)
                self.assert_not_scoped("bash tests/run.sh")

    def test_a_repo_that_is_not_a_toolkit_checkout_passes(self):
        for name in CHECKOUT_PATHS:
            with self.subTest(name):
                reset_repo(self.repo)
                change_pair(self.repo)
                target = self.repo / name
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
                self.assert_not_scoped("bash tests/run.sh")

    def test_an_unborn_head_and_a_folder_in_no_repo_pass(self):
        unborn = self.folder / "unborn"
        for name, text in COMMITTED.items():
            write_file(unborn, name, text)
        git(unborn, "init", "-q", "-b", "trunk")
        self.assert_not_scoped("bash tests/run.sh", cwd=unborn)
        self.assert_not_scoped("bash tests/run.sh", cwd=self.outside)

    def test_a_place_in_doubt_passes(self):
        change_pair(self.repo)
        other = self.outside
        commands = [
            "cd $X && bash tests/run.sh",
            "bash $X/tests/run.sh",
            f"env -C {other} bash tests/run.sh",
            f"sudo -D {other} bash tests/run.sh",
            f"systemd-run --user --scope --working-directory={other} bash tests/run.sh",
            f"uv run --directory {other} bash tests/run.sh",
            "docker exec c bash tests/run.sh",
            "bash $(git rev-parse --show-toplevel)/tests/run.sh",
            f"python3 -m unittest discover -s {other}",
        ]
        for command in commands:
            with self.subTest(command):
                self.assert_not_scoped(command)

    def test_no_working_folder_or_a_relative_one_passes(self):
        change_pair(self.repo)
        for cwd in (None, "relative/dir"):
            with self.subTest(cwd=cwd):
                payload = hook_payload("bash tests/run.sh", None)
                if cwd is not None:
                    payload["cwd"] = cwd
                self.assertNotIn(SCOPED_MARKER, reason_of(run_hook(payload)))

    def test_a_targeted_run_and_text_that_names_the_suite_pass(self):
        change_pair(self.repo)
        for command in ("python3 tests/parallel_tests.py test_foo_bar.py", "cat <<'EOF'\nbash tests/run.sh\nEOF"):
            with self.subTest(command):
                self.assert_not_scoped(command)

    def test_an_inline_interpreter_call_keeps_the_inline_text(self):
        change_pair(self.repo)
        reason = self.assert_not_scoped("bash tests/run.sh; python3 -c 'print(1)'")
        self.assertIn("Write the code to a script file", reason)

    def test_a_failing_git_status_is_reported_and_the_foreground_deny_answers(self):
        change_pair(self.repo)
        stubs = self.folder / "stubs"
        stubs.mkdir()
        real_git = shutil.which("git")
        write_stub(stubs / "git", f'for word in "$@"; do [ "$word" = status ] && exit 1; done\nexec {real_git} "$@"')
        env = {**os.environ, "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"}
        result = run_hook(hook_payload("bash tests/run.sh", self.repo), env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("inline-interpreter-hint", result.stderr)
        self.assertNotIn(SCOPED_MARKER, reason_of(result))
        self.assertIn("run_in_background", reason_of(result))


if __name__ == "__main__":
    unittest.main()
