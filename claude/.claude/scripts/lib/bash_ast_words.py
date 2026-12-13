"""Words of a Bash AST command: the kinds that form a command word, `$'...'` decoding and unquoting a word node."""

import re

REDIRECT_KINDS = frozenset({"file_redirect", "heredoc_redirect", "herestring_redirect", "redirected_statement"})
COMMAND_WORD_KINDS = frozenset(
    {
        "word",
        "string",
        "raw_string",
        "ansi_c_string",
        "concatenation",
        "simple_expansion",
        "expansion",
        "command_substitution",
        "process_substitution",
        "number",
    }
)
SUBSTITUTION_KINDS = frozenset({"command_substitution", "process_substitution"})
ANSI_C_ESCAPE = re.compile(r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|.)", re.DOTALL)
MAX_CODE_POINT = 0x10FFFF
ANSI_C_SINGLE = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}


def decode_ansi_c_escape(found):
    body = found.group(1)
    if body[0] in "xuU" and len(body) > 1:
        code_point = int(body[1:], 16)
        if code_point > MAX_CODE_POINT:
            return found.group(0)
        return chr(code_point)
    if body[0] in "01234567":
        return chr(int(body, 8) & 0xFF)
    return ANSI_C_SINGLE.get(body, body)


def decode_ansi_c(content):
    """The text of a `$'...'` string as bash reads it: \\xHH, \\NNN, \\uHHHH, \\n and the like become
    their characters."""
    return ANSI_C_ESCAPE.sub(decode_ansi_c_escape, content)


def _unescape_bare_word(txt):
    out, i = [], 0
    while i < len(txt):
        if txt[i] == "\\" and i + 1 < len(txt):
            out.append(txt[i + 1])
            i += 2
        else:
            out.append(txt[i])
            i += 1
    return "".join(out)


def outer_substitutions(nodes):
    for node in nodes:
        if node.kind in SUBSTITUTION_KINDS:
            yield node
            continue
        yield from outer_substitutions(node.children)


def _text_with_substitutions(node, replacement):
    raw = node.text.encode("utf-8")
    pieces = []
    cursor = 0
    for substitution in outer_substitutions(node.children):
        pieces.append(raw[cursor : substitution.start - node.start])
        pieces.append(replacement.encode("utf-8"))
        cursor = substitution.end - node.start
    pieces.append(raw[cursor:])
    return b"".join(pieces).decode("utf-8", errors="replace")


def unquote_word(node, substitution_as=None):
    """Decode one command-argument AST node into its unquoted string value. With `substitution_as` set, each `$(...)`
    or backtick part reads as that text."""
    if substitution_as is not None and node.kind in SUBSTITUTION_KINDS:
        return substitution_as
    if node.kind == "raw_string" and len(node.text) >= 2 and node.text[0] == "'" and node.text[-1] == "'":
        return node.text[1:-1]
    if node.kind == "string" and len(node.text) >= 2 and node.text[0] == '"' and node.text[-1] == '"':
        text = node.text if substitution_as is None else _text_with_substitutions(node, substitution_as)
        return text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if node.kind == "ansi_c_string" and node.text.startswith("$'") and node.text.endswith("'"):
        return decode_ansi_c(node.text[2:-1])
    if node.kind == "concatenation" and node.children:
        return "".join(unquote_word(c, substitution_as) for c in node.children)
    return _unescape_bare_word(node.text) if node.kind == "word" else node.text


def command_words(cmd_node, include_assignments=False):
    raw_words, words = [], []
    previous_end = None
    for child in cmd_node.children:
        if child.start == previous_end and child.field == "argument":
            # tree-sitter-bash splits `$S/run$n.db` after its second `$`; the halves touch, so they are one word.
            raw_words[-1] += child.text
            words[-1] += unquote_word(child)
            previous_end = child.end
            continue
        if include_assignments and child.kind == "variable_assignment":
            raw_words.append(child.text)
            words.append(child.text)
        elif child.kind == "command_name":
            raw_words.append(child.text)
            words.append("".join(unquote_word(c) for c in child.children) if child.children else child.text)
        elif (
            (child.field == "argument" or child.kind in COMMAND_WORD_KINDS)
            and child.kind not in REDIRECT_KINDS
            and child.kind not in ("redirect", "heredoc", "variable_assignment")
        ):
            raw_words.append(child.text)
            words.append(unquote_word(child))
        else:
            continue
        previous_end = child.end
    return tuple(words), tuple(raw_words)
