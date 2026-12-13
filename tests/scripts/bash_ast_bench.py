"""Bench the shell readers and the gates' decisions: an old git ref against the working tree, over real commands.

    bash_ast_bench.py run --old-ref REF [--sample N] [--seed S] [--transcripts DIR] [--grammar-dir DIR] --out DIR
    bash_ast_bench.py check --report FILE --classes FILE
    bash_ast_bench.py side --scripts DIR --commands FILE --out FILE            (internal: one side's rows)

`run` collects the commands (a sample of the Bash calls in the transcripts, the string constants of the ref's test
files that read as a statement, the replay corpus), reads each with both sides' scripts in separate processes that
share one tree-sitter grammar, and writes DIR/commands.jsonl and DIR/report.json. `check` exits 1 on a changed
decision of a decision probe that the classes file does not class, and on any `regression`.
"""

import argparse
import ast
import collections
import hashlib
import json
import os
import pathlib
import random
import re
import signal
import subprocess
import sys
import tempfile

SIDE_SUBFOLDERS = ("lib", "gates", "tools", "review", "code")
CLASS_NAMES = ("bug-fix", "regression", "grammar-bug")
READER_PROBES = frozenset({"steps"})
# The library readers that read a command through read_command, with the value each gives for text it cannot read
# (the value its docstring states). and_step_scopes gives the stripped text as its one step.
UNREADABLE_VALUES = {
    "check_scope.command_check_scope": "unresolved",
    "check_scope.runs_whole_check": False,
    "check_scope.runs_tests": False,
    "check_scope.runs_cargo_clippy": False,
    "criteria_verdict.has_pipe": False,
    "suites_on_github.may_run_locally": False,
    "bash_opened_paths.bash_opened_paths": [],
    "docker_run_names.unnamed_docker_runs": [],
}
AND_STEP_PROBE = "check_scope.and_step_scopes"
READ_PROBES = frozenset(UNREADABLE_VALUES) | {AND_STEP_PROBE}
SCOPE_RANK = {"none": 0, "targeted": 1, "unresolved": 2, "whole": 3}
# tree-sitter-bash 0.25.1 reads a redirect between a heredoc's opener and a pipe on that line as an ERROR.
HEREDOC_REDIRECT_PIPE = re.compile(r"<<-?\s*['\"]?\w+['\"]?[^\n|]*[<>]&?\d*\s*\|")
# Valid zsh that tree-sitter-bash 0.25.1 rejects: `$=NAME`, a bare `==` word, a glob qualifier such as `*(N)`, `>!`.
ZSH_VALID_FORMS = re.compile(r"\$=\w|(?:^|\s)==(?:\s|$)|[*?\]]\([A-Za-z.@/^]{1,3}\)|>>?!")
SUBSTITUTION_NODES = frozenset({"command_substitution", "process_substitution"})
SUBSTITUTION_TAG = "reads-substitution"
HEREDOC_TAG = "heredoc-body-data"
SUBSTITUTION_PLACEHOLDER = b"x"
LIVE_SUBSTITUTION = re.compile(r"(?<!\\)(?:\\\\)*(\$\(|`)")
# A heredoc fed to one of these is code, so its body is not explained as data.
SHELL_PROGRAMS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "ssh", "eval", "source", "."})
ANY_TRUE_PROBES = frozenset(
    {
        "check_scope.runs_whole_check",
        "check_scope.runs_tests",
        "check_scope.runs_cargo_clippy",
        "criteria_verdict.has_pipe",
    }
)
GROUP_OR_LOOP_START = re.compile(r"(!\s*)?(\(|\{|\[\[|(for|while|until|if|case|select)\b)")
SAMPLES_PER_GROUP = 10
SAMPLE_CHARACTERS = 160
MAX_CONSTANT_CHARACTERS = 2000
COMMAND_SECONDS = 10
SHARDS_PER_SIDE = 7
SIDE_HOLD_PROBES = frozenset(
    {
        "git_calls.git_calls",
        "git_commit_calls.git_commit_dirs",
        "directory_emptying_deletes.rm_target_paths",
        "masked_commit_pipelines.has_masked_commit",
        "land_lane_calls.runs_script",
    }
)
SOURCE_RANK = {"corpus": 0, "test": 1, "transcript": 2}
MISSING = "missing"

# (module, function, argument kind) per decision probe; the probe is named `<module>.<function>`.
DECISION_PROBES = (
    ("wait_loop_gate", "deny_reason", "command"),
    ("wait_loop_gate", "kill_reason", "command"),
    ("wait_loop_gate", "starts_detached_job", "command"),
    ("rg_path_gate", "hanging_rg", "command"),
    ("rg_path_gate", "rewrite_hanging_rg", "command"),
    ("inline_interpreter_hint", "runs_stdin_code", "command"),
    ("inline_interpreter_hint", "runs_inline_code", "command"),
    ("pipe_shell_check", "pipes_into_shell", "command"),
    ("memory_cap_scope", "capped_command", "command"),
    ("memory_cap_scope", "uncapped_test_run", "command"),
    ("memory_cap_scope", "foreground_full_suite", "command"),
    ("check_scope", "command_check_scope", "command_cwd"),
    ("check_scope", "and_step_scopes", "command_cwd"),
    ("check_scope", "runs_whole_check", "command_cwd"),
    ("check_scope", "runs_cargo_clippy", "command"),
    ("check_scope", "runs_tests", "command"),
    ("check_scope", "names_test_runner", "command"),
    ("masked_commit_pipelines", "has_masked_commit", "command"),
    ("git_calls", "git_calls", "command_dot"),
    ("git_commit_calls", "git_commit_dirs", "commit_dirs"),
    ("directory_emptying_deletes", "rm_target_paths", "command_cwd"),
    ("bash_opened_paths", "bash_opened_paths", "command_cwd"),
    ("docker_run_names", "unnamed_docker_runs", "command_cwd"),
    ("land_lane_calls", "runs_script", "command_script"),
    ("deferred_push_check", "is_trigger", "command"),
    ("criteria_verdict", "has_pipe", "command"),
    ("suites_on_github", "may_run_locally", "command_cwd"),
)


def command_hash(probe, command):
    return hashlib.sha256((probe + "\0" + command).encode("utf-8", "surrogatepass")).hexdigest()


# ---------------------------------------------------------------- side: one side's rows (runs under `python3 -I`)


class ProbeTimeoutError(Exception):
    pass


def _raise_timeout(_signal_number, _frame):
    raise ProbeTimeoutError()


def jsonable(value):
    """The value as JSON data, with repr for what JSON cannot hold."""

    def fallback(item):
        if isinstance(item, (set, frozenset)):
            return sorted(repr(member) for member in item)
        return repr(item)

    return json.loads(json.dumps(value, default=fallback, sort_keys=True))


def load_side_module(name):
    """The module, or MISSING when this side has no file of that name."""
    import importlib

    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name == name:
            return MISSING
        raise


class Side:
    def __init__(self, scripts_dir, workdir, state_dir):
        scripts_dir = pathlib.Path(scripts_dir)
        for subfolder in SIDE_SUBFOLDERS:
            sys.path.insert(0, str(scripts_dir / subfolder))
        self.workdir = str(workdir)
        self.home = str(pathlib.Path(workdir) / "home")
        self.state_dir = str(state_dir)
        self.bash_ast = load_side_module("bash_ast")
        self.is_new = hasattr(self.bash_ast, "read_command")
        self.modules = {}

    def module(self, name):
        if name not in self.modules:
            self.modules[name] = load_side_module(name)
        return self.modules[name]

    def old_steps(self, command):
        shell_statements = self.module("shell_statements")
        shell_command = self.module("shell_command")
        return shell_command.split_command_steps(shell_statements.shell_code(command))

    def readable(self, command):
        """(readable, reason): the new reader's own verdict, or whether the old reader raises."""
        if self.is_new:
            parsed = self.bash_ast.read_command(command)
            return parsed.readable, parsed.unreadable_reason
        shell_options = self.module("shell_options")
        shell_statements = self.module("shell_statements")
        try:
            shell_options.parse_simple_commands(shell_statements.shell_code(command))
        except Exception as error:
            return False, type(error).__name__
        return True, ""

    def steps_probe(self, command):
        if self.is_new:
            parsed = self.bash_ast.read_command(command)
            return [[self.bash_ast.list_operator(s), list(s.all_words)] for s in parsed.statements]
        shell_command = self.module("shell_command")
        steps = []
        for operator, step in self.old_steps(command):
            for words in shell_command.step_words(step):
                steps.append([operator, list(words)])
        return steps

    def quality_steps_probe(self, command):
        quality_check_cap = self.module("quality_check_cap")
        if hasattr(quality_check_cap, "split_command_steps"):
            steps = quality_check_cap.split_command_steps(quality_check_cap.shell_code(command))
        else:
            steps = self.bash_ast.read_command(command)
        checks, _format_indexes = quality_check_cap.collect_command_steps(
            steps, self.workdir, self.home, self.state_dir, "bench"
        )
        return [check.norm for check in checks]

    def call_arguments(self, kind, command):
        if kind == "command":
            return (command,)
        if kind == "command_cwd":
            return (command, self.workdir)
        if kind == "command_dot":
            return (command, ".")
        if kind == "command_script":
            return (command, "land_lane.py")
        words_commit = lambda words, directory: len(words) > 1 and words[1] == "commit"  # noqa: E731
        return (command, self.workdir, words_commit)

    def run_probe(self, module_name, function_name, kind, command):
        """The probe's value as JSON data, MISSING, or {"error": <type name>}."""
        module = self.module(module_name)
        function = getattr(module, function_name, None) if module != MISSING else None
        if function is None:
            return MISSING
        try:
            return jsonable(function(*self.call_arguments(kind, command)))
        except Exception as error:
            return {"error": type(error).__name__}

    def guarded(self, producer):
        try:
            return jsonable(producer())
        except Exception as error:
            return {"error": type(error).__name__}

    def row(self, command, reader_only):
        readable, reason = self.readable(command)
        probes = {"steps": self.guarded(lambda: self.steps_probe(command))}
        tags = []
        probe_tags = {}
        reductions = {}
        if not reader_only:
            reductions = self.reductions(command)
            probes["quality_check_cap.collect_command_steps"] = self.guarded(lambda: self.quality_steps_probe(command))
            for module_name, function_name, kind in DECISION_PROBES:
                name = f"{module_name}.{function_name}"
                probes[name] = self.run_probe(module_name, function_name, kind, command)
                if self.is_new and not readable and name in SIDE_HOLD_PROBES:
                    probe_tags[name] = ["unread-held-for-p8"]
            if self.is_new:
                for name, read_tags in self.read_tags(command, probes).items():
                    probe_tags.setdefault(name, []).extend(read_tags)
            if self.is_new and self.quality_segment_error_tree(command):
                probe_tags["quality_check_cap.collect_command_steps"] = ["cli-error-tree"]
        if self.cli_error_tree(command):
            tags.append("cli-error-tree")
        return {
            "readable": readable,
            "reason": reason,
            "tags": tags,
            "probe_tags": probe_tags,
            "probes": probes,
            "reductions": reductions,
        }

    def read_tags(self, command, probes):
        """The tag on has_pipe when its value agrees with the tree's own pipeline nodes."""
        parsed = self.bash_ast.read_command(command)
        root = self.bash_ast.parse_bash(command) if parsed.readable else None
        if root is None or has_node_kind(root, "pipeline") != probes.get("criteria_verdict.has_pipe"):
            return {}
        return {"criteria_verdict.has_pipe": ["pipe-agrees-with-tree"]}

    def reductions(self, command):
        """Per tag, the library readers' values on the command with that construct taken out, and for substitutions
        their values on each command taken out."""
        if not hasattr(self.bash_ast, "parse_bash"):
            return {}
        root = self.bash_ast.parse_bash(command)
        if root is None:
            return {}
        result = {}
        substitutions = outer_nodes(root, SUBSTITUTION_NODES)
        if substitutions:
            reduced = without_nodes(command, substitutions, SUBSTITUTION_PLACEHOLDER)
            inner = [substitution_body(node) for node in substitutions]
            result[SUBSTITUTION_TAG] = {
                "probes": self.read_probe_values(reduced),
                "inner": [{"text": text, "probes": self.read_probe_values(text)} for text in inner],
            }
        bodies = outer_nodes(root, frozenset({"heredoc_body"}))
        if bodies and not self.feeds_shell(command) and not has_live_substitution(root):
            reduced = without_nodes(command, bodies, b"")
            result[HEREDOC_TAG] = {"probes": self.read_probe_values(reduced), "inner": []}
        return result

    def read_probe_values(self, command):
        values = {}
        for module_name, function_name, kind in DECISION_PROBES:
            name = f"{module_name}.{function_name}"
            if name in READ_PROBES:
                values[name] = self.run_probe(module_name, function_name, kind, command)
        return values

    def feeds_shell(self, command):
        if not self.is_new:
            return False
        for statement in self.bash_ast.read_command(command).statements:
            if any(os.path.basename(word) in SHELL_PROGRAMS for word in statement.all_words):
                return True
        return False

    def cli_error_tree(self, command):
        """The old side's tree is missing, or the new side's tree ends on the zero-width ERROR it adds for an error
        tree-sitter reports only outside the XML (agent-evals #169)."""
        grammar_path = getattr(self.bash_ast, "bash_grammar_path", None)
        if grammar_path is None or grammar_path() is None:
            return False
        root = self.bash_ast.parse_bash(command)
        if not self.is_new:
            return root is None
        if root is None or not root.children:
            return False
        last_child = root.children[-1]
        return last_child.kind == "ERROR" and last_child.start == last_child.end == root.end

    def quality_segment_error_tree(self, command):
        """True when quality_check_cap still cuts the command into steps by text and one step's tree carries the
        #169 marker: the old side now reads that cut step as a tree, the new side falls back to its word splitter."""
        quality_check_cap = self.module("quality_check_cap")
        if not hasattr(quality_check_cap, "split_command_steps"):
            return False
        steps = self.guarded(lambda: quality_check_cap.split_command_steps(quality_check_cap.shell_code(command)))
        if not isinstance(steps, list):
            return False
        return any(self.cli_error_tree(segment.strip()) for _operator, segment in steps)


def has_node_kind(node, kind):
    return node.kind == kind or any(has_node_kind(child, kind) for child in node.children)


def has_live_substitution(node):
    """True when a heredoc with an unquoted delimiter holds a substitution, which the shell runs."""
    if node.kind == "heredoc":
        marker = next((child.text for child in node.children if child.kind == "heredoc_start"), "")
        bodies = [child.text for child in node.children if child.kind == "heredoc_body"]
        unquoted = not any(quote in marker for quote in "'\"\\")
        if unquoted and any(LIVE_SUBSTITUTION.search(body) for body in bodies):
            return True
    return any(has_live_substitution(child) for child in node.children)


def outer_nodes(node, kinds):
    """The outermost nodes of the given kinds, in source order."""
    if node.kind in kinds:
        return [node]
    found = []
    for child in node.children:
        found.extend(outer_nodes(child, kinds))
    return found


def without_nodes(command, nodes, replacement):
    source = command.encode("utf-8", errors="replace")
    for node in sorted(nodes, key=lambda node: node.start, reverse=True):
        source = source[: node.start] + replacement + source[node.end :]
    return source.decode("utf-8", errors="replace")


def substitution_body(node):
    """The command text between a substitution's delimiters: `$(...)`, `<(...)`, `>(...)` or backticks."""
    opening = 1 if node.text.startswith("`") else 2
    return node.text[opening:-1]


def side_main(arguments):
    signal.signal(signal.SIGALRM, _raise_timeout)
    with tempfile.TemporaryDirectory(prefix="bash-ast-side-") as state_dir:
        side = Side(arguments.scripts, arguments.workdir, state_dir)
        commands = [json.loads(line) for line in pathlib.Path(arguments.commands).read_text().splitlines()]
        with open(arguments.out, "w", encoding="utf-8") as out_file:
            for entry in commands:
                signal.alarm(COMMAND_SECONDS)
                try:
                    row = side.row(entry["command"], arguments.reader_only)
                except Exception as error:
                    row = {
                        "readable": False,
                        "reason": f"bench-error {type(error).__name__}",
                        "tags": [],
                        "probe_tags": {},
                        "probes": {},
                    }
                finally:
                    signal.alarm(0)
                row["id"] = entry["id"]
                out_file.write(json.dumps(row) + "\n")
    return 0


# ---------------------------------------------------------------- run: collect commands, run both sides, report


def transcript_commands(transcripts_dir):
    """The unique Bash commands in the transcript JSONL files."""
    commands = set()
    for transcript in sorted(pathlib.Path(transcripts_dir).expanduser().rglob("*.jsonl")):
        with open(transcript, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if '"name":"Bash"' not in line and '"name": "Bash"' not in line:
                    continue
                commands.update(bash_commands_in_line(line))
    return commands


def bash_commands_in_line(line):
    try:
        entry = json.loads(line)
        content = entry["message"]["content"]
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(content, list):
        return []
    found = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") == "Bash":
            command = (item.get("input") or {}).get("command")
            if isinstance(command, str) and command:
                found.append(command)
    return found


def docstring_constants(tree):
    skipped = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                skipped.add(id(first.value))
    return skipped


def test_file_constants(old_ref, repo_root):
    """Every string constant (docstrings aside) in the ref's tests/scripts/test_*.py, read with `git show`."""
    listing = subprocess.run(
        ["git", "-C", str(repo_root), "ls-tree", "-r", "--name-only", old_ref, "tests/scripts"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")
    constants = set()
    for path in listing:
        if not pathlib.PurePosixPath(path).name.startswith("test_") or not path.endswith(".py"):
            continue
        source = subprocess.run(
            ["git", "-C", str(repo_root), "show", f"{old_ref}:{path}"], capture_output=True, text=True, check=True
        ).stdout
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        skipped = docstring_constants(tree)
        for node in ast.walk(tree):
            is_text = isinstance(node, ast.Constant) and isinstance(node.value, str)
            if is_text and id(node) not in skipped and 0 < len(node.value) <= MAX_CONSTANT_CHARACTERS:
                constants.add(node.value)
    return constants


def write_commands(path, entries):
    with open(path, "w", encoding="utf-8") as out_file:
        for index, (command, source) in enumerate(entries):
            out_file.write(json.dumps({"id": index, "source": source, "command": command}) + "\n")


def side_environment(grammar_dir, workdir):
    return {"PATH": os.environ["PATH"], "HOME": str(workdir / "home"), "TREE_SITTER_PARSER_DIR": str(grammar_dir)}


def start_side(scripts_dir, commands_file, out_file, workdir, environment, reader_only=False):
    arguments = [
        sys.executable,
        "-I",
        str(pathlib.Path(__file__).resolve()),
        "side",
        "--scripts",
        str(scripts_dir),
        "--commands",
        str(commands_file),
        "--out",
        str(out_file),
        "--workdir",
        str(workdir),
    ]
    if reader_only:
        arguments.append("--reader-only")
    error_file = open(f"{out_file}.err", "w", encoding="utf-8")  # noqa: SIM115  (the side process owns it until exit)
    return subprocess.Popen(arguments, env=environment, cwd=str(pathlib.Path(out_file).parent), stderr=error_file)


def split_commands_file(commands_file, out_dir):
    """The command file cut into SHARDS_PER_SIDE contiguous shard files, in order."""
    lines = pathlib.Path(commands_file).read_text(encoding="utf-8").splitlines()
    size = max(1, -(-len(lines) // SHARDS_PER_SIDE))
    shard_files = []
    for number, start in enumerate(range(0, len(lines), size)):
        shard_file = pathlib.Path(out_dir) / f"shard-{number}.jsonl"
        shard_file.write_text("\n".join(lines[start : start + size]) + "\n", encoding="utf-8")
        shard_files.append(shard_file)
    return shard_files


def run_both_sides(sides, commands_file, out_dir, grammar_dir, reader_only=False):
    """Rows per side name. `sides` is {name: scripts dir}; each side reads the commands in SHARDS_PER_SIDE processes of
    its own, all running together."""
    shard_files = split_commands_file(commands_file, out_dir)
    workdir = pathlib.Path(out_dir) / "cwd"
    (workdir / "home").mkdir(parents=True, exist_ok=True)
    environment = side_environment(grammar_dir, workdir)
    processes = []
    for name, scripts_dir in sides.items():
        for number, shard_file in enumerate(shard_files):
            out_file = pathlib.Path(out_dir) / f"{name}.{number}.rows.jsonl"
            process = start_side(scripts_dir, shard_file, out_file, workdir, environment, reader_only)
            processes.append((name, number, out_file, process))
    rows = {name: [] for name in sides}
    for name, number, out_file, process in processes:
        if process.wait() != 0:
            raise RuntimeError(f"the {name} side, shard {number}, exited {process.returncode}")
        text = out_file.read_text(encoding="utf-8")
        rows[name].extend(json.loads(line) for line in text.splitlines())
    return rows


def readable_by_either(constants, sides, out_dir, grammar_dir):
    """The constants that at least one side reads as a statement."""
    ordered = sorted(constants)
    candidates_file = pathlib.Path(out_dir) / "constants.jsonl"
    write_commands(candidates_file, [(command, "test") for command in ordered])
    rows = run_both_sides(sides, candidates_file, out_dir, grammar_dir, reader_only=True)
    kept = []
    for index, command in enumerate(ordered):
        counts = [
            len(rows[name][index]["probes"]["steps"])
            for name in rows
            if isinstance(rows[name][index]["probes"]["steps"], list)
        ]
        if any(counts):
            kept.append(command)
    return kept


def collect_entries(arguments, sides, out_dir):
    import gate_replay
    import toolkit_paths

    entries = {}

    def add(command, source):
        if command not in entries or SOURCE_RANK[source] < SOURCE_RANK[entries[command]]:
            entries[command] = source

    unique = sorted(transcript_commands(arguments.transcripts))
    random.Random(arguments.seed).shuffle(unique)
    for command in unique[: arguments.sample]:
        add(command, "transcript")
    constants = test_file_constants(arguments.old_ref, toolkit_paths.REPO_ROOT)
    for command in readable_by_either(constants, sides, out_dir, arguments.grammar_dir):
        add(command, "test")
    for call in gate_replay.load_corpus(gate_replay.CORPUS):
        if isinstance(call.get("command"), str) and call["command"]:
            add(call["command"], "corpus")
    return sorted(entries.items(), key=lambda pair: (SOURCE_RANK[pair[1]], pair[0]))


def classify_change(probe, old_value, new_value, old_readable, new_readable):
    """same, newly-read, newly-unreadable, differ, or missing for one probe of one command."""
    if old_value == MISSING or new_value == MISSING:
        return MISSING
    if old_value == new_value:
        return "same"
    if new_readable and not old_readable:
        return "newly-read"
    if old_readable and not new_readable:
        return "newly-unreadable"
    return "differ"


def leading_blanks(command):
    return command[: len(command) - len(command.lstrip())]


def changed_tags(probe, command, old_row, new_row, old_value, new_value):
    tags = list(old_row["tags"]) + list(new_row["tags"])
    tags += old_row["probe_tags"].get(probe, []) + new_row["probe_tags"].get(probe, [])
    is_text = isinstance(old_value, str) and isinstance(new_value, str)
    if probe == "memory_cap_scope.capped_command" and is_text and new_value == leading_blanks(command) + old_value:
        tags.append("capped-leading-blanks")
    if not new_row["readable"] and new_value == unreadable_value(probe, command):
        tags.append("unread-docstring-value")
        if HEREDOC_REDIRECT_PIPE.search(command):
            tags.append("grammar-heredoc-redirect-pipe")
        if ZSH_VALID_FORMS.search(command):
            tags.append("grammar-zsh-valid")
    if probe == AND_STEP_PROBE and and_steps_only_recut(old_value, new_value):
        tags.append("and-steps-outer")
    if probe in READ_PROBES and new_row["readable"]:
        if substitution_explains(probe, old_row, new_row, old_value, new_value):
            tags.append(SUBSTITUTION_TAG)
        if heredoc_explains(probe, old_row, new_row, old_value, new_value):
            tags.append(HEREDOC_TAG)
    return sorted(set(tags))


def unreadable_value(probe, command):
    if probe == AND_STEP_PROBE:
        return [[command.strip(), "unresolved"]]
    return UNREADABLE_VALUES.get(probe, MISSING)


def widest_scope(scopes):
    return max(scopes, key=SCOPE_RANK.__getitem__)


def step_key(step):
    return "".join(step.split()).rstrip(";")


def and_steps_only_recut(old_value, new_value):
    """True when the two cuts are the same `&&` chain: each new step is the next old step with its scope, or a group or
    loop that joins the next old steps and has the widest of their scopes, or the next old step is one that master
    left whole around a loop and the next new steps cut it, with the widest of their scopes."""
    if not (isinstance(old_value, list) and isinstance(new_value, list) and old_value and new_value):
        return False
    old_at = 0
    new_at = 0
    while old_at < len(old_value) and new_at < len(new_value):
        new_step, new_scope = new_value[new_at]
        merged = merged_step_count(old_value[old_at:], new_step, new_scope)
        if merged:
            old_at += merged
            new_at += 1
            continue
        old_step, old_scope = old_value[old_at]
        cut = cut_step_count(new_value[new_at:], old_step, old_scope)
        if cut == 0:
            return False
        old_at += 1
        new_at += cut
    return old_at == len(old_value) and new_at == len(new_value)


def cut_step_count(new_steps, old_step, old_scope):
    """How many leading new steps make up the old step, joined by `&&` and with the old scope as their widest, or 0."""
    wanted = step_key(old_step)
    keys = []
    scopes = []
    for count, (new_step, new_scope) in enumerate(new_steps, start=1):
        keys.append(step_key(new_step))
        scopes.append(new_scope)
        if "&&".join(keys) != wanted:
            continue
        return count if widest_scope(scopes) == old_scope else 0
    return 0


def merged_step_count(old_steps, new_step, new_scope):
    """How many leading old steps the new step stands for, or 0 when it stands for none."""
    wanted = step_key(new_step)
    keys = []
    scopes = []
    for count, (old_step, old_scope) in enumerate(old_steps, start=1):
        keys.append(step_key(old_step))
        scopes.append(old_scope)
        if "&&".join(keys) != wanted:
            continue
        if count > 1 and not GROUP_OR_LOOP_START.match(new_step.strip()):
            return 0
        return count if widest_scope(scopes) == new_scope else 0
    return 0


def step_scope_list(value):
    """The scopes of an and_step_scopes value, or the value itself when it is not one (an error)."""
    if not isinstance(value, list):
        return value
    return [scope for _step, scope in value]


def comparable(probe, value):
    """The part of a probe's value that a reduced command keeps: step texts differ once a construct is cut out."""
    if probe == AND_STEP_PROBE:
        return step_scope_list(value)
    return value


def substitution_explains(probe, old_row, new_row, old_value, new_value):
    """True when the old value is the one without the substitutions, and the new value is that plus what the commands
    inside them give."""
    old_reduction = old_row.get("reductions", {}).get(SUBSTITUTION_TAG)
    new_reduction = new_row.get("reductions", {}).get(SUBSTITUTION_TAG)
    if old_reduction is None or new_reduction is None:
        return False
    if comparable(probe, old_value) != comparable(probe, old_reduction["probes"][probe]):
        return False
    reduced_value = new_reduction["probes"][probe]
    if comparable(probe, reduced_value) != comparable(probe, old_reduction["probes"][probe]):
        return False
    inner = new_reduction["inner"]
    if probe == "suites_on_github.may_run_locally":
        return new_value is False
    if probe == AND_STEP_PROBE:
        return new_value_adds_inner_scopes(new_value, reduced_value, inner)

    values = [reduced_value] + [entry["probes"][probe] for entry in inner]
    if probe in ANY_TRUE_PROBES:
        return all(isinstance(value, bool) for value in values) and new_value == any(values)
    return all(value in SCOPE_RANK for value in values) and new_value == widest_scope(values)


def new_value_adds_inner_scopes(new_value, reduced_value, inner):
    if not (isinstance(new_value, list) and isinstance(reduced_value, list) and len(new_value) == len(reduced_value)):
        return False
    for (step, scope), (_reduced_step, reduced_scope) in zip(new_value, reduced_value, strict=True):
        scopes = [reduced_scope]
        scopes += [entry["probes"]["check_scope.command_check_scope"] for entry in inner if entry["text"] in step]
        if not all(value in SCOPE_RANK for value in scopes) or scope != widest_scope(scopes):
            return False
    return True


def heredoc_explains(probe, old_row, new_row, old_value, new_value):
    """True when both sides agree once the heredoc bodies are gone, and the new side never read them."""
    old_reduction = old_row.get("reductions", {}).get(HEREDOC_TAG)
    new_reduction = new_row.get("reductions", {}).get(HEREDOC_TAG)
    if old_reduction is None or new_reduction is None:
        return False
    new_reduced = comparable(probe, new_reduction["probes"][probe])
    old_reduced = comparable(probe, old_reduction["probes"][probe])
    return old_reduced == new_reduced and comparable(probe, new_value) == new_reduced


def group_id(probe, category, old_value, new_value, tags):
    text = json.dumps([probe, category, old_value, new_value, tags], sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def cut(value):
    return json.dumps(value, sort_keys=True)[:SAMPLE_CHARACTERS]


def build_report(entries, old_rows, new_rows):
    counts = collections.defaultdict(collections.Counter)
    groups = {}
    for entry, old_row, new_row in zip(entries, old_rows, new_rows, strict=True):
        command = entry["command"]
        for probe in sorted(set(old_row["probes"]) | set(new_row["probes"])):
            old_value = old_row["probes"].get(probe, MISSING)
            new_value = new_row["probes"].get(probe, MISSING)
            category = classify_change(probe, old_value, new_value, old_row["readable"], new_row["readable"])
            counts[probe][category] += 1
            if category in ("same", MISSING):
                continue
            tags = changed_tags(probe, command, old_row, new_row, old_value, new_value)
            key = group_id(probe, category, old_value, new_value, tags)
            group = groups.setdefault(
                key,
                {
                    "id": key,
                    "probe": probe,
                    "category": category,
                    "old": cut(old_value),
                    "new": cut(new_value),
                    "tags": tags,
                    "count": 0,
                    "hashes": [],
                    "samples": [],
                },
            )
            group["count"] += 1
            group["hashes"].append(command_hash(probe, command))
            if len(group["samples"]) < SAMPLES_PER_GROUP:
                sample = {"hash": group["hashes"][-1], "source": entry["source"]}
                if entry["source"] != "transcript":
                    sample["text"] = command[:SAMPLE_CHARACTERS]
                group["samples"].append(sample)
    sources = collections.Counter(entry["source"] for entry in entries)
    ordered_groups = sorted(groups.values(), key=lambda group: (group["probe"], group["category"], group["id"]))
    return {
        "summary": {
            "commands": len(entries),
            "sources": dict(sources),
            "probes": {probe: dict(counter) for probe, counter in sorted(counts.items())},
        },
        "groups": ordered_groups,
    }


def run_main(arguments):
    import gate_replay
    import toolkit_paths

    out_dir = pathlib.Path(arguments.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bash-ast-bench-") as ref_root:
        old_scripts = gate_replay.scripts_at_ref(arguments.old_ref, ref_root)
        sides = {"old": old_scripts, "new": toolkit_paths.SCRIPTS_DIR}
        entries = [
            {"id": index, "source": source, "command": command}
            for index, (command, source) in enumerate(collect_entries(arguments, sides, out_dir))
        ]
        commands_file = out_dir / "commands.jsonl"
        write_commands(commands_file, [(entry["command"], entry["source"]) for entry in entries])
        rows = run_both_sides(sides, commands_file, out_dir, arguments.grammar_dir)
    report = build_report(entries, rows["old"], rows["new"])
    (out_dir / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=1))
    return 0


# ---------------------------------------------------------------- check: every changed decision is classed


def read_json(path, what):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"bash_ast_bench: cannot read the {what} {path}: {error}", file=sys.stderr)
        raise SystemExit(2) from error


def entry_class(entry, label):
    class_name = entry.get("class") if isinstance(entry, dict) else None
    if class_name not in CLASS_NAMES:
        print(f"bash_ast_bench: {label}: class must be one of {list(CLASS_NAMES)}", file=sys.stderr)
        raise SystemExit(2)
    return class_name


def worst_class(class_names):
    for ranked in ("regression", "grammar-bug"):
        if ranked in class_names:
            return ranked
    return class_names[0]


def group_class(group, classes):
    """The class a changed-decision group takes, or None when nothing classes it."""
    if group["category"] == "newly-read":
        return "bug-fix"
    rules = classes.get("rules", {})
    rule_classes = [entry_class(rules[tag], f"rule {tag}") for tag in group["tags"] if tag in rules]
    if rule_classes:
        return worst_class(rule_classes)
    entries = classes.get("groups", {})
    if group["id"] in entries:
        return entry_class(entries[group["id"]], f"group {group['id']}")
    per_row = [entries.get(row_hash) for row_hash in group["hashes"]]
    if per_row and all(entry is not None for entry in per_row):
        return worst_class([entry_class(entry, "row entry") for entry in per_row])
    return None


def describe(group):
    sample = group["samples"][0] if group["samples"] else {}
    text = sample.get("text", sample.get("hash", ""))
    return (
        f"{group['probe']} {group['category']} x{group['count']} id={group['id']} "
        f"old={group['old']} new={group['new']} tags={group['tags']} sample={text!r}"
    )


def check_main(arguments):
    report = read_json(arguments.report, "report")
    classes = read_json(arguments.classes, "classes file")
    unclassed = []
    regressions = []
    for group in report["groups"]:
        if group["probe"] in READER_PROBES:
            continue
        class_name = group_class(group, classes)
        if class_name is None:
            unclassed.append(group)
        elif class_name == "regression":
            regressions.append(group)
    for group in unclassed:
        print(f"unclassed: {describe(group)}")
    for group in regressions:
        print(f"regression: {describe(group)}")
    print(f"{len(report['groups'])} changed groups, {len(unclassed)} unclassed, {len(regressions)} regressions")
    return 1 if unclassed or regressions else 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command_name", required=True)
    run = commands.add_parser("run")
    run.add_argument("--old-ref", required=True)
    run.add_argument("--sample", type=int, default=50000)
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--transcripts", default="~/.claude/projects")
    run.add_argument("--grammar-dir", default="/usr/lib/tree_sitter")
    run.add_argument("--out", required=True)
    side = commands.add_parser("side")
    side.add_argument("--scripts", required=True)
    side.add_argument("--workdir", required=True, help="the fixed cwd every probe runs in; holds an empty `home`")
    side.add_argument("--commands", required=True)
    side.add_argument("--out", required=True)
    side.add_argument("--reader-only", action="store_true")
    check = commands.add_parser("check")
    check.add_argument("--report", required=True)
    check.add_argument("--classes", required=True)
    return parser


def main(argv=None):
    arguments = build_parser().parse_args(argv)
    handlers = {"run": run_main, "side": side_main, "check": check_main}
    return handlers[arguments.command_name](arguments)


if __name__ == "__main__":
    sys.exit(main())
