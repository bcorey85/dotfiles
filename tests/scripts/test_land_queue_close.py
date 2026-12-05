import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB_DIR = pathlib.Path(os.environ.get("LAND_QUEUE_CLOSE_LIB_DIR", str(REPO_ROOT / "claude/.claude/scripts/lib")))


def load_module():
    if str(LIB_DIR) not in sys.path:
        sys.path.insert(0, str(LIB_DIR))
    spec = importlib.util.spec_from_file_location("land_queue_close", LIB_DIR / "land_queue_close.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


land_queue_close = load_module()


def run_git(repo, *args):
    finished = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if finished.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {finished.stderr}")
    return finished.stdout.strip()


def write_queue_item(evals_dir, slug, status):
    item_path = evals_dir / "queue" / f"{slug}.md"
    item_path.parent.mkdir(parents=True, exist_ok=True)
    item_path.write_text(
        f'---\ntype: "QueueItem"\ntitle: "{slug}"\nstatus: "{status}"\n---\n\n## Context\nx\n',
        encoding="utf-8",
    )


def write_stub_build_queue(evals_dir, log_path, exit_code=0):
    script = evals_dir / "bin" / "build_queue.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        "import json, pathlib, sys\n"
        f"log = pathlib.Path({str(log_path)!r})\n"
        "with log.open('a', encoding='utf-8') as handle:\n"
        "    handle.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )


class LandQueueCloseTest(unittest.TestCase):
    def make_lane_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        repo = root / "dotfiles"
        repo.mkdir()
        run_git(repo, "init", "-b", "master")
        run_git(repo, "config", "user.name", "Test")
        run_git(repo, "config", "user.email", "test@example.com")
        (repo / "README.md").write_text("base\n", encoding="utf-8")
        run_git(repo, "add", "README.md")
        run_git(repo, "commit", "-m", "base")
        base_sha = run_git(repo, "rev-parse", "HEAD")

        note_path = repo / "docs" / "changes" / "notes" / "2026-12-04-sample-batch.md"
        note_path.parent.mkdir(parents=True, exist_ok=True)
        note_path.write_text(
            '---\ntype: "Change"\nqueue: ["open-one", "already-done"]\n---\n\n## Change\nx\n',
            encoding="utf-8",
        )
        run_git(repo, "add", str(note_path.relative_to(repo)))
        run_git(repo, "commit", "-m", "add change note")
        landed_sha = run_git(repo, "rev-parse", "HEAD")

        git_dir = pathlib.Path(run_git(repo, "rev-parse", "--path-format=absolute", "--git-dir"))
        ticket_dir = git_dir / "claude-plans" / "sample-batch"
        ticket_dir.mkdir(parents=True, exist_ok=True)
        (ticket_dir / "00-ticket.md").write_text(
            "# Sample\n\nSource: ~/agent-evals/queue/from-ticket.md\nSource: ~/agent-evals/queue/open-one.md\n",
            encoding="utf-8",
        )
        return root, repo, base_sha, landed_sha

    def test_closes_open_items_from_change_note_list_and_lane_ticket_skipping_closed(self):
        root, repo, base_sha, landed_sha = self.make_lane_repo()
        evals_dir = root / "agent-evals"
        log_path = root / "calls.jsonl"
        write_queue_item(evals_dir, "open-one", "running")
        write_queue_item(evals_dir, "already-done", "done")
        write_queue_item(evals_dir, "from-ticket", "queued")
        write_stub_build_queue(evals_dir, log_path, exit_code=0)

        closed, failed = land_queue_close.close_landed_queue_items(
            str(repo), base_sha, landed_sha, "master", prefix="merge_gate: ", agent_evals=evals_dir
        )

        self.assertEqual(closed, ["open-one", "from-ticket"])
        self.assertEqual(failed, [])
        calls = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][:4], ["set", "open-one", "--status", "done"])
        self.assertIn(landed_sha[:9], calls[0][-1])
        self.assertIn("2026-12-04-sample-batch", calls[0][-1])
        self.assertEqual(calls[1][:4], ["set", "from-ticket", "--status", "done"])

    def test_build_queue_failure_does_not_raise_and_reports_failed_slug(self):
        root, repo, base_sha, landed_sha = self.make_lane_repo()
        evals_dir = root / "agent-evals"
        log_path = root / "calls.jsonl"
        write_queue_item(evals_dir, "open-one", "running")
        write_stub_build_queue(evals_dir, log_path, exit_code=1)

        closed, failed = land_queue_close.close_landed_queue_items(
            str(repo), base_sha, landed_sha, "master", prefix="land_lane: ", agent_evals=evals_dir
        )

        self.assertEqual(closed, [])
        self.assertEqual(failed, ["open-one"])


if __name__ == "__main__":
    unittest.main()
