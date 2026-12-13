"""Stand-ins for the commands a script under test calls, and helpers that lay out and run a copy of the script."""

import pathlib
import shutil
import subprocess

SCRIPT_LIB_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "lib"
SOURCED_LIBS = (
    "toolkit-tools.bash",
    "main-checkout.bash",
    "branch-claim.bash",
    "base-gap.bash",
    "capture-apart.bash",
    "mise-shims.bash",
)


def copy_sourced_libs(root):
    """Copy the libraries a script sources to <root>/lib, where a copy of the script in <root>/bin finds them."""
    copy_script_lib_modules(root, *SOURCED_LIBS)


def copy_script_lib_modules(root, *module_names):
    """Copy the named scripts/.local/lib modules (for example "lane_list.py") to <root>/lib."""
    lib_dir = pathlib.Path(root) / "lib"
    lib_dir.mkdir(exist_ok=True)
    for module_name in module_names:
        shutil.copy(SCRIPT_LIB_DIR / module_name, lib_dir / module_name)


def add_submodule(run_git, tree, source_folder):
    """Commit a submodule `subm` into `tree`. `run_git(folder, *args)` runs git and raises on failure; the source
    repository is created in `source_folder`."""
    run_git(source_folder.parent, "init", "-q", "-b", "main", str(source_folder))
    (source_folder / "s.txt").write_text("x\n")
    run_git(source_folder, "add", "s.txt")
    run_git(source_folder, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "s")
    run_git(tree, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source_folder), "subm")
    run_git(tree, "commit", "-q", "-m", "add submodule")


def write_stub(path, body):
    path.write_text("#!/bin/bash\n" + body + "\n")
    path.chmod(0o755)


def run_through_stow_symlink(script, scratch, *args):
    """Run a copy of `script` through a symlink in a bin folder whose parent has no lib.

    The real script and the library sit in a separate checkout, as stow links them.
    """
    scratch = pathlib.Path(scratch)
    real_bin = scratch / "checkout" / "scripts" / ".local" / "bin"
    real_bin.mkdir(parents=True)
    real_script = real_bin / script.name
    shutil.copy(script, real_script)
    copy_sourced_libs(real_bin.parent)
    linked_bin = scratch / "linked" / "bin"
    linked_bin.mkdir(parents=True)
    (linked_bin / script.name).symlink_to(real_script)
    return subprocess.run([str(linked_bin / script.name), *args], capture_output=True, text=True, timeout=30)
