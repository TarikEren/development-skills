"""ci/other/sds-checks.sh: the kit's checks on a provider with no CI file of its own."""
import os
import shutil
import subprocess
from pathlib import Path

from tests.repository import RepositoryTest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "project-kit" / "ci" / "other" / "sds-checks.sh"
PINNED = "v0.0.0"
GOOD = "chore: x\n\nChange-Id: unit-x-20261008T100000Z-aaaa\n"


class ChecksTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.kit = self.root / ".sds-kit"
        for part in ("project-kit/tools", "plugins"):
            shutil.copytree(REPO / part, self.kit / part,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for command in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "kit"),
                        ("tag", PINNED)):
            subprocess.run(["git", *command], cwd=self.kit, check=True, capture_output=True)
        text = SCRIPT.read_text(encoding="utf-8")
        self.write({"sds-checks.sh": text.replace(
            next(line for line in text.splitlines() if line.startswith("KIT_REF=")),
            f"KIT_REF={PINNED}")})
        self.base = self.commit(GOOD, {".sds/software-id": "unit-x\n", ".gitignore": ".sds-kit\n"})
        self.git("branch", "-f", "trunk")

    def checks(self, *args: str) -> tuple[int, str]:
        done = subprocess.run(["sh", "sds-checks.sh", *args], cwd=self.root, text=True,
                              capture_output=True, env={**os.environ, "SDS_MAIN": "trunk"})
        return done.returncode, done.stdout + done.stderr

    def test_a_range_that_holds_to_the_rules_passes_every_check(self):
        self.commit(GOOD.replace("aaaa", "bbbb"), {"README.md": "x"})
        status, out = self.checks("range", self.base, "HEAD")
        self.assertEqual(status, 0, out)
        self.assertIn("pass the test check", out)
        self.assertIn("problems in the tests of", out)
        self.assertIn("pass the risk level check", out)

    def test_each_check_fails_the_run(self):
        for message, files in (
                ("chore: x\n", {"a.txt": "x"}),
                (GOOD.replace("chore", "feat").replace("aaaa", "cccc"), {"a.py": "x"}),
                (GOOD.replace("aaaa", "dddd"), {"tests/test_a.py": "def test_a():\n    f()\n"}),
                (GOOD.replace("aaaa", "eeee") + "Risk-Level: small\n",
                 {"db/migrations/001.sql": "x"})):
            with self.subTest(message):
                self.git("reset", "-q", "--hard", self.base)
                self.commit(message, files)
                status, out = self.checks("range", self.base, "HEAD")
                self.assertNotEqual(status, 0, out)

    def test_a_tag_checks_its_release_note(self):
        for tag, said in (("v9.9.9", "9.9.9"), ("viewer/v9.9.9", "viewer")):
            status, out = self.checks("tag", tag)
            self.assertNotEqual(status, 0, out)
            self.assertIn(said, out)

    def test_a_kit_at_another_release_is_not_used(self):
        subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "newer"], cwd=self.kit,
                       check=True)
        status, out = self.checks("range", self.base, "HEAD")
        self.assertEqual(status, 2, out)
        self.assertIn(PINNED, out)

    def test_anything_else_says_how_it_is_run(self):
        for args in ((), ("range", self.base), ("tag",), ("deploy", "x")):
            status, out = self.checks(*args)
            self.assertEqual(status, 2, out)
            self.assertIn("sds-checks.sh range", out)
