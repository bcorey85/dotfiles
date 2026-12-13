"""Fails when a prompt block and its row in docs/rule-anchors.md drift apart: a block with no row, a row whose block
changed or went, or a row whose file is gone."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths

RULE_ANCHORS = os.environ.get("RULE_ANCHORS_SCRIPT") or str(toolkit_paths.TOOLS_DIR / "rule-anchors.sh")
DRIFT_HELP = (
    "Run `rule-anchors.sh list <file>` for each file named above and update its row in "
    "docs/rule-anchors.md: replace the hash, then fix the evidence and the reason."
)


def awk_reads_heading_intervals():
    """False on an awk whose regex has no {n,m} interval: the script's block finder then sees no heading."""
    probe = subprocess.run(["awk", 'BEGIN { exit !("## x" ~ /^#{1,6} /) }'], capture_output=True)
    return probe.returncode == 0


def write_stale_sidecar_fixture(root):
    """Writes a rules.md and a sidecar whose only row holds a hash no block has."""
    (root / "claude" / ".claude" / "rules.md").write_text("# Rule\n\nbody text\n")
    (root / "docs").mkdir()
    (root / "docs" / "rule-anchors.md").write_text(
        "| hash | file | section | reason |\n| 00000000 | rules.md | # Rule | stale row |\n"
    )


class SidecarRepo:
    """A git repo on `main` holding rules.md, its sidecar and a copy of the script, with one base commit."""

    def __init__(self, repo):
        self.repo = repo
        self.script = repo / "claude" / ".claude" / "scripts" / "tools" / "rule-anchors.sh"
        self.script.parent.mkdir(parents=True)
        shutil.copy(RULE_ANCHORS, self.script)
        self.rules = repo / "claude" / ".claude" / "rules.md"
        self.sidecar = repo / "docs" / "rule-anchors.md"
        self.sidecar.parent.mkdir()
        self.env = {key: value for key, value in os.environ.items() if key != "RULE_ANCHORS"}

        self.write_rules("first", "second")
        self.sidecar.write_text(
            "| hash | file | section | evidence | reason |\n| --- | --- | --- | --- | --- |\n"
            "| 00000000 | rules.md | # One | judgment | one |\n"
            "| 00000000 | rules.md | # Two | judgment | two |\n"
        )
        self.git("init", "-q", "-b", "main")
        self.run_script("rehash")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def git(self, *args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=self.repo,
            env=self.env,
            check=True,
            capture_output=True,
        )

    def run_script(self, command):
        return subprocess.run(
            ["bash", str(self.script), command], cwd=self.repo, env=self.env, capture_output=True, text=True
        )

    def write_rules(self, first, second):
        self.rules.write_text(f"# One\n\n{first}\n\n# Two\n\n{second}\n")

    def replace_reason(self, old, new):
        text = self.sidecar.read_text()
        self.sidecar.write_text(text.replace(f"| {old} |", f"| {new} |"))

    def merge_left_into_right(self, edit_left, edit_right):
        """Commits each edit on its own branch off main, then merges left into right; returns the merge result."""
        for branch, edit in (("left", edit_left), ("right", edit_right)):
            self.git("checkout", "-q", "main")
            self.git("checkout", "-qb", branch)
            edit()
            self.run_script("rehash")
            self.git("commit", "-qam", branch)
        return subprocess.run(["git", "merge", "left"], cwd=self.repo, env=self.env, capture_output=True, text=True)


@unittest.skipUnless(awk_reads_heading_intervals(), "this awk has no regex interval support")
class RuleAnchorsTest(unittest.TestCase):
    def test_every_prompt_block_has_a_current_row(self):
        result = subprocess.run(["bash", RULE_ANCHORS, "check"], capture_output=True, text=True)
        faults = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, f"{faults}\n{DRIFT_HELP}")
        self.assertEqual(faults, "", f"{faults}\n{DRIFT_HELP}")

    def test_check_reads_the_checkout_it_runs_in_not_the_one_the_script_lives_in(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = pathlib.Path(temp_dir)
            installed_script = temp_path / "elsewhere" / "claude" / ".claude" / "scripts" / "tools" / "rule-anchors.sh"
            installed_script.parent.mkdir(parents=True)
            shutil.copy(RULE_ANCHORS, installed_script)

            checkout = temp_path / "checkout"
            checkout_script = checkout / "claude" / ".claude" / "scripts" / "tools" / "rule-anchors.sh"
            checkout_script.parent.mkdir(parents=True)
            shutil.copy(RULE_ANCHORS, checkout_script)
            write_stale_sidecar_fixture(checkout)
            subprocess.run(["git", "init", "-q", str(checkout)], check=True)

            env = {key: value for key, value in os.environ.items() if key != "RULE_ANCHORS"}
            result = subprocess.run(
                ["bash", str(installed_script), "check"], cwd=checkout, env=env, capture_output=True, text=True
            )

        output = result.stdout + result.stderr
        self.assertIn("STALE  rules.md  00000000", output, output)
        self.assertEqual(result.returncode, 1, output)

    def check_from_unrelated_cwd(self, make_git_repo):
        """Runs `check` from a cwd with no dotfiles checkout; returns the combined output and exit code."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = pathlib.Path(temp_dir)
            installed = temp_path / "installed"
            installed_script = installed / "claude" / ".claude" / "scripts" / "tools" / "rule-anchors.sh"
            installed_script.parent.mkdir(parents=True)
            shutil.copy(RULE_ANCHORS, installed_script)
            write_stale_sidecar_fixture(installed)

            unrelated = temp_path / "unrelated"
            unrelated.mkdir()
            if make_git_repo:
                subprocess.run(["git", "init", "-q", str(unrelated)], check=True)

            env = {key: value for key, value in os.environ.items() if key != "RULE_ANCHORS"}
            result = subprocess.run(
                ["bash", str(installed_script), "check"], cwd=unrelated, env=env, capture_output=True, text=True
            )
        return result.stdout + result.stderr, result.returncode

    def test_check_falls_back_to_the_script_checkout_in_a_git_repo_without_the_script(self):
        output, returncode = self.check_from_unrelated_cwd(make_git_repo=True)
        self.assertIn("STALE  rules.md  00000000", output, output)
        self.assertEqual(returncode, 1, output)

    def test_check_falls_back_to_the_script_checkout_outside_any_git_repo(self):
        output, returncode = self.check_from_unrelated_cwd(make_git_repo=False)
        self.assertIn("STALE  rules.md  00000000", output, output)
        self.assertEqual(returncode, 1, output)

    def test_rehash_resolves_a_merge_that_conflicts_only_on_adjacent_row_hashes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = SidecarRepo(pathlib.Path(temp_dir))
            merged = fixture.merge_left_into_right(
                lambda: fixture.write_rules("first changed", "second"),
                lambda: fixture.write_rules("first", "second changed"),
            )
            self.assertNotEqual(merged.returncode, 0, "the fixture must conflict on the sidecar")

            result = fixture.run_script("rehash")
            check = fixture.run_script("check")

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("<<<<<<<", fixture.sidecar.read_text())
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_rehash_refuses_a_merge_that_conflicts_beyond_the_row_hashes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = SidecarRepo(pathlib.Path(temp_dir))
            merged = fixture.merge_left_into_right(
                lambda: fixture.replace_reason("one", "left reason"),
                lambda: fixture.replace_reason("one", "right reason"),
            )
            self.assertNotEqual(merged.returncode, 0, "the fixture must conflict on the sidecar")
            merged_bytes = fixture.sidecar.read_bytes()

            result = fixture.run_script("rehash")

            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("rows conflict beyond their hashes", result.stdout)
            self.assertEqual(fixture.sidecar.read_bytes(), merged_bytes)

    def test_rehash_keeps_a_hand_resolved_sidecar_that_is_not_yet_added(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = SidecarRepo(pathlib.Path(temp_dir))
            fixture.merge_left_into_right(
                lambda: fixture.replace_reason("one", "left reason"),
                lambda: fixture.replace_reason("one", "right reason"),
            )
            fixture.run_script("rehash")
            fixture.git("checkout", "--ours", "docs/rule-anchors.md")
            fixture.replace_reason("right reason", "hand resolved")

            result = fixture.run_script("rehash")

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("| hand resolved |", fixture.sidecar.read_text())

    def test_rehash_keeps_the_row_edits_of_both_branches(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = SidecarRepo(pathlib.Path(temp_dir))

            def write_three_blocks(second, third):
                fixture.rules.write_text(f"# One\n\nfirst\n\n# Two\n\n{second}\n\n# Three\n\n{third}\n")

            def edit_left():
                write_three_blocks("second changed", "third")
                fixture.replace_reason("one", "left reason")

            def edit_right():
                write_three_blocks("second", "third changed")
                fixture.replace_reason("three", "right reason")

            write_three_blocks("second", "third")
            with fixture.sidecar.open("a") as sidecar:
                sidecar.write("| 00000000 | rules.md | # Three | judgment | three |\n")
            fixture.run_script("rehash")
            fixture.git("commit", "-qam", "third block")
            merged = fixture.merge_left_into_right(edit_left, edit_right)
            self.assertNotEqual(merged.returncode, 0, "the fixture must conflict on the sidecar")

            result = fixture.run_script("rehash")

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("| left reason |", fixture.sidecar.read_text())
            self.assertIn("| right reason |", fixture.sidecar.read_text())

    def test_rehash_fails_on_a_row_whose_section_has_no_block(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = SidecarRepo(pathlib.Path(temp_dir))
            fixture.rules.write_text("# One\n\nfirst\n")

            result = fixture.run_script("rehash")

            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("rules.md", result.stdout)
            self.assertIn("# Two", result.stdout)


if __name__ == "__main__":
    unittest.main()
