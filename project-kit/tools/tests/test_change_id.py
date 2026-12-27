"""Minting a change identifier, through the kit's wrapper of the skill's script."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from change_id import CHANGE_ID, Attribution, attribution, main, mint, software_id, time_zone
from tests.repository import ALL_UNITS, MonorepoTest, RepositoryTest, package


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


class AttributionTest(MonorepoTest):
    """Which release units a staged change affects, per release-notes.md, Release units."""

    def staged(self, files: dict[str, str]) -> Attribution:
        self.stage(files)
        return attribution(self.root)

    def assertAttributed(self, files: dict[str, str], software: str,
                         affects: tuple[str, ...] = (), packages: tuple[str, ...] = ()):
        self.assertEqual(self.staged(files), Attribution(software, affects, packages, True))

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
