"""Minting a change identifier, through the kit's wrapper of the skill's script."""
import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from change_id import (CHANGE_ID, LOCKFILES, ROOT_BUILD_DIRS, ROOT_BUILD_FILES, Attribution,
                       attribution, main, mint, software_id, time_zone)
from tests.repository import (ALL_UNITS, ListedMonorepoTest, MonorepoTest, RepositoryTest,
                              package)


class MintTest(unittest.TestCase):
    def test_timestamp_is_utc_and_says_so_unless_a_zone_is_given(self):
        minted = mint("auth-service", datetime(2026, 10, 5, 9, 0, 0, tzinfo=timezone.utc))
        self.assertRegex(minted, r"^auth-service-20261005T090000Z-")
        self.assertIsNotNone(CHANGE_ID.match(minted), minted)

    def test_a_zone_shifts_the_time_and_drops_the_z(self):
        minted = mint("auth-service", datetime(2026, 10, 5, 22, 30, 0, tzinfo=timezone.utc),
                      timezone(timedelta(hours=3)))
        self.assertRegex(minted, r"^auth-service-20261006T013000-")
        self.assertIsNotNone(CHANGE_ID.match(minted), minted)

    def test_two_identifiers_minted_together_differ(self):
        moment = datetime(2026, 10, 5, 9, 0, 0, tzinfo=timezone.utc)
        self.assertNotEqual(mint("x", moment), mint("x", moment))


class FormatTest(unittest.TestCase):
    def test_an_identifier_in_utc_is_accepted(self):
        self.assertIsNotNone(CHANGE_ID.match("sds-20260929T132418Z-e830"))

    def test_explicit_offset_is_rejected(self):
        self.assertIsNone(CHANGE_ID.match("sds-20261005T120000+0300-ab12"))

    def test_short_random_tail_is_rejected(self):
        self.assertIsNone(CHANGE_ID.match("sds-20261005T120000-ab1"))


class SoftwareIdTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / ".sds").mkdir()
        self.file = self.root / ".sds" / "software-id"

    def test_reads_the_stored_id_ignoring_surrounding_whitespace_and_crlf(self):
        self.file.write_bytes(b"documents\r\n")
        self.assertEqual(software_id(self.root), "documents")

    def test_missing_file_refuses_to_guess(self):
        self.file.parent.rmdir()
        with self.assertRaises(SystemExit) as raised:
            software_id(self.root)
        self.assertIn("never guessed", str(raised.exception))

    def test_empty_file_refuses_to_guess(self):
        self.file.write_text("\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            software_id(self.root)

    def test_malformed_id_is_refused(self):
        self.file.write_text("My App\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as raised:
            software_id(self.root)
        self.assertIn("not a software id", str(raised.exception))


class TimeZoneTest(unittest.TestCase):
    """The optional .sds/time-zone, per **Change identifiers** in release-notes.md."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / ".sds").mkdir()

    def record(self, value: str) -> None:
        (self.root / ".sds" / "time-zone").write_text(value, encoding="utf-8")

    def test_no_file_is_utc(self):
        self.assertEqual(time_zone(self.root), timezone.utc)

    def test_utc_and_fixed_offsets_are_read(self):
        for value, hours in (("UTC\n", 0), ("+03:00\n", 3), ("-05:30\n", -5.5)):
            with self.subTest(value):
                self.record(value)
                self.assertEqual(time_zone(self.root), timezone(timedelta(hours=hours)))

    def test_anything_else_is_refused(self):
        for value in ("", "Europe/London", "+3", "+25:00", "+03:75"):
            with self.subTest(value):
                self.record(value)
                with self.assertRaises(SystemExit) as raised:
                    time_zone(self.root)
                self.assertIn("time-zone", str(raised.exception))

    def test_the_script_mints_in_the_recorded_zone(self):
        (self.root / ".sds" / "software-id").write_text("auth-service\n", encoding="utf-8")
        for value, ending in (("UTC", True), ("+03:00", False)):
            with self.subTest(value):
                self.record(value)
                out = io.StringIO()
                with redirect_stdout(out):
                    main(["--root", str(self.root)])
                parsed = CHANGE_ID.match(out.getvalue().strip())
                self.assertEqual(parsed["timestamp"].endswith("Z"), ending)


class Staged:
    """What a staged change is attributed to."""

    def staged(self, files: dict[str, str]) -> Attribution:
        self.stage(files)
        return attribution(self.root)

    def assertAttributed(self, files: dict[str, str], software: str,
                         affects: tuple[str, ...] = (), packages: tuple[str, ...] = ()):
        self.assertEqual(self.staged(files), Attribution(software, affects, packages, True))

    def assertRefused(self, files: dict[str, str], *said: str):
        with self.assertRaises(SystemExit) as raised:
            self.staged(files)
        for text in said:
            self.assertIn(text, str(raised.exception))


class AttributionTest(Staged, MonorepoTest):
    """Which release units a staged change affects, per release-notes.md, Release units."""

    def test_a_change_inside_one_app_carries_that_apps_id(self):
        self.assertAttributed({"apps/inventory/app/page.tsx": "y"}, "inventory")

    def test_an_app_of_several_packages_is_one_unit(self):
        self.assertAttributed({"apps/email-service/worker/index.ts": "y",
                               "apps/email-service/db/schema.prisma": "y"}, "email-service")

    def test_a_package_inside_a_unit_reaches_every_unit_that_depends_on_it(self):
        # error-codes is shared-sdk's own, and reaches both apps through sdk. It is
        # in a unit's directory, so no Changes-Package trailer names it.
        self.assertAttributed({"packages/shared-sdk/error-codes/index.ts": "y"},
                              "example-apps", ALL_UNITS)

    def test_a_shared_package_one_app_depends_on_carries_that_apps_id(self):
        self.assertAttributed({"packages/ui/index.ts": "y"}, "inventory")

    def test_a_shared_package_several_apps_depend_on_names_the_package(self):
        self.assertAttributed({"packages/eslint-config/index.js": "y"}, "example-apps",
                              ("email-service", "inventory"), ("@example/eslint-config",))

    def test_dev_dependencies_count(self):
        self.assertAttributed({"packages/tsconfig/base.json": "{ }"}, "inventory")

    def test_the_generator_reaches_email_service_through_its_worker(self):
        self.assertAttributed({"tooling/create-app/index.ts": "y"}, "email-service")

    def test_a_root_build_file_affects_every_unit(self):
        for name in ("turbo.json", "package.json", "pnpm-workspace.yaml", ".npmrc",
                     "tsconfig.base.json"):
            with self.subTest(name):
                self.git("reset", "-q", "--hard")
                content = (self.root / name).read_text(encoding="utf-8")
                self.assertAttributed({name: content + "\n"}, "example-apps", ALL_UNITS)

    def test_the_lockfile_alone_affects_every_unit(self):
        self.assertAttributed({"pnpm-lock.yaml": "lockfileVersion: '9.1'\n"}, "example-apps",
                              ALL_UNITS)

    def test_the_lockfile_belongs_to_the_units_whose_package_json_changes(self):
        self.assertAttributed({"pnpm-lock.yaml": "lockfileVersion: '9.1'\n",
                               "apps/inventory/package.json":
                                   package("inventory", "@example/sdk")},
                              "inventory")

    def test_a_change_no_unit_reaches_carries_the_monorepos_id(self):
        self.assertAttributed({".claude/settings.json": "{ }", "README.md": "y",
                               ".github/workflows/ci.yml": "name: ci2\n"}, "example-apps")

    def test_a_package_no_unit_depends_on_is_named_without_affects(self):
        self.assertAttributed({"tooling/lint/package.json": package("@example/lint"),
                               "tooling/lint/index.ts": "x"},
                              "example-apps", (), ("@example/lint",))

    def test_a_directory_the_workspace_excludes_is_no_package(self):
        # packages/*/* matches it, and !**/fixtures/** takes it out again.
        self.assertAttributed({"packages/eslint-config/fixtures/package.json":
                                   package("eslint-fixture")},
                              "example-apps", ("email-service", "inventory"),
                              ("@example/eslint-config",))

    def test_several_apps_changed_directly_name_no_package(self):
        self.assertAttributed({"apps/inventory/app/page.tsx": "y",
                               "apps/email-service/web/app/page.tsx": "y"},
                              "example-apps", ("email-service", "inventory"))

    def test_a_new_app_with_its_lockfile_entry_carries_the_new_id(self):
        self.assertAttributed({"apps/orders/.sds/software-id": "orders\n",
                               "apps/orders/package.json":
                                   package("orders", "@example/sdk"),
                               "apps/orders/app/page.tsx": "x",
                               "pnpm-lock.yaml": "lockfileVersion: '9.1'\n"}, "orders")

    def test_a_deleted_root_build_file_still_affects_every_unit(self):
        self.git("rm", "-q", "turbo.json")
        self.assertEqual(attribution(self.root),
                         Attribution("example-apps", ALL_UNITS, (), True))

    def test_trailers_are_affects_then_changes_package(self):
        self.assertEqual(Attribution("example-apps", ("a", "b"), ("@x/p",), True).trailers(),
                         ["Affects: a", "Affects: b", "Changes-Package: @x/p"])

    def test_the_script_prints_the_change_id_then_its_trailers(self):
        self.stage({"packages/eslint-config/index.js": "y"})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--root", str(self.root)]), 0)
        lines = out.getvalue().splitlines()
        self.assertTrue(CHANGE_ID.match(lines[0]) and lines[0].startswith("example-apps-"),
                        lines)
        self.assertEqual(lines[1:], ["Affects: email-service", "Affects: inventory",
                                     "Changes-Package: @example/eslint-config"])

    def test_a_missing_root_id_refuses_to_guess(self):
        self.git("rm", "-q", "--cached", ".sds/software-id")
        with self.assertRaises(SystemExit) as raised:
            attribution(self.root)
        self.assertIn("never guessed", str(raised.exception))

    def test_a_malformed_unit_id_is_refused(self):
        with self.assertRaises(SystemExit) as raised:
            self.staged({"apps/inventory/.sds/software-id": "Bio Inventory\n"})
        self.assertIn("not a software id", str(raised.exception))

    def test_a_unit_inside_another_is_refused(self):
        with self.assertRaises(SystemExit) as raised:
            self.staged({"apps/email-service/web/.sds/software-id": "web\n"})
        self.assertIn("inside", str(raised.exception))

    def test_an_unreadable_package_json_is_refused(self):
        with self.assertRaises(SystemExit) as raised:
            self.staged({"packages/ui/package.json": "{ not json"})
        self.assertIn("packages/ui/package.json", str(raised.exception))


    def test_a_unit_pnpm_knows_nothing_of_has_to_list_what_it_is_built_from(self):
        # A Python app in a pnpm workspace: no manifest says what it depends on.
        app = {"apps/report/.sds/software-id": "report\n", "apps/report/main.py": "x"}
        self.assertRefused(app, "apps/report/.sds/depends-on")
        self.assertAttributed({**app, "apps/report/.sds/depends-on": "packages/ui\n"},
                              "report")
        self.git("commit", "-q", "-m", "x")
        self.assertAttributed({"packages/ui/index.ts": "y"}, "example-apps",
                              ("inventory", "report"), ("@example/ui",))

    def test_a_list_adds_to_what_the_workspace_says(self):
        self.commit("x\n", {"apps/inventory/.sds/depends-on": "locales\n", "locales/en": "x"})
        self.assertAttributed({"locales/en": "y"}, "inventory")
        self.git("reset", "-q", "--hard")
        self.assertAttributed({"packages/ui/index.ts": "y"}, "inventory")


class ListedAttributionTest(Staged, ListedMonorepoTest):
    """A monorepo without pnpm: each unit lists what it is built from."""

    def test_a_shared_folder_one_app_lists_carries_that_apps_id(self):
        self.assertAttributed({"libs/ui/index.js": "y"}, "web")

    def test_a_shared_path_several_units_list_is_named_as_it_is_listed(self):
        # web reaches schemas through the sdk, whose list is followed too.
        self.assertAttributed({"schemas/widget.json": "{ }"}, "example-apps",
                              ("sdk", "tool", "web"), ("schemas/widget.json",))
        self.git("reset", "-q", "--hard")
        self.assertAttributed({"schemas/order.json": "{ }"}, "example-apps",
                              ("sdk", "web"), ("schemas",))

    def test_a_folder_inside_another_unit_is_named_by_no_trailer(self):
        self.assertAttributed({"libs/sdk/core/index.js": "y"}, "example-apps", ("sdk", "web"))

    def test_only_the_listed_part_of_another_unit_counts(self):
        self.assertAttributed({"libs/sdk/docs/guide.md": "y"}, "sdk")

    def test_a_folder_no_unit_lists_carries_the_monorepos_id(self):
        self.assertAttributed({"libs/unused/index.js": "y"}, "example-apps")

    def test_a_missing_list_is_an_error_that_says_what_to_write(self):
        self.git("rm", "-q", "--cached", "apps/tool/.sds/depends-on")
        (self.root / "apps/tool/.sds/depends-on").unlink()
        self.assertRefused({"apps/web/index.js": "y"}, "apps/tool/.sds/depends-on",
                           "does not exist", "empty")

    def test_an_empty_list_says_the_unit_needs_nothing_else(self):
        self.assertAttributed({"apps/tool/.sds/depends-on": "", "libs/ui/index.js": "y"},
                              "example-apps", ("tool", "web"), ("libs/ui",))

    def test_a_listed_path_that_names_nothing_is_refused(self):
        self.assertRefused({"apps/tool/.sds/depends-on": "libs/gone\n"}, "libs/gone",
                           "apps/tool/.sds/depends-on")

    def test_a_path_out_of_the_repository_or_a_pattern_is_refused(self):
        for path in ("/libs/ui", "../libs/ui", "libs/*", "libs/../libs/ui", "."):
            with self.subTest(path):
                self.assertRefused({"apps/tool/.sds/depends-on": f"{path}\n"}, path)

    def test_a_root_build_file_of_any_ecosystem_affects_every_unit(self):
        for name in ("Cargo.toml", "go.work", "pyproject.toml", "settings.gradle.kts",
                     "gradle/libs.versions.toml", "Directory.Packages.props",
                     "CMakeLists.txt", "Makefile", ".tool-versions", "nx.json"):
            with self.subTest(name):
                self.git("reset", "-q", "--hard")
                self.assertAttributed({name: "changed"}, "example-apps",
                                      ("sdk", "tool", "web"))

    def test_each_lockfile_belongs_to_the_units_whose_own_manifest_changes(self):
        self.assertAttributed({"package-lock.json": "{ }", "apps/web/package.json": "{ }"},
                              "web")
        self.git("reset", "-q", "--hard")
        self.assertAttributed({"Cargo.lock": "x", "apps/tool/Cargo.toml": "x"}, "tool")

    def test_a_lockfile_changed_beside_another_ecosystems_manifest_is_alone(self):
        self.assertAttributed({"Cargo.lock": "x", "apps/web/package.json": "{ }"},
                              "example-apps", ("sdk", "tool", "web"))


class DocumentedTest(unittest.TestCase):
    """release-notes.md lists the root files; the script has to know the same ones."""

    def test_the_root_build_files_and_the_lockfiles_are_those_the_skill_lists(self):
        text = (Path(__file__).resolve().parents[3] / "plugins" / "sds" / "skills"
                / "sds-commit" / "references" / "release-notes.md").read_text(encoding="utf-8")
        section = text.split("### Root files", 1)[1].split("\n## ", 1)[0]
        rows = [[re.findall(r"`(?:\*\*)?/([^`]+)`", cell) for cell in line.split("|")[2:-1]]
                for line in section.splitlines() if line.startswith("| ")][1:]
        build = {name for row in rows for name in row[0]}
        self.assertEqual(build, set(ROOT_BUILD_FILES) | {f"{d}/" for d in ROOT_BUILD_DIRS}
                         | {"tsconfig*.json"})
        locks = {lock: set(row[2]) for row in rows for lock in row[1]}
        self.assertEqual(locks, {lock: set(names) for lock, names in LOCKFILES.items()})


class SingleServiceTest(RepositoryTest):
    def test_a_repository_holding_one_service_prints_only_its_id(self):
        self.commit("chore: initial commit\n", {".sds/software-id": "auth-service\n",
                                                "src/a.py": "x"})
        self.stage({"src/a.py": "y"})
        self.assertEqual(attribution(self.root), Attribution("auth-service"))
        out = io.StringIO()
        with redirect_stdout(out):
            main(["--root", str(self.root)])
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertTrue(out.getvalue().startswith("auth-service-"))


if __name__ == "__main__":
    unittest.main()
