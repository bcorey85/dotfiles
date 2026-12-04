"""review_loop_prompt_file.py: the prompt file of a scripted review loop run, and the command that starts the run.

The prompt file is header lines (`key: value`), a blank line, then the handoff block. The header keys are lane
(required), mode, caller, repo, plan, phase, later-phase files, guidance, structure-pass, and:
  base: <commit>            review every change since the commit, commits included
  given-base: <ref>         the base as given, written only when the base line holds something else: its merge
                            base with HEAD, or a commit built on the base with merges left out
  files: <path>, <path>     review only these files
  held files: <path>, ...   files another session holds (dirty at the run's start, not the run's own): never
                            reviewed, never edited
  held-by: <json list>      the proof for held files: one {"path", "session", "claim"} object per file a named
                            session holds. A held file with no row is held without proof: its findings go to the coder
  ruled-out files: <path>, ...  files the user ruled out of this review: never reviewed, no finding on one goes to a
                            coder, and a coder pass never leaves one changed
  findings: <json file>     fix-first: a JSON list of finding texts the fix coder applies before any review
  user-ruled: <n>, <n>      the 1-based numbers of the findings the user accepted
  user-ruled-at: <time>     when the fix run was launched, the time the coder is told those findings were accepted;
                            required with user-ruled (read_prompt stops without it)
  adopted: <json list>      the findings whose plan change a ruling adopted: one {"number", "text", "finding_text",
                            "owner", "ruled_at"} object each, the number among the user-ruled ones; the fix pass must
                            apply each
  session-ruled: <n>, <n>   the 1-based numbers of the findings a session ruled on; the fix coder's re-ask of one is a
                            skip
  no-review: yes            fix-first with no review after the fix
  reviewer-model: <model>   the model every reviewer runs on
  coder-model: <model>      the model the fix coder runs on; with no line the coder runs on its agent's own model
  ci-gate: <CI run>         the caller's ruling that this CI run is the test gate: no local full check runs
  skip-gates: <gate>, <gate>  gates the caller turned off (full-check): the loop runs none of them and the packet
                            reads each as skipped by the caller, unless a ci-gate: line is given, which wins
  run-notes: <file>         the caller's run notes, a text file whose text every reviewer and fix coder prompt holds;
                            a named file that is unreadable or blank stops the run
  iter: <n>                 review rounds an earlier run of the same review already used
  fix_rounds: <n>           fix rounds an earlier run of the same review already reported
  post_cap_passes: <kind>, <kind>
                            the post-cap pass kinds an earlier run of the same review already reported
"""
import json
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / "../lib")]
import plan_format
import script_utils
from handback_store import AdoptedRuling
from review_loop_post_cap import post_cap_kinds
from stop_file_names import RUN_NOTES_FILE

# Who runs the reviewers (--reviewers): `claude -p` calls of the loop script, or the main session as its subagents.
REVIEWERS_HEADLESS = "headless"
REVIEWERS_MAIN = "main"
PROMPT_FILE = "prompt.txt"
LOOP_FOLDER = "loop-script"
BASE_KEY = "base"
GIVEN_BASE_KEY = "given-base"
# Prompt header keys. The /code run record's plan key is a separate fact, owned by phase_asks.PLAN_KEY.
PLAN_KEY = "plan"
REPO_KEY = "repo"
FILES_KEY = "files"
HELD_FILES_KEY = "held files"
RULED_OUT_FILES_KEY = "ruled-out files"
HELD_BY_KEY = "held-by"
HOLDER_FIELDS = ("path", "session", "claim")
ADOPTED_HEADER_KEY = "adopted"
ADOPTED_FIELDS = ("number", *AdoptedRuling._fields)
FINDINGS_KEY = "findings"
USER_RULED_HEADER_KEY = "user-ruled"
USER_RULED_AT_KEY = "user-ruled-at"
SESSION_RULED_HEADER_KEY = "session-ruled"
NO_REVIEW_KEY = "no-review"
REVIEWER_MODEL_KEY = "reviewer-model"
CODER_MODEL_KEY = "coder-model"
CI_GATE_KEY = "ci-gate"
SKIP_GATES_KEY = "skip-gates"
RUN_NOTES_KEY = "run-notes"
FULL_CHECK_GATE = "full-check"
SKIPPABLE_GATES = (FULL_CHECK_GATE,)
ITER_KEY = "iter"
FIX_ROUNDS_KEY = "fix_rounds"
POST_CAP_PASSES_KEY = "post_cap_passes"
LIST_SEPARATOR = ", "
YES = "yes"


class PromptFileError(ValueError):
    """A prompt file, or a file its header names, that does not hold the expected form."""


def holder_row(path, session, claim):
    """One holder row of the held-by line, with the fields `header_held_by` expects."""
    return dict(zip(HOLDER_FIELDS, (path, session, claim), strict=True))


def render_prompt(header, handoff):
    """The prompt file text of [(key, value)] header pairs and a handoff block."""
    lines = [f"{key}: {value}" for key, value in header]
    return "\n".join(lines) + "\n\n" + handoff.strip() + "\n"


def read_prompt(path):
    """({header key: value}, handoff block) of the review prompt file. The header ends at the first blank line."""
    header_text, _separator, handoff = pathlib.Path(path).read_text().partition("\n\n")
    header = {}
    ruled_line_number = 0
    for line_number, line in enumerate(header_text.splitlines(), start=1):
        key, separator, value = line.partition(":")
        if separator:
            header[key.strip()] = value.strip()
        if separator and key.strip() == USER_RULED_HEADER_KEY:
            ruled_line_number = line_number
    if not header.get("lane"):
        raise PromptFileError(f"the prompt file {path} has no lane line")
    if ruled_line_number and not header.get(USER_RULED_AT_KEY):
        raise PromptFileError(f"{path}:{ruled_line_number}: a {USER_RULED_HEADER_KEY} line needs a {USER_RULED_AT_KEY} "
                              f"line; expected `{USER_RULED_AT_KEY}: <time>`")
    return header, handoff.strip()


def header_list(header, key):
    """The comma-separated values of one header line, [] when it is absent."""
    return [value for value in header.get(key, "").split(LIST_SEPARATOR) if value]


def header_post_cap_passes(header):
    """The post-cap pass kinds of the header, [] when it has none. An empty or unknown kind stops the run."""
    try:
        return post_cap_kinds(header.get(POST_CAP_PASSES_KEY, ""), LIST_SEPARATOR)
    except ValueError as error:
        raise PromptFileError(f"the prompt file's {POST_CAP_PASSES_KEY} line {error}") from error


def skippable_gate_problem(gate):
    """"" when `gate` is in SKIPPABLE_GATES, else the sentence that names it and the gates a caller may skip."""
    if gate in SKIPPABLE_GATES:
        return ""
    return f"{gate!r} is not a gate; expected one of {LIST_SEPARATOR.join(SKIPPABLE_GATES)}"


def header_skipped_gates(header):
    """The gate names of the skip-gates line, [] when it is absent. A name outside SKIPPABLE_GATES stops the run."""
    gates = list(dict.fromkeys(header_list(header, SKIP_GATES_KEY)))
    for gate in gates:
        problem = skippable_gate_problem(gate)
        if problem:
            raise PromptFileError(f"the prompt file's {SKIP_GATES_KEY} line: {problem}")
    return gates


def header_json_rows(header, key, expected):
    """The JSON list of one header line, [] when it is absent. A value that is not JSON or not a list stops the run
    with `expected` in the message."""
    value = header.get(key, "")
    if not value:
        return []
    try:
        rows = json.loads(value)
    except json.JSONDecodeError as error:
        raise PromptFileError(f"the prompt file's {key} line is not JSON ({error}); {expected}") from error
    if not isinstance(rows, list):
        raise PromptFileError(f"the prompt file's {key} line holds {value!r}; {expected}")
    return rows


def header_held_by(header):
    """The holder rows of the held-by line as {path: {"path", "session", "claim"}}, {} when the header has none. A
    value that is not a JSON list of objects with those three non-empty string fields stops the run."""
    expected = 'expected a JSON list of {"path": ..., "session": ..., "claim": ...} objects'
    rows = header_json_rows(header, HELD_BY_KEY, expected)
    holders = {}
    for row in rows:
        if not isinstance(row, dict) or not all(
                isinstance(row.get(field), str) and row[field].strip() for field in HOLDER_FIELDS):
            raise PromptFileError(f"the prompt file's {HELD_BY_KEY} line holds the row {row!r}; {expected}")
        holders[row["path"]] = {field: row[field] for field in HOLDER_FIELDS}
    return holders


def header_adopted(header, findings):
    """{finding text: its row} for the adopted line: the rows of the findings it names, {} when the header has none. A
    value that is not a JSON list of objects with the `ADOPTED_FIELDS`, or a number that names no finding, stops the
    run."""
    expected = f"expected a JSON list of objects with the fields {', '.join(ADOPTED_FIELDS)}"
    rows = header_json_rows(header, ADOPTED_HEADER_KEY, expected)
    adopted = {}
    for row in rows:
        if not isinstance(row, dict) or not set(ADOPTED_FIELDS) <= set(row):
            raise PromptFileError(f"the prompt file's {ADOPTED_HEADER_KEY} line holds the row {row!r}; {expected}")
        number = row["number"]
        if not isinstance(number, int) or not 1 <= number <= len(findings):
            raise PromptFileError(f"the prompt file's {ADOPTED_HEADER_KEY} line holds the number {number!r}; "
                                  f"expected the number of one of the {len(findings)} findings")
        adopted[findings[number - 1]] = row
    return adopted


def header_whole_number(header, key):
    """The whole number on one header line: 0 when the header has no such line."""
    value = header.get(key, "0")
    if not (value.isascii() and value.isdecimal()):
        raise PromptFileError(f"the prompt file's {key} line holds {value!r}; expected a whole number")
    return int(value)


def header_iter(header):
    """The rounds an earlier run already used: 0 when the header has no iter line."""
    return header_whole_number(header, ITER_KEY)


def header_fix_rounds(header):
    """The fix rounds an earlier run already reported: 0 when the header has no fix_rounds line."""
    return header_whole_number(header, FIX_ROUNDS_KEY)


def read_run_notes_file(notes_file):
    """The text of a run notes file. A file that cannot be read, or is blank, stops the run and names the file."""
    try:
        notes = pathlib.Path(notes_file).read_text()
    except (OSError, UnicodeDecodeError) as error:
        raise PromptFileError(f"{notes_file}: {error}; expected the run notes as a text file") from error
    if not notes.strip():
        raise PromptFileError(f"{notes_file}: the run notes file is blank; expected the run notes as a text file")
    return notes


def copy_run_notes(notes_file, loop_dir):
    """Check the run notes file and copy it to <loop dir>/run-notes.txt: the copy's path, which the header names."""
    notes = read_run_notes_file(notes_file)
    copy = pathlib.Path(loop_dir) / RUN_NOTES_FILE
    script_utils.write_text_atomically(copy, notes)
    return copy


def header_run_notes(header):
    """The run notes the header's run-notes line names: "" when the header has none."""
    notes_file = header.get(RUN_NOTES_KEY, "")
    if not notes_file:
        return ""
    return read_run_notes_file(notes_file)


def write_findings(path, findings):
    pathlib.Path(path).write_text(json.dumps(findings, indent=2) + "\n")


def read_findings(header):
    """The finding texts of a fix-first run, from the JSON file the findings line names."""
    findings_file = header.get(FINDINGS_KEY, "")
    if not findings_file:
        return []
    try:
        findings = json.loads(pathlib.Path(findings_file).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise PromptFileError(f"{findings_file}: {error}; expected a JSON list of finding texts") from error
    if not script_utils.is_nonblank_string_list(findings):
        raise PromptFileError(f"{findings_file}: expected a JSON list of non-empty finding texts")
    return findings


def header_ruled(header, findings, key):
    """The texts of the findings the `key` line (the user-ruled or session-ruled line) names, [] when the header has
    none. A number that is no whole number, or names no finding, stops the run."""
    words = header_list(header, key)
    for word in words:
        if not (word.isascii() and word.isdecimal()):
            raise PromptFileError(f"the prompt file's {key} line holds {word!r}; expected the "
                                  f"number of one of the {len(findings)} findings")
    try:
        return script_utils.numbered_items([int(word) for word in words], findings)
    except script_utils.ItemNumberError as error:
        raise PromptFileError(f"the prompt file's {key} line holds {str(error.number)!r}; "
                              f"expected the number of one of the {error.item_count} findings") from error


def plan_read_line(repo, plan, phase):
    """The brief line that names the plan lines a reviewer reads: the phase's section, when the plan on disk has one.
    None with no phase, an unreadable plan or no section for the phase."""
    if not phase:
        return None
    plan_file = pathlib.Path(repo) / plan
    if not plan_file.is_file():
        return None
    plan_lines = plan_file.read_text(errors="replace").splitlines()
    line_range = plan_format.phase_line_range(plan_lines, phase)
    if line_range is None:
        return None
    first, last = line_range
    heading = plan_lines[first - 1].strip()
    return (f"Phase {phase} is the `{heading}` section of the plan, lines {first}-{last} at the run's start. "
            "Read only that section of it.")


def reviewer_brief(header, handoff, repo):
    """The brief every reviewer of the run gets. The plan's folder is left out of the diff command and of the
    untracked files: the plan documents are not the change under review. The brief names the plan lines of the
    phase when `repo` holds the plan, the header has a `phase:` and the plan has a matching section."""
    plan = header.get(PLAN_KEY, "")
    lines = [f"{key}: {header[key]}" for key in (PLAN_KEY, "phase") if header.get(key)]
    plan_folder = plan_format.plan_folder(plan)
    read_line = plan_read_line(repo, plan, header.get("phase"))
    if read_line:
        lines.append(read_line)
    if plan_folder:
        plan_part = "the plan section named here" if read_line else f"`{plan}`"
        has_decisions = (pathlib.Path(repo) / plan_folder / plan_format.DECISION_LOG_NAME).is_file()
        names = [plan_part, f"`{plan_format.CRITERIA_FILE_NAME}`", f"`{plan_format.TICKET_FILE_NAME}`"]
        if has_decisions:
            names.append(f"`{plan_format.DECISION_LOG_NAME}`")
        openable = ", ".join(names[:-1]) + " and " + names[-1]
        lines.append(f"The files under {plan_folder} are plan documents, not the change: do not review them, and "
                     f"open none of them but {openable}.")
        if has_decisions:
            lines.append(f"A question that a ruling recorded in `{plan_format.DECISION_LOG_NAME}` or in the plan "
                         "answers is not an ask: do not file it.")
    if header.get(BASE_KEY):
        base = header[BASE_KEY]
        diff_command = f"git diff {base}"
        untracked = "untracked files"
        if plan_folder:
            diff_command += f" -- . '{plan_format.plan_folder_exclude(plan)}'"
            untracked += f" outside {plan_folder}"
        lines.append(f"Review every change since {base}, commits included: `{diff_command}` plus {untracked}.")
    lines += ["Handoff:", handoff]
    return "\n".join(lines)


def script_run_dir(state_dir, agent_id):
    """The folder of a script run: <state dir>/loop-script/<agent id>."""
    return pathlib.Path(state_dir) / LOOP_FOLDER / agent_id


def write_script_prompt(state_dir, agent_id, prompt):
    """(prompt file, log file) of a script run under <state dir>/loop-script/<agent id>, with the prompt written."""
    script_dir = script_run_dir(state_dir, agent_id)
    script_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = script_dir / PROMPT_FILE
    prompt_file.write_text(prompt)
    return prompt_file, script_dir / "script.log"


def loop_script_command(loop_script, repo_dir, state_dir, session_id, agent_id, prompt_file, gate_commands=(),
                        reviewers=REVIEWERS_HEADLESS, gates_every_run=False):
    """The argv that runs review_loop_script.py, with one --gate-command per gate command. gates_every_run makes the
    loop run them on every converged run; a time budget bounds only the run on a converged run with no untested fix."""
    command = [sys.executable, str(loop_script), str(repo_dir), "--state-dir", str(state_dir), "--session", session_id,
               "--agent-id", agent_id, "--prompt-file", str(prompt_file), "--reviewers", reviewers]
    for gate_command in gate_commands:
        command += ["--gate-command", gate_command]
    if gates_every_run:
        command.append("--gates-every-run")
    return command
