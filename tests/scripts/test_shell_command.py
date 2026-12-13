"""Checks for shell_command.py: reading a command line as steps joined by operators."""
import os
import pathlib
import sys
import unittest

import toolkit_paths

HERE = pathlib.Path(__file__).resolve().parent
LIVE_SCRIPTS_DIR = toolkit_paths.LIB_DIR
SCRIPTS_DIR = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or (HERE if (HERE / "shell_command.py").exists()
                                                                  else LIVE_SCRIPTS_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

from git_commit_calls import (
    UNPLACED_COMMIT,
    git_call_commits,
    git_commit_dirs,
    runs_commit_call,
)
from shell_command import (
    and_steps,
    and_steps_or_whole,
    is_redirect_word,
    parse_raw_simple_commands,
    parse_simple_commands,
    process_substitution_bounds,
    raw_words_without_redirections,
    redirect_takes_next_word,
    redirection_writes_file,
    segment_words,
    split_command_steps,
    split_simple_commands,
    substitution_spans,
    without_process_substitutions,
    without_redirection_words,
    without_substitution_bodies,
    without_substitutions,
    words_by_blank,
    words_without_redirections,
)
from shell_steps import group_depth_change, legacy_runs_only_after_success, legacy_step_surely_ran


def plain_commit_call(words, _directory):
    """A commit_call for git_commit_dirs: a call commits when git_call_commits says it does by itself."""
    return git_call_commits(words)


def plain_commit_dirs(command, start_dir):
    """git_commit_dirs where a call commits when git_call_commits says it does by itself."""
    placed = git_commit_dirs(command, start_dir, plain_commit_call)
    return None if placed is None else placed.commit_dirs


class RedirectWordTest(unittest.TestCase):
    def test_a_word_that_starts_a_redirect_is_one(self):
        for word in (">", "2>", "&>f", ">>f"):
            self.assertTrue(is_redirect_word(word), word)
        for word in ("echo", "a>b", "-i"):
            self.assertFalse(is_redirect_word(word), word)

    def test_a_redirect_word_with_no_target_takes_the_next_word(self):
        for word in (">", "2>", "&>", ">&", ">>&", "<&", "0<&", ">|", ">>|", "&>|", ">!", ">>!", ">&|", ">>&|", "&>>|"):
            self.assertTrue(redirect_takes_next_word(word), word)
        for word in (">f", "&>f", "2>&1"):
            self.assertFalse(redirect_takes_next_word(word), word)


class WithoutRedirectionWordsTest(unittest.TestCase):
    def test_a_redirect_word_and_the_target_of_a_bare_one_are_dropped(self):
        cases = {
            ("push", "origin", "feature", ">", "main"): ["push", "origin", "feature"],
            ("push", "origin", "feature", "2>", "master"): ["push", "origin", "feature"],
            ("restore", "src", ">", "."): ["restore", "src"],
            ("restore", "src", ">out", "f"): ["restore", "src", "f"],
            ("restore", "src", "2>&1"): ["restore", "src"],
            ("restore", "src", "&>f"): ["restore", "src"],
        }
        for words, expected in cases.items():
            with self.subTest(words=words):
                self.assertEqual(without_redirection_words(list(words), list(words)), expected)

    def test_a_word_that_is_quoted_in_the_blanked_words_stays_an_argument(self):
        self.assertEqual(without_redirection_words(["push", ">", "main"], ["push", '""', "main"]),
                         ["push", ">", "main"])


class GitCommitDirsTest(unittest.TestCase):
    def test_each_commit_is_read_in_the_dir_its_cd_and_git_c_name(self):
        cases = (
            ("git commit -m x", ["/a"]),
            ("cd /b && git commit -m x", ["/b"]),
            ("( cd /b && git commit -m x )", ["/b"]),
            ("cd b && git -C c commit -m x", ["/a/b/c"]),
            ("git -C /c commit -m \"$(echo hi)\"", ["/c"]),
            ("cd /b; git commit -m x; cd /c; git commit -m y", ["/b", "/c"]),
            ("cd ~/r && git commit", [os.path.expanduser("~/r")]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_each_call_that_makes_a_commit_is_read_in_its_dir_and_a_sequence_end_is_not(self):
        cases = (
            ("git merge --no-edit side", ["/a"]),
            ("cd /b && git -C c cherry-pick abc", ["/b/c"]),
            ("git revert HEAD", ["/a"]),
            ("git rebase --continue", ["/a"]),
            ("git rebase main", []),
            ("git merge --abort", []),
            ("git cherry-pick --quit", []),
            ("git rebase --skip", ["/a"]),
            ("git am --continue", ["/a"]),
            ("git am --abort", []),
            ("git merge --no-commit side", []),
            ("git merge --squash side", []),
            ("git cherry-pick -n abc", []),
            ("git cherry-pick --no-commit abc", []),
            ("git revert -n abc", []),
            ("git revert --no-commit abc", []),
            ("git am --skip", ["/a"]),
            ("git am --quit", []),
            ("git revert --abort", []),
            ("git am --show-current-patch", []),
            ("git merge --no-commit --commit side", ["/a"]),
            ("git merge --commit --no-commit side", []),
            ("git merge --squash --no-commit --commit side", ["/a"]),
            ("git merge --squash --no-squash side", ["/a"]),
            ("git merge --no-squash --squash side", []),
            ("git merge --no-commit --abort", []),
            ("git pull origin main", []),
            ("git cherry-pick --continue", ["/a"]),
            ("git revert --skip", ["/a"]),
            ("git merge --ff-only origin/master", []),
            ("git merge --ff-only --no-ff side", ["/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_a_commit_message_holding_a_stop_flag_still_commits(self):
        cases = (
            ('git commit -m "handle --abort"', ["/a"]),
            ("git commit -m --abort", ["/a"]),
            ("git commit -m --quit", ["/a"]),
            ("git commit --no-commit -m x", ["/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_a_stop_flag_given_as_an_options_value_is_a_message_not_a_stop(self):
        cases = (
            ("git merge --no-ff -m --abort side", ["/a"]),
            ("git merge -m --quit side", ["/a"]),
            ("git merge -m --squash side", ["/a"]),
            ("git merge -m --no-commit side", ["/a"]),
            ("git merge -F --abort side", ["/a"]),
            ("git merge -m msg --squash side", []),
            ("git am --exclude --abort mbox", ["/a"]),
            ("git cherry-pick -m --abort abc", ["/a"]),
            ("git revert -m 1 --no-commit abc", []),
            ("git cherry-pick -X --quit abc", ["/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_abort_and_quit_end_the_sequence_only_as_the_calls_one_argument(self):
        cases = (
            ("git merge --abort", []),
            ("git am --quit", []),
            ("git merge --abort side", ["/a"]),
            ("git merge side --abort", ["/a"]),
            ("git cherry-pick --abort abc", ["/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_a_commit_call_given_to_git_commit_dirs_decides_which_calls_count(self):
        placed = git_commit_dirs("cd /b && git -C c ci -m x && git status && git -C d status", "/a",
                                 lambda words, directory: "ci" in words and directory == "/b/c")
        self.assertEqual(["/b/c"], placed.commit_dirs)
        self.assertEqual(["git", "-C", "c", "ci", "-m", "x"], placed.first_call_words)

    def test_a_git_call_after_parallel_xargs_or_find_exec_is_placed(self):
        commands = ("parallel git merge ::: x", "xargs git merge", "find . -exec git merge {} ;",
                    "find . -execdir git merge {} ;", "watch git merge", "flock /tmp/l git merge topic")
        for command in commands:
            with self.subTest(command=command):
                placed = git_commit_dirs(command, "/a", lambda words, _directory: "merge" in words)
                self.assertEqual(["/a"], placed.commit_dirs)
                self.assertEqual("git", placed.first_call_words[0])

    def test_a_group_opened_after_an_operator_and_a_newline_reads_like_the_one_line_form(self):
        one_line = plain_commit_dirs("true && (cd /tmp && git commit -m x)\ngit commit -m y", "/a")
        broken = plain_commit_dirs("true &&\n(cd /tmp && git commit -m x)\ngit commit -m y", "/a")
        self.assertEqual(["/tmp", "/a"], one_line)
        self.assertEqual(one_line, broken)

    def test_find_without_exec_is_no_launcher(self):
        self.assertEqual([], plain_commit_dirs("find . -name git merge", "/a"))

    def test_a_git_word_that_is_only_an_argument_starts_no_call(self):
        for command in ("echo git merge topic", "echo run git commit now", "git log --grep git merge",
                        "git diff HEAD -- git commit"):
            with self.subTest(command=command):
                self.assertEqual([], plain_commit_dirs(command, "/a"))

    def test_a_commit_call_that_answers_unplaced_commit_is_listed_unplaced_and_names_no_dir(self):
        placed = git_commit_dirs("git -C /b ship && git -C /c ci", "/a",
                                 lambda words, _directory: UNPLACED_COMMIT if "ship" in words else True)
        self.assertEqual(["/c"], placed.commit_dirs)
        self.assertEqual([["git", "-C", "/b", "ship"]], placed.unplaced)

    def test_a_commit_that_cannot_be_placed_is_listed_in_the_unplaced_argument_and_a_placed_one_is_not(self):
        commands = ('cd "$WT" && git commit -m x', "popd && git commit -m x",
                    "env -C /b git commit -m x", "git --git-dir=/b/.git commit -m x")
        for command in commands:
            with self.subTest(command):
                placed = git_commit_dirs(command, "/a", plain_commit_call)
                self.assertEqual([], placed.commit_dirs)
                self.assertEqual(1, len(placed.unplaced))
        placed = git_commit_dirs("cd /b && git commit -m x && git -C /c status", "/a", plain_commit_call)
        self.assertEqual([], placed.unplaced)

    def test_a_command_with_no_commit_names_no_dir_and_one_that_cannot_be_read_is_none(self):
        for command in ("cd /b && git status", "ls"):
            with self.subTest(command):
                self.assertEqual([], plain_commit_dirs(command, "/a"))
        self.assertIsNone(plain_commit_dirs("git commit -m 'unclosed", "/a"))

    def test_a_commit_after_a_cd_to_a_folder_the_shell_expands_is_left_out(self):
        for command in ('cd "$B" && git commit -m x', "cd $D && git commit -m x", "cd /b && cd $D && git commit"):
            with self.subTest(command):
                self.assertEqual([], plain_commit_dirs(command, "/a"))

    def test_popd_and_cd_dash_return_to_the_dir_they_name(self):
        cases = (
            ("pushd /b && popd && git commit", ["/a"]),
            ("pushd /b && git commit && popd && git commit", ["/b", "/a"]),
            ("cd /b && cd - && git commit", ["/a"]),
            ("cd /b && cd - && cd - && git commit", ["/b"]),
            ("(cd /b && cd -) && git commit", ["/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_a_commit_after_a_popd_or_cd_dash_with_nothing_to_return_to_is_left_out(self):
        for command in ("popd && git commit", "cd - && git commit", "pushd && git commit"):
            with self.subTest(command):
                self.assertEqual([], plain_commit_dirs(command, "/a"))

    def test_a_commit_run_through_env_or_sudo_with_a_chdir_is_left_out(self):
        for command in ("env -C /b git commit", "env -C/b git commit", "env --chdir=/b git commit",
                        "sudo -D /b git commit", "sudo -D/b git commit", "sudo --chdir=/b git commit",
                        "env -vC /b git commit", "sudo -vD /b git commit", "env -iC /b git commit",
                        "env -C /b git commit && git commit"):
            with self.subTest(command):
                expected = ["/a"] if command.endswith("&& git commit") else []
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))
        self.assertEqual(["/a"], plain_commit_dirs("env -u X git commit", "/a"))
        self.assertEqual(["/a"], plain_commit_dirs("env -iu X git commit", "/a"))

    def test_sudo_dash_c_closes_descriptors_and_does_not_move_a_commit(self):
        self.assertEqual(["/a"], plain_commit_dirs("sudo -C 3 git commit", "/a"))

    def test_a_cd_inside_a_subshell_does_not_move_a_commit_after_the_subshell_closes(self):
        cases = (
            ("(cd /other && make) && git commit -m x", ["/a"]),
            ("(cd /other)\ngit commit -m x", ["/a"]),
            ("( (cd /x && make) && cd /y && git commit -m x )", ["/y"]),
            ("(cd /b && git commit -m x)", ["/b"]),
            ("(cd /b && git commit -m x) && git commit -m y", ["/b", "/a"]),
        )
        for command, expected in cases:
            with self.subTest(command):
                self.assertEqual(expected, plain_commit_dirs(command, "/a"))

    def test_a_commit_whose_git_options_are_not_followed_is_left_out(self):
        for command in ("git --git-dir=/g commit -m x", "git --work-tree /w commit -m x", "git -C '' commit"):
            with self.subTest(command):
                self.assertEqual([], plain_commit_dirs(command, "/a"))


class RunsCommitCallTest(unittest.TestCase):
    def test_a_pull_is_no_commit_call(self):
        self.assertFalse(git_call_commits(["git", "pull"]))
        self.assertFalse(runs_commit_call(["git", "pull", "--no-rebase"]))

    def test_a_commit_call_behind_a_launcher_counts_and_one_behind_echo_does_not(self):
        for command in (["parallel", "git", "merge", "x"], ["flock", "/tmp/l", "git", "merge", "x"],
                        ["watch", "git", "merge"], ["find", ".", "-execdir", "git", "merge", "{}", ";"]):
            with self.subTest(command=command):
                self.assertTrue(runs_commit_call(command))
        self.assertFalse(runs_commit_call(["echo", "git", "merge", "x"]))
        self.assertFalse(runs_commit_call(["find", ".", "-name", "git", "merge"]))


class AndStepsTest(unittest.TestCase):
    def test_a_command_joined_only_by_and_gives_its_stripped_steps(self):
        self.assertEqual(["ruff check .", "pytest -q"], and_steps("ruff check . && pytest -q"))

    def test_an_operator_inside_a_parenthesised_group_stays_in_its_step(self):
        cases = {
            "lint && (cd web && npm exec -- vitest run)": ["lint", "(cd web && npm exec -- vitest run)"],
            "(cd web && npm test) && (cd api; pytest | tail || true)": ["(cd web && npm test)",
                                                                       "(cd api; pytest | tail || true)"],
            "(a && b) | c": None,
            "(a && b) || c": None,
            "'(' && x": ["'('", "x"],
        }
        for command, expected in cases.items():
            with self.subTest(command):
                self.assertEqual(expected, and_steps(command))

    def test_any_other_operator_gives_none(self):
        for command in ("a || b", "a | b", "a && b; c", "a & b"):
            with self.subTest(command):
                self.assertIsNone(and_steps(command))

    def test_any_other_operator_gives_the_stripped_command_as_the_one_step_when_asked_for_the_whole(self):
        self.assertEqual(["ruff check .", "pytest -q"], and_steps_or_whole(" ruff check . && pytest -q "))
        self.assertEqual(["a && b; c"], and_steps_or_whole(" a && b; c "))


class WordsByBlankTest(unittest.TestCase):
    def test_text_is_split_on_blanks_and_newlines_with_quotes_ignored(self):
        self.assertEqual(["sed", "-i", "'s/a", "b/'", "f"], words_by_blank("sed  -i\t's/a b/'\nf "))

    def test_an_unbalanced_quote_makes_segment_words_fall_back_to_the_same_split(self):
        self.assertEqual(["echo", "'a", "b"], words_by_blank("echo 'a b"))
        self.assertEqual(words_by_blank("echo 'a b"), segment_words("echo 'a b"))


class WithoutSubstitutionBodiesTest(unittest.TestCase):
    def test_the_inside_of_each_substitution_is_replaced(self):
        cases = {'tee a "$(ls *)"': 'tee a "$(x)"', "tee `ls *` b": "tee `x` b", "tee a*": "tee a*"}
        for text, expected in cases.items():
            self.assertEqual(without_substitution_bodies(text), expected, text)


class WithoutSubstitutionsTest(unittest.TestCase):
    def test_each_outermost_span_is_replaced_whole(self):
        cases = {"F=$(git x)/stop.md && cat": "F=x/stop.md && cat", "a `ls *` b": "a x b",
                 "$(a $(b)) c": "x c", "tee a*": "tee a*", "echo '$(ls)'": "echo '$(ls)'"}
        for text, expected in cases.items():
            self.assertEqual(without_substitutions(text), expected, text)


class WithoutProcessSubstitutionsTest(unittest.TestCase):
    def test_each_outermost_span_is_replaced_whole(self):
        cases = {"diff <(a | head) b": "diff x b", "m < <(a | head -3)": "m < x", "t >(a; b) c": "t x c",
                 "a <(b <(c)) d": "a x d", "echo '<(a | b)'": "echo '<(a | b)'", "a < b": "a < b",
                 "a <(b": "a x"}
        for text, expected in cases.items():
            self.assertEqual(without_process_substitutions(text), expected, text)


class RawWordsWithoutRedirectionsTest(unittest.TestCase):
    def test_quotes_stay_and_redirections_with_bare_targets_are_left_out(self):
        cases = {
            'tee "a b" > out 2>&1 \'c\'': ["tee", '"a b"', "'c'"],
            "env A=\"a tee b*\" tee f": ["env", 'A="a tee b*"', "tee", "f"],
            "echo \\tee >out x": ["echo", "\\tee", "x"],
            "tee >| out a": ["tee", "a"],
            "tee >>| out a": ["tee", "a"],
            "tee &>| out a": ["tee", "a"],
        }
        for text, expected in cases.items():
            self.assertEqual(raw_words_without_redirections(text), expected, text)


class WordsWithoutRedirectionsTest(unittest.TestCase):
    def test_an_unquoted_redirection_is_left_out_with_its_bare_target(self):
        cases = {
            "sed -i s/a/b/ f > out.log": ["sed", "-i", "s/a/b/", "f"],
            "sed -i s/a/b/ f 2>&1": ["sed", "-i", "s/a/b/", "f"],
            "sed -i s/a/b/ f >out.log g": ["sed", "-i", "s/a/b/", "f", "g"],
            "sed -i s/a/b/ f &> out.log": ["sed", "-i", "s/a/b/", "f"],
        }
        for text, expected in cases.items():
            self.assertEqual(words_without_redirections(text), expected, text)

    def test_a_quoted_or_escaped_redirect_look_alike_stays_a_word(self):
        cases = {
            "x '>&' f": ["x", ">&", "f"],
            'x ">&" f': ["x", ">&", "f"],
            "x '2>&' f": ["x", "2>&", "f"],
            "x '>' f": ["x", ">", "f"],
            "x '2>' f": ["x", "2>", "f"],
            "x \\> f": ["x", ">", "f"],
        }
        for text, expected in cases.items():
            self.assertEqual(words_without_redirections(text), expected, text)

    def test_a_quoted_script_with_an_escaped_ampersand_keeps_the_real_redirection_after_it(self):
        self.assertEqual(words_without_redirections("sed -i 's/a/g(\\&c)/' f 2>&1"), ["sed", "-i", "s/a/g(\\&c)/", "f"])

    def test_an_unclosed_quote_gives_none(self):
        self.assertIsNone(words_without_redirections("echo 'a b"))


class SplitSimpleCommandsTest(unittest.TestCase):
    def test_operators_and_groups_end_a_command_and_quotes_are_resolved(self):
        self.assertEqual(split_simple_commands('(cd x && git add "a b.md") ; git commit -m \'it is\' | cat & ls'),
                         [["cd", "x"], ["git", "add", "a b.md"], ["git", "commit", "-m", "it is"], ["cat"], ["ls"]])

    def test_an_unquoted_newline_ends_a_command_but_a_quoted_one_stays_in_the_word(self):
        self.assertEqual(split_simple_commands('git add a.md\ngit commit -m "one\ntwo"\n\n'),
                         [["git", "add", "a.md"], ["git", "commit", "-m", "one\ntwo"]])
        self.assertEqual(split_simple_commands("a &&\nb"), [["a"], ["b"]])

    def test_redirections_and_their_targets_are_dropped(self):
        self.assertEqual(split_simple_commands("git commit -m x 2>&1 >out.log"), [["git", "commit", "-m", "x"]])
        self.assertEqual(split_simple_commands("a &>/dev/null & b >> f"), [["a"], ["b"]])

    def test_a_hash_word_is_kept_not_read_as_a_comment(self):
        self.assertEqual(split_simple_commands("git add a.md # b"), [["git", "add", "a.md", "#", "b"]])

    def test_an_empty_quoted_word_is_a_word(self):
        self.assertEqual(split_simple_commands('git commit -m ""'), [["git", "commit", "-m", ""]])

    def test_text_it_cannot_trust_raises(self):
        for command in ('git commit -m "open', 'git commit -m ";"', "git commit -m '&&'", r"git add a\;b",
                        'a ";"', "a ;> b", 'a ">" b', "a '(' b", 'a "|" b', r"a \> b"):
            with self.assertRaises(ValueError, msg=command):
                split_simple_commands(command)

    def test_a_quoted_word_holding_only_a_newline_raises(self):
        for command in ('git commit -m y docs/x.md "\n" ls src/a.py', "a '\n' b", 'a "\n\n" b'):
            with self.assertRaises(ValueError, msg=command):
                split_simple_commands(command)

    def test_a_number_then_a_space_then_a_redirection_raises_but_a_file_descriptor_does_not(self):
        for command in ("git add a.md 5 >/dev/null", "a 5 > f", "a 12\t<in"):
            with self.assertRaises(ValueError, msg=command):
                split_simple_commands(command)
        self.assertEqual(split_simple_commands("a 2>&1 b 3>f"), [["a", "b"]])
        self.assertEqual(split_simple_commands("echo 5"), [["echo", "5"]])


class ParseRawSimpleCommandsTest(unittest.TestCase):
    def test_a_word_keeps_its_quotes(self):
        self.assertEqual(parse_raw_simple_commands("rm \"d/a\" 'd/b'"), [["rm", "\"d/a\"", "'d/b'"]])

    def test_a_redirection_is_left_out(self):
        self.assertEqual(parse_raw_simple_commands("rm d/c >x 2>&1"), [["rm", "d/c"]])

    def test_a_pipe_and_an_and_list_split_into_commands(self):
        self.assertEqual(parse_raw_simple_commands("rm d/c |& wc d/e && ls"),
                         [["rm", "d/c"], ["wc", "d/e"], ["ls"]])

    def test_unreadable_text_raises_as_the_resolved_reading_does(self):
        with self.assertRaises(ValueError):
            parse_raw_simple_commands("rm 'd/a")


class ParseSimpleCommandsTest(unittest.TestCase):
    def test_each_command_carries_its_redirections_with_their_targets(self):
        self.assertEqual(parse_simple_commands("echo x >> a.txt 2>&1 && git show HEAD:a > b <in &>c"),
                         [(["echo", "x"], [(">>", "a.txt"), (">&", "1")]),
                          (["git", "show", "HEAD:a"], [(">", "b"), ("<", "in"), ("&>", "c")])])

    def test_a_redirection_with_no_words_is_still_a_command_but_not_a_split_one(self):
        self.assertEqual(parse_simple_commands("echo x; > f"), [(["echo", "x"], []), ([], [(">", "f")])])
        self.assertEqual(split_simple_commands("echo x; > f"), [["echo", "x"]])

    def test_a_redirection_with_no_target_gets_an_empty_one(self):
        self.assertEqual(parse_simple_commands("a >"), [(["a"], [(">", "")])])
        self.assertEqual(parse_simple_commands("a > ; b"), [(["a"], [(">", "")]), (["b"], [])])
        self.assertEqual(parse_simple_commands("a > > f"), [(["a"], [(">", ""), (">", "f")])])

    def test_a_quoted_target_is_resolved_and_a_run_of_operator_characters_it_cannot_sort_raises(self):
        self.assertEqual(parse_simple_commands('a > "/dev/null"'), [(["a"], [(">", "/dev/null")])])
        with self.assertRaises(ValueError):
            parse_simple_commands("a <| f")

    def test_a_clobber_redirection_is_an_output_redirection(self):
        self.assertEqual(parse_simple_commands("echo x >| f.txt"), [(["echo", "x"], [(">|", "f.txt")])])
        self.assertTrue(redirection_writes_file(">|", "f.txt"))

    def test_an_adjacent_bang_clobber_is_an_output_redirection_and_a_spaced_bang_is_a_file_name(self):
        self.assertEqual(parse_simple_commands("echo x >! f.txt"), [(["echo", "x"], [(">|", "f.txt")])])
        self.assertEqual(parse_simple_commands("echo x >>! f.txt"), [(["echo", "x"], [(">>|", "f.txt")])])
        self.assertEqual(parse_simple_commands("echo x >!f.txt"), [(["echo", "x"], [(">|", "f.txt")])])
        self.assertEqual(parse_simple_commands("echo x > !f.txt"), [(["echo", "x"], [(">", "!f.txt")])])
        self.assertEqual(parse_simple_commands("echo '>!' x"), [(["echo", ">!", "x"], [])])


class SplitCommandStepsTest(unittest.TestCase):
    def test_each_step_carries_the_operator_before_it(self):
        steps = split_command_steps("a && b || c | d; e\nf")
        self.assertEqual(steps, [("", "a "), ("&&", " b "), ("||", " c "), ("|", " d"), (";", " e"), (";", "f")])

    def test_single_step_has_no_operator(self):
        self.assertEqual(split_command_steps("ls -la"), [("", "ls -la")])

    def test_a_newline_after_a_list_operator_continues_the_list(self):
        cases = {
            "a &&\nb": [("", "a "), ("&&", "\nb")],
            "a ||  \n\n b": [("", "a "), ("||", "  \n\n b")],
            "a |\nb": [("", "a "), ("|", "\nb")],
            "a |&\nb": [("", "a |&\nb")],
            "a |& # c\nb": [("", "a |& # c\nb")],
            "a && # c\nb": [("", "a "), ("&&", " # c\nb")],
            "a && 'x # y'\nb": [("", "a "), ("&&", " 'x # y'"), (";", "b")],
            "a &\nb": [("", "a "), ("&", ""), (";", "b")],
            "a;\nb": [("", "a"), (";", ""), (";", "b")],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(split_command_steps(command), expected)

    def test_an_input_descriptor_copy_is_no_lone_ampersand(self):
        self.assertEqual(split_command_steps("cat <&3 | b"), [("", "cat <&3 "), ("|", " b")])

    def test_a_lone_ampersand_is_an_operator(self):
        self.assertEqual(split_command_steps("a & b &"), [("", "a "), ("&", " b "), ("&", "")])

    def test_redirect_and_pipe_stderr_ampersands_stay_inside_their_step(self):
        for command in ("a 2>&1", "a >&2", "a &> f", "a &>> f", "a |& b"):
            self.assertEqual(len(split_command_steps(command)), 1, command)
        self.assertEqual(len(split_command_steps("a >f 2>&1 | b")), 2)

    def test_a_quoted_operator_stays_inside_its_step(self):
        steps = split_command_steps("rg -n 'typecheck|tsc|lint' f | head")
        self.assertEqual(steps, [("", "rg -n 'typecheck|tsc|lint' f "), ("|", " head")])
        for command in ('echo "a && b"', "echo 'a || b; c'", "echo a\\;b", 'echo "x\\" | y"'):
            self.assertEqual(len(split_command_steps(command)), 1, command)

    def test_an_unquoted_pipe_after_a_quoted_one_still_splits(self):
        self.assertEqual(len(split_command_steps("npm test | tee x")), 2)
        self.assertEqual(len(split_command_steps("echo 'a|b' && echo \"c;d\" ; ls")), 3)


class RunsOnlyAfterSuccessTest(unittest.TestCase):
    def test_steps_chained_by_and_run_only_after_the_earlier_step_succeeded(self):
        steps = split_command_steps("a && b && c")
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 1))
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 2))
        self.assertTrue(legacy_runs_only_after_success(steps, 1, 2))

    def test_semicolon_newline_or_and_pipe_let_the_later_step_run_after_a_failure(self):
        for command in ("a ; b", "a\nb", "a || b", "a | b"):
            steps = split_command_steps(command)
            self.assertFalse(legacy_runs_only_after_success(steps, 0, 1), command)

    def test_one_loose_operator_anywhere_between_the_steps_breaks_the_chain(self):
        steps = split_command_steps("a && b; c")
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 1))
        self.assertFalse(legacy_runs_only_after_success(steps, 0, 2))
        self.assertFalse(legacy_runs_only_after_success(steps, 1, 2))

    def test_a_step_is_not_gated_by_itself_or_by_a_later_step(self):
        steps = split_command_steps("a && b && c")
        self.assertFalse(legacy_runs_only_after_success(steps, 1, 1))
        self.assertFalse(legacy_runs_only_after_success(steps, 2, 0))

    def test_a_group_opened_on_the_line_after_an_operator_keeps_the_chain_inside_it(self):
        for command in ("a &&\n{ b; c; }", "a &&\n(b; c)"):
            steps = split_command_steps(command)
            with self.subTest(command=command):
                self.assertEqual(1, group_depth_change(steps[1][1]))
                self.assertTrue(legacy_runs_only_after_success(steps, 0, 2), command)

    def test_a_brace_group_after_an_operator_and_a_newline_opens_a_group(self):
        self.assertEqual(1, group_depth_change("\n{ cd x"))
        self.assertEqual(1, group_depth_change(" { cd x"))
        self.assertEqual(1, group_depth_change("\n(cd x"))

    def test_pipes_after_the_first_and_keep_the_chain(self):
        steps = split_command_steps("a && b 2>&1 | tail && c | tail")
        self.assertEqual([legacy_runs_only_after_success(steps, 0, later) for later in (1, 2, 3, 4)], [True] * 4)

    def test_a_pipe_right_after_the_earlier_step_breaks_the_chain(self):
        steps = split_command_steps("a | cat && b")
        self.assertFalse(legacy_runs_only_after_success(steps, 0, 2))

    def test_a_group_entered_through_and_holds_the_chain_until_it_closes(self):
        steps = split_command_steps("a && { b; c; }; d")
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 1))
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 2))
        self.assertFalse(legacy_runs_only_after_success(steps, 0, 4))
        steps = split_command_steps("a && (b; c); d")
        self.assertTrue(legacy_runs_only_after_success(steps, 0, 2))
        self.assertFalse(legacy_runs_only_after_success(steps, 0, 3))

    def test_a_group_that_is_not_entered_through_and_gives_no_chain(self):
        steps = split_command_steps("a; { b; c; }")
        self.assertFalse(legacy_runs_only_after_success(steps, 0, 2))

    def test_an_or_before_the_earlier_step_can_skip_it(self):
        self.assertFalse(legacy_runs_only_after_success(split_command_steps("t || a && b"), 1, 2))
        self.assertFalse(legacy_runs_only_after_success(split_command_steps("x && t || a && b"), 2, 3))
        self.assertTrue(legacy_runs_only_after_success(split_command_steps("t || x; a && b"), 2, 3))
        self.assertTrue(legacy_runs_only_after_success(split_command_steps("t || x\na && b"), 2, 3))
        self.assertTrue(legacy_runs_only_after_success(split_command_steps("t & a && b"), 1, 2))

    def test_a_lone_ampersand_ends_the_chain(self):
        self.assertFalse(legacy_runs_only_after_success(split_command_steps("a & b"), 0, 1))
        self.assertFalse(legacy_runs_only_after_success(split_command_steps("a && b & c"), 0, 2))


class StepSurelyRanTest(unittest.TestCase):
    def test_after_success_only_or_hides_a_step(self):
        steps = split_command_steps("a && b || c")
        self.assertEqual([legacy_step_surely_ran(steps, i, True) for i in range(3)], [True, True, False])

    def test_after_failure_setup_steps_do_not_hide_the_next_step(self):
        steps = split_command_steps("cd x && source v && FOO=1 && export A=1 && pytest && eslint")
        self.assertEqual([legacy_step_surely_ran(steps, i, False) for i in range(6)],
                         [True, True, True, True, True, False])

    def test_after_failure_a_setup_step_before_a_newline_continuation_does_not_hide_the_next_step(self):
        steps = split_command_steps("cd /r &&\nsource env &&\nmake test")
        self.assertEqual([legacy_step_surely_ran(steps, i, False) for i in range(3)], [True, True, True])

    def test_after_failure_and_or_both_hide_a_step(self):
        steps = split_command_steps("a && b; c")
        self.assertEqual([legacy_step_surely_ran(steps, i, False) for i in range(3)], [True, False, False])

    def test_after_failure_semicolon_and_pipe_steps_ran(self):
        steps = split_command_steps("a; b | c")
        self.assertEqual([legacy_step_surely_ran(steps, i, False) for i in range(3)], [True, True, True])

    def test_a_step_sent_to_the_background_never_surely_ran(self):
        steps = split_command_steps("a & b")
        self.assertEqual([legacy_step_surely_ran(steps, i, True) for i in range(2)], [False, True])
        steps = split_command_steps("x; a && b | c &")
        self.assertEqual([legacy_step_surely_ran(steps, i, True) for i in range(4)], [True, False, False, False])


class SubstitutionSpansTest(unittest.TestCase):
    def test_a_span_is_found_outside_quotes_and_inside_double_quotes(self):
        cases = {
            "echo $(a; b) x": ["a; b"],
            'echo "$(a > f)"': ["a > f"],
            "echo `a > f`": ["a > f"],
            'echo "`a`" $(b)': ["a", "b"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, substitution_spans(command))

    def test_only_the_outermost_span_is_returned_with_its_inner_text_whole(self):
        self.assertEqual(["a $(b) c"], substitution_spans("echo $(a $(b) c)"))

    def test_a_span_in_single_quotes_a_comment_or_after_a_backslash_is_text(self):
        for command in ("echo '$(a)'", "echo x # $(a)", "echo \\$(a)", "echo '`a`'"):
            with self.subTest(command=command):
                self.assertEqual([], substitution_spans(command))

    def test_a_span_that_never_closes_runs_to_the_end(self):
        self.assertEqual(["a > f"], substitution_spans("echo $(a > f"))


class SegmentWordsTest(unittest.TestCase):
    def test_segment_words_keeps_quoted_code_with_operator_characters_as_one_word(self):
        segment = "python3 -c 'x = 1 > 0; (y) | z'"
        self.assertEqual(["python3", "-c", "x = 1 > 0; (y) | z"], segment_words(segment))

    def test_segment_words_splits_text_with_an_unbalanced_quote_on_whitespace(self):
        self.assertEqual(["echo", "'a", "b"], segment_words("echo 'a  b"))


class ProcessSubstitutionBoundsTest(unittest.TestCase):
    def test_each_outermost_unquoted_process_substitution_gives_its_inner_bounds(self):
        cases = {
            "a >(b c": [(4, 7)],
            "echo '>(x)'": [],
            "echo \\>(x)": [],
            "cat <(a) <(b)": [(6, 7), (11, 12)],
            "x >(y >(z))": [(4, 10)],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(process_substitution_bounds(command), expected)


if __name__ == "__main__":
    unittest.main()
