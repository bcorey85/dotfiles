"""Test helper: a suites-on-GitHub setting file in a temp folder, as a Source the toolkit reads in place of
/etc/claude-toolkit/suites-on-github."""

import os
import pathlib
import sys
import tempfile

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import suites_on_github


def setting_source(test, text="on\n"):
    """A Source whose file holds `text`, owned by this uid, with its temp folder as the top. The file and the folder
    go when `test` ends."""
    scratch = tempfile.TemporaryDirectory()
    test.addCleanup(scratch.cleanup)
    top = pathlib.Path(scratch.name)
    top.chmod(0o755)
    path = top / "suites-on-github"
    path.write_text(text)
    path.chmod(0o644)
    return suites_on_github.Source(str(path), os.getuid(), str(top))
