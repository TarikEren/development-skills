"""sds-project's fact reader, as an installed plugin carries it."""
import importlib.util
import io
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "plugins" / "sds" / "skills" / "sds-project" / "scripts" / "read_facts.py"

FACTS = {
    "software-id": "inventory",
    "project-kind": "service",
    "git-provider": "github",
    "identity-provider": "entra-id",
    "test-order": "tests-first",
}

NOT_USED = "Status: not used\nAnswered by: Jane Doe\n"
AGGREGATOR = ("Status: used\n"
              "Service: log-store\n"
              "Purpose: Keeps every app's log records, searched and alerted on in Grafana\n"
              "Reached by: stdout, collected by Grafana Alloy\n"
              "Interface: https://git.example.com/example-apps/apps/log-store/README.md\n"
              "Delivery: collected\n"
              "Retention: meets\n"
              "Answered by: Jane Doe\n"
              "\n"
              "Labels are the record's id, type and severity.\n")

DATABASE = ("Status: used\n"
            "Service: the example-apps core database\n"
            "Purpose: Holds the app's own data, beside the core tables it reads\n"
            "Reached by: PostgreSQL, at DATABASE_URL\n"
            "Configuration: DATABASE_URL\n"
            "Interface: https://git.example.com/example-apps/packages/core-db/README.md\n"
            "Shared: yes\n"
            "Schema: inventory\n"
            "Reads: core\n"
            "Answered by: Jane Doe\n")


def load():
    """The plugin's script as a fresh module, wherever the plugin is installed."""
    spec = importlib.util.spec_from_file_location("sds_read_facts", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProjectCase(unittest.TestCase):
    """A repository with every fact and service recorded at its root, to change one at a time."""

    def setUp(self):
        self.module = load()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        (self.root / ".git").mkdir(parents=True)
        for fact, value in FACTS.items():
            self.record(self.root, fact, value)
        self.service(self.root, "log-aggregator", NOT_USED)

    def record(self, where: Path, fact: str, value: str) -> None:
        folder = where / ".sds"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / fact).write_text(value + "\n", encoding="utf-8")

    def service(self, where: Path, capability: str, text: str) -> None:
        folder = where / ".sds" / "services"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{capability}.md").write_text(text, encoding="utf-8")

    def read(self, *args: str, path: Path | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            status = self.module.main(["--path", str(path or self.root), *args])
        return status, out.getvalue()


class FactsTest(ProjectCase):
    """The single-value facts under .sds/."""

    def test_every_fact_recorded(self):
        status, out = self.read()
        self.assertEqual(status, 0, out)
        for fact, value in FACTS.items():
            self.assertIn(f"{fact}={value}", out)

    def test_a_missing_fact_is_not_run(self):
        (self.root / ".sds" / "test-order").unlink()
        status, out = self.read()
        self.assertEqual(status, 2, out)
        self.assertIn("test-order", out)
        self.assertIn("missing", out)

    def test_a_value_outside_the_choices(self):
        self.record(self.root, "git-provider", "bitbucket")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("bitbucket", out)
        self.assertIn("github", out)

    def test_a_software_id_in_the_wrong_format(self):
        self.record(self.root, "software-id", "Bio Inventory")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("software-id", out)

    def test_the_nearest_file_above_the_path_wins(self):
        unit = self.root / "apps" / "web"
        self.record(unit, "test-order", "implementation-first")
        status, out = self.read("test-order", path=unit / "src")
        self.assertEqual(status, 0, out)
        self.assertIn("test-order=implementation-first", out)

    def test_nothing_above_the_repository_is_read(self):
        (self.root / ".sds" / "test-order").unlink()
        self.record(self.root.parent, "test-order", "tests-first")
        status, out = self.read("test-order")
        self.assertEqual(status, 2, out)

    def test_only_the_facts_asked_for(self):
        status, out = self.read("test-order")
        self.assertEqual(status, 0, out)
        self.assertEqual(out.strip(), "test-order=tests-first")

    def test_the_time_zone_is_optional_and_never_asked(self):
        status, out = self.read()
        self.assertEqual(status, 0, out)
        self.assertNotIn("time-zone", out)
        self.record(self.root, "time-zone", "+03:00")
        status, out = self.read()
        self.assertEqual(status, 0, out)
        self.assertIn("time-zone=+03:00", out)

    def test_a_time_zone_that_is_no_fixed_offset_is_invalid(self):
        for value in ("Europe/London", "+25:00"):
            with self.subTest(value):
                self.record(self.root, "time-zone", value)
                status, out = self.read()
                self.assertEqual(status, 1, out)
                self.assertIn(value, out)

    def test_the_log_aggregator_is_a_service_not_a_fact(self):
        status, out = self.read("log-aggregator")
        self.assertEqual(status, 2, out)
        self.assertIn("not a fact", out)

    def test_an_unknown_fact_is_not_run(self):
        status, out = self.read("favourite-colour")
        self.assertEqual(status, 2, out)
        self.assertIn("favourite-colour", out)


class KindTest(ProjectCase):
    """What the project is decides which facts it needs, per **The kind** in sds-project."""

    def forget(self, *names: str) -> None:
        for name in names:
            (self.root / ".sds" / name).unlink()

    def test_a_kind_outside_the_choices(self):
        self.record(self.root, "project-kind", "microservice")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("library", out)

    def test_a_library_is_asked_neither_for_logins_nor_for_an_aggregator(self):
        self.forget("identity-provider", "services/log-aggregator.md")
        for kind in ("library", "other"):
            with self.subTest(kind):
                self.record(self.root, "project-kind", kind)
                status, out = self.read()
                self.assertEqual(status, 0, out)
                self.assertNotIn("identity-provider", out)
                self.assertNotIn("log-aggregator", out)

    def test_an_application_says_who_signs_people_in_and_needs_no_aggregator(self):
        self.record(self.root, "project-kind", "application")
        self.forget("services/log-aggregator.md")
        self.record(self.root, "identity-provider", "none")
        status, out = self.read()
        self.assertEqual(status, 0, out)
        self.assertIn("identity-provider=none", out)
        self.forget("identity-provider")
        self.assertEqual(self.read()[0], 2)

    def test_a_service_and_a_job_need_every_answer(self):
        self.forget("services/log-aggregator.md")
        for kind in ("service", "job"):
            with self.subTest(kind):
                self.record(self.root, "project-kind", kind)
                self.assertEqual(self.read()[0], 2)

    def test_what_a_kind_does_not_need_is_still_checked_when_recorded(self):
        self.record(self.root, "project-kind", "library")
        self.record(self.root, "identity-provider", "somebody")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("somebody", out)

    def test_a_missing_kind_is_asked_first(self):
        self.forget("project-kind", "identity-provider", "services/log-aggregator.md")
        status, out = self.read()
        self.assertEqual(status, 2, out)
        self.assertIn("project-kind: missing", out)
        self.assertNotIn("identity-provider", out)

    def test_a_unit_never_takes_its_kind_from_the_monorepos_root(self):
        unit = self.root / "apps" / "web"
        self.record(unit, "software-id", "web")
        for root_kind in ("monorepo", "other"):
            with self.subTest(root_kind):
                self.record(self.root, "project-kind", root_kind)
                status, out = self.read("project-kind", path=unit / "src")
                self.assertEqual(status, 2, out)
                self.assertIn("project-kind: missing", out)
        self.record(unit, "project-kind", "service")
        status, out = self.read(path=unit)
        self.assertEqual(status, 0, out)
        self.assertIn("project-kind=service", out)

    def test_a_monorepos_root_needs_only_what_every_unit_shares(self):
        self.record(self.root, "project-kind", "monorepo")
        self.forget("identity-provider", "services/log-aggregator.md")
        status, out = self.read()
        self.assertEqual(status, 0, out)

    def test_a_unit_is_no_monorepo(self):
        unit = self.root / "apps" / "web"
        self.record(unit, "software-id", "web")
        self.record(unit, "project-kind", "monorepo")
        status, out = self.read("project-kind", path=unit)
        self.assertEqual(status, 1, out)
        self.assertIn("root", out)


class SkillTest(ProjectCase):
    """The tables of sds-project/SKILL.md say what the reader accepts."""

    def rows(self, heading: str) -> list[list[str]]:
        text = (SCRIPT.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        body = re.split(rf"^## {heading}$", text, maxsplit=1, flags=re.M)[1].split("\n## ")[0]
        return [[cell.strip() for cell in line.strip("|").split("|")]
                for line in body.splitlines() if line.startswith("| `")]

    def test_the_facts_table_lists_each_fact_and_its_values(self):
        listed = {row[0].strip("`"): tuple(re.findall(r"`([^`]+)`", row[1]))
                  for row in self.rows("The facts")}
        self.assertEqual(listed, {fact: values or () for fact, values in self.module.FACTS.items()})

    def test_the_kind_table_lists_each_kind(self):
        kinds = [row[0].strip("`") for row in self.rows("The kind") if not row[0].startswith("`sds-")]
        self.assertEqual(tuple(kinds), self.module.FACTS["project-kind"])


class OtherProviderTest(ProjectCase):
    """A provider the skills have no page for is named in a service file."""

    LOGIN = ("Status: used\nService: Auth0\nPurpose: Signs people in\n"
             "Reached by: HTTPS, at AUTH_ISSUER\nInterface: https://auth0.com/docs\n"
             "Issues: tokens\nPrincipal key: sub\nAnswered by: Jane Doe\n")

    def test_an_identity_provider_of_another_kind_is_described(self):
        self.record(self.root, "identity-provider", "other")
        status, out = self.read()
        self.assertEqual(status, 2, out)
        self.assertIn("services/identity-provider: missing", out)
        self.service(self.root, "identity-provider", self.LOGIN)
        status, out = self.read()
        self.assertEqual(status, 0, out)

    def test_it_says_what_it_issues_and_what_names_a_person(self):
        for line in ("Issues: tokens\n", "Principal key: sub\n"):
            with self.subTest(line):
                self.record(self.root, "identity-provider", "other")
                self.service(self.root, "identity-provider", self.LOGIN.replace(line, ""))
                status, out = self.read()
                self.assertEqual(status, 1, out)
                self.assertIn(line.split(":")[0], out)

    def test_a_provider_named_other_is_one_the_project_uses(self):
        self.record(self.root, "identity-provider", "other")
        self.service(self.root, "identity-provider", NOT_USED)
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("none", out)

    def test_a_git_provider_of_another_kind_is_described(self):
        self.record(self.root, "git-provider", "other")
        self.assertEqual(self.read()[0], 2)
        self.service(self.root, "git-provider",
                     "Status: used\nService: Forgejo\nPurpose: Hosts the repository\n"
                     "Reached by: HTTPS\nInterface: https://forgejo.org/docs\n"
                     "Answered by: Jane Doe\n")
        self.assertEqual(self.read()[0], 0)

    def test_no_git_provider_is_an_answer(self):
        self.record(self.root, "git-provider", "none")
        self.assertEqual(self.read()[0], 0)


class ServicesTest(ProjectCase):
    """The services under .sds/services/, each determined, then learned."""

    def test_a_service_not_used_needs_its_status_and_who_answered(self):
        status, out = self.read()
        self.assertEqual(status, 0, out)
        self.assertIn("services/log-aggregator=not used", out)

    def test_a_used_service_with_every_field(self):
        self.service(self.root, "log-aggregator", AGGREGATOR)
        status, out = self.read("services/log-aggregator")
        self.assertEqual(status, 0, out)
        self.assertEqual(out.strip(), "services/log-aggregator=used")

    def test_a_used_service_missing_a_field(self):
        self.service(self.root, "log-aggregator", AGGREGATOR.replace("Interface: ", "Docs: "))
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("Interface", out)

    def test_a_status_outside_the_choices(self):
        self.service(self.root, "log-aggregator", NOT_USED.replace("not used", "maybe"))
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("maybe", out)

    def test_who_answered_is_required(self):
        self.service(self.root, "log-aggregator", "Status: not used\n")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("Answered by", out)

    def test_a_delivery_outside_the_choices(self):
        self.service(self.root, "log-aggregator", AGGREGATOR.replace("collected", "emailed"))
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("collected, pushed", out)

    def test_a_used_aggregator_says_whether_it_keeps_records_long_enough(self):
        self.service(self.root, "log-aggregator", AGGREGATOR.replace("Retention: meets\n", ""))
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("Retention", out)

    def test_an_aggregator_not_used_needs_neither(self):
        status, out = self.read("services/log-aggregator")
        self.assertEqual(status, 0, out)

    def test_an_undetermined_log_aggregator_is_not_run(self):
        (self.root / ".sds" / "services" / "log-aggregator.md").unlink()
        status, out = self.read()
        self.assertEqual(status, 2, out)
        self.assertIn("services/log-aggregator", out)
        self.assertIn("missing", out)

    def test_any_other_service_is_read_and_checked(self):
        self.service(self.root, "email", "Status: used\nService: email-service\nAnswered by: Jane\n")
        status, out = self.read()
        self.assertEqual(status, 1, out)
        self.assertIn("services/email", out)
        self.assertIn("Purpose", out)

    def test_a_units_own_service_wins(self):
        unit = self.root / "apps" / "web"
        self.service(unit, "log-aggregator", AGGREGATOR)
        status, out = self.read("services/log-aggregator", path=unit)
        self.assertEqual(status, 0, out)
        self.assertEqual(out.strip(), "services/log-aggregator=used")

    def test_a_shared_database_with_its_schema(self):
        self.service(self.root, "database", DATABASE)
        status, out = self.read("services/database")
        self.assertEqual(status, 0, out)

    def test_a_shared_database_names_its_schema(self):
        self.service(self.root, "database", DATABASE.replace("Schema: inventory\n", ""))
        status, out = self.read("services/database")
        self.assertEqual(status, 1, out)
        self.assertIn("Schema", out)

    def test_a_schema_name_in_the_wrong_format(self):
        self.service(self.root, "database", DATABASE.replace("inventory", "Bad-Schema"))
        status, out = self.read("services/database")
        self.assertEqual(status, 1, out)
        self.assertIn("Bad-Schema", out)

    def test_a_database_of_its_own_needs_no_schema(self):
        own = DATABASE.replace("Shared: yes", "Shared: no").replace("Schema: inventory\n", "")
        self.service(self.root, "database", own.replace("Reads: core\n", ""))
        status, out = self.read("services/database")
        self.assertEqual(status, 0, out)

    def test_whether_the_database_is_shared_is_required(self):
        self.service(self.root, "database", DATABASE.replace("Shared: yes\n", ""))
        status, out = self.read("services/database")
        self.assertEqual(status, 1, out)
        self.assertIn("Shared", out)

    def test_a_capability_name_in_the_wrong_format(self):
        status, out = self.read("services/Log Aggregator")
        self.assertEqual(status, 2, out)
        self.assertIn("not a capability", out)


if __name__ == "__main__":
    unittest.main()
