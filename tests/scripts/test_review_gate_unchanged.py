import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import isolated_state
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import review_credit
import reviewed_tree

CHECK_SCRIPT = pathlib.Path(
    os.environ.get("REVIEW_GATE_UNCHANGED_SCRIPT")
    or pathlib.Path(__file__).resolve().parents[1] / "review_gate_unchanged.py"
)


class ReviewGateUnchangedTest(unittest.TestCase):
    def setUp(self):
        isolated_state.isolate_state_root(self)
        self.gate_folder = reviewed_tree.review_gate_dir()
        self.credit_file = self.gate_folder / review_credit.CREDIT_FILE_NAME
        self.env = {**os.environ, "REVIEW_GATE_CHECK_DIR": str(self.gate_folder)}
        run_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(run_tmp.cleanup)
        self.run_tmp = run_tmp.name

    def add_credit_key(self, key):
        self.gate_folder.mkdir(parents=True, exist_ok=True)
        store = json.loads(self.credit_file.read_text()) if self.credit_file.is_file() else {}
        store[key] = []
        self.credit_file.write_text(json.dumps(store))

    def snapshot_after_first_record(self):
        self.add_credit_key("/srv/first/repo")
        return self.check("snapshot").stdout

    def test_an_untouched_folder_passes(self):
        taken = self.snapshot_after_first_record()
        self.assertEqual(self.compare(taken).returncode, 0)

    def test_new_keys_outside_the_run_folder_pass(self):
        taken = self.snapshot_after_first_record()
        self.add_credit_key("/srv/other/repo")
        self.add_credit_key("/srv/third/repo")
        self.assertEqual(self.compare(taken).returncode, 0)

    def test_a_changed_or_removed_file_passes(self):
        taken = self.snapshot_after_first_record()
        self.credit_file.write_text("{}\n")
        self.assertEqual(self.compare(taken).returncode, 0)
        self.credit_file.unlink()
        self.assertEqual(self.compare(taken).returncode, 0)

    def test_a_new_key_under_the_run_folder_fails_and_names_file_and_key(self):
        taken = self.snapshot_after_first_record()
        leaked_repo = str(pathlib.Path(self.run_tmp) / "test-repo")
        self.add_credit_key(leaked_repo)
        done = self.compare(taken)
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"{review_credit.CREDIT_FILE_NAME}: {leaked_repo}", done.stderr)

    def test_a_key_under_the_real_path_of_a_symlinked_run_folder_fails(self):
        real_folder = pathlib.Path(self.run_tmp) / "real"
        real_folder.mkdir()
        link = pathlib.Path(self.run_tmp) / "link"
        link.symlink_to(real_folder)
        taken = self.check("snapshot").stdout
        self.add_credit_key(str(real_folder.resolve() / "repo"))
        done = self.check("compare", str(link), stdin=taken)
        self.assertEqual(done.returncode, 1)

    def test_a_new_temp_key_outside_the_given_run_folder_passes(self):
        taken = self.check("snapshot")
        other_run_repo = str(pathlib.Path(tempfile.gettempdir()) / "other-run" / "repo")
        self.add_credit_key(other_run_repo)
        done = self.compare(taken.stdout)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stderr, "")

    def test_a_key_under_a_folder_that_only_shares_the_run_folder_prefix_passes(self):
        taken = self.check("snapshot")
        sibling_repo = self.run_tmp + "d/repo"
        self.add_credit_key(sibling_repo)
        done = self.compare(taken.stdout)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stderr, "")

    def compare(self, snapshot):
        return self.check("compare", self.run_tmp, stdin=snapshot)

    def check(self, *arguments, stdin=""):
        return subprocess.run(
            [sys.executable, "-I", str(CHECK_SCRIPT), *arguments],
            input=stdin,
            env=self.env,
            text=True,
            capture_output=True,
        )


if __name__ == "__main__":
    unittest.main()
