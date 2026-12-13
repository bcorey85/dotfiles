"""Checks for masked_commit_pipelines.py: a git commit that runs only after the success of a pipeline into tail or head,
with pipefail off. The case table lives here; the gate tests wire the rule once."""

import os
import shlex
import sys
import unittest

import toolkit_paths

LIB_DIR = os.environ.get("MASKED_COMMIT_LIB_DIR") or toolkit_paths.LIB_DIR
sys.path.insert(0, str(LIB_DIR))

import bash_ast
import masked_commit_pipelines

COMMIT = "git commit -m x"
PLACEHOLDER = "<C>"

PLAIN_REFUSED = (
    "a | tail && <C>",
    "python3 build_changes.py | tail -2 && python3 merge_built_page.py --check . && <C>",
    "a | head -3 && b && <C>",
    "a 2>&1 | tail && <C>",
    "a 2>&1|tail -n 3&&git commit",
    "a |& tail && <C>",
    "(a) |& tail && <C>",
    "((a) |& tail) && <C>",
    "(cd x && make) |& tail -5 && <C>",
    "(a && b) |& tail -5 && <C>",
    "(a | tail) |& cat | tail && <C>",
    "a | tail && (b) |& git commit -F -",
    "a | tail>log && <C>",
    "a | 2>/dev/null tail && <C>",
    "a | >log tail && <C>",
    "a | timeout 5 /usr/bin/tail && <C>",
    "! a | tail && <C>",
    "git status | head && <C>",
    "a | tail && [ ${PIPESTATUS[0]} -eq 0 ] && <C>",
    "<C> && a | tail && <C>",
    "x | tail; a | tail && <C>",
    "set -o pipefail; x | tail; set +o pipefail; a | tail && <C>",
)
GROUPS_REFUSED = (
    "(a | tail) && <C>",
    "(a | tail; ) && <C>",
    "(\n a | tail\n) && <C>",
    "{ a | tail; } && <C>",
    "{\n a | tail\n} && <C>",
    "{ a | tail;\n\n} && <C>",
    "{ a | tail -2; } 2>&1 && <C>",
    "{ a | tail && x; } && <C>",
    "{ { a | tail; }; } && <C>",
    "( { a | tail; } ) && <C>",
    "a | { tail; } && <C>",
    "{ a; b; } 2>&1 | tail && <C>",
    "a | tail && { git add .; git commit; }",
)
COMMIT_SPELLINGS_REFUSED = (
    "a | tail && git -C d commit",
    "a | tail && git -c k=v commit",
    "a | tail && env X=1 git commit",
    "a | tail &&\ngit commit",
    "a | tail &&\n# a note\ngit commit",
    "a | tail && \\\ngit commit",
)
BODY_REFUSED = (
    "for f in a; do a | tail && git commit; done",
    "while x; do a | tail && git commit; done",
    "if x; then a | tail && git commit; fi",
    "bash <<EOF\na | tail && git commit\nEOF",
)
COMPOUND_REFUSED = (
    "a | tail && (for f in x; do y; done; z) && <C>",
    "a | tail && (for f in x; do y; done; <C>)",
    "a | tail && (for f in x; do y; done > log; <C>)",
    "a | tail && (if x; then y; fi; <C>)",
    "a | tail && ((for f in x; do y; done); z; <C>)",
    "a | tail && for f in x; do y; done && <C>",
    "a | tail && while x; do y; done && <C>",
    "a | tail && until x; do y; done && <C>",
    "a | tail && if x; then y; fi && <C>",
    "a | tail && x && for f in x; do y; done && z && <C>",
    "a | tail && for f in x; do git commit; done",
    "a | tail && while x; do git commit; done",
    "a | tail && if x; then git commit; fi",
    "for f in x; do a | tail; done && <C>",
    "while x; do a | tail; done && <C>",
    "until x; do a | tail; done && <C>",
    "if a; then b | tail; fi && <C>",
    "a | tail && for f in x; do for g in y; do z; done; done && <C>",
    "a | tail && for f in x; do y; done > log && <C>",
    "for f in x; do a | tail; done 2>&1 && <C>",
    "for f in x; do a | tail -1; done > log && <C>",
    "while read f; do a | tail; done < list && <C>",
    "for f in x; do a | tail; done < <(b) && <C>",
    "if x; then a | tail; fi 2>/dev/null && <C>",
    "for f in x; do a | tail && b; done > log && <C>",
    "a | tail && if x; then y; else z; fi && <C>",
    "a | tail && select f in x; do y; done && <C>",
    "select f in x; do a | tail; done && <C>",
    "a | tail && y |& { z; <C>; }",
    "a | tail && for f in a; do if x; then y; fi; done > log && <C>",
    'slugs=(a b) && python3 bin/build_queue.py "${slugs[@]}" 2>&1 | tail -3 && files=(Q.md) && '
    'for s in "${slugs[@]}"; do files+=("queue/$s.md"); done && git add -- "${files[@]}" && git commit -q -m x .',
)
COMPOUND_REWRITE_REFUSED = (
    "for f in x; do y; done |& tail && <C>",
    "for f in x; do y; done 2>&1 |& tail && <C>",
    "if x; then y; fi |& tail && <C>",
    "while x; do y; done < list |& tail && <C>",
    "(for f in x; do y; done 2>&1) |& tail && <C>",
    "(set -o pipefail; for f in x; do y; done > log); a | tail && <C>",
    "a | tail && while read f; do y; done < <(a; b) && <C>",
    "(for f in x; do a | tail; done) && <C>",
    "a | tail && for f in x; do echo ${f} done; y; done && <C>",
    "a | tail && for f in x; do echo {a,b} done; y; done && <C>",
    "a | tail && for f in x; do echo *(N) done; y; done && <C>",
    "a | tail && for f in x; do (echo ${f} done); y; done && <C>",
    "a | tail && for f in ${a} done; do y; z; done && <C>",
    "for f in x; do echo ${f} done; a | tail; done && <C>",
    "a | tail && for f in x; do cp a.{x,y} done; z; done && <C>",
    "a | tail && for f in x; do y=${f%.md} fi; z; done && <C>",
    "a | tail && { for f in x; do y; done > ${log}; z; } && <C>",
    "a | tail && { for f in x; do y; done 2>${log}; z; } && <C>",
    "a | tail && for f in x; do for g in y; do z; done > ${log}; w; done && <C>",
    "a | tail && for g in x; do for f in x; do y; done < ${g}; z; done && <C>",
    "a | tail && { for f in x; do y; done > *(N); z; } && <C>",
    "a | tail && for g in l; do if [[ x ]] { y }; done && <C>",
    "a | tail && for g in l; do if (y) then (z) fi; w; done && <C>",
    "a | tail && for((i=0;i<3;i++)); do y; done && <C>",
    "a | tail && if((x)); then y; fi && <C>",
    "a | tail && while(x); do y; done && <C>",
    'a | tail && for f in x; do echo ") done"; done && <C>',
    "a | tail && for f in x; do y; done 2>&1 | tee 'a|&b' && <C>",
)
OR_BEFORE_REFUSED = (
    "b || a | tail && <C>",
    "b || a | tail && y && <C>",
    "x || (a | tail) && <C>",
    "x || { a | tail; } && <C>",
)
NESTED_REFUSED = (
    "bash -c 'a | tail && git commit'",
    "set -o pipefail; bash -c 'a | tail && git commit'",
    "bash +o pipefail -c 'a | tail && git commit'",
    "bash -o pipefail <<EOF\na | tail && git commit\nEOF",
    "bash -c '{ a | tail; } && git commit'",
    "eval 'a | tail && git commit'",
    "a | tail && bash -c 'git commit'",
    "a | tail && >log bash -c 'git commit'",
    "a | tail && bash >log -c 'git commit'",
    "bash 2>/dev/null -c 'a | tail && git commit'",
    ">log bash -c 'a | tail && git commit'",
    "2>&1 eval 'a | tail && git commit'",
    "ssh h 'a | tail && git commit' 2>&1",
    "set -o pipefail; ssh h 'a | tail && git commit'",
    "a | tail && 2>/dev/null bash -c 'git commit'",
    "a | tail && ssh h 'cd x && git commit' 2>&1",
    "zsh --pipefail -c 'a | tail && git commit'",
    "x |& bash -c 'a | tail && git commit'",
)
UNREADABLE_NESTED_PASSED = (
    "make | tail && bash -c 'echo git commit; echo \"oops'",
    "make | tail && bash -c 'cat >! f <<< \"git commit\"'",
)
UNREADABLE_NESTED_REFUSED = (
    "a | tail && bash -c 'git commit; echo \"oops'",
    "a | tail && bash -c 'cat >! f; git commit'",
)
PIPEFAIL_OFF_PREFIXES = (
    "set -o pipefail; set +o pipefail; ",
    "(set -o pipefail; b); ",
    "(set -o pipefail; (b)); ",
    "set -opipefail; ",
    "options[pipefail]=on; ",
    "setopt pipefail; unsetopt pipefail; ",
    "(setopt pipefail); ",
    "set -o nopipefail; ",
    "set -o errexit; ",
    "set -o PIPE_FAIL; set +o pipe_fail; ",
    "setopt NO_PIPE_FAIL; ",
    "setopt pipefail; setopt nopipefail; ",
    "setopt pipefail; unsetopt PIPE_FAIL; ",
    "shopt -so pipefail; shopt -uo pipefail; ",
    "shopt -s pipefail; ",
    "shopt -o pipefail; ",
    "set -o pipefail | cat; ",
    "x | set -o pipefail; ",
    "x |& set -o pipefail; ",
)
PIPEFAIL_OFF_WHOLE = (
    "(set -o pipefail; a) | tail && <C>",
    "( set -o pipefail; a ) |& tail && <C>",
    "a | tail && set -o pipefail && <C>",
)

APPROVED_PASSED = (
    "a > log; rc=$?; tail log; [ $rc -eq 0 ] && <C>",
    "a > log 2>&1; rc=$?; tail -5 log | head -2; [ $rc -eq 0 ] && <C>",
    "a | tail; [ ${PIPESTATUS[0]} -eq 0 ] && <C>",
)
PIPEFAIL_ON_PASSED = (
    "set -o pipefail; a | tail && <C>",
    "set -o pipefail && a | tail && <C>",
    "set -o pipefail\na | tail && <C>",
    "set -eo pipefail; a | tail && <C>",
    "set -euo pipefail; a | tail && <C>",
    "set -e -o pipefail; a | tail && <C>",
    "set -o errexit -o pipefail; a | tail && <C>",
    "setopt pipefail; a | tail && <C>",
    "setopt PIPE_FAIL && a | tail && <C>",
    "(set -o pipefail; a | tail) && <C>",
    "{ set -o pipefail; a | tail; } && <C>",
    "set -o pipefail; { a | tail; } && <C>",
    "set -o pipefail; eval 'a | tail && git commit'",
    "bash -o pipefail -c 'a | tail && git commit'",
    "bash -euo pipefail -c 'a | tail && git commit'",
    "zsh -o pipefail -c 'a | tail && git commit'",
    "zsh -o pipe_fail -c 'a | tail && git commit'",
    "zsh +o nopipefail -c 'a | tail && git commit'",
    "set -o PIPE_FAIL; a | tail && <C>",
    "set -o pipe_fail; a | tail && <C>",
    "set -o PIPEFAIL && a | tail && <C>",
    "set -euo PIPE_FAIL\na | tail && <C>",
    "set +o NO_PIPE_FAIL; a | tail && <C>",
    "unsetopt NO_PIPE_FAIL; a | tail && <C>",
    "unsetopt nopipefail; a | tail && <C>",
    "emulate -R zsh -o pipefail; a | tail && <C>",
    "shopt -so pipefail; a | tail && <C>",
    "shopt -os pipefail; a | tail && <C>",
    "shopt -s -o pipefail; a | tail && <C>",
    "shopt -o -s pipefail && a | tail && <C>",
)
NO_CHAIN_PASSED = (
    "a | tail; b && <C>",
    "a | tail\nb && <C>",
    "a | tail & <C>",
    "{ a | tail & } && <C>",
    "{ a | tail; }; <C>",
    "a | tail && { x; y; }; <C>",
    "{ a | tail; x && git commit; }",
    "a | tail && for f in x; do y; done; <C>",
    "a | tail && for f in x; do echo 'done'; y; done; <C>",
    "a | tail && case x in y) z;; esac && <C>",
    "a | tail; <C>",
    "a | tail && for f in x; do y & done; wait; <C>",
    "a | tail && if x; then y & fi; <C>",
    "a | tail && while x; do y & done\nwait\n<C>",
    "a | tail && { if x; then y & fi }; <C>",
    "a | tail && { y & }; <C>",
    "for f in x; do a | tail & done && <C>",
    "a | tail && (for f in x; do y; done); <C>",
    "for f in x; do a | tail; done |& cat && <C>",
    "until a | tail; do <C>; done",
    "a | tail && (for f in x; do if y; then z; fi; done); <C>",
    "set -o pipefail; bash <<EOF\na | tail && git commit\nEOF",
    "if a | head; then b; fi && <C>",
    "while a | tail; do <C>; done",
    "a | tail && { x; } |& cat; <C>",
    "a | tail && for f in a; do if x; then y; fi; done > log; <C>",
    "a | tail && for f in a; do if x; then y; fi\ndone 2>/dev/null\n<C>",
    "a | tail && while read l; do if x; then y; fi; done < f; <C>",
    "a | tail && for f in x; do for g in z; do y; done; done <<< z; <C>",
    "a | tail && for f in x; do [ x ] && { y; }; done < f; <C>",
)
OR_AFTER_PASSED = (
    "a | tail || b && <C>",
    "a | tail && b || c && <C>",
    "{ a | tail; } || x && <C>",
)
SHELL_HEREDOC_BODY_PASSED = ("a | tail && bash <<EOF\ngit commit\nEOF",)
NOT_LAST_STAGE_PASSED = (
    "a | tail | grep x && <C>",
    "{ a | tail; } | grep x && <C>",
    "tail log && <C>",
    "(a | tail) |& cat && <C>",
    "(a | tail) |& grep x && <C>",
)
NO_COMMIT_PASSED = (
    "a | tail",
    "a | tail && b",
    "a | tail && git merge topic",
    "a | tail && git cherry-pick abc",
    "a | tail && git rebase --continue",
    "a | tail && git commit-tree HEAD^{tree}",
    "a | tail && git log",
    "<C> && git log | head -1",
    "<C> 2>&1 | tail -3 && git push",
)
DATA_PASSED = (
    "echo 'a | tail && git commit'",
    "git commit -m 'a | tail && git commit'",
    "cat > f <<EOF\na | tail && git commit\nEOF",
    "git commit -F - <<EOF\na | tail && git commit\nEOF",
    'f=$(ls | head -1) && git add "$f" && <C>',
)
PROCESS_SUBSTITUTION_PASSED = (
    "diff <(a | head) b && <C>",
    "mapfile -t f < <(a | head -3) && <C>",
    "while read l; do y; done < <(a | head -3) && <C>",
    "tee >(a | tail) < log && <C>",
)


def with_commit(cases):
    return [case.replace(PLACEHOLDER, COMMIT) for case in cases]


def with_prefixes(prefixes):
    return [prefix + "a | tail && " + COMMIT for prefix in prefixes]


class MaskedCommitPipelinesTest(unittest.TestCase):
    def assert_all(self, cases, expected):
        for command in cases:
            with self.subTest(command=command):
                want = bash_ast.UNREADABLE if not bash_ast.read_command(command).readable else expected
                self.assertIs(masked_commit_pipelines.has_masked_commit(command), want)

    def test_a_commit_that_hangs_on_a_pipeline_into_tail_or_head_is_refused(self):
        groups = (
            PLAIN_REFUSED,
            GROUPS_REFUSED,
            COMMIT_SPELLINGS_REFUSED,
            BODY_REFUSED,
            COMPOUND_REFUSED,
            COMPOUND_REWRITE_REFUSED,
            OR_BEFORE_REFUSED,
            NESTED_REFUSED,
        )
        for group in groups:
            self.assert_all(with_commit(group), True)

    def test_a_pipeline_with_pipefail_off_at_it_is_refused(self):
        self.assert_all(with_prefixes(PIPEFAIL_OFF_PREFIXES), True)
        self.assert_all(with_commit(PIPEFAIL_OFF_WHOLE), True)

    def test_the_approved_form_and_pipefail_on_pass(self):
        self.assert_all(with_commit(APPROVED_PASSED), False)
        self.assert_all(with_commit(PIPEFAIL_ON_PASSED), False)

    def test_a_commit_that_does_not_hang_on_the_pipeline_passes(self):
        groups = (NO_CHAIN_PASSED, OR_AFTER_PASSED, SHELL_HEREDOC_BODY_PASSED)
        for group in groups:
            self.assert_all(with_commit(group), False)

    def test_a_pipeline_that_is_not_into_tail_or_head_or_has_no_commit_after_it_passes(self):
        for group in (NOT_LAST_STAGE_PASSED, NO_COMMIT_PASSED, DATA_PASSED):
            self.assert_all(with_commit(group), False)

    def test_a_pipeline_inside_a_process_substitution_passes(self):
        self.assert_all(with_commit(PROCESS_SUBSTITUTION_PASSED), False)

    def test_text_the_readers_cannot_split_does_not_raise(self):
        self.assert_all(["echo 'x", ")", "} && " + COMMIT, "", "a | tail &&"], False)

    def test_an_unclosed_quote_after_a_piped_check_is_refused(self):
        self.assert_all(["a | tail && git commit -m 'x", 'a | tail && git commit -m "x'], True)

    def test_nested_code_is_read_to_the_depth_limit_only(self):
        command = "a | tail && " + COMMIT
        for level in range(1, 4):
            command = "bash -c " + shlex.quote(command)
            with self.subTest(level=level):
                self.assertTrue(masked_commit_pipelines.has_masked_commit(command))
        command = "bash -c " + shlex.quote(command)
        self.assertFalse(masked_commit_pipelines.has_masked_commit(command))

    def test_a_nested_commit_is_read_to_the_depth_limit_only(self):
        commit = COMMIT
        for level in range(1, 4):
            commit = "bash -c " + shlex.quote(commit)
            with self.subTest(level=level):
                self.assertTrue(masked_commit_pipelines.has_masked_commit("a | tail && " + commit))
        too_deep = "bash -c " + shlex.quote(commit)
        self.assertFalse(masked_commit_pipelines.has_masked_commit("a | tail && " + too_deep))

    def test_unreadable_nested_text_names_a_commit_only_when_a_command_runs_it(self):
        self.assert_all(UNREADABLE_NESTED_PASSED, False)
        self.assert_all(UNREADABLE_NESTED_REFUSED, True)

    def test_the_caller_can_start_with_pipefail_on(self):
        command = "a | tail && " + COMMIT
        self.assertFalse(masked_commit_pipelines.has_masked_commit(command, pipefail=True))


if __name__ == "__main__":
    unittest.main()
