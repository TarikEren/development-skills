"""A throwaway git repository for the tools' tests, and a monorepo to fill it with."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def package(name: str, *deps: str, dev: tuple[str, ...] = ()) -> str:
    """A package.json on the given workspace packages, and on one that is not."""
    return json.dumps({"name": name, "private": True,
                       "dependencies": {**{dep: "workspace:*" for dep in deps},
                                        "zod": "4.1.12"},
                       "devDependencies": {dep: "workspace:^" for dep in dev}})


# example-apps's layout: two apps, one of them three packages
# under one id; the published shared-sdk unit, whose sdk depends on its
# error-codes; shared packages; the generator, which email-service's worker
# depends on; and the root's own files.
MONOREPO = {
    ".sds/software-id": "example-apps\n",
    "package.json": json.dumps({"name": "example-apps", "private": True}),
    "pnpm-workspace.yaml": ("# the workspace\npackages:\n  - \"apps/*\"\n  - 'apps/*/*'\n"
                            "  - packages/*   # shared\n  - packages/*/*\n  - tooling/*\n"
                            "  - '!**/fixtures/**'\n"),
    "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
    "turbo.json": "{}",
    "tsconfig.base.json": "{}",
    ".npmrc": "@example:registry=https://registry.example.invalid/\n",
    ".claude/settings.json": "{}",
    ".github/workflows/ci.yml": "name: ci\n",
    "README.md": "x",
    "apps/inventory/.sds/software-id": "inventory\n",
    "apps/inventory/package.json": package("inventory", "@example/sdk", "@example/ui",
                                               dev=("@example/eslint-config",
                                                    "@example/tsconfig")),
    "apps/inventory/app/page.tsx": "x",
    "apps/email-service/.sds/software-id": "email-service\n",
    "apps/email-service/web/package.json": package("@email-service/web", "@example/sdk",
                                                "@email-service/db",
                                                dev=("@example/eslint-config",)),
    "apps/email-service/web/app/page.tsx": "x",
    "apps/email-service/worker/package.json": package("@email-service/worker", "@email-service/db",
                                                   "@example/create-app"),
    "apps/email-service/worker/index.ts": "x",
    "apps/email-service/db/package.json": package("@email-service/db"),
    "apps/email-service/db/schema.prisma": "x",
    "packages/shared-sdk/.sds/software-id": "shared-sdk\n",
    "packages/shared-sdk/release-notes/.gitkeep": "",
    "packages/shared-sdk/sdk/package.json": package("@example/sdk", "@example/error-codes"),
    "packages/shared-sdk/sdk/index.ts": "x",
    "packages/shared-sdk/error-codes/package.json": package("@example/error-codes"),
    "packages/shared-sdk/error-codes/index.ts": "x",
    "packages/shared-sdk/task-spec/package.json": package("@example/task-spec"),
    "packages/shared-sdk/task-spec/index.ts": "x",
    "packages/ui/package.json": package("@example/ui"),
    "packages/ui/index.ts": "x",
    "packages/ui/fixtures/package.json": package("ui-fixture"),
    "packages/eslint-config/package.json": package("@example/eslint-config"),
    "packages/eslint-config/index.js": "x",
    "packages/tsconfig/package.json": package("@example/tsconfig"),
    "packages/tsconfig/base.json": "{}",
    "tooling/create-app/package.json": package("@example/create-app"),
    "tooling/create-app/index.ts": "x",
}

ALL_UNITS = ("email-service", "inventory", "shared-sdk")

# A monorepo without pnpm: a web app and a Rust tool beside a shared library that is
# a unit of its own, each unit listing what it is built from outside its directory.
LISTED_MONOREPO = {
    ".sds/software-id": "example-apps\n",
    "package.json": json.dumps({"name": "example-apps", "workspaces": ["apps/*", "libs/*"]}),
    "package-lock.json": "{}",
    "Cargo.toml": "[workspace]\n",
    "Cargo.lock": "version = 4\n",
    "README.md": "x",
    "apps/web/.sds/software-id": "web\n",
    "apps/web/.sds/depends-on": "# what the site imports\nlibs/ui/\n./libs/sdk/core  \n\n",
    "apps/web/package.json": "{}",
    "apps/web/index.js": "x",
    "apps/tool/.sds/software-id": "tool\n",
    "apps/tool/.sds/depends-on": "schemas/widget.json\n",
    "apps/tool/Cargo.toml": "[package]\n",
    "apps/tool/src/main.rs": "x",
    "libs/sdk/.sds/software-id": "sdk\n",
    "libs/sdk/.sds/depends-on": "schemas\n",
    "libs/sdk/core/index.js": "x",
    "libs/sdk/docs/guide.md": "x",
    "libs/ui/index.js": "x",
    "libs/unused/index.js": "x",
    "schemas/widget.json": "{}",
    "schemas/order.json": "{}",
}


class RepositoryTest(unittest.TestCase):
    """A repository isolated from any git configuration on the machine."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        empty = self.root.parent / f"{self.root.name}.gitconfig"
        empty.write_text("", encoding="utf-8")
        self.addCleanup(empty.unlink)
        self.enterContext(mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}))
        self.git("init", "-q")

    def git(self, *args: str, stdin: str | None = None) -> str:
        return subprocess.run(["git", *args], cwd=self.root, input=stdin, text=True,
                              capture_output=True, check=True).stdout

    def write(self, files: dict[str, str]) -> None:
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def stage(self, files: dict[str, str]) -> None:
        """Write the files and stage every change in the working tree."""
        self.write(files)
        self.git("add", "-A")

    def commit(self, message: str, files: dict[str, str]) -> str:
        """Commit the files with the message, and return the new commit's hash."""
        self.stage(files)
        self.git("commit", "-q", "--allow-empty", "-F", "-", stdin=message)
        return self.git("rev-parse", "HEAD").strip()


class MonorepoTest(RepositoryTest):
    """A repository whose first commit is the MONOREPO tree."""

    def setUp(self):
        super().setUp()
        self.initial = self.commit("chore: create example-apps\n\n"
                                   "Change-Id: example-apps-20261008T100000-aaaa\n", MONOREPO)


class ListedMonorepoTest(RepositoryTest):
    """A repository whose first commit is the LISTED_MONOREPO tree."""

    def setUp(self):
        super().setUp()
        self.initial = self.commit("chore: create example-apps\n\n"
                                   "Change-Id: example-apps-20261008T100000-aaaa\n",
                                   LISTED_MONOREPO)
