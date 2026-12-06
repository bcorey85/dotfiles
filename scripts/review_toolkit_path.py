"""Puts the live review loop's script folders of this tree on sys.path, so review_core and review_driver import the
facts those folders own."""
import pathlib
import sys

TOOLKIT_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "claude" / ".claude" / "scripts"
sys.path[:0] = [str(TOOLKIT_SCRIPTS / folder) for folder in ("lib", "review", "code")]
