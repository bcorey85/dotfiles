"""Runs herdr-sessionizer and herdr-project-open against stub fzf, herdr-api and herdr-dev commands."""

import os
import pathlib
import subprocess
import tempfile
import unittest

from stubs import write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"

HERDR_API_BODY = """printf '%s\\n' "$*" >> "$CALLS"
case "$1 $2" in
    "workspace list") printf '%s\\n' "${WORKSPACES:-{\\"result\\":{\\"workspaces\\":[]\\}\\}}" ;;
    "workspace create") echo '{"result":{"workspace":{"workspace_id":"w9"}}}' ;;
    *) echo '{}' ;;
esac"""


class HerdrSessionizerTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = pathlib.Path(os.path.realpath(scratch.name))
        self.dev = self.home / "dev"
        self.local_bin = self.home / ".local" / "bin"
        self.local_bin.mkdir(parents=True)
        self.calls = self.home / "calls"
        self.offered = self.home / "offered"
        (self.dev / "plain").mkdir(parents=True)
        self.shop_main = self.add_layout("shop")
        write_stub(self.local_bin / "herdr-api", HERDR_API_BODY)
        write_stub(self.local_bin / "herdr-dev", 'printf "herdr-dev %s\\n" "$*" >> "$CALLS"')
        write_stub(self.local_bin / "fzf", 'tee "$OFFERED" | grep -Fx -- "$PICK"')
        (self.local_bin / "herdr-project-open").symlink_to(BIN_DIR / "herdr-project-open")

    def add_layout(self, name):
        """A bare layout in ~/dev with one worktree, `main`."""
        layout = self.dev / name
        self.git("init", "-q", "--bare", "-b", "main", layout / ".bare")
        (layout / ".git").write_text("gitdir: ./.bare\n")
        self.git("-C", layout, "worktree", "add", "-q", "--orphan", "-b", "main", layout / "main")
        return layout / "main"

    def git(self, *args):
        subprocess.run(["git", *map(str, args)], check=True, capture_output=True)

    def pick(self, folder, workspaces=None):
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env.update(HOME=str(self.home), CALLS=str(self.calls), OFFERED=str(self.offered), PICK=str(folder))
        if workspaces:
            env["WORKSPACES"] = workspaces
        finished = subprocess.run(["bash", str(BIN_DIR / "herdr-sessionizer")], env=env, capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return self.calls.read_text().splitlines()

    def test_a_bare_layout_is_offered_as_its_worktrees_and_a_plain_folder_as_itself(self):
        self.git("-C", self.dev / "shop", "worktree", "add", "-q", "--orphan", "-b", "fix", self.dev / "shop" / "fix")
        elsewhere = self.home / "elsewhere"
        self.git("-C", self.dev / "shop", "worktree", "add", "-q", "--orphan", "-b", "away", elsewhere)

        self.pick(self.dev / "plain")

        self.assertEqual(
            self.offered.read_text().splitlines(),
            sorted(
                str(self.home / name) for name in ("dev/plain", "dev/shop/fix", "dev/shop/main", "dotfiles", "vault")
            ),
        )

    def test_a_layout_with_no_worktree_is_offered_as_itself(self):
        self.git("init", "-q", "--bare", self.dev / "empty" / ".bare")
        (self.dev / "empty" / ".git").write_text("gitdir: ./.bare\n")

        self.pick(self.dev / "plain")

        self.assertIn(str(self.dev / "empty"), self.offered.read_text().splitlines())

    def test_picking_a_worktree_opens_it_under_a_label_with_the_repo_name(self):
        calls = self.pick(self.shop_main)

        self.assertIn(f"workspace create --cwd {self.shop_main} --label shop-main --focus", calls)
        self.assertIn(f"herdr-dev {self.shop_main} w9", calls)

    def test_picking_the_same_folder_name_in_another_repo_does_not_reuse_its_workspace(self):
        other_main = self.add_layout("bank")
        open_workspace = '{"result":{"workspaces":[{"label":"shop-main","workspace_id":"w1"}]}}'

        calls = self.pick(other_main, workspaces=open_workspace)

        self.assertNotIn("workspace focus w1", calls)
        self.assertIn(f"workspace create --cwd {other_main} --label bank-main --focus", calls)

    def test_picking_an_open_worktree_focuses_its_workspace(self):
        open_workspace = '{"result":{"workspaces":[{"label":"shop-main","workspace_id":"w1"}]}}'

        calls = self.pick(self.shop_main, workspaces=open_workspace)

        self.assertEqual(calls[-1], "workspace focus w1")

    def test_picking_a_plain_folder_keeps_the_folder_name_as_label(self):
        calls = self.pick(self.dev / "plain")

        self.assertIn(f"workspace create --cwd {self.dev / 'plain'} --label plain --focus", calls)


if __name__ == "__main__":
    unittest.main()
