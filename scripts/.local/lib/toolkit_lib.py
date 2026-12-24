"""Where the agent-toolkit Python lib is, for the scripts that import from it."""

import pathlib

# The stowed link resolves into the dotfiles checkout, which holds the agent-toolkit submodule.
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]


def toolkit_lib_dir():
    candidates = (
        _REPO_ROOT / "agent-toolkit" / "claude" / ".claude" / "scripts" / "lib",
        pathlib.Path.home() / ".claude" / "scripts" / "lib",
    )
    return next((candidate for candidate in candidates if candidate.is_dir()), candidates[0])
