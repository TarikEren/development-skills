# Project kit

What a project generator takes from this repository so that every new
project, of any kind and in any language, starts on the `sds` conventions, and what each
generated project runs to stay on them.

## What the generator does

1. **Asks for the software id** and writes it to `.sds/software-id`. The
   id is supplied by the user, and never derived from the project's name; see
   `plugins/sds/skills/sds-logging/references/log-record.md`. A
   generator that cannot get one leaves the file out, and everything that
   needs the id then asks for it.
2. **Copies `template/`** into the new project:

   | File | Does |
   |------|------|
   | `.claude/settings.json` | Registers this marketplace and enables `sds`, pinned to a release, so the skills load for anyone who trusts the project folder |
   | `.claude/roles/` | Keeps the developer and the tester on their own side, per **The role controls** below |
   | `CLAUDE.md` | Tells an assistant where the id lives, which skills govern the project, and which checks to run. The project appends its own notes |
   | `.githooks/commit-msg` | Checks each commit message locally, and mints its `Change-Id:` |

3. **Adds `.sds-kit/` to the project's `.gitignore`.** That is where a
   developer who wants the local hook, or the checks, checks out this
   repository, and where CI checks it out too.
4. **Copies the CI file for the project's git provider**, once the
   `sds-project` skill has recorded it: `ci/github/.github/workflows/sds.yml`
   or `ci/gitlab/.gitlab-ci.yml`. For another provider, or none, it copies
   `ci/other/sds-checks.sh` to the project's root, for its pipeline or a person to
   run, per `sds-ci/references/other-provider.md`. Each runs the commit, test, risk level, specification
   and release note checks from a checkout of this repository at the pinned
   release, and the first two hold a marked place for a service's conformance
   check. A generator that does not know the provider copies none, and the
   assistant asks.
5. **MAY write `.sds/test-paths`**, one glob per line, when the project's
   tests live where the test check's built-in list would not find them. A
   project whose tests follow its language's usual layout needs no file. It MAY
   also write `.sds/time-zone`, a fixed offset such as `+03:00`, when the
   user wants `Change-Id` timestamps in local time rather than UTC, and
   `.sds/high-risk-paths`, one glob per line, for code that no small change may
   touch, such as the module that takes payments.
6. **Leaves the other facts to the assistant**, or asks for them itself:
   `.sds/project-kind` first, because it decides which rules and which other facts
   the project needs. In a monorepo each unit records its own, and lists its shared
   folders in `.sds/depends-on` where pnpm's manifests do not.

In a monorepo, the generator writes a new app's directory
and never copies `template/`: the monorepo's root already holds the settings
and the workflow every app shares. The tools below work there too,
attributing each commit to the release units it affects, per **Release units**
in `plugins/sds/skills/sds-commit/references/release-notes.md`.

## What it never copies

The skills. A copied skill is a second copy of a contract, and it drifts from
the first the moment either changes — the failure this repository exists to
prevent. A project references the plugin through `.claude/settings.json`
instead.

Nor this repository's own `CLAUDE.md`, `.gitattributes` or
`scripts/check_invariants.py`. They describe editing the specifications, not
building a project.

## The role controls

`sds-testing` and `sds-reviewing` have a developer who never sees the
acceptance tests, a tester who never sees the code, and a reviewer who reads both,
changes neither, and keeps a record the other two never read.
`template/.claude/roles/` is what holds a role to that:

| File | Does |
|------|------|
| `role_guard.py` | A `PreToolUse` hook, registered in `.claude/settings.json`. It refuses a restricted agent every hidden file, any search that would cover one, any write outside its own paths, every command but its own, and starting another agent |
| `test_results.py` | The results-only interface: it runs the project's test tiers and prints what the role may see of them. No message it shows holds a stack frame, a code frame or a file path. `--failures` leaves out what passed, and `--keep` writes each tier's titles and statuses to `.sds-results/`, for `check_specs.py --results` |
| `prove.py` | Gives a developer or a reviewer a throwaway copy to break a rule in, without the files their role does not see, and runs the tests or the program there. `new --at v1.2.0` copies an earlier version for a reviewer, to try the way back to it |
| `roles.json` | The project's to fill in: its code and acceptance paths, its dependencies and its test tiers, and each role's agent names, paths, commands and sds scripts |

To set it up, in `roles.json`:

1. **Name the project's paths**: `code`, every folder the developer writes, such
   as `["src/**", "migrations/**"]`, and `acceptance`, the acceptance tests',
   such as `["tests/acceptance/**"]`. They stand for `{code}` and `{acceptance}`
   in each role's paths. Until both are filled in, the guard refuses the
   developer and the tester every call, because it could hold neither to a side.
   Acceptance tests MAY sit inside a folder of `code`, as a JVM project's do.
   Name no file that restricts a role: not the manifest that holds the project's
   scripts, nor a runner's configuration. Where a build leaves compiled code
   behind, as `target/` or `bin/` do, add its folder to `code` too, so that the
   tester does not read it.
2. **Name the project's agents.** An agent `roles.json` does not name is not
   restricted, so name every reviewer: `{agent}` in a path it writes is its own
   name, which is its folder in the review record.
3. **Add the project's own commands** to each role's `commands`: its typecheck,
   its linter, and, for the developer, its build, such as `cargo build` or
   `npm run lint`. A command ending in ` *` takes arguments, so give it only to a
   script that checks its own. The commands listed already start the two scripts
   above; where the machines have `python` and no `python3`, change them.
   List what starts the product in `programs`, as
   `{"app": ["go", "run", "./cmd/app"]}`: `prove.py start COPY app` then runs it in a
   throwaway copy, which is how a developer and a reviewer try it. List there too
   what a reviewer needs to try a way back, such as the command that undoes a
   migration or restores a backup, because no role runs a command that is not named.
4. **Name the dependencies** a throwaway copy links, in `dependencies`, where the
   three listed are not the project's. Never build output. A Python package
   installed as editable is imported from the working tree, so a rule broken in
   the copy is not seen: give the tier's command a path of its own, as
   `["env", "PYTHONPATH=src", …]` does.
5. **Give each tier** its command, its report and its filter, per the table.
6. As the developer and the tester, try to read a file of the other side, and as
   a reviewer to change one of either, and see each refused.

| A tier's | Holds |
|----------|-------|
| `command` | What runs it, as a list of words. The filter goes last, or where `"{filter}"` stands |
| `report` | The Jest or Vitest JSON or JUnit XML file it writes, or a pattern such as `build/test-results/test/*.xml` where it writes one a class. A report holds the expected values the results leave out, so it is deleted once read and hidden from every role. Hide any other output a runner keeps, such as traces |
| `filter` | The option that takes a title. With `{}` in it, the title goes there. `-k` is read as pytest's expression, with `and`, `or` and `not` |
| `ids` | Where a test is a function, how its name writes `WID-30.AC6`: `WID_30_AC6` or `wid_30_ac6`. The filter is then written the same way |
| `own` | `true` when the tier holds only the developer's own tests. A report that names no file, as Java's, Go's and Rust's do, otherwise shows a developer only the kind of failure. When such a tier does not start, a developer also sees the end of what its runner printed, so its command builds no acceptance test |

For example, to be run once and compared with what the runner's own version
documents. Give a runner that keeps earlier results the option that ignores them, as
`-count=1` and `--rerun` do here: it otherwise prints an old pass for a rule broken since.

| Runner | `command` | `report` | `filter` |
|--------|-----------|----------|----------|
| Jest | `["npx", "jest", "--json", "--outputFile=.test-results/unit.json"]` | `.test-results/unit.json` | `--testNamePattern` |
| Node's own | `["node", "--test", "--test-reporter=junit", "--test-reporter-destination=.test-results/unit.xml", "{filter}", "src/**/*.test.js"]` | `.test-results/unit.xml` | `--test-name-pattern` |
| pytest | `["python3", "-m", "pytest", "--junitxml=.test-results/unit.xml", "tests/unit"]` | `.test-results/unit.xml` | `-k` |
| Go, with gotestsum | `["gotestsum", "--junitfile", ".test-results/unit.xml", "--", "-count=1", "{filter}", "./..."]` | `.test-results/unit.xml` | `-run` |
| Rust, with cargo-nextest and a `ci` profile that writes JUnit | `["cargo", "nextest", "run", "--profile", "ci"]` | `target/nextest/ci/junit.xml` | `{}` |
| Gradle | `["./gradlew", "test", "--rerun"]` | `build/test-results/test/*.xml` | `--tests=*{}*` |
| Maven | `["mvn", "test"]` | `target/surefire-reports/TEST-*.xml` | `-Dtest=*#*{}*` |
| .NET, with JunitXml.TestLogger | `["dotnet", "test", "--logger", "junit;LogFilePath=.test-results/unit.xml"]` | `.test-results/unit.xml` | `--filter=DisplayName~{}` |
| PHPUnit | `["vendor/bin/phpunit", "--log-junit", ".test-results/unit.xml"]` | `.test-results/unit.xml` | `--filter` |
| RSpec, with rspec_junit_formatter | `["bundle", "exec", "rspec", "--format", "RspecJunitFormatter", "--out", ".test-results/unit.xml"]` | `.test-results/unit.xml` | `-e` |

A runner that writes neither format needs a small script of the project's own
that turns its output into JUnit XML. A command in a project's own task runner,
such as an npm script that starts `test_results.py`, MAY stand in for the listed
ones, once `roles.json` names it.

A project whose scaffold already ships a hook and a results script keeps those,
and leaves this folder out.

**What it does not bound.** The guard bounds the tools an agent calls, not the
code it writes: a developer's own unit test could still open an acceptance test
when it runs, and a test a reviewer runs, or the copy it changes, could still
write outside it. The review looks for that, and a checkout without the other
side's files prevents it. The hook blocks a call when it fails to start only
from Claude Code 2.1.295 on; on an earlier version, a machine without Python
runs unguarded.

## Pinning

`.claude/settings.json` and each CI file name one release of this
repository, as `ref` and as `KIT_REF`. The skills an assistant reads
and the checks CI runs then come from the same version, and a contract change
reaches a project when someone bumps both — never silently from `main`.
Invariant 10 in `scripts/check_invariants.py` keeps the template and the three
CI files pinned to the release they ship in.

Claude Code registers the marketplace once a person accepts the workspace trust
dialog for the project folder. The plugin is listed by a relative path, so it
then loads without a separate install.

## Private repository access

If this repository is private:

- A developer needs git credentials Claude Code can use without prompting, as
  it has no token of its own and a `GITHUB_TOKEN` in the environment does not
  authenticate it by itself. `gh auth login` followed by `gh auth setup-git`
  provides them.
- CI needs `SDS_READ_TOKEN`, a token that can only read this
  repository, as a CI secret, per `sds-ci`.

## The tools

| Tool | Does | Needs |
|------|------|-------|
| `tools/change_id.py` | Prints a new `Change-Id` from `.sds/software-id`, through the `sds-commit` skill's own `mint_change_id.py` | The standard library |
| `tools/commit_msg.py --hook FILE` | Checks one message as a commit-msg hook, minting a missing `Change-Id` | The standard library |
| `tools/commit_msg.py --range A..B` | Checks every non-merge commit in a range | The standard library |
| `tools/check_tests.py --range A..B [--main REF]` | Checks that every `feat` and `fix` commit in a range adds something to a test that can prove a behaviour, or names its exemption in a `Test-Exempt:` trailer, per `sds-testing`. A deleted or moved test, a comment, and, in a language the scan reads, a skipped or assertion-free test do not count. An exemption fails when the commit changes more than it covers. `--main` names the main branch, so that a unit's acceptance tests are found on its branch before the range. Test paths come from `.sds/test-paths` at the checkout, or a built-in list | The standard library |
| `tools/check_levels.py --range A..B` | Checks that the commits marked `Risk-Level: small` are a small change, per **The risk level** in `sds-project`: no feature or breaking change, no specification or high-risk path touched, at most 50 product lines changed over the whole range, and, as `Test-Exempt: config`, no number of three or more digits that the specification states. It notes a high-risk path in a commit not marked `high`, and a range that mixes small with other commits. `--specs` names another place for the specification | The standard library |
| `tools/check_project.py --range A..B` | Scans the test files a range changes for skipped, focused and assertion-free tests, and checks each service's specification and what the tests cite, up to the stage before the stage plan's. A service with no specification yet is reported as not checked. `--specs` names another place for it | The standard library |
| `tools/check_release_note.py VERSION` | Checks a release note against its range, after its commit and before the tag. In a monorepo it takes the unit's tag, e.g. `inventory/v2.4.0` | The standard library |
| `tools/units.py` | Release units as of a commit already made, for the checks above: the same attribution the mint script gives a staged change | The standard library |
| `conformance/check_service.py --base-url URL` | Checks a running instance's standard endpoints against `openapi.yaml`. It runs the `sds-testing` skill's own `scripts/check_service.py`, which an installed plugin carries, so an assistant runs the same check without this repository | `requirements.txt` |
| `conformance/check_service.py --self-test` | Checks the fixtures against the schemas, and every check against `stub_service.py` | `requirements.txt` |

This repository runs every one of them against itself in CI.
