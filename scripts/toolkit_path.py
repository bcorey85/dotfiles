"""Puts the toolkit's script folders of this tree on sys.path, so top-level harness-agnostic cores import the
deterministic helpers those folders own."""
import pathlib
import sys

TOOLKIT_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "claude" / ".claude" / "scripts"
sys.path[:0] = [str(TOOLKIT_SCRIPTS / folder) for folder in ("lib", "review", "code")]
