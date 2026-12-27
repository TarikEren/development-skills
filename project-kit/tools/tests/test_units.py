"""units.py: release units as of a commit already made."""
import unittest

from change_id import Attribution
from tests.repository import (ALL_UNITS, ListedMonorepoTest, MonorepoTest, RepositoryTest,
                              package)
from units import commit_attribution, holding_units, predates_monorepo, release_units


class CommitAttributionTest(MonorepoTest):
    def test_a_commit_is_attributed_against_its_first_parent(self):
        self.commit("feat(ui): x\n", {"apps/email-service/web/app/page.tsx": "y"})
        sha = self.commit("feat(ui): y\n", {"packages/ui/index.ts": "y"})
        self.assertEqual(commit_attribution(self.root, sha),
                         Attribution("inventory", (), (), True))

    def test_the_first_commit_is_attributed_against_nothing(self):
        found = commit_attribution(self.root, self.initial)
        self.assertEqual(found.software_id, "example-apps")
        self.assertEqual(found.affects, ALL_UNITS)
        self.assertEqual(found.packages, ("@example/create-app", "@example/eslint-config",
                                          "@example/tsconfig", "@example/ui"))

    def test_the_units_are_those_of_the_commits_own_tree(self):
        sha = self.commit("feat: add orders\n",
                          {"apps/orders/.sds/software-id": "orders\n",
                           "apps/orders/package.json": package("orders")})
        self.assertEqual(release_units(self.root, sha)["apps/orders"], "orders")
        self.assertNotIn("apps/orders", release_units(self.root, self.initial))
        self.assertEqual(commit_attribution(self.root, sha).software_id, "orders")


class ListedCommitTest(ListedMonorepoTest):
    def test_a_shared_folder_is_credited_as_the_commits_own_lists_say(self):
        before = self.commit("feat: x\n", {"libs/ui/index.js": "y"})
        self.commit("refactor: stop using ui\n",
                    {"apps/web/.sds/depends-on": "libs/sdk/core\n"})
        after = self.commit("feat: y\n", {"libs/ui/index.js": "z"})
        self.assertEqual(commit_attribution(self.root, before).software_id, "web")
        self.assertEqual(commit_attribution(self.root, after).software_id, "example-apps")


class ImportedHistoryTest(RepositoryTest):
    def test_a_commit_from_before_the_monorepo_is_not_attributed_but_held(self):
        # A history moved in with git filter-repo: an app's own id file, no root one.
        sha = self.commit("fix: mend x\n", {"apps/documents/.sds/software-id": "documents\n",
                                            "apps/documents/src/x.ts": "x"})
        self.assertTrue(predates_monorepo(self.root, sha))
        self.assertIsNone(commit_attribution(self.root, sha))
        self.assertEqual(holding_units(self.root, sha), ("documents",))

    def test_an_empty_commit_from_before_the_monorepo_belongs_to_its_history(self):
        # It changes no path, but the history it came in with is one unit's.
        self.commit("init\n", {"apps/documents/.sds/software-id": "documents\n"})
        sha = self.commit("chore: an empty commit\n", {})
        self.assertEqual(holding_units(self.root, sha), ("documents",))


class SingleServiceTest(RepositoryTest):
    def test_a_repository_holding_one_service_gives_every_commit_its_id(self):
        self.write({".sds/software-id": "auth-service\n"})
        sha = self.commit("chore: initial commit\n", {"src/a.py": "x"})
        self.assertEqual(commit_attribution(self.root, sha), Attribution("auth-service"))
        self.assertFalse(predates_monorepo(self.root, sha))
        self.assertEqual(release_units(self.root, sha), {})


if __name__ == "__main__":
    unittest.main()
