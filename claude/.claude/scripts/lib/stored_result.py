"""stored_result.py: whether a transcript tool result is a stored result, and the name of its file. Owner of that test.
Import it; never read the tag or the header another way. Standard library and `script_utils`."""

import pathlib
import re

import script_utils

PERSISTED_TAG = "<persisted-output>"
ARTIFACT_LINE = "<artifact-content-authored-by-others/>"
STORED_NAME = re.compile(r"tool-results/([^\s\"'<>]+)")
STORED_HEADER = re.compile(r"(?:Output too large(?: \([^)]*\))?\. )?Full output saved to: (\S+)")


def is_inside_tool_results(name):
    """Whether a stored file name stays below the `tool-results` folder: it is not absolute and holds no `..` part."""
    parts = pathlib.PurePosixPath(name).parts
    return bool(parts) and not name.startswith("/") and ".." not in parts


def stored_name_of_text(text):
    """The file name a stored result text names: the text starts with the tag, its next line is an optional artifact
    line, and the line after starts with `Full output saved to: <path>`, with or without `Output too large. ` or
    `Output too large (<size>). ` before it, where the path holds `tool-results/<name>`. None for any other text."""
    if not text.startswith(PERSISTED_TAG):
        return None
    lines = text.split("\n")[1:]
    if lines and lines[0].strip() == ARTIFACT_LINE:
        lines = lines[1:]
    if not lines:
        return None
    header = STORED_HEADER.match(lines[0])
    if header is None:
        return None
    name = STORED_NAME.search(header.group(1))
    if name is None:
        return None
    return name.group(1)


def is_stored_text(text):
    """Whether the result text is a stored result."""
    return stored_name_of_text(text) is not None


def persisted_output_path(record):
    """The `persistedOutputPath` string of a row's toolUseResult; None when the row has none."""
    result = record.get("toolUseResult")
    if isinstance(result, dict) and isinstance(result.get("persistedOutputPath"), str):
        return result["persistedOutputPath"]
    return None


def is_stored_result(record, text):
    """Whether a tool result text of a row is a stored result: the row names a `persistedOutputPath`, or the text is a
    stored result text."""
    if persisted_output_path(record):
        return True
    return is_stored_text(text)


def stored_names(record):
    """The file names of the stored results that a row names: its toolUseResult's `persistedOutputPath` and the path
    in each stored result text. A name that is absolute or holds `..` is skipped."""
    names = []
    persisted_path = persisted_output_path(record)
    if persisted_path is not None:
        names.extend(STORED_NAME.findall(persisted_path))
    for text in result_texts(record):
        name = stored_name_of_text(text)
        if name is not None:
            names.append(name)
    inside = [name for name in names if is_inside_tool_results(name)]
    return list(dict.fromkeys(inside))


def result_texts(record):
    """The raw text of each tool_result block of a row."""
    texts = []
    for block in script_utils.record_blocks(record, "tool_result"):
        content = block.get("content")
        texts.extend(block_result_texts(content))
    return texts


def result_part_text(part):
    """The text of a tool_result part that is a string or a text item; None for any other part."""
    if isinstance(part, str):
        return part
    if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
        return part["text"]
    return None


def block_result_texts(content):
    """The raw texts of a tool_result block's content: the string itself, or the text of each text part."""
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    texts = [result_part_text(part) for part in content]
    return [text for text in texts if text is not None]
