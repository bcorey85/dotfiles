"""steering_answers.py: the steering files a hillclimb run listed (`steering.json`) and the answer held for each long
one (`steering-answers.json`), in the run's folder. Owner of both files. Standard library, `read_run_store`,
`script_utils` and `steering_limit`."""
import json

import read_run_store
import script_utils
import steering_limit

LIST_FILE = "steering.json"
ANSWERS_FILE = "steering-answers.json"
LINE_KEYS = ("check_lines", "no_op_lines")
ANSWER_KEYS = {"file", "none", *LINE_KEYS}
ANSWER_FORM = (
    '{"file": <marked file>, "check_lines": [<line>...], "no_op_lines": [<line>...]}'
    ' or {"file": <marked file>, "none": true}'
)


class AnswerError(Exception):
    """An answer line that the verb refuses."""


def save_list(run_id, files):
    """Write the run's steering list in one atomic write."""
    content = json.dumps({"files": sorted(files)})
    script_utils.write_text_atomically(read_run_store.run_dir(run_id) / LIST_FILE, content + "\n")


def read_list(run_id):
    """The run's steering files; None when `check` has not written the list."""
    found = script_utils.read_json_object(read_run_store.run_dir(run_id) / LIST_FILE)
    files = found.get("files")
    return files if isinstance(files, list) else None


def marked_files(files):
    """{file: live line count} of each file over the limit; a file that cannot be read is not marked."""
    marked = {}
    for file in files:
        try:
            count = steering_limit.line_count(file)
        except OSError:
            continue
        if steering_limit.is_over_limit(count):
            marked[file] = count
    return marked


def _is_line_number(value, count):
    return script_utils.is_int(value) and 1 <= value <= count


def _line_numbers(found, key, count, number):
    values = found.get(key, [])
    if not isinstance(values, list):
        raise AnswerError(f"answer line {number}: {key} is not a list; expected {ANSWER_FORM}")
    for value in values:
        if not _is_line_number(value, count):
            raise AnswerError(f"answer line {number}: {key} holds {value!r}; a line number is 1 to {count}")
    return values


def parse_answer_lines(text, marked):
    """{file: answer} of the JSON lines in `text`. Raises AnswerError on any bad line; nothing is kept then."""
    answers = {}
    try:
        numbered = list(script_utils.json_lines(text))
    except script_utils.JsonLineError as error:
        raise AnswerError(f"answer line {error.number} is not JSON: {error.error}; expected {ANSWER_FORM}") from error
    for number, found in numbered:
        if not isinstance(found, dict):
            raise AnswerError(f"answer line {number} is not a JSON object; expected {ANSWER_FORM}")
        unknown = sorted(set(found) - ANSWER_KEYS)
        if unknown:
            raise AnswerError(f"answer line {number}: unknown key {', '.join(unknown)}; expected {ANSWER_FORM}")
        file = found.get("file")
        if not isinstance(file, str):
            raise AnswerError(f"answer line {number}: `file` is not text; expected {ANSWER_FORM}")
        if file not in marked:
            raise AnswerError(f"answer line {number}: `file` is not a marked file; marked: {', '.join(marked)}")
        if file in answers:
            raise AnswerError(f"answer line {number}: {file} is already answered in this save; one line for each file")
        if "none" in found and not isinstance(found["none"], bool):
            raise AnswerError(f"answer line {number}: `none` is not true or false; expected {ANSWER_FORM}")
        count = marked[file]
        lines = {key: _line_numbers(found, key, count, number) for key in LINE_KEYS}
        has_lines = any(lines.values())
        if found.get("none") is True and has_lines:
            raise AnswerError(f"answer line {number}: `none` with line numbers; expected {ANSWER_FORM}")
        if found.get("none") is not True and not has_lines:
            raise AnswerError(f"answer line {number}: no line numbers; give them, or `none`; expected {ANSWER_FORM}")
        answers[file] = lines
    return answers


def read_steering_answers(run_id):
    """The saved answers, {file: {check_lines, no_op_lines}}."""
    return script_utils.read_json_object(read_run_store.run_dir(run_id) / ANSWERS_FILE)


def answered(marked, answers):
    """The marked files with an answer whose line numbers all still exist."""
    found = []
    for file, count in marked.items():
        answer = answers.get(file)
        if not isinstance(answer, dict):
            continue
        numbers = [number for key in LINE_KEYS for number in answer.get(key, [])]
        if all(_is_line_number(number, count) for number in numbers):
            found.append(file)
    return found


def save_answers(run_id, new_answers):
    """Merge `new_answers` into the saved ones in one atomic write; the merged answers."""
    merged = {**read_steering_answers(run_id), **new_answers}
    if new_answers:
        content = json.dumps(merged, sort_keys=True)
        script_utils.write_text_atomically(read_run_store.run_dir(run_id) / ANSWERS_FILE, content + "\n")
    return merged


def state_text(marked, answers):
    """(text, complete): `N of M marked files answered`, then one line for each marked file."""
    done = set(answered(marked, answers))
    lines = [f"{len(done)} of {len(marked)} marked files answered"]
    for file in marked:
        shown = _answer_text(answers[file]) if file in done else "no answer"
        lines.append(f"{file}: {shown}")
    return "\n".join(lines) + "\n", len(done) == len(marked)


def _answer_text(answer):
    if not any(answer.get(key) for key in LINE_KEYS):
        return "none"
    check = ", ".join(str(number) for number in answer.get("check_lines", [])) or "none"
    no_op = ", ".join(str(number) for number in answer.get("no_op_lines", [])) or "none"
    return f"check lines {check}; no-ops {no_op}"
