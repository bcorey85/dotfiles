"""Shell option tables, interpreter classifiers, and piped-command reader for lib/shell_command.py."""

"""Read a shell command line as steps joined by operators, without running or fully parsing it."""
import os
import posixpath
import re
import shlex

from code_text import SP
from shell_quoting import unquoted_matches

# `>|` and `>&|` (clobber redirection) are not a pipe. `|&` (pipe both streams), `>&`, `&>` and `&&` are not a lone `&`;
# a lone `&` sends the step before it to the background. `<&` (duplicate an input descriptor) is no lone `&` either.
# The group does not capture, so a pattern built on this one keeps its own groups.
OPERATOR = re.compile(r"(?:\|\||&&|(?<!>)(?<!>&)\|(?!&)|(?<![<>&|])&(?![&>])|;|\n)")
# The operators after which a newline continues the list: the next line is the right side of the operator.
LINE_CONTINUING_OPERATORS = ("&&", "||", "|")
SEPARATOR_CHARS = set("();|&\n")
REDIRECT_CHARS = set("<>&")
# shlex drops the quotes and escapes, so a quoted or escaped operator character would read as a real operator.
HIDDEN_OPERATOR = re.compile(r"""\\[();|&<>\n]|(["'])\s*[();|&<>\n][\s();|&<>]*\1""")
# `5 >f` redirects stdout and leaves 5 as an argument, but dropping a redirect's file descriptor would take the 5.
SPACED_REDIRECT_NUMBER = re.compile(r"(?<!\S)\d+[ \t]+[<>]")
# The target of `>&1`, `2>&1` or `>&-` copies or closes a file descriptor; any other `>&` target is a file.
FILE_DESCRIPTOR_TARGET = re.compile(r"\d+-?|-")
# A word that starts a redirect: `>f`, `<f`, `2>f`, `&>f`.
REDIRECT_WORD = re.compile(r"(?:\d+|&)?[<>]")
# Where a redirect target word ends, and the `>` operators that open one: the one copy of both.
WORD_END_CHARACTERS = SP + "|&;<>()"
_REDIRECT_BASE = r">>?&?"
REDIRECT_OPERATOR = _REDIRECT_BASE + "[|!]?"
ADJACENT_BANG_CLOBBER = re.compile(_REDIRECT_BASE + "!")
# The lexer reads `>|`, `>>|`, `&>|`, `>&|` and `>>&|` as one operator token.
CLOBBER_TOKEN = re.compile(r"(?:&?>>?|>>?&)\|")
# A bare redirect word (`>`, `2>`, `&>>`) takes the next word as its target; `2>&1` and `>out` carry theirs.
BARE_REDIRECT_WORD = re.compile(r"^(\d*(?:[<>]{1,2}|>>?[|!])&?|\d*>>?&[|!]|&>{1,2}[|!]?)$")
# docker, podman and docker compose options that take the next word as their value.
# `--opt=value` is one word, read as a flag.
DOCKER_VALUE_OPTIONS = {
    "-e", "--env", "-w", "--workdir", "-u", "--user", "--entrypoint", "-v", "--volume", "--name", "-p", "--publish",
    "--network", "--env-file", "-f", "--file", "--project-name", "--project-directory", "--profile", "-l", "--label",
    "--mount", "--add-host", "--cap-add", "--cap-drop", "--hostname", "--platform", "--context", "--volumes-from",
    "-m", "--memory", "--cpus", "--gpus", "--shm-size", "--ulimit", "--tmpfs", "--device", "--restart", "--pull",
    "--security-opt", "--log-opt", "--index", "--ansi", "--progress",
    "--log-driver", "--cidfile", "--ipc", "--pid", "--cgroupns", "--systemd", "--stop-signal", "--detach-keys",
    "--net", "--pod", "--userns", "--uts", "--cgroup-parent", "--dns", "--dns-search", "--dns-option", "--group-add",
    "--health-cmd", "--health-interval", "--health-retries", "--health-timeout", "--stop-timeout", "--ip", "--ip6",
    "--mac-address", "--label-file", "--pids-limit", "--memory-swap", "--cpu-shares", "--cpuset-cpus",
    "--blkio-weight", "--runtime", "--sysctl", "--storage-opt", "--volume-driver", "--domainname", "--expose",
    "--link", "--network-alias", "--isolation", "--kernel-memory", "--oom-score-adj", "--attach", "-a",
    "-H", "--host", "-c", "--config", "--log-level", "--tlscacert", "--tlscert", "--tlskey", "--connection", "--url",
    "--identity", "--root", "--runroot", "--storage-driver",
    "-h", "--memory-reservation", "--cpu-period", "--cpu-quota", "--cpuset-mems", "--device-cgroup-rule",
    "--device-read-bps", "--device-write-bps", "--annotation", "--tz", "--secret",
}
GROUP_WORDS = {"{", "!", "if", "then", "elif", "else", "while", "until", "do"}
SHELL_INTERPRETERS = {"sh", "bash", "zsh", "dash", "ksh"}
# Programs that run the command named after their own words (`find -exec` is read apart: runs_through_launcher).
LAUNCHER_PROGRAMS = ("xargs", "parallel", "watch", "flock")
# Container programs: `exec` and `run` run the command named after them inside a container.
CONTAINER_PROGRAMS = ("docker", "podman")
# Programs whose `exec` and `run` take a service, container or image (`docker` itself, and the compose launcher).
COMPOSE_PROGRAMS = ("docker", "docker-compose")
# Other programs that run their arguments as commands, locally or on another host.
ARGUMENT_RUNNER_PROGRAMS = ("eval", "su", "script", "ssh")
# A command text that names one of these as a word may run code the parser does not read: a shell's `-c` text, an
# `eval` argument, a command run through another program or on another host. A quoted mention counts, except a
# shell name right after a `|` or a backslash: that is a regex alternative such as `(py|sh)`. A name that is part of
# a file name (`run.sh`, `~/.ssh/config`, `deploy-script.py`, `ssh-keygen`) is no runner: a `.` before it or a `.` or
# `-` after it joins it to a longer word.
CODE_RUNNERS = re.compile(
    r"(?<![|\\.])\b(" + "|".join(sorted(SHELL_INTERPRETERS)) + r")(?=\.exe\b|(?![\w.-]))"
    r"|(?<!\.)\b(" + "|".join(ARGUMENT_RUNNER_PROGRAMS + LAUNCHER_PROGRAMS) + r")(?=\.exe\b|(?![\w.-]))"
    r"|\bgit\b[^\n]*\brebase\b[^\n]*\s(--exec|-x)\b"
    r"|\bfind\b[^\n]*\s-exec(dir)?\b"
    r"|\b(" + "|".join(CONTAINER_PROGRAMS) + r")\b[^\n]*\b(exec|run)\b"
    r"|\bkubectl\b[^\n]*\bexec\b"
)
SHELL_VALUE_OPTIONS = {"--rcfile", "--init-file", "--init"}
# Words that run the command after them; each maps to the options that take the next word as their value.
WRAPPER_VALUE_OPTIONS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "sudo": {"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt", "-C", "-r", "-t", "-U", "-D", "-R",
             "--chdir", "--chroot"},
    "doas": {"-u", "-C"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "nohup": set(),
    "time": {"-o", "--output", "-f", "--format"},
    "command": set(),
    "exec": {"-a"},
    "builtin": set(),
    "stdbuf": {"-i", "-o", "-e"},
    "setsid": set(),
    "detach": set(),
    "ionice": {"-c", "-n", "-p"},
    "unbuffer": set(),
    "taskset": set(),
    # zsh precommand modifiers: each runs the command after it (`-` is a login-shell marker, a lone word).
    "nocorrect": set(),
    "noglob": set(),
    "-": set(),
}
# The wrappers whose first word after their options is a value, not the command: timeout's duration, taskset's CPU
# mask or list.
WRAPPERS_WITH_A_LEADING_VALUE = {"timeout", "taskset"}
# `uv run`, `poetry run` and `pipenv run` run the command after their options.
RUNNER_WRAPPERS = {
    "uv": {"--with", "--with-requirements", "--python", "-p", "--directory", "--project", "--env-file", "--group",
           "--extra", "--package", "--index"},
    "poetry": {"-C", "--directory", "-P", "--project"},
    "pipenv": {"--python", "--pypi-mirror"},
}
# By interpreter family: the name pattern, the flags after which it runs no program from stdin or a script (a module,
# a version, help), the options that take the next word as their value, the letters that end a short-flag cluster
# whose next word is code (`-c`, `-Bc`, `-le`), the letters whose attached value ends the walk with no code
# (`-mcProfile`; the next word is not consumed), and the long flags that take the next word as code. nodejs is the
# node family.
INTERPRETER_FAMILIES = {
    "python": {"name": r"python[\d.]*", "no_stdin_code_flags": {"-m", "-V", "-VV", "--version", "-h", "--help"},
               "value_options": {"-W", "-X", "-Q"}, "inline_code_letters": "c", "attached_value_letters": "m",
               "inline_code_flags": set()},
    "perl": {"name": r"perl", "no_stdin_code_flags": {"-v", "-V", "--version", "-h", "--help"},
             "value_options": {"-I", "-M", "-C"}, "inline_code_letters": "eE", "attached_value_letters": "xF",
             "inline_code_flags": set()},
    "ruby": {"name": r"ruby", "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
             "value_options": {"-I", "-r", "-C", "-E"}, "inline_code_letters": "e", "attached_value_letters": "xFK",
             "inline_code_flags": set()},
    "node": {"name": r"node(?:js)?", "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
             "value_options": {"-r", "--require", "--import", "-C", "--conditions"}, "inline_code_letters": "ep",
             "attached_value_letters": "", "inline_code_flags": {"--print", "--eval"}},
    "php": {"name": r"php", "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
            "value_options": {"-d", "-c", "-r"}, "inline_code_letters": "r", "attached_value_letters": "f",
            "inline_code_flags": set()},
}
INTERPRETER = re.compile("|".join(family["name"] for family in INTERPRETER_FAMILIES.values()), re.I)
MANAGE_SCRIPT = "manage.py"
# Words that name stdin as the program file of an interpreter, like `-`.
STDIN_PROGRAM_FILES = {"-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"}
# Redirections that carry code inside the command: a heredoc or a here-string. A file read with `<` is a script file,
# as in `python3 <file>`.
STDIN_CODE_REDIRECTIONS = {"<<", "<<<"}


def runs_through_launcher(words):
    """True when the command's words start with a LAUNCHER_PROGRAMS program or a `find` with `-exec`/`-execdir`."""
    if not words:
        return False
    program = posixpath.basename(words[0])
    if program in LAUNCHER_PROGRAMS:
        return True
    return program == "find" and any(word in ("-exec", "-execdir") for word in words)


def code_letter_position(word, family):
    # The index in word of the code letter of a short-flag cluster of the INTERPRETER_FAMILIES entry `family` (`-c`,
    # `-Bc`), or None. The cluster is read one letter at a time: a value option ends it, because the rest of the word
    # is its value (`-rdotenv/config`, `-Xtracemalloc`).
    if not re.match(r"-[a-zA-Z]", word):
        return None
    for position, letter in enumerate(word[1:], start=1):
        if letter in family["inline_code_letters"]:
            return position
        if letter in family["attached_value_letters"]:
            return None  # the rest of the word is this option's value, not a code letter (`-mcProfile`, `-fw.php`)
        if not letter.isalpha() or "-" + letter in family["value_options"]:
            return None
    return None


def is_inline_code_option(word, family):
    # True when word is an option of the INTERPRETER_FAMILIES entry `family` that carries code: a short-flag cluster
    # ending in a code letter, or a long code flag. Code attached to the cluster (`-cprint(1)`) counts.
    if word in family["inline_code_flags"]:
        return True
    return code_letter_position(word, family) is not None


def attached_inline_code(word, family):
    # The code attached to the code letter of an option for which is_inline_code_option is True (`-cprint(1)` gives
    # `print(1)`); "" when the code is the next word (`-c`, `-Bc`) or the option is a long flag.
    if word in family["inline_code_flags"]:
        return ""
    position = code_letter_position(word, family)
    if position is None:
        return ""
    return word[position + 1:]


def interpreter_family(word):
    # The INTERPRETER_FAMILIES key whose name fully matches the basename of word (/usr/bin/python3.12, nodejs), or None.
    program = os.path.basename(word)
    for family, rules in INTERPRETER_FAMILIES.items():
        if re.fullmatch(rules["name"], program, re.I):
            return family
    return None




def redirection_writes_file(operator, target):
    """True when a redirection can create or change a file: an output operator (`>`, `>>`, `&>`, `>&`, `<>`) whose
    target is not /dev/null and not a file-descriptor copy (`>&1`, `>&2`, `>&-`). An input redirection never does."""
    if ">" not in operator or target == "/dev/null":
        return False
    return not (operator.endswith("&") and FILE_DESCRIPTOR_TARGET.fullmatch(target))


def is_redirect_word(word):
    """True when the word starts with a redirect operator; one that starts with a quote or backslash never does."""
    return bool(REDIRECT_WORD.match(word))


def redirect_takes_next_word(word):
    """True when the redirect word has no target of its own, so the next word is its target."""
    return bool(BARE_REDIRECT_WORD.match(word))


def kept_outside_redirections(word_shapes):
    """The words of (word, shape) pairs with each redirection dropped: a word whose shape is a redirect, and the next
    word when the redirect has no target of its own (`>` `main`). The shape is what the redirect is read from."""
    kept = []
    skip_target = False
    for word, shape in word_shapes:
        if skip_target:
            skip_target = False
            continue
        if is_redirect_word(shape):
            skip_target = redirect_takes_next_word(shape)
            continue
        kept.append(word)
    return kept


def without_redirection_words(words, blanked_words):
    """The words with each redirection dropped. `blanked_words` are the same words with each quoted string blanked; a
    redirect is read from them, so a quoted `'>'` stays a plain word."""
    return kept_outside_redirections(zip(words, blanked_words, strict=True))


def split_simple_commands(command):
    """The words of each simple command in a shell command, with the quotes and escapes resolved (see
    parse_simple_commands). A command that is only a redirection is left out."""
    return [words for words, _redirections in parse_simple_commands(command) if words]


def parse_simple_commands(command):
    """Split a shell command into its simple commands, each a pair (words, redirections). Words have the quotes and
    escapes resolved; a redirection is (operator, target), with a target of "" when none follows. Operators, `(`,
    `)` and an unquoted newline end a command (an empty one is left out); a redirection's file descriptor number is
    not a word; a comment is not a comment, its words stay. Raises ValueError for text this reading cannot trust: an
    unclosed quote, a quoted or escaped operator character, a number then a space then a redirection (`5 >f`), or a
    run of operator characters it cannot sort (`<|`). `>|` and the adjacent `>!` are output redirections."""
    return [(words, redirections) for words, redirections, _piped in parse_piped_commands(command)]


def parse_piped_commands(command):
    """Like parse_simple_commands, but each command is a triple (words, redirections, piped): piped is True when
    the command reads from a pipe, that is, a `|` or `|&` comes right before it. Raises ValueError as
    parse_simple_commands does."""
    return _read_commands(command, posix=True)


def parse_raw_simple_commands(command):
    """The raw words of each simple command in a shell command, split where parse_simple_commands splits, with the
    quotes still in place and each redirection left out. Raises ValueError as parse_simple_commands does. A word that
    glues a quoted part to more text (`a"b c"d`), or holds a backslash-escaped blank (`a\\ b`), is cut differently
    than parse_simple_commands cuts it, so a caller pairs a raw command with a parsed one by comparing their words,
    and has a fallback for no match."""
    return [words for words, _redirections, _piped in _read_commands(command, posix=False) if words]


def _read_commands(command, posix):
    if HIDDEN_OPERATOR.search(command):
        raise ValueError("operator character inside quotes or after a backslash")
    if SPACED_REDIRECT_NUMBER.search(command):
        raise ValueError("a number, a space and a redirection")

    lexer = shlex.shlex(with_bang_clobber_as_pipe(command), posix=posix, punctuation_chars="();<>|&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    reader = _PipedCommandReader()
    for token in lexer:
        reader.read(token)
    return reader.finish()


def with_bang_clobber_as_pipe(command):
    """The command with the `!` of each unquoted adjacent clobber operator (`>!`, `>>!`, `>&!`, `>>&!`) written as
    `|`, so the lexer reads one operator. `> !name` is a `>` and a file named `!name`, and is left as it is."""
    characters = list(command)
    for found in unquoted_matches(ADJACENT_BANG_CLOBBER, command):
        characters[found.end() - 1] = "|"
    return "".join(characters)


class _PipedCommandReader:
    """The commands read so far from the tokens of parse_piped_commands, and the command being read."""

    def __init__(self):
        self.commands = []
        self.piped = False
        self.next_piped = False
        self.words = []
        self.redirections = []
        self.pending_operator = None

    def read(self, token):
        characters = set(token)
        if token and characters <= SEPARATOR_CHARS:
            self._end_command(token)
        elif token and (characters <= REDIRECT_CHARS or CLOBBER_TOKEN.fullmatch(token)):
            self._start_redirection(token)
        elif token and characters <= SEPARATOR_CHARS | REDIRECT_CHARS:
            raise ValueError("unsorted operator characters: " + token)
        elif self.pending_operator is not None:
            self.redirections.append((self.pending_operator, token))
            self.pending_operator = None
        else:
            self.words.append(token)

    def finish(self):
        self._close_pending_operator()
        self._save_command()
        return self.commands

    def _close_pending_operator(self):
        if self.pending_operator is not None:
            self.redirections.append((self.pending_operator, ""))
        self.pending_operator = None

    def _save_command(self):
        if self.words or self.redirections:
            self.commands.append((self.words, self.redirections, self.piped))

    def _end_command(self, separator):
        self._close_pending_operator()
        if self.words or self.redirections:
            self._save_command()
            self.next_piped = False
        if separator.replace("\n", "").replace("(", "") in ("|", "|&"):
            self.next_piped = True
        self.piped = self.next_piped
        self.words = []
        self.redirections = []

    def _start_redirection(self, operator):
        self._close_pending_operator()
        if self.words and self.words[-1].isdigit():
            self.words.pop()
        self.pending_operator = operator


