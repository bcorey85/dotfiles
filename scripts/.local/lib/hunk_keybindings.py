#!/usr/bin/env python3
"""Keep [keybindings] in ~/.config/hunk/config.toml the same as hunk/keybindings.toml in this repo.

Usage: hunk_keybindings.py [--shared FILE]. How it decides: .claude/rules/hunk.md.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import tempfile
import tomllib

TABLE = "keybindings"
SHARED_FILE = pathlib.Path(__file__).resolve().parents[3] / "hunk" / "keybindings.toml"
HEADER = re.compile(r"^\s*\[\s*keybindings\s*\]\s*(#.*)?$")
MARKED_BLOCK = "# >>> "
# theme-mode's marked block starts with a comment, not with a table header.
SECTION_END = re.compile(rf"^(\s*\[|{MARKED_BLOCK})")


class UnsafeEditError(Exception):
    """The file has a shape this script does not edit."""


def xdg_dir(variable: str, default: str) -> pathlib.Path:
    return pathlib.Path(os.environ.get(variable) or pathlib.Path.home() / default)


def read_keys(text: str) -> dict | None:
    """The [keybindings] table, or None when the text has none."""
    keys = tomllib.loads(text).get(TABLE)
    if keys is None:
        return None
    if not isinstance(keys, dict) or any(isinstance(value, dict) for value in keys.values()):
        raise UnsafeEditError("nested [keybindings]")
    return keys


def merge_keys(shared: dict, local: dict, last: dict) -> dict:
    """The shared keys, plus each change that only the local side made since the last run."""
    merged = dict(shared)
    for key in shared.keys() | local.keys() | last.keys():
        if shared.get(key) != last.get(key):
            continue
        if key in local:
            merged[key] = local[key]
        else:
            merged.pop(key, None)
    return merged


def with_keys(text: str, keys: dict) -> str:
    """The TOML text with its [keybindings] table replaced; comments and other tables stay."""
    rows = [f"{json.dumps(key)} = {json.dumps(keys[key], ensure_ascii=False)}" for key in sorted(keys)]
    lines = text.splitlines()
    header_at = next((index for index, line in enumerate(lines) if HEADER.match(line)), None)
    if header_at is None:
        blocks = (index for index, line in enumerate(lines) if line.startswith(MARKED_BLOCK))
        header_at = next(blocks, len(lines))
        lines.insert(header_at, f"[{TABLE}]")
    body_at = header_at + 1
    end = next((index for index in range(body_at, len(lines)) if SECTION_END.match(lines[index])), len(lines))
    body = lines[body_at:end]
    comments = [line for line in body if line.lstrip().startswith("#")]
    spacing = [""] if body and not body[-1].strip() else []
    updated = "\n".join([*lines[:body_at], *comments, *rows, *spacing, *lines[end:]]) + "\n"

    expected = {**tomllib.loads(text), TABLE: keys}
    if tomllib.loads(updated) != expected:
        raise UnsafeEditError("an edit would change more than [keybindings]")
    return updated


def write_atomic(path: pathlib.Path, text: str) -> None:
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
    descriptor, name = tempfile.mkstemp(prefix=".hunk-keys.", dir=target.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(name, mode)
        os.replace(name, target)
    except BaseException:
        pathlib.Path(name).unlink(missing_ok=True)
        raise


def sync(shared_file: pathlib.Path, config_file: pathlib.Path, last_file: pathlib.Path) -> list[str]:
    """Brings both tables in step. Returns the messages for the user."""
    shared_text = shared_file.read_text(encoding="utf-8")
    config_text = config_file.read_text(encoding="utf-8")
    shared = read_keys(shared_text) or {}
    local = read_keys(config_text)
    # No local table is a new or reset config, not a wish to remove every key.
    is_first_run = local is None or not last_file.exists()
    last = {} if is_first_run else json.loads(last_file.read_text(encoding="utf-8"))
    local = local or {}

    merged = merge_keys(shared, local, last)
    messages = [
        f"{key}: {json.dumps(value)} here gave way to the shared {json.dumps(merged.get(key))}"
        for key, value in sorted(local.items())
        if merged.get(key) != value and last.get(key) != value
    ]
    if merged != local:
        write_atomic(config_file, with_keys(config_text, merged))
    if merged != shared:
        write_atomic(shared_file, with_keys(shared_text, merged))
        messages.append(f"changed on this machine: commit and push {shared_file}")
    if is_first_run or merged != last:
        write_atomic(last_file, json.dumps(merged, indent=2, sort_keys=True) + "\n")
    return messages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shared", type=pathlib.Path, default=SHARED_FILE)
    arguments = parser.parse_args()
    config_file = xdg_dir("XDG_CONFIG_HOME", ".config") / "hunk" / "config.toml"
    last_file = xdg_dir("XDG_STATE_HOME", ".local/state") / "hunk-keybindings" / "last.json"
    if not config_file.exists():
        return 0
    try:
        messages = sync(arguments.shared, config_file, last_file)
    except (OSError, ValueError, UnsafeEditError) as error:
        print(f"hunk keys not synced: {error}", file=sys.stderr)
        return 1
    for message in messages:
        print(f"hunk keys: {message}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
