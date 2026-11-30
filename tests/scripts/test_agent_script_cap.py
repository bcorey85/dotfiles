"""agent-script-cap.zsh, read through zsh/.zshenv, moves a Claude Bash call's shell into a capped systemd scope.

The fake Bash call is `zsh -c <script>` with ZDOTDIR at the repo's zsh folder, a temp HOME that holds the script under
.local/lib, CLAUDECODE=1 and CLAUDE_PID at this test's pid. Stub busctl tests run wherever zsh is; the real-scope
tests need a systemd user manager that can start a capped scope, so CI skips them.
"""
import contextlib
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import textwrap
import time
import unittest

import stubs
import systemd_scope
import toolkit_paths

CAP_ZSH = pathlib.Path(os.environ.get("AGENT_SCRIPT_CAP_ZSH") or
                       toolkit_paths.REPO_ROOT / "scripts" / ".local" / "lib" / "agent-script-cap.zsh")
ZSH = shutil.which("zsh")
NO_CAP_PREFIX = "agent-script-cap: this command runs with no memory cap: "
DEFAULT_CAP_BYTES = 6 * 1024 ** 3
RUN_SECONDS = 60
# Pages are touched by the repeat, so the bytes count against the cap. Below the 400 MB ceiling for any test.
ALLOCATE_BYTES = 390 * 10 ** 6


class CallCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name).resolve()
        self.home = self.root / "home"
        lib = self.home / ".local" / "lib"
        lib.mkdir(parents=True)
        (lib / "agent-script-cap.zsh").symlink_to(CAP_ZSH)
        self.plain_zdotdir = self.root / "plain-zdotdir"
        self.plain_zdotdir.mkdir()
        self.bus_dir = self.root / "run"
        self.bus_dir.mkdir()
        (self.bus_dir / "bus").write_text("")

    def environment(self, zdotdir, **overrides):
        env = {key: value for key, value in os.environ.items()
               if key not in ("CLAUDECODE", "CLAUDE_PID", "AGENT_SCRIPT_MEMORY_MAX", "ZDOTDIR")}
        # The repo's .zshenv exports RIPGREP_CONFIG_PATH; setting it here keeps the plain zsh's names the same.
        env.update(HOME=str(self.home), ZDOTDIR=str(zdotdir), CLAUDECODE="1", CLAUDE_PID=str(os.getpid()),
                   RIPGREP_CONFIG_PATH=str(self.home / ".config" / "ripgrep" / "config"))
        env.update(overrides)
        return {key: value for key, value in env.items() if value is not None}

    def run_zsh(self, zdotdir, script, zsh_args=("-c",), preexec_fn=None, **overrides):
        env = self.environment(zdotdir, **overrides)
        return subprocess.run([ZSH, *zsh_args, script], env=env, capture_output=True, text=True,
                              timeout=RUN_SECONDS, preexec_fn=preexec_fn)

    def call(self, script, **overrides):
        """Runs the script as a Bash call would, with the repo's .zshenv."""
        return self.run_zsh(toolkit_paths.ZSHENV_DIR, script, **overrides)

    def plain_call(self, script, zsh_args=("-c",), **overrides):
        """Runs the same script under a zsh that reads no .zshenv of ours."""
        return self.run_zsh(self.plain_zdotdir, script, zsh_args=zsh_args, **overrides)


@unittest.skipUnless(ZSH, "zsh is not installed")
class StubBusctlTest(CallCase):
    COMMAND = "print -r -- hello; exit 7"

    def setUp(self):
        super().setUp()
        self.stub_dir = self.root / "stub"
        self.args_file = self.root / "busctl-args"

    def install_stub(self, exit_code=0):
        self.stub_dir.mkdir(exist_ok=True)
        stubs.write_stub(self.stub_dir / "busctl", textwrap.dedent(f"""\
            printf '%s\\n' "$@" > {self.args_file}
            exit {exit_code}"""))

    def stub_env(self, **overrides):
        values = {"PATH": f"{self.stub_dir}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.bus_dir)}
        values.update(overrides)
        return values

    def busctl_args(self):
        return self.args_file.read_text().splitlines()

    def assert_args_hold(self, args, *sequence):
        width = len(sequence)
        windows = [tuple(args[start:start + width]) for start in range(len(args))]
        self.assertIn(tuple(sequence), windows, f"{sequence} not in {args}")

    def assert_plain_zsh_result(self, **overrides):
        self.install_stub()
        env = self.stub_env(**overrides)
        capped = self.call(self.COMMAND, **env)
        plain = self.plain_call(self.COMMAND, **env)
        self.assertFalse(self.args_file.exists(), "busctl was called")
        self.assertEqual((capped.stdout, capped.stderr, capped.returncode),
                         (plain.stdout, plain.stderr, plain.returncode))
        self.assertEqual(capped.returncode, 7)

    def test_no_claudecode_returns_early(self):
        self.assert_plain_zsh_result(CLAUDECODE=None)

    def test_empty_claudecode_returns_early(self):
        self.assert_plain_zsh_result(CLAUDECODE="")

    def test_parent_that_is_not_claude_returns_early(self):
        self.assert_plain_zsh_result(CLAUDE_PID="1")

    def test_no_bus_socket_returns_early(self):
        empty_run_dir = self.root / "empty-run"
        empty_run_dir.mkdir()
        self.assert_plain_zsh_result(XDG_RUNTIME_DIR=str(empty_run_dir))

    def test_unset_runtime_dir_returns_early(self):
        self.assert_plain_zsh_result(XDG_RUNTIME_DIR=None)

    def test_no_busctl_on_path_returns_early(self):
        empty_path = self.root / "no-tools"
        empty_path.mkdir()
        self.assert_plain_zsh_result(PATH=str(empty_path))

    def test_interactive_shell_returns_early(self):
        zdotdir = self.root / "interactive-zdotdir"
        zdotdir.mkdir()
        (zdotdir / ".zshenv").write_text(f"source {toolkit_paths.ZSHENV_DIR / '.zshenv'}\n")
        self.install_stub()
        env = self.stub_env()
        capped = self.run_zsh(zdotdir, self.COMMAND, zsh_args=("-i", "-c"), **env)
        plain = self.plain_call(self.COMMAND, zsh_args=("-i", "-c"), **env)
        self.assertFalse(self.args_file.exists(), "busctl was called")
        self.assertEqual((capped.stdout, capped.stderr, capped.returncode),
                         (plain.stdout, plain.stderr, plain.returncode))

    def test_command_hash_table_is_left_alone(self):
        self.install_stub()
        env = self.stub_env()
        capped = self.call("hash", **env)
        plain = self.plain_call("hash", **env)
        self.assertTrue(self.args_file.exists(), "busctl was not called")
        self.assertEqual(capped.stdout, plain.stdout)

    def test_bus_call_carries_the_default_cap_no_swap_and_oom_policy(self):
        self.install_stub()
        self.call(self.COMMAND, **self.stub_env())
        args = self.busctl_args()
        self.assert_args_hold(args, "MemoryMax", "t", str(DEFAULT_CAP_BYTES))
        self.assert_args_hold(args, "MemorySwapMax", "t", "0")
        self.assert_args_hold(args, "OOMPolicy", "s", "continue")
        self.assert_args_hold(args, "CollectMode", "s", "inactive-or-failed")

    def test_memory_max_variable_sets_the_cap_for_each_suffix(self):
        cases = {"512K": 512 * 1024, "300M": 300 * 1024 ** 2, "2G": 2 * 1024 ** 3}
        self.install_stub()
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.args_file.unlink(missing_ok=True)
                self.call(self.COMMAND, AGENT_SCRIPT_MEMORY_MAX=value, **self.stub_env())
                self.assert_args_hold(self.busctl_args(), "MemoryMax", "t", str(expected))

    def test_bad_memory_max_gives_one_line_and_the_default(self):
        self.install_stub()
        huge = ("17179869185G", "9000000000G", "17179869184G", "99999999999999999999G",
                "1000000000G", "1000000000000M", "1000000000000000K")
        for value in ("12X", "0G", "G", "-5M", "1.5G", "10", "000K", *huge):
            with self.subTest(value=value):
                self.args_file.unlink(missing_ok=True)
                done = self.call(self.COMMAND, AGENT_SCRIPT_MEMORY_MAX=value, **self.stub_env())
                lines = [line for line in done.stderr.splitlines() if "AGENT_SCRIPT_MEMORY_MAX" in line]
                self.assertEqual(len(lines), 1, done.stderr)
                self.assertIn(f"={value} ", lines[0])
                self.assertIn("K, M or G", lines[0])
                self.assert_args_hold(self.busctl_args(), "MemoryMax", "t", str(DEFAULT_CAP_BYTES))

    def test_largest_allowed_digits_and_leading_zeros_keep_the_value(self):
        self.install_stub()
        cases = {"999999999G": 999999999 * 1024 ** 3, "000000000000000003G": 3 * 1024 ** 3,
                 "999999999999999K": 999999999999999 * 1024, "999999999999M": 999999999999 * 1048576}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.args_file.unlink(missing_ok=True)
                done = self.call(self.COMMAND, AGENT_SCRIPT_MEMORY_MAX=value, **self.stub_env())
                self.assertNotIn("AGENT_SCRIPT_MEMORY_MAX", done.stderr)
                self.assert_args_hold(self.busctl_args(), "MemoryMax", "t", str(expected))

    def test_program_created_earlier_on_path_runs_like_in_plain_zsh(self):
        self.install_stub()
        new_dir = self.root / "new"
        new_dir.mkdir()
        script = textwrap.dedent(f"""\
            print -r -- '#!{ZSH}' > {new_dir}/df
            print -r -- 'print new' >> {new_dir}/df
            chmod +x {new_dir}/df
            df
            """)
        env = self.stub_env(PATH=f"{new_dir}:{self.stub_dir}:{os.environ['PATH']}")
        capped = self.call(script, **env)
        plain = self.plain_call(script, **env)
        self.assertEqual(capped.stdout, plain.stdout)
        self.assertIn("new", capped.stdout)

    def test_unit_name_carries_pid_and_time_and_the_shell_is_the_moved_pid(self):
        self.install_stub()
        self.call(self.COMMAND, **self.stub_env())
        args = self.busctl_args()
        units = [arg for arg in args if arg.startswith("agent-script-")]
        self.assertEqual(len(units), 1, args)
        matched = re.fullmatch(r"agent-script-(\d+)-\d+\.scope", units[0])
        assert matched is not None, units[0]
        self.assert_args_hold(args, "PIDs", "au", "1", matched.group(1))

    def test_zsh_started_by_claude_is_capped(self):
        launcher = self.root / "launcher"
        launcher.mkdir()
        claude = launcher / "claude"
        shutil.copy(os.path.realpath("/bin/sh"), claude)
        self.install_stub()
        env = self.environment(toolkit_paths.ZSHENV_DIR, **self.stub_env(), CLAUDE_PID="1")
        subprocess.run([str(claude), "-c", '"$1" -c "$2"; exit $?', "launcher", str(ZSH), self.COMMAND],
                       env=env, capture_output=True, text=True, timeout=RUN_SECONDS)
        self.assertTrue(self.args_file.exists(), "busctl was not called for a zsh whose parent is claude")

    def test_command_can_assign_the_epoch_variables_and_sees_no_extra_names(self):
        names_script = "EPOCHSECONDS=5; print -r -- ok ${(ok)parameters} ${(ok)builtins}"
        for exit_code in (0, 1):
            with self.subTest(exit_code=exit_code):
                self.install_stub(exit_code=exit_code)
                capped = self.call(names_script, **self.stub_env())
                plain = self.plain_call(names_script, **self.stub_env())
                self.assertEqual(capped.stdout, plain.stdout, capped.stderr)
                self.assertEqual(capped.returncode, plain.returncode)

    def assert_one_no_cap_line(self, done):
        no_cap_lines = [line for line in done.stderr.splitlines() if line.startswith(NO_CAP_PREFIX)]
        self.assertEqual(len(no_cap_lines), 1, done.stderr)
        self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
        self.assertEqual(done.stdout, "hello\n")
        self.assertEqual(done.returncode, 7)

    def test_module_that_fails_to_load_is_left_unloaded_and_gives_one_no_cap_line(self):
        names_script = 'print -r -- hello; print -r -- ${(ok)builtins} ${(ok)parameters} >&2; exit 7'
        self.install_stub()
        env = self.stub_env(EPOCHREALTIME="5")
        capped = self.call(names_script, **env)
        plain = self.plain_call(names_script, **env)
        capped_lines = capped.stderr.splitlines()
        self.assertEqual(len(capped_lines), 2, capped.stderr)
        self.assertTrue(capped_lines[0].startswith(NO_CAP_PREFIX), capped.stderr)
        self.assertEqual(capped_lines[1], plain.stderr.strip())
        self.assertEqual((capped.stdout, capped.returncode), (plain.stdout, plain.returncode))

    def test_bad_value_with_a_newline_prints_one_line(self):
        self.install_stub()
        done = self.call(self.COMMAND, **self.stub_env(AGENT_SCRIPT_MEMORY_MAX="1\n2"))
        bad_value_lines = [line for line in done.stderr.splitlines() if "AGENT_SCRIPT_MEMORY_MAX" in line]
        self.assertEqual(len(bad_value_lines), 1, done.stderr)
        self.assertEqual(len(done.stderr.splitlines()), 2, done.stderr)

    def test_failing_busctl_gives_one_no_cap_line_and_the_command_runs(self):
        self.install_stub(exit_code=1)
        self.assert_one_no_cap_line(self.call(self.COMMAND, **self.stub_env()))

    def test_busctl_that_moves_nothing_gives_one_no_cap_line_and_the_command_runs(self):
        self.install_stub(exit_code=0)
        self.assert_one_no_cap_line(self.call(self.COMMAND, **self.stub_env()))


@unittest.skipUnless(ZSH, "zsh is not installed")
@unittest.skipUnless(ZSH and systemd_scope.systemd_scope_works(), "no systemd user scope with a memory cap here")
class RealScopeTest(CallCase):
    CAP = "200M"

    def setUp(self):
        super().setUp()
        self.allocate_script = self.root / "allocate.py"
        self.allocate_script.write_text(f"data = b'x' * {ALLOCATE_BYTES}\nprint('survived', len(data))\n")
        self.sleepers = []
        self.addCleanup(self.stop_sleepers)

    def stop_sleepers(self):
        for sleeper in self.sleepers:
            sleeper.kill()
            sleeper.wait()

    def capped_call(self, script, **overrides):
        return self.call(script, AGENT_SCRIPT_MEMORY_MAX=self.CAP, **overrides)

    @staticmethod
    def oom_score_writer(value):
        def write_oom_score():
            pathlib.Path("/proc/self/oom_score_adj").write_text(str(value))

        return write_oom_score

    @staticmethod
    def oom_score_at_most(value):
        def write_oom_score():
            score_file = pathlib.Path("/proc/self/oom_score_adj")
            current = int(score_file.read_text())
            score_file.write_text(str(min(value, current)))

        return write_oom_score

    def start_outside_sleeper(self):
        sleeper = subprocess.Popen(["sleep", "300"])
        self.sleepers.append(sleeper)
        return sleeper

    def run_kill_script(self, allocate_line):
        """Runs a call that starts a background sibling, runs the allocation, then checks what survived."""
        pid_file = self.root / "background.pid"
        script = textwrap.dedent(f"""\
            sleep 300 >/dev/null 2>&1 &
            print -r -- $! > {pid_file}
            {allocate_line}
            print -r -- "status=$?"
            print -r -- "next command ran"
            kill -0 $(<{pid_file}) && print -r -- "sibling alive"
            """)
        outside = self.start_outside_sleeper()
        try:
            done = self.capped_call(script)
        finally:
            background_pid = int(pid_file.read_text()) if pid_file.exists() else None
            if background_pid:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(background_pid, 9)
        self.assertIsNone(outside.poll(), "a process outside the call was killed")
        self.assertNotIn("survived", done.stdout)
        self.assertIn("status=137", done.stdout.splitlines(), done.stdout + done.stderr)
        self.assertIn("next command ran", done.stdout.splitlines())
        self.assertIn("sibling alive", done.stdout.splitlines())
        self.assertEqual(done.returncode, 0)

    def test_script_over_the_cap_is_killed_alone(self):
        self.run_kill_script(f"python3 {self.allocate_script}")

    def test_script_started_through_nested_sh_and_timeout_is_killed_alone(self):
        self.run_kill_script(f"sh -c 'timeout 60 python3 {self.allocate_script}'")

    def test_ordinary_script_prints_with_no_stderr_and_keeps_its_exit_code(self):
        ordinary = self.root / "ordinary.py"
        ordinary.write_text("import sys\nprint('hello')\nsys.exit(int(sys.argv[1]))\n")
        for code in (0, 7):
            with self.subTest(code=code):
                done = self.capped_call(f"python3 {ordinary} {code}")
                self.assertEqual((done.stdout, done.stderr, done.returncode), ("hello\n", "", code))

    def test_scope_has_the_cap_no_swap_oom_policy_continue_and_ends_with_the_call(self):
        script = textwrap.dedent("""\
            unit=${$(</proc/$$/cgroup):t}
            print -r -- "unit=$unit"
            systemctl --user show -p MemoryMax -p MemorySwapMax -p OOMPolicy $unit
            """)
        done = self.capped_call(script)
        shown = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
        self.assertEqual(shown["MemoryMax"], str(200 * 1024 ** 2), done.stdout + done.stderr)
        self.assertEqual(shown["MemorySwapMax"], "0")
        self.assertEqual(shown["OOMPolicy"], "continue")
        self.assertTrue(shown["unit"].startswith("agent-script-"), shown["unit"])
        self.assert_scope_gone(shown["unit"])

    def assert_scope_gone(self, unit):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            probe = subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True)
            if probe.returncode != 0:
                return
            time.sleep(0.2)
        self.fail(f"{unit} is still active after the call ended")

    def test_oom_score_adj_is_500_inside_the_call(self):
        done = self.capped_call("print -r -- $(</proc/$$/oom_score_adj)",
                                preexec_fn=self.oom_score_at_most(100))
        self.assertEqual(done.stdout.strip(), "500", done.stderr)

    def test_oom_score_adj_above_500_is_kept(self):
        done = self.capped_call("print -r -- $(</proc/$$/oom_score_adj)",
                                preexec_fn=self.oom_score_writer(700))
        self.assertEqual(done.stdout.strip(), "700", done.stderr)

    def test_nested_zsh_stays_in_the_calls_scope(self):
        script = textwrap.dedent("""\
            print -r -- "outer=$(</proc/$$/cgroup)"
            zsh -c 'print -r -- "inner=$(</proc/$$/cgroup)"'
            print -r -- ran-after
            """)
        done = self.capped_call(script)
        values = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
        self.assertTrue(values["outer"].endswith(".scope"), done.stdout + done.stderr)
        self.assertEqual(values["inner"], values["outer"])

    def test_zsh_in_a_scope_the_call_started_stays_in_that_scope(self):
        script = textwrap.dedent("""\
            print -r -- "outer=$(</proc/$$/cgroup)"
            systemd-run --user --scope --quiet -- zsh -c 'print -r -- "inner=$(</proc/self/cgroup)"'
            print -r -- ran-after
            """)
        done = self.capped_call(script)
        values = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
        self.assertNotEqual(values["inner"], values["outer"], done.stdout + done.stderr)
        self.assertRegex(values["inner"], r"/run-[^/]*\.scope$")

    def test_zsh_in_a_scope_started_as_the_calls_last_command_stays_in_that_scope(self):
        script = "systemd-run --user --scope --quiet -- zsh -c 'print -r -- \"inner=$(</proc/self/cgroup)\"'"
        done = self.capped_call(script)
        values = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
        self.assertRegex(values["inner"], r"/run-[^/]*\.scope$", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
