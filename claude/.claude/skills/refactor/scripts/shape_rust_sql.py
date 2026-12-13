"""Rust `fn` and SQL `WITH <cte> AS (...)` extractors for shape_clones.

Pure-stdlib scanners so Rust and SQL diffs get renamed-copy, near-match and nearest-helper detection without
requiring external parser grammars.
"""

from typing import NamedTuple

ID_TOKEN = "ID"
ATTRIBUTE_TOKEN = "ATTR"
LITERAL_TOKEN = "LIT"

RUST_KEYWORDS = frozenset(
    {
        "as",
        "async",
        "await",
        "break",
        "const",
        "continue",
        "crate",
        "else",
        "enum",
        "Err",
        "fn",
        "for",
        "if",
        "impl",
        "in",
        "let",
        "loop",
        "match",
        "mod",
        "move",
        "mut",
        "None",
        "Ok",
        "pub",
        "ref",
        "return",
        "self",
        "Self",
        "Some",
        "static",
        "struct",
        "super",
        "trait",
        "type",
        "unsafe",
        "use",
        "where",
        "while",
    }
)
RUST_BOOLS = frozenset({"true", "false"})
RUST_MULTI_OPS = (
    "..=",
    "...",
    "<<=",
    ">>=",
    "::",
    "->",
    "=>",
    "..",
    "<=",
    ">=",
    "==",
    "!=",
    "&&",
    "||",
    "+=",
    "-=",
    "*=",
    "/=",
    "%=",
    "&=",
    "|=",
    "^=",
    "<<",
    ">>",
)

SQL_KEYWORDS = frozenset(
    {
        "ABS",
        "ALL",
        "AND",
        "ARRAY_AGG",
        "AS",
        "ASC",
        "AVG",
        "BETWEEN",
        "BY",
        "CASE",
        "CAST",
        "COALESCE",
        "COUNT",
        "CROSS",
        "CURRENT",
        "DATE",
        "DATETIME",
        "DENSE_RANK",
        "DESC",
        "DISTINCT",
        "ELSE",
        "END",
        "EXCEPT",
        "EXISTS",
        "FILTER",
        "FIRST",
        "FIRST_VALUE",
        "FOLLOWING",
        "FROM",
        "FULL",
        "GLOB",
        "GROUP",
        "GROUP_CONCAT",
        "GROUPS",
        "HAVING",
        "IFNULL",
        "ILIKE",
        "IN",
        "INNER",
        "INSTR",
        "INTERSECT",
        "IS",
        "JOIN",
        "JSON_EXTRACT",
        "JULIANDAY",
        "LAG",
        "LAST",
        "LAST_VALUE",
        "LEAD",
        "LEFT",
        "LENGTH",
        "LIKE",
        "LIMIT",
        "LOWER",
        "MAX",
        "MIN",
        "NATURAL",
        "NOT",
        "NULL",
        "NULLIF",
        "NULLS",
        "OFFSET",
        "ON",
        "OR",
        "ORDER",
        "OUTER",
        "OVER",
        "PARTITION",
        "PRECEDING",
        "RANGE",
        "RANK",
        "RECURSIVE",
        "REPLACE",
        "RIGHT",
        "ROUND",
        "ROW",
        "ROW_NUMBER",
        "ROWS",
        "SELECT",
        "STRFTIME",
        "STRING_AGG",
        "SUBSTR",
        "SUM",
        "THEN",
        "TOTAL",
        "TRIM",
        "UNBOUNDED",
        "UNION",
        "UNIXEPOCH",
        "UPPER",
        "USING",
        "VALUES",
        "WHEN",
        "WHERE",
        "WINDOW",
        "WITH",
    }
)
SQL_BOOLS = frozenset({"TRUE", "FALSE"})
SQL_MULTI_OPS = ("->>", "<>", "!=", "<=", ">=", "||", "::", "->")


class RawToken(NamedTuple):
    kind: str  # "ident", "lit", "op", "lifetime"
    text: str
    line: int
    start: int
    end: int


def _is_ident_start(ch):
    return ch.isalpha() or ch == "_"


def _is_ident_part(ch):
    return ch.isalnum() or ch == "_"


def _line_breaks(text, start, end):
    return text.count("\n", start, end)


# -------------------------------------------------------------------- Rust


def _skip_rust_block_comment(text, pos, line):
    depth = 1
    length = len(text)
    pos += 2
    while pos < length and depth > 0:
        if text[pos : pos + 2] == "/*":
            depth += 1
            pos += 2
        elif text[pos : pos + 2] == "*/":
            depth -= 1
            pos += 2
        else:
            if text[pos] == "\n":
                line += 1
            pos += 1
    return pos, line


def _scan_rust_raw_string(text, pos, line):
    """Scan r"...", r#"..."#, br#"..."#, cr#"..."# starting at the first prefix char. Returns (new_pos, new_line) or
    None when `pos` does not start a raw string."""
    length = len(text)
    cursor = pos
    if cursor < length and text[cursor] in ("b", "c"):
        cursor += 1
    if cursor >= length or text[cursor] != "r":
        return None
    cursor += 1
    hashes = 0
    while cursor < length and text[cursor] == "#":
        hashes += 1
        cursor += 1
    if cursor >= length or text[cursor] != '"':
        return None
    cursor += 1
    closing = '"' + ("#" * hashes)
    end_idx = text.find(closing, cursor)
    if end_idx == -1:
        return length, line + _line_breaks(text, pos, length)
    new_pos = end_idx + len(closing)
    return new_pos, line + _line_breaks(text, pos, new_pos)


def _scan_quoted_string(text, pos, line):
    """Scan a double-quoted string with backslash escapes starting at the opening `"`."""
    length = len(text)
    cursor = pos + 1
    while cursor < length:
        ch = text[cursor]
        if ch == "\\" and cursor + 1 < length:
            if text[cursor + 1] == "\n":
                line += 1
            cursor += 2
            continue
        if ch == "\n":
            line += 1
        if ch == '"':
            return cursor + 1, line
        cursor += 1
    return length, line


def _scan_rust_char_or_lifetime(text, pos, line):
    """Distinguish a char literal (`'a'`, `'\\n'`, `'\\u{...}'`) from a lifetime (`'a`, `'static`)."""
    length = len(text)
    cursor = pos + 1
    if cursor >= length:
        return RawToken("op", "'", line, pos, cursor), cursor, line
    if text[cursor] == "\\":
        cursor += 2
        while cursor < length and text[cursor] != "'" and text[cursor] != "\n":
            cursor += 1
        if cursor < length and text[cursor] == "'":
            cursor += 1
            return RawToken("lit", text[pos:cursor], line, pos, cursor), cursor, line
        return RawToken("op", "'", line, pos, pos + 1), pos + 1, line
    if cursor + 1 < length and text[cursor + 1] == "'" and text[cursor] != "\n":
        end = cursor + 2
        return RawToken("lit", text[pos:end], line, pos, end), end, line
    if _is_ident_start(text[cursor]):
        end = cursor + 1
        while end < length and _is_ident_part(text[end]):
            end += 1
        return RawToken("lifetime", text[pos:end], line, pos, end), end, line
    return RawToken("op", "'", line, pos, pos + 1), pos + 1, line


def _scan_number(text, pos):
    length = len(text)
    cursor = pos + 1
    while cursor < length and (text[cursor].isalnum() or text[cursor] == "_"):
        cursor += 1
    if cursor + 1 < length and text[cursor] == "." and text[cursor + 1].isdigit():
        cursor += 2
        while cursor < length and (text[cursor].isalnum() or text[cursor] == "_"):
            cursor += 1
    if cursor < length and text[cursor - 1] in ("e", "E") and text[cursor] in ("+", "-"):
        cursor += 1
        while cursor < length and (text[cursor].isalnum() or text[cursor] == "_"):
            cursor += 1
    return cursor


def _match_multi_op(text, pos, ops):
    for op in ops:
        if text.startswith(op, pos):
            return op
    return None


def _skip_ws_and_line_comment(text, pos, line, line_comment):
    length = len(text)
    while pos < length:
        ch = text[pos]
        if ch in " \t\r":
            pos += 1
        elif ch == "\n":
            line += 1
            pos += 1
        elif text.startswith(line_comment, pos):
            nl = text.find("\n", pos + len(line_comment))
            pos = length if nl == -1 else nl
        else:
            break
    return pos, line


def _scan_common_token(text, pos, line, multi_ops):
    ch = text[pos]
    length = len(text)
    if ch.isdigit():
        end = _scan_number(text, pos)
        return RawToken("lit", text[pos:end], line, pos, end), end
    if _is_ident_start(ch):
        end = pos + 1
        while end < length and _is_ident_part(text[end]):
            end += 1
        return RawToken("ident", text[pos:end], line, pos, end), end
    op = _match_multi_op(text, pos, multi_ops)
    if op is not None:
        return RawToken("op", op, line, pos, pos + len(op)), pos + len(op)
    return RawToken("op", ch, line, pos, pos + 1), pos + 1


def _tokenize_rust(text):
    tokens = []
    pos, line, length = 0, 1, len(text)
    while pos < length:
        pos, line = _skip_ws_and_line_comment(text, pos, line, "//")
        if pos >= length:
            break
        ch = text[pos]
        if text[pos : pos + 2] == "/*":
            pos, line = _skip_rust_block_comment(text, pos, line)
            continue
        raw = _scan_rust_raw_string(text, pos, line)
        if raw is not None:
            new_pos, new_line = raw
            tokens.append(RawToken("lit", text[pos:new_pos], line, pos, new_pos))
            pos, line = new_pos, new_line
            continue
        if ch in ("b", "c") and pos + 1 < length and text[pos + 1] == '"':
            new_pos, new_line = _scan_quoted_string(text, pos + 1, line)
            tokens.append(RawToken("lit", text[pos:new_pos], line, pos, new_pos))
            pos, line = new_pos, new_line
            continue
        if ch == "b" and pos + 1 < length and text[pos + 1] == "'":
            tok, new_pos, new_line = _scan_rust_char_or_lifetime(text, pos + 1, line)
            if tok.kind == "lit":
                tokens.append(RawToken("lit", text[pos:new_pos], line, pos, new_pos))
                pos, line = new_pos, new_line
                continue
        if ch == '"':
            new_pos, new_line = _scan_quoted_string(text, pos, line)
            tokens.append(RawToken("lit", text[pos:new_pos], line, pos, new_pos))
            pos, line = new_pos, new_line
            continue
        if ch == "'":
            tok, pos, line = _scan_rust_char_or_lifetime(text, pos, line)
            tokens.append(tok)
            continue
        tok, pos = _scan_common_token(text, pos, line, RUST_MULTI_OPS)
        tokens.append(tok)
    return tokens


def _find_matching(tokens, open_idx, open_text, close_text):
    depth = 0
    for idx in range(open_idx, len(tokens)):
        text = tokens[idx].text
        if text == open_text:
            depth += 1
        elif text == close_text:
            depth -= 1
            if depth == 0:
                return idx
    return None


def _normalize_rust_params(tokens, start_idx, end_idx):
    """Parameter names without their `: Type` annotations, wrapped in parens."""
    out = ["("]
    depth = 0
    in_type = False
    idx = start_idx + 1
    while idx < end_idx:
        tok = tokens[idx]
        if tok.text in ("(", "[", "{", "<"):
            depth += 1
        elif tok.text in (")", "]", "}", ">"):
            depth = max(0, depth - 1)
        elif depth == 0 and tok.text == ",":
            in_type = False
            out.append(",")
        elif depth == 0 and tok.text == ":":
            in_type = True
        elif not in_type:
            if tok.kind == "ident":
                if tok.text in ("self", "mut", "ref"):
                    out.append(tok.text)
                else:
                    out.append(ID_TOKEN)
            elif tok.text == "&":
                out.append("&")
        idx += 1
    out.append(")")
    return out


def _rust_attr_end(tokens, idx, end_idx):
    if tokens[idx].text != "#" or idx + 1 > end_idx:
        return None
    next_idx = idx + 1
    if tokens[next_idx].text == "!" and next_idx + 1 <= end_idx:
        next_idx += 1
    if tokens[next_idx].text != "[":
        return None
    close_bracket = _find_matching(tokens, next_idx, "[", "]")
    if close_bracket is not None and close_bracket <= end_idx:
        return close_bracket + 1
    return None


def _normalize_rust_body(tokens, start_idx, end_idx):
    """Normalized body tokens: keywords/operators kept, `.field` -> `. ATTR`, other idents -> `ID`, literals -> `LIT`,
    lifetimes and `#[...]` attributes dropped."""
    out = []
    idx = start_idx
    prev_dot = False
    while idx <= end_idx:
        tok = tokens[idx]
        if tok.kind == "lifetime":
            idx += 1
            continue
        attr_end = _rust_attr_end(tokens, idx, end_idx)
        if attr_end is not None:
            idx = attr_end
            continue
        if tok.kind == "lit":
            out.append(LITERAL_TOKEN)
            prev_dot = False
        elif tok.kind == "ident":
            if tok.text in RUST_BOOLS:
                out.append(LITERAL_TOKEN)
            elif prev_dot:
                out.append(ATTRIBUTE_TOKEN)
            elif tok.text in RUST_KEYWORDS:
                out.append(tok.text)
            else:
                out.append(ID_TOKEN)
            prev_dot = False
        else:
            out.append(tok.text)
            prev_dot = tok.text == "."
        idx += 1
    return out


def _compact_signature(source_text, name, open_paren_tok, close_paren_tok):
    raw = source_text[open_paren_tok.start : close_paren_tok.end]
    compact = " ".join(raw.split())
    return f"{name}{compact}"


def _rust_body_open(tokens, after_params_idx):
    """Scan past return type and `where` clause to the opening `{` of a `fn` body, or None for a `;` declaration."""
    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    idx = after_params_idx
    while idx < len(tokens):
        text = tokens[idx].text
        if text == "(":
            paren_depth += 1
        elif text == ")":
            paren_depth = max(0, paren_depth - 1)
        elif text == "[":
            bracket_depth += 1
        elif text == "]":
            bracket_depth = max(0, bracket_depth - 1)
        elif paren_depth == 0 and bracket_depth == 0:
            if text == ";" and brace_depth == 0:
                return None
            if text == "{":
                return idx
        idx += 1
    return None


def rust_functions(path, source_text, shape_factory):
    """Extract every Rust `fn` with a body from `source_text` as `shape_factory(...)` entries."""
    tokens = _tokenize_rust(source_text)
    shapes = []
    idx = 0
    total = len(tokens)
    while idx < total:
        if tokens[idx].kind != "ident" or tokens[idx].text != "fn":
            idx += 1
            continue
        fn_line = tokens[idx].line
        if idx + 1 >= total or tokens[idx + 1].kind != "ident":
            idx += 1
            continue
        name = tokens[idx + 1].text
        cursor = idx + 2
        if cursor < total and tokens[cursor].text == "<":
            close_gen = _find_matching(tokens, cursor, "<", ">")
            if close_gen is None:
                idx += 1
                continue
            cursor = close_gen + 1
        if cursor >= total or tokens[cursor].text != "(":
            idx += 1
            continue
        close_params = _find_matching(tokens, cursor, "(", ")")
        if close_params is None:
            idx += 1
            continue
        body_open = _rust_body_open(tokens, close_params + 1)
        if body_open is None:
            idx = close_params + 1
            continue
        body_close = _find_matching(tokens, body_open, "{", "}")
        if body_close is None:
            idx = body_open + 1
            continue
        signature = _compact_signature(source_text, name, tokens[cursor], tokens[close_params])
        norm_tokens = (
            "fn",
            *_normalize_rust_params(tokens, cursor, close_params),
            *_normalize_rust_body(tokens, body_open, body_close),
        )
        # Keep calls, macros and qualified names separate from the normalized clone tokens.
        operations = frozenset(
            tokens[i].text
            for i in range(body_open + 1, body_close)
            if tokens[i].kind == "ident"
            and tokens[i].text not in RUST_KEYWORDS
            and (tokens[i + 1].text in ("(", "!") or tokens[i - 1].text == "::")
        )
        shapes.append(shape_factory(path, name, signature, fn_line, tokens[body_close].line, norm_tokens, operations))
        idx = body_open + 1
    return shapes


# --------------------------------------------------------------------- SQL


def _scan_sql_quoted(text, pos, line, quote_char):
    """Scan a SQL `'...'`, `"..."` or `` `...` `` token with doubled-quote escaping."""
    length = len(text)
    cursor = pos + 1
    while cursor < length:
        ch = text[cursor]
        if ch == "\n":
            line += 1
        if ch == quote_char:
            if cursor + 1 < length and text[cursor + 1] == quote_char:
                cursor += 2
                continue
            return cursor + 1, line
        cursor += 1
    return length, line


def _tokenize_sql(text):
    tokens = []
    pos, line, length = 0, 1, len(text)
    while pos < length:
        pos, line = _skip_ws_and_line_comment(text, pos, line, "--")
        if pos >= length:
            break
        ch = text[pos]
        if text[pos : pos + 2] == "/*":
            end_idx = text.find("*/", pos + 2)
            if end_idx == -1:
                break
            line += _line_breaks(text, pos, end_idx + 2)
            pos = end_idx + 2
            continue
        if ch == "'":
            new_pos, new_line = _scan_sql_quoted(text, pos, line, "'")
            tokens.append(RawToken("lit", text[pos:new_pos], line, pos, new_pos))
            pos, line = new_pos, new_line
            continue
        if ch in ('"', "`"):
            new_pos, new_line = _scan_sql_quoted(text, pos, line, ch)
            inner = text[pos + 1 : new_pos - 1]
            tokens.append(RawToken("ident", inner, line, pos, new_pos))
            pos, line = new_pos, new_line
            continue
        if ch in (":", "@", "$") and pos + 1 < length and (text[pos + 1].isalnum() or text[pos + 1] == "_"):
            end = pos + 2
            while end < length and _is_ident_part(text[end]):
                end += 1
            tokens.append(RawToken("lit", text[pos:end], line, pos, end))
            pos = end
            continue
        if ch == "?":
            tokens.append(RawToken("lit", "?", line, pos, pos + 1))
            pos += 1
            continue
        tok, pos = _scan_common_token(text, pos, line, SQL_MULTI_OPS)
        tokens.append(tok)
    return tokens


def _normalize_sql_body(tokens, start_idx, end_idx):
    """Normalized tokens of a CTE's `( ... )` body: SQL keywords uppercased, `.col` -> `. ATTR`, other idents ->
    `ID`, literals and bind parameters -> `LIT`."""
    out = []
    prev_dot = False
    for idx in range(start_idx + 1, end_idx):
        tok = tokens[idx]
        if tok.kind == "lit":
            out.append(LITERAL_TOKEN)
            prev_dot = False
        elif tok.kind == "ident":
            upper = tok.text.upper()
            if upper in SQL_BOOLS:
                out.append(LITERAL_TOKEN)
            elif prev_dot:
                out.append(ATTRIBUTE_TOKEN)
            elif upper in SQL_KEYWORDS:
                out.append(upper)
            else:
                out.append(ID_TOKEN)
            prev_dot = False
        else:
            out.append(tok.text)
            prev_dot = tok.text == "."
    return tuple(out)


def _parse_cte_entry(tokens, cursor):
    """Parse `<name> [(cols)] AS [NOT MATERIALIZED | MATERIALIZED] ( ... )` starting at `cursor`.
    Returns `(name, first_line, open_idx, close_idx)` or None."""
    total = len(tokens)
    if cursor >= total or tokens[cursor].kind != "ident":
        return None
    name_tok = tokens[cursor]
    cursor += 1
    if cursor < total and tokens[cursor].text == "(":
        close_cols = _find_matching(tokens, cursor, "(", ")")
        if close_cols is None:
            return None
        cursor = close_cols + 1
    if cursor >= total or tokens[cursor].kind != "ident" or tokens[cursor].text.upper() != "AS":
        return None
    cursor += 1
    if cursor < total and tokens[cursor].kind == "ident" and tokens[cursor].text.upper() == "NOT":
        cursor += 1
    if cursor < total and tokens[cursor].kind == "ident" and tokens[cursor].text.upper() == "MATERIALIZED":
        cursor += 1
    if cursor >= total or tokens[cursor].text != "(":
        return None
    close_body = _find_matching(tokens, cursor, "(", ")")
    if close_body is None:
        return None
    return name_tok.text, name_tok.line, cursor, close_body


def sql_ctes(path, source_text, shape_factory):
    """Extract every `WITH [RECURSIVE] <cte> AS (...)` block from `source_text` as `shape_factory(...)` entries."""
    tokens = _tokenize_sql(source_text)
    shapes = []
    idx = 0
    total = len(tokens)
    while idx < total:
        if tokens[idx].kind != "ident" or tokens[idx].text.upper() != "WITH":
            idx += 1
            continue
        cursor = idx + 1
        if cursor < total and tokens[cursor].kind == "ident" and tokens[cursor].text.upper() == "RECURSIVE":
            cursor += 1
        parsed_any = False
        while cursor < total:
            entry = _parse_cte_entry(tokens, cursor)
            if entry is None:
                break
            parsed_any = True
            name, first_line, open_idx, close_idx = entry
            norm_tokens = _normalize_sql_body(tokens, open_idx, close_idx)
            shapes.append(shape_factory(path, name, f"CTE {name}", first_line, tokens[close_idx].line, norm_tokens))
            cursor = close_idx + 1
            if cursor < total and tokens[cursor].text == ",":
                cursor += 1
                continue
            break
        idx = cursor if parsed_any else idx + 1
    return shapes
