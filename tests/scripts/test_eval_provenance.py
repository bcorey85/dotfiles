"""Refuse eval provenance (findings/proposals paths, round IDs, arm counts) in tracked claude/.claude/ files."""

import pathlib
import re
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

PROVENANCE_PATTERNS = (
    (
        "agent-evals findings/proposals/method path",
        re.compile(r"agent-evals/(?:findings|proposals|FINDINGS\.md|METHOD\.md|ledger|[\w-]+-sealed)\b"),
    ),
    ("findings/ or proposals/ dated file path", re.compile(r"\b(?:findings|proposals)/20\d\d-\d\d-\d\d-")),
    (
        "eval round ID citation",
        re.compile(r"\b(?:SEAM-AB|LOOPRESP|CODEPHASE\d+|SUBSTR-\d+|SM-\d+|PREC-\d+|CODEREMOVE-\d+|REVIEWCORE\d+)\b"),
    ),
    ("eval arm count", re.compile(r"\b\d+/arm\b")),
)


def scan_tracked_toolkit_files(repo_root=REPO_ROOT):
    listed = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "claude/.claude/"],
        capture_output=True,
        text=True,
        check=True,
    )
    hits = []
    for rel in listed.stdout.splitlines():
        path = repo_root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, pattern in PROVENANCE_PATTERNS:
                if pattern.search(line):
                    hits.append(f"{rel}:{lineno}: {label}: {line.strip()[:100]}")
    return hits


class EvalProvenanceTest(unittest.TestCase):
    def test_tracked_toolkit_files_contain_no_eval_provenance(self):
        hits = scan_tracked_toolkit_files()
        self.assertEqual(hits, [], "Eval provenance found in tracked toolkit files:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
