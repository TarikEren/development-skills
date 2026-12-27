"""The name check: what it finds, what it lets through, and which files it reads.

The names are assembled here, never written out, so that this file passes the
check it tests.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check_names.py"
COMPANY = "Bio" + "Eksen"
APP = "bio" + "-inventory"


class CheckNames(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "--quiet")

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def run_check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root)],
                              capture_output=True, text=True, encoding="utf-8")

    def assert_found(self, content: str) -> None:
        self.write("notes.md", f"first line\n{content}\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1, content)
        self.assertIn("notes.md:2", result.stdout)

    def test_finds_the_company_in_any_case_and_spelling(self) -> None:
        for name in (COMPANY, COMPANY.upper(), COMPANY.lower(), "Bio" + " Eksen",
                     "bio" + "-eksen", "bio" + "_eksen", "B\u0130O" + "EKSEN", "b\u0131o" + "eksen",
                     f"@{COMPANY.lower()}/sdk", f"{COMPANY.upper()}_TOKEN"):
            with self.subTest(name):
                self.assert_found(f"for {name} services")

    def test_finds_an_app_or_database_named_with_its_prefix(self) -> None:
        for name in (APP, "bio" + "_inventory_test", "api://" + APP, "BIO" + "_TOKEN"):
            with self.subTest(name):
                self.assert_found(f"e.g. `{name}`")

    def test_lets_other_words_through(self) -> None:
        self.write("notes.md", "biology, a biography, symbio-tic, antibio_x, eksen, inventory\n")
        self.assertEqual(self.run_check().returncode, 0)

    def test_finds_a_name_in_a_path(self) -> None:
        self.write(f".{COMPANY.lower()}/software-id", "sds\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("its path", result.stdout)

    def test_reads_new_files_and_not_ignored_ones(self) -> None:
        self.write(".gitignore", "ignored.md\n")
        self.write("ignored.md", COMPANY)
        self.assertEqual(self.run_check().returncode, 0)
        self.write("untracked.md", COMPANY)
        self.assertEqual(self.run_check().returncode, 1)

    def test_a_tracked_file_deleted_from_disk_is_no_failure(self) -> None:
        self.write("gone.md", "text")
        self.write("kept.md", "text")
        self.git("add", ".")
        (self.root / "gone.md").unlink()
        self.assertEqual(self.run_check().returncode, 0)

    def test_reports_not_run_where_there_is_nothing_to_read(self) -> None:
        self.assertEqual(self.run_check().returncode, 2)


if __name__ == "__main__":
    unittest.main()
