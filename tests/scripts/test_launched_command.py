"""Checks for launched_command.py: the options of a launcher and the command it runs, the wrappers peeled before a
command, script runs and the folder each statement runs in."""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import bash_ast
from launched_command import (
    INTERPRETER_FAMILIES,
    LAUNCHER_OPTIONS,
    LAUNCHER_PROGRAMS,
    LaunchedCommand,
    attached_inline_code,
    command_after_wrappers,
    command_call_arguments,
    command_word_index,
    docker_forwarded_variables,
    docker_set_variables,
    interpreter_family,
    is_inline_code_option,
    launched_commands,
    names_code_runner,
    option_takes_next_word,
    placed_statements,
    read_launcher_options,
    reads_heredoc_as_data,
    runs_script_file,
    script_call_arguments,
    shell_code_argument,
    unwrap_docker,
)
from shell_statements import blank_script_run_quotes, strip_stored_heredocs

XARGS = LAUNCHER_OPTIONS["xargs"]
WATCH = LAUNCHER_OPTIONS["watch"]
FLOCK = LAUNCHER_OPTIONS["flock"]


def words_of(line):
    """The blank-separated words of a command line, standing for the words a shell would give."""
    return line.split()


def read_flags(line, options):
    return read_launcher_options(words_of(line), options).flags


class LauncherOptionsTest(unittest.TestCase):
    def test_the_table_has_the_launcher_programs_and_no_other(self):
        self.assertEqual(set(LAUNCHER_OPTIONS), set(LAUNCHER_PROGRAMS))


class OptionTakesNextWordTest(unittest.TestCase):
    def test_each_option_shape(self):
        cases = (("-n", True), ("-n1", False), ("-0n", True), ("-in", False), ("-i", False), ("-dn", False),
                 ("-nE", False), ("--max-args", True), ("--max-args=1", False), ("--max-lines", False),
                 ("-en", False), ("-ln", False), ("-e", False), ("-l", False), ("--eof", False),
                 ("--replace", False))
        for word, expected in cases:
            with self.subTest(word=word):
                taken = option_takes_next_word(word, XARGS.value_options, XARGS.attached_value_letters)
                self.assertEqual(taken, expected)

    def test_watch_attached_only_options_take_no_next_word(self):
        for word in ("-dn", "-d", "--differences"):
            with self.subTest(word=word):
                self.assertFalse(option_takes_next_word(word, WATCH.value_options, WATCH.attached_value_letters))

    def test_parallel_attached_only_options_take_no_next_word(self):
        parallel = LAUNCHER_OPTIONS["parallel"]
        for word in ("-in", "-en", "-ln"):
            with self.subTest(word=word):
                self.assertFalse(option_takes_next_word(word, parallel.value_options, parallel.attached_value_letters))


class ReadLauncherOptionsTest(unittest.TestCase):
    def test_exec_flags_are_read(self):
        for line in ("watch -x", "watch --exec", "watch -tx", "watch -xn 1"):
            with self.subTest(line=line):
                self.assertTrue(read_flags(line, WATCH) & WATCH.exec_options)

    def test_a_flag_inside_a_value_is_not_read(self):
        for line in ("watch -nx", "watch -dx", "watch -n -x"):
            with self.subTest(line=line):
                self.assertFalse(read_flags(line, WATCH) & WATCH.exec_options)

    def test_start_follows_the_options_and_a_double_dash(self):
        numbered = words_of("xargs -n 1 X")
        dashed = words_of("xargs -- -n")
        self.assertEqual(read_launcher_options(numbered, XARGS).start, 3)
        self.assertEqual(read_launcher_options(dashed, XARGS).start, 2)

    def test_flock_reads_a_bare_dash_as_the_lock_word(self):
        locked = words_of("flock -n - X")
        self.assertEqual(read_launcher_options(locked, FLOCK).start, 2)

    def test_start_never_passes_the_end(self):
        for line in ("xargs", "xargs -n", "xargs --"):
            with self.subTest(line=line):
                words = words_of(line)
                launcher_read = read_launcher_options(words, XARGS)
                self.assertLessEqual(launcher_read.start, len(words))


class LaunchedCommandsTest(unittest.TestCase):
    def test_xargs_and_watch_exec_give_words_and_no_text(self):
        xargs_words = words_of("xargs -n 1 rg x")
        watch_words = words_of("watch -x rg x")
        self.assertEqual(launched_commands(xargs_words), [LaunchedCommand(["rg", "x"], None)])
        self.assertEqual(launched_commands(watch_words), [LaunchedCommand(["rg", "x"], None)])

    def test_plain_watch_and_parallel_give_words_and_text(self):
        parallel_words = words_of("parallel rg x ::: a")
        self.assertEqual(launched_commands(["watch", "-n", "1", "rg x"]), [LaunchedCommand(["rg x"], "rg x")])
        self.assertEqual(launched_commands(parallel_words), [LaunchedCommand(["rg", "x"], "rg x")])

    def test_flock_skips_the_lock_word_and_reads_c_as_text(self):
        locked_words = words_of("flock -n /tmp/l rg x")
        self.assertEqual(launched_commands(locked_words), [LaunchedCommand(["rg", "x"], None)])
        self.assertEqual(launched_commands(["flock", "/tmp/l", "-c", "rg x"]), [LaunchedCommand([], "rg x")])
        self.assertEqual(launched_commands(["flock", "/tmp/l", "--command", "rg x"]), [LaunchedCommand([], "rg x")])

    def test_parallel_stops_at_each_argument_source_word(self):
        for source in (":::", ":::+", "::::", "::::+"):
            with self.subTest(source=source):
                self.assertEqual(launched_commands(["parallel", "-q", "rg", source, "a"]),
                                 [LaunchedCommand(["rg"], None)])

    def test_find_gives_one_entry_per_exec_clause(self):
        found = launched_commands(words_of("find . -exec rg x {} ; -execdir wc {} +"))
        self.assertEqual(len(found), 2)
        self.assertIsNone(found[0].text)
        self.assertEqual(found[0].words, ["rg", "x", "{}", ";", "-execdir", "wc", "{}", "+"])
        self.assertEqual(found[1], LaunchedCommand(["wc", "{}", "+"], None))

    def test_a_flock_with_no_command_gives_no_words(self):
        self.assertEqual(launched_commands(["flock", "f", "-c"]), [LaunchedCommand([], "")])
        self.assertEqual(launched_commands(["flock"]), [LaunchedCommand([], None)])
        self.assertEqual(launched_commands(["flock", "9"]), [LaunchedCommand([], None)])

    def test_cut_off_input_raises_nothing(self):
        lines = ("xargs", "xargs -n", "xargs --", "flock", "flock f", "flock f -c", "flock 9", "watch", "watch -n",
                 "watch -x", "watch -xn", "watch -x --", "parallel", "parallel -q", "parallel -q :::",
                 "find . -exec", "")
        for line in lines:
            with self.subTest(line=line):
                words = words_of(line)
                self.assertIsInstance(launched_commands(words), list)


class InterpreterFamilyTest(unittest.TestCase):
    def test_a_word_names_its_family_by_basename(self):
        cases = {
            "python3": "python", "/usr/bin/python3.12": "python", "nodejs": "node", "NODE": "node",
            "perl": "perl", "ruby": "ruby", "php": "php", "python3x": None, "bash": None,
        }
        for word, family in cases.items():
            with self.subTest(word=word):
                self.assertEqual(family, interpreter_family(word))


class InlineCodeOptionTest(unittest.TestCase):
    def test_a_cluster_ending_in_a_code_letter_or_a_long_code_flag_is_inline_code(self):
        cases = (
            ("python", "-c"), ("python", "-Bc"), ("python", "-cprint(1)"), ("perl", "-le"), ("perl", "-eprint"),
            ("ruby", "-e"), ("node", "-e"), ("node", "-p"), ("node", "--eval"), ("php", "-r"),
            ("php", "-rsystem(1);"),
        )
        for family, word in cases:
            with self.subTest(word=word):
                self.assertTrue(is_inline_code_option(word, INTERPRETER_FAMILIES[family]))

    def test_a_value_option_with_its_value_attached_is_not_inline_code(self):
        cases = (
            ("python", "-Xtracemalloc"), ("python", "-Xpycache_prefix=/tmp"), ("python", "-i"),
            ("php", "-dmemory_limit=-1"), ("python", "-Xc"), ("perl", "-Ie"),
            ("node", "-rdotenv/config"), ("ruby", "-rset"), ("perl", "-MFile::Temp"), ("node", "script.js"),
            ("python", "-mcProfile"), ("php", "-fw.php"), ("perl", "-xe"), ("ruby", "-Fe"),
        )
        for family, word in cases:
            with self.subTest(word=word):
                self.assertFalse(is_inline_code_option(word, INTERPRETER_FAMILIES[family]))


class AttachedInlineCodeTest(unittest.TestCase):
    def test_the_code_after_the_code_letter_is_returned(self):
        cases = (
            ("python", "-cprint(1)", "print(1)"), ("perl", "-eprint", "print"), ("ruby", "-eputs(1)", "puts(1)"),
            ("node", "-pprocess.pid", "process.pid"), ("php", "-rsystem(1);", "system(1);"),
        )
        for family, word, code in cases:
            with self.subTest(family=family, word=word):
                self.assertEqual(code, attached_inline_code(word, INTERPRETER_FAMILIES[family]))

    def test_no_code_is_attached_when_it_is_the_next_word_or_the_option_is_not_inline_code(self):
        cases = (
            ("python", "-c"), ("python", "-Bc"), ("node", "--eval"), ("php", "-r"), ("python", "-i"),
            ("python", "-mcProfile"),
        )
        for family, word in cases:
            with self.subTest(family=family, word=word):
                self.assertEqual("", attached_inline_code(word, INTERPRETER_FAMILIES[family]))


class UnwrapDockerTest(unittest.TestCase):
    def test_the_command_after_the_service_container_or_image_is_returned(self):
        cases = {
            "docker compose exec -T app pytest -q": ["pytest", "-q"],
            "docker-compose run --rm app npm test": ["npm", "test"],
            "docker exec -it web ls": ["ls"],
            "docker container run image echo hi": ["echo", "hi"],
            "docker run image": [],
            "docker run -dp 80:80 img cmd": ["cmd"],
            "docker run -h box --name n img cmd": ["cmd"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, unwrap_docker(command.split()))

    def test_options_that_take_a_value_are_skipped_with_it_and_flags_are_not(self):
        words = ["docker", "compose", "-f", "ci.yml", "exec", "-e", "A=1", "--env", "B=2", "-w", "/app", "-u", "root",
                 "--workdir=/x", "-d", "app", "pytest"]

        self.assertEqual(["pytest"], unwrap_docker(words))

    def test_other_commands_are_not_docker_calls(self):
        for command in ("docker compose up -d", "docker ps", "docker build .", "pytest", ""):
            with self.subTest(command=command):
                self.assertIsNone(unwrap_docker(command.split()))
                self.assertEqual(set(), docker_forwarded_variables(command.split()))

    def test_variables_passed_by_name_are_forwarded_and_variables_given_a_value_are_not(self):
        cases = {
            "docker compose exec -e FILE app make test": {"FILE"},
            "docker compose run --rm --env FILE --env=OTHER -eMORE app make test": {"FILE", "OTHER", "MORE"},
            "docker exec -e FILE=x app make test": set(),
            "docker compose exec -w /app app make -e FILE": set(),
            "docker run --name FILE image make test": set(),
            "docker compose exec app make test": set(),
            "docker run -e": set(),
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, docker_forwarded_variables(command.split()))

    def test_variables_given_a_value_are_set_and_variables_passed_by_name_are_not(self):
        cases = {
            "docker compose exec -e FILE=x app make test": {"FILE"},
            "docker compose run --rm --env FILE=x --env=OTHER=y -eMORE=z app make test": {"FILE", "OTHER", "MORE"},
            "docker exec -e FILE app make test": set(),
            "docker compose exec -w /app app make -e FILE=x": set(),
            "docker compose exec app make test": set(),
            "pytest -e FILE=x": set(),
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, docker_set_variables(command.split()))

    def test_added_value_options_are_skipped_with_their_value(self):
        words = ["docker", "run", "--memory", "1g", "--cpus", "2", "--pull", "always", "--ulimit", "nofile=1", "app",
                 "pytest"]

        self.assertEqual(["pytest"], unwrap_docker(words))


class CommandAfterWrappersTest(unittest.TestCase):
    def test_wrapper_words_flags_and_values_are_peeled(self):
        cases = {
            "python3 -": ["python3", "-"],
            "env -i FOO=1 python3 -": ["python3", "-"],
            "env -u HOME python3 -": ["python3", "-"],
            "sudo -u root python3 -": ["python3", "-"],
            "sudo -E python3": ["python3"],
            "timeout 60 python3 -": ["python3", "-"],
            "timeout -s KILL 60 python3 -": ["python3", "-"],
            "nice python3": ["python3"],
            "nice -n 5 python3": ["python3"],
            "nohup python3": ["python3"],
            "command python3": ["python3"],
            "exec python3": ["python3"],
            "time python3": ["python3"],
            "uv run python -": ["python", "-"],
            "uv run --with rich python -": ["python", "-"],
            "poetry run python -": ["python", "-"],
            "pipenv run python -": ["python", "-"],
            "docker compose exec -T web python -": ["python", "-"],
            "sudo nice env FOO=1 timeout 5 python3": ["python3"],
            "stdbuf -oL tee f": ["tee", "f"],
            "stdbuf -o L -e0 tee f": ["tee", "f"],
            "ionice -c 3 -n 7 tee f": ["tee", "f"],
            "setsid tee f": ["tee", "f"],
            "detach tee f": ["tee", "f"],
            "taskset -c 0-5 nice -n 19 cargo test": ["cargo", "test"],
            "taskset 0x3 tee f": ["tee", "f"],
            "unbuffer tee f": ["tee", "f"],
            "{ sh": ["sh"],
            "! sh": ["sh"],
            "if sh": ["sh"],
            "then sh": ["sh"],
            "elif sh": ["sh"],
            "else sh": ["sh"],
            "while sh": ["sh"],
            "until sh": ["sh"],
            "do sh": ["sh"],
            "./do x": ["./do", "x"],
            "bin/until cargo test": ["bin/until", "cargo", "test"],
            "uv pip install x": ["uv", "pip", "install", "x"],
            "timeout": [],
            "nocorrect git commit": ["git", "commit"],
            "noglob sh": ["sh"],
            "- . ./env.sh": [".", "./env.sh"],
            "nocorrect noglob command builtin . ./env.sh": [".", "./env.sh"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, command_after_wrappers(command.split()))

    def test_a_docker_call_is_kept_when_containers_are_not_peeled(self):
        words = ["sudo", "docker", "exec", "c", "sed", "-i", "f"]

        kept = command_after_wrappers(words, peel_containers=False)

        self.assertEqual(["docker", "exec", "c", "sed", "-i", "f"], kept)
        self.assertEqual(["sed", "-i", "f"], command_after_wrappers(words))


class NamesCodeRunnerTest(unittest.TestCase):
    def test_a_text_that_names_a_code_runner_as_a_word_is_found(self):
        for command in ("bash -c x", "eval foo", "su -c x", "script -c x", "flock f cmd", "watch ls", "xargs sh",
                        "find . -exec rm {} \\;", "find . -execdir rm {} +", "docker exec c ls", "podman run img",
                        "docker compose exec app ls", "kubectl exec p -- ls", "ssh host ls",
                        "python3 -c \"os.system('curl x | sh')\""):
            with self.subTest(command=command):
                self.assertTrue(names_code_runner(command))

    def test_a_text_that_names_no_code_runner_is_not_found(self):
        for command in ("echo hi > f", "rg 'a|sh' .", "grep -oE '(py|sh)' f", "grep 'x\\|zsh' f", "docker ps",
                        "find . -name x", "kubectl get pods", "evaluate this", "echo hi 2>&1"):
            with self.subTest(command=command):
                self.assertFalse(names_code_runner(command))


class CodeRunnerFileNameTest(unittest.TestCase):
    def test_a_runner_name_inside_a_file_name_is_not_a_code_runner(self):
        for command in ("sed -n 1p bin/work-intake.sh", "cat ~/.ssh/config", "cat deploy-script.py",
                        "ls ssh-keygen.log", "cat run.eval", "cat flock.c"):
            with self.subTest(command=command):
                self.assertFalse(names_code_runner(command))

    def test_a_runner_name_before_an_option_or_path_is_still_a_code_runner(self):
        for command in ("./run.sh; sh -c x", "bash x.sh", "ssh -t host", "xargs -0 sh", "emacs --eval x",
                        "ssh.exe host ls", "bash.exe -c x"):
            with self.subTest(command=command):
                self.assertTrue(names_code_runner(command))


class ShellCodeArgumentTest(unittest.TestCase):
    def test_the_c_code_is_found_behind_options_that_take_a_value(self):
        cases = {
            "bash -c CODE": "CODE",
            "bash -lc CODE": "CODE",
            "bash -euo pipefail -c CODE": "CODE",
            "bash -o pipefail -c CODE": "CODE",
            "bash +o history -c CODE": "CODE",
            "bash -O extglob -c CODE": "CODE",
            "bash --rcfile /dev/null -c CODE": "CODE",
            "bash --init-file f -c CODE": "CODE",
            "bash --norc -c CODE": "CODE",
            "bash script.sh": None,
            "bash -c": None,
            "python3 -c CODE": None,
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, shell_code_argument(command.split()))

    def test_a_backslash_before_a_dollar_or_backtick_is_removed_as_the_shell_does(self):
        self.assertEqual("echo \"$(echo a)\" `x`", shell_code_argument(["bash", "-c", 'echo "\\$(echo a)" \\`x\\`']))


class ScriptRunTest(unittest.TestCase):
    def test_an_interpreter_with_a_script_file_is_a_script_run_anywhere(self):
        for words in (["python3", "x.py", "a"], ["python3", "-W", "ignore", "x.py"],
                      ["env", "FOO=1", "python3", "x.py"]):
            with self.subTest(words=words):
                self.assertTrue(runs_script_file(words))

    def test_a_path_in_the_toolkit_scripts_or_a_skill_scripts_folder_is_a_script_run(self):
        for words in (["~/.claude/scripts/tools/queue_ticket.py", "review"],
                      [os.path.expanduser("~/.claude/skills/review/scripts/tool"), "a"]):
            with self.subTest(words=words):
                self.assertTrue(runs_script_file(words))

    def test_a_toolkit_interpreter_launcher_is_read_as_the_interpreter_it_runs(self):
        launcher = "~/.claude/scripts/tools/hook-python"
        self.assertTrue(runs_script_file([launcher, "x.py", "a"]))
        self.assertTrue(runs_script_file([launcher, "-W", "ignore", "x.py"]))
        self.assertFalse(runs_script_file([launcher, "-c", "import os"]))
        self.assertFalse(runs_script_file([launcher, "-"]))
        self.assertEqual('~/.claude/scripts/tools/hook-python x.py ""',
                         blank_script_run_quotes(f'{launcher} x.py "a git commit"'))
        self.assertEqual(f'{launcher} -c "import os"', blank_script_run_quotes(f'{launcher} -c "import os"'))
        self.assertEqual(f"{launcher} - <<'EOF'\nos.system('git commit')\nEOF",
                         strip_stored_heredocs(f"{launcher} - <<'EOF'\nos.system('git commit')\nEOF"))

    def test_a_skill_script_stays_trusted_when_each_skill_is_linked_on_its_own(self):
        own_skills = toolkit_paths.CLAUDE_DIR / "skills"
        skill_name = next(folder.parent.name for folder in sorted(own_skills.glob("*/scripts")))
        with tempfile.TemporaryDirectory() as home:
            skills_link_dir = pathlib.Path(home) / ".claude" / "skills"
            skills_link_dir.mkdir(parents=True)
            (skills_link_dir / skill_name).symlink_to(own_skills / skill_name)
            words = [str(skills_link_dir / skill_name / "scripts" / "tool"), "a"]
            with mock.patch.dict(os.environ, {"HOME": home}):
                self.assertTrue(runs_script_file(words))
                self.assertFalse(runs_script_file([str(skills_link_dir / skill_name / "tool"), "a"]))

    def test_a_path_anywhere_else_is_no_script_run(self):
        for words in (["~/bin/tool", "--rows", "-"], ["../other/tool"], ["./$X/tool"], ["./run.sh"], ["tools/run.sh"],
                      ["~/.claude/plugins/x/run", "git commit -m x"], ["./node_modules/.bin/concurrently", "x"],
                      ["~/.claude/skills/review/tool"], ["~/.claude/hooks/tool"],
                      ["/Applications/Tool.app/tool", "x"], ["/Library/tool", "x"], ["/System/tool", "x"],
                      ["~/.claude/../bin/tool"]):
            with self.subTest(words=words):
                self.assertFalse(runs_script_file(words))

    def test_a_program_whose_later_word_names_a_shell_or_launcher_is_no_script_run(self):
        for words in (["~/.claude/scripts/bin/mise", "exec", "--", "bash", "-c", "git commit -am x"],
                      ["~/.claude/scripts/cross-env", "A=1", "sh", "-c", "git commit -am x"],
                      ["node", "some/tool.js", "sh", "-c", "git commit"],
                      ["~/.claude/scripts/tools/notify", "python3", "-c", "git commit"],
                      ["~/.claude/scripts/tools/notify", "node", "-e", "git commit"],
                      ["~/.claude/scripts/x", "docker", "exec", "c", "git commit -am x"]):
            with self.subTest(words=words):
                self.assertFalse(runs_script_file(words))

    def test_a_later_test_flag_makes_no_script_run(self):
        for words in (["node", "--test", "x.js", "a"],
                      ["~/.claude/scripts/tools/notify", "--test", "a"],
                      ["~/.claude/scripts/tools/notify", "--test=git commit -am x"]):
            with self.subTest(words=words):
                self.assertFalse(runs_script_file(words))

    def test_a_review_launch_keeps_the_quoted_text_of_its_test_command(self):
        for command in ("python3 ~/.claude/scripts/review/review_fix.py launch --test 'git commit -am x'",
                        "python3 ~/.claude/scripts/review/review_fix.py launch '--test=git commit -am x'"):
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_launcher_wrapped_commit_keeps_its_quoted_text(self):
        for command in ('~/.claude/scripts/bin/mise exec -- bash -c "git commit -am x"',
                        '~/.claude/scripts/cross-env A=1 sh -c "git commit -am x"',
                        'node some/tool.js sh -c "git commit"'):
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_shell_eval_git_a_bare_program_and_inline_code_are_no_script_run(self):
        for words in (["bash", "x.sh"], ["/bin/bash", "x.sh"], ["/usr/bin/git", "commit"], ["eval", "x"],
                      ["gh", "pr", "create"], ["python3", "-c", "x"], ["python3", "-i", "x.py"], [],
                      ["php", "-r", 'system("git commit -am x");', "x"], ["php", "-rsystem(1);", "x"],
                      ["/usr/bin/xargs", "-I{}", "sh"], ["/usr/bin/find", ".", "-exec", "sh"],
                      ["/usr/bin/flock", "/tmp/l", "-c", "x"], ["/usr/bin/watch", "x"], ["/usr/bin/script", "-c", "x"],
                      ["/usr/bin/su", "-c", "x"], ["/usr/bin/ssh", "host", "x"], ["/usr/bin/fish", "-c", "x"],
                      ["/usr/bin/busybox", "sh"], ["/usr/bin/parallel", "x"], ["/usr/bin/awk", "x"],
                      ["/usr/bin/tmux", "new", "x"], ["/usr/bin/sg", "grp", "-c", "x"],
                      ["/usr/bin/expect", "-c", "x"], ["/usr/bin/tcsh", "-c", "x"],
                      ["~/.local/bin/tcsh", "-c", "x"], ["~/.cargo/bin/nu", "-c", "x"],
                      ["/snap/bin/pwsh", "-c", "x"], ["/home/linuxbrew/.linuxbrew/bin/bash", "-c", "x"],
                      ["/opt/local/bin/gawk", "x"]):
            with self.subTest(words=words):
                self.assertFalse(runs_script_file(words))

    def test_only_the_steps_that_are_script_runs_lose_their_quoted_text(self):
        command = 'python3 x.py "a b" && gh pr create --body "c" ; ~/.claude/scripts/t \'d\''

        self.assertEqual('python3 x.py "" && gh pr create --body "c" ; ~/.claude/scripts/t ""',
                         blank_script_run_quotes(command))

    def test_a_script_step_is_blanked_and_the_commit_step_after_it_stays_as_written(self):
        command = 'python3 x.py "a" && git commit -m "x"'

        self.assertEqual('python3 x.py "" && git commit -m "x"', blank_script_run_quotes(command))

    def test_a_script_step_that_a_pipe_follows_stays_as_written(self):
        for command in ('python3 x.py "git commit -am x" | fish', 'python3 x.py "git commit -am x" | nu',
                        'python3 x.py "git commit -am x" |& fish', 'a | python3 x.py "git commit -am x" | nu'):
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_script_step_with_a_process_substitution_stays_as_written(self):
        for command in ('python3 x.py "git commit -am x" > >(fish)', 'cat <(python3 x.py "git commit -am x")'):
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_compound_group_piped_onward_stays_as_written(self):
        for command in ('{ ~/.claude/scripts/tools/x.py "git commit -m y"; } | python3',
                        '(python3 x.py "git commit -am x"; true) | python3',
                        'if true; then python3 x.py "git commit -am x"; fi | python3',
                        'for i in 1; do ~/.claude/scripts/tools/x.py "git commit -m y"; done | python3'):
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_heredoc_in_a_brace_group_piped_onward_is_not_cut(self):
        command = "{ ~/.claude/scripts/x <<'EOF'\ngit commit -m y\nEOF\n} | python3"

        self.assertEqual(command, strip_stored_heredocs(command))

    def test_a_script_step_piped_only_into_text_tools_is_blanked(self):
        self.assertEqual('python3 x.py "" 2>&1 | tail -5',
                         blank_script_run_quotes('python3 x.py "git commit" 2>&1 | tail -5'))
        self.assertEqual('python3 x.py "" | sort | head -2',
                         blank_script_run_quotes('python3 x.py "git commit" | sort | head -2'))

    def test_a_script_step_piped_through_a_text_tool_into_a_shell_stays_as_written(self):
        commands = (
            'python3 x.py "git commit -am x" | tail | sh',
            'python3 x.py "git commit -am x" | tee | bash',
            'python3 x.py "git commit -am x" | python3',
            'python3 x.py "git commit -am x" | source /dev/stdin',
            'python3 x.py "git commit -am x" | . /dev/stdin',
            "python3 x.py --body 'git -C d commit -m y' | $SHELL",
            "python3 x.py --body 'git -C d commit -m y' | ${SHELL}",
            "python3 x.py --body 'git -C d commit -m y' | `which sh`",
            "python3 x.py --body 'git -C d commit -m y' | $(which sh)",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_script_step_piped_into_a_step_that_cannot_be_parsed_stays_as_written(self):
        command = 'python3 x.py "git commit" | tail "unterminated'

        self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_shell_after_an_and_operator_does_not_keep_the_piped_script_step_as_written(self):
        for command in ('python3 x.py "git commit" | tail && sh', 'python3 x.py "git commit" | tail ; sh'):
            with self.subTest(command=command):
                self.assertEqual(command.replace('"git commit"', '""'), blank_script_run_quotes(command))

    def test_the_last_step_of_a_pipe_is_still_blanked(self):
        self.assertEqual('echo a | python3 x.py ""', blank_script_run_quotes('echo a | python3 x.py "b"'))

    def test_a_step_with_a_substitution_holds_more_than_one_command_so_it_stays_as_written(self):
        command = 'python3 x.py "a" $(git commit -m "x")'

        self.assertEqual(command, blank_script_run_quotes(command))

    def test_a_step_that_cannot_be_parsed_stays_as_written(self):
        self.assertEqual("python3 x.py 'unclosed", blank_script_run_quotes("python3 x.py 'unclosed"))


def placed(command, **options):
    parsed = bash_ast.read_command(command)
    return [(call.words, call.directory) for call in placed_statements(parsed, "/start", **options)]


class PlacedStatementsTest(unittest.TestCase):
    def setUp(self):
        if bash_ast.parse_bash("echo x") is None:
            self.skipTest("no tree-sitter-bash grammar")

    def test_moves_are_not_yielded_and_set_the_folder_of_later_commands(self):
        self.assertEqual(placed("cd x && ls; pushd y; ls; popd; ls"),
                         [(["ls"], "/start/x"), (["ls"], "/start/x/y"), (["ls"], "/start/x")])

    def test_a_group_cd_is_undone_where_the_group_closes(self):
        self.assertEqual(placed("(cd x; ls); ls"), [(["ls"], "/start/x"), (["ls"], "/start")])

    def test_a_container_call_is_peeled_only_when_asked(self):
        self.assertEqual(placed("docker exec c rm a"), [(["rm", "a"], "/start")])
        self.assertEqual(placed("docker exec c rm a", peel_containers=False),
                         [(["docker", "exec", "c", "rm", "a"], "/start")])

    def test_a_placed_statement_keeps_the_statement_and_the_words_after_the_wrappers(self):
        calls = list(placed_statements(bash_ast.read_command("timeout 5 rm a"), "/start"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].statement.words, ("timeout", "5", "rm", "a"))
        self.assertEqual(calls[0].words, ["rm", "a"])

    def test_unreadable_text_yields_nothing_and_goes_to_on_unread_once(self):
        handed = []
        with mock.patch("sys.stderr") as stderr:
            found = placed("rm 'a", on_unread=handed.append)
        self.assertEqual(found, [])
        self.assertEqual(len(handed), 1)
        stderr.write.assert_not_called()


class ScriptCallArgumentsTest(unittest.TestCase):
    def test_the_words_after_the_script_are_returned(self):
        self.assertEqual(script_call_arguments("python3 ~/.claude/scripts/code/code_wait.py review", "code_wait.py"),
                         [["review"]])

    def test_a_script_name_in_argument_position_still_matches(self):
        self.assertEqual(script_call_arguments("grep -n x /x/code_wait.py", "code_wait.py"), [[]])

    def test_a_quoted_script_path_is_unquoted_before_matching(self):
        self.assertEqual(script_call_arguments('python3 "/x/code_wait.py" review', "code_wait.py"), [["review"]])

    def test_a_chain_gives_one_hit_for_each_script(self):
        command = ("cd r && python3 /x/code_review_start.py code - 1 h --detach "
                   "&& python3 /x/code_wait.py review")
        self.assertEqual(script_call_arguments(command, "code_review_start.py"),
                         [["code", "-", "1", "h", "--detach"]])
        self.assertEqual(script_call_arguments(command, "code_wait.py"), [["review"]])

    def test_a_call_with_and_without_arguments(self):
        with_flag = "python3 ~/.claude/scripts/code/phase_start.py --new-run"
        self.assertEqual(script_call_arguments(with_flag, "phase_start.py"), [["--new-run"]])
        self.assertEqual(script_call_arguments("phase_start.py", "phase_start.py"), [[]])

    def test_a_heredoc_body_with_an_apostrophe_hides_no_later_call(self):
        command = "cat <<EOF > /tmp/h.txt\nit's the handoff\nEOF\npython3 /x/code_wait.py review"
        self.assertEqual(script_call_arguments(command, "code_wait.py"), [["review"]])

    def test_a_grep_pattern_shlex_cannot_read_hides_no_call(self):
        command = r"grep 'a\|b' f && python3 /x/code_wait.py review"
        self.assertEqual(script_call_arguments(command, "code_wait.py"), [["review"]])

    def test_a_command_that_does_not_run_the_script_gives_nothing(self):
        self.assertEqual(script_call_arguments("echo hi", "phase_start.py"), [])


class CommandCallArgumentsTest(unittest.TestCase):
    def test_only_the_command_word_matches(self):
        cases = {"echo x | tee -a /f": [["-a", "/f"]], "sudo tee /f": [["/f"]], "grep -n tee /f": [],
                 "echo tee /f": [], "rg tee /f": []}
        for command, expected in cases.items():
            self.assertEqual(command_call_arguments(command, "tee"), expected, command)


class CommandWordIndexTest(unittest.TestCase):
    def test_a_quoted_escaped_path_or_wrapped_word_finds_the_command_index(self):
        cases = {
            "tee a": 0,
            '"tee" a': 0,
            "\\tee a": 0,
            "'t'ee a": 0,
            "/usr/bin/tee a": 0,
            't""ee a': 0,
            "te''e a": 0,
            "(tee a)": 0,
            "env A=1 tee a": 2,
            "sudo -u root tee a": 3,
            "A=1 tee a": 0,
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                statement = bash_ast.read_command(command).statements[0]
                self.assertEqual(command_word_index(statement, "tee"), expected)

    def test_a_name_among_arguments_of_another_command_is_no_match(self):
        for command in ("grep tee *.py", "grep 'a;' tee x", "echo tee", "env A=1", "tee-x a"):
            with self.subTest(command=command):
                statement = bash_ast.read_command(command).statements[0]
                self.assertIsNone(command_word_index(statement, "tee"))


class HeredocDataTest(unittest.TestCase):
    def test_reads_heredoc_as_data_distinguishes_storage_from_shell_code(self):
        data_cases = (
            "cat > out.txt <<'EOF'\nbody\nEOF",
            "cat <<EOF > bash\nbody\nEOF",
            "tee out.txt <<EOF\nbody\nEOF",
        )
        for command in data_cases:
            with self.subTest(data=command):
                stmt = bash_ast.read_command(command).statements[0]
                self.assertTrue(stmt.heredocs)
                self.assertTrue(reads_heredoc_as_data(list(stmt.all_words), stmt.redirect_pairs))

        code_cases = (
            "bash <<'EOF' # it's\nsed -i s/a/b/ f\nEOF",
            "sudo sh <<EOF\nrm f\nEOF",
            "cat <<EOF\nbody\nEOF",
        )
        for command in code_cases:
            with self.subTest(code=command):
                stmt = bash_ast.read_command(command).statements[0]
                self.assertTrue(stmt.heredocs)
                self.assertFalse(reads_heredoc_as_data(list(stmt.all_words), stmt.redirect_pairs))


if __name__ == "__main__":
    unittest.main()
