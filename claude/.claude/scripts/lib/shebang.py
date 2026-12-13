"""The interpreter a script's first line names."""

import pathlib

SHEBANG_PREFIX = "#!"
ENV_PROGRAM = "env"


def shebang_interpreter(first_line):
    """The program name a `#!` line runs, or None when the line is no shebang or names no program.

    `#!/bin/bash` gives bash. `#!/usr/bin/env -S python3 -u` gives python3: env's options and `NAME=value` words are
    skipped."""
    text = first_line.strip()
    if not text.startswith(SHEBANG_PREFIX):
        return None
    words = text[len(SHEBANG_PREFIX) :].split()
    if not words:
        return None
    program = pathlib.PurePosixPath(words[0]).name
    if program != ENV_PROGRAM:
        return program
    for word in words[1:]:
        if word.startswith("-") or "=" in word:
            continue
        return pathlib.PurePosixPath(word).name
    return None
