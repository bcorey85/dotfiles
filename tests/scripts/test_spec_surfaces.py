"""End-to-end CLI tests for code/spec_surfaces.py on a small Django-shaped repo."""

import os
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("SPEC_SURFACES_SCRIPT") or toolkit_paths.CODE_DIR / "spec_surfaces.py")

SOURCE = {
    "app/models.py": """
        class Item(Model):
            def disassemble(self, user):
                self.status = 'gone'
                self.save()

        class Order(Model):
            def clean_line_item(self, line):
                line.pk = None
                line.order = self

        class BarcodeMixin:
            def format_matched_response(self, user):
                serializer = serializer_class(self)
                return serializer.data
    """,
    "app/serializers.py": """
        class DisassembleItemSerializer(Serializer):
            def save(self):
                item = self.context['item']
                item.disassemble(self.context['user'])
    """,
    "app/api.py": """
        class InstanceInfoView(APIView):
            def get(self, request):
                model_type = request.query_params.get('model_type')
                return model_type

        class NotesImageList(ListCreateAPI):
            def get_queryset(self):
                return self.queryset.filter(note__model_type=self.kwargs['type'])

            def perform_create(self, serializer):
                serializer.save()
    """,
}

RESEARCH = """
# Research

- `DisassembleItemSerializer` :2 calls `disassemble`.
"""

SPEC = """
# Spec

### What We're NOT Doing

{exclusions}

## Phase 1: Lock

### Changes Required:

**File**: `app/models.py` — `format_matched_response` (`:12`) raises when hidden.
**File**: `app/api.py` — `NotesImageList` filter (`:7`) hides rows of hidden orders.
"""


def run(verb, task_dir, *flags):
    return subprocess.run([sys.executable, str(SCRIPT), verb, str(task_dir), *flags], capture_output=True, text=True,
                          check=False)


class SpecSurfacesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        for name, text in SOURCE.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text).lstrip())
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "."], check=True)
        self.task = root / "docs" / "plans" / "demo"
        self.task.mkdir(parents=True)
        (self.task / "02-research.md").write_text(RESEARCH)

    def write_spec(self, exclusions=""):
        (self.task / "spec.md").write_text(SPEC.format(exclusions=exclusions))

    def test_research_refuses_a_dropped_serializer_until_it_is_excluded(self):
        self.write_spec()
        dropped = run("research", self.task)
        self.assertEqual(dropped.returncode, 1, dropped.stderr)
        self.assertIn("DisassembleItemSerializer", dropped.stdout)

        self.write_spec("- `DisassembleItemSerializer`: disassembly leaves stock where it is")
        self.assertEqual(run("research", self.task).returncode, 0)

    def test_census_lists_the_generic_endpoint_and_the_lifecycle_and_copy_paths(self):
        self.write_spec()
        census = run("census", self.task, "--access", "--lock", "Item")
        self.assertEqual(census.returncode, 1, census.stderr)
        for name in ("InstanceInfoView", "disassemble", "clean_line_item"):
            self.assertIn(f"`{name}`", census.stdout)
        self.assertNotIn("NotesImageList", census.stdout)

    def test_census_reads_the_checkout_that_owns_the_task(self):
        root = pathlib.Path(self.tmp.name)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.com",
                "commit",
                "--no-gpg-sign",
                "-qm",
                "Initial source",
            ],
            cwd=root,
            check=True,
        )
        with tempfile.TemporaryDirectory() as parent:
            linked = pathlib.Path(parent) / "linked"
            subprocess.run(["git", "worktree", "add", "-q", "--detach", str(linked)], cwd=root, check=True)
            endpoint = linked / "app" / "linked.py"
            endpoint.write_text(
                "class LinkedInfoView(APIView):\n"
                "    def get(self, request):\n"
                "        return request.query_params.get('model_type')\n"
            )
            subprocess.run(["git", "add", "app/linked.py"], cwd=linked, check=True)
            git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=linked, text=True)
            task = pathlib.Path(git_dir.strip()) / "claude-plans" / "claude-plans" / "subtask"
            task.mkdir(parents=True)
            (task / "spec.md").write_text(SPEC.format(exclusions=""))

            census = run("census", task, "--access")
            self.assertIn("`LinkedInfoView`", census.stdout, census.stderr)

    def test_parity_flags_a_read_only_change_and_a_serializer_without_context(self):
        self.write_spec()
        parity = run("parity", self.task)
        self.assertEqual(parity.returncode, 1, parity.stderr)
        self.assertIn("perform_create", parity.stdout)
        self.assertIn("`BarcodeMixin.format_matched_response`", parity.stdout)


if __name__ == "__main__":
    unittest.main()
