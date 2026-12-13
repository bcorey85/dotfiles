"""Structural checks on toolkit markdown links and shared-file consumer lists."""

import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from toolkit_paths import CLAUDE_DIR, OPENCODE_AGENTS_DIR


def markdown_files(*folders):
    return sorted(file for folder in folders for file in folder.rglob("*.md"))


def consumers_line(shared_file):
    for line in shared_file.read_text().splitlines():
        if line.startswith("Consumers:"):
            return line
    raise AssertionError(f"no Consumers: line in {shared_file}")


def consumer_token(relative_path):
    """How a consumers line names the file at `relative_path` (relative to the claude dir)."""
    parts = relative_path.split("/")
    if parts[0] == "agents":
        return parts[1].removesuffix(".md")
    if parts[0] == "skills" and "scripts" not in parts:
        return f"/{parts[1]}"
    return relative_path


def citing_tokens(cited_name, own_file):
    """The consumer token of every toolkit file under the claude dir, and every opencode agent port,
    that names `cited_name`."""
    tokens = set()
    for folder in ("agents", "skills", "scripts"):
        for file in sorted((CLAUDE_DIR / folder).rglob("*")):
            if not file.is_file() or file == own_file or "__pycache__" in file.parts:
                continue
            if cited_name not in file.read_text(errors="ignore"):
                continue
            tokens.add(consumer_token(file.relative_to(CLAUDE_DIR).as_posix()))
    for port in sorted(OPENCODE_AGENTS_DIR.glob("*.md")):
        if cited_name in port.read_text(errors="ignore"):
            tokens.add(port.stem)
    return tokens


class ToolkitProseFactsTest(unittest.TestCase):
    def test_every_claude_skill_and_agent_pointer_names_a_file_that_exists(self):
        pointer = re.compile(r"~/\.claude/((?:skills|agents)/[A-Za-z0-9_./-]+\.md)")
        all_files = markdown_files(CLAUDE_DIR, OPENCODE_AGENTS_DIR)
        plugin_dir = CLAUDE_DIR / "plugins"
        files = [file for file in all_files if not file.is_relative_to(plugin_dir)]
        self.assertTrue(files)
        for file in files:
            for target in pointer.findall(file.read_text()):
                self.assertTrue((CLAUDE_DIR / target).is_file(), f"{file} points at missing {target}")

    def test_every_bare_shared_pointer_in_a_script_names_a_file_that_exists(self):
        pointer = re.compile(r"_shared/[A-Za-z0-9_-]+\.md")
        skills_dir = CLAUDE_DIR / "skills"
        script_folders = [CLAUDE_DIR / "scripts", *sorted(skills_dir.glob("*/scripts"))]
        script_files = sorted(
            file for folder in script_folders for file in folder.rglob("*") if file.is_file() and not file.is_symlink()
        )
        self.assertTrue(script_files)
        for file in script_files:
            try:
                text = file.read_text()
            except UnicodeDecodeError:
                continue
            for target in pointer.findall(text):
                self.assertTrue((skills_dir / target).is_file(), f"{file} points at missing {target}")

    def test_the_shared_consumer_lists_name_the_files_that_cite_them(self):
        shared = CLAUDE_DIR / "skills" / "_shared"
        for name in ("escape-ratchet", "code-vocabulary"):
            shared_file = shared / f"{name}.md"
            listed = set(re.findall(r"`([^`]+)`", consumers_line(shared_file)))
            self.assertEqual(listed, citing_tokens(name, shared_file), name)


if __name__ == "__main__":
    unittest.main()
