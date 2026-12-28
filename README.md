# development-skills

Development skills for artificial intelligence assisted engineering: how a
project is specified, built, tested, reviewed and released, written to be
loaded by coding assistants as well as read by people.

Everything ships as one Claude Code plugin, [`sds`](plugins/sds/), from the
marketplace `development-skills`. The first release will be `0.1.0`.

## Skills

| Skill | Covers |
|-------|--------|
| [`sds-api-design`](plugins/sds/skills/sds-api-design/) | HTTP API conventions, both sides of a call: the standard health and admin endpoints, response envelopes, error shape, pagination and status codes — and, for a caller, deadlines, timeouts, retries, circuit breaking and idempotency |
| [`sds-auth`](plugins/sds/skills/sds-auth/) | Who may call what: operator and app credentials, how they are presented and validated, with any identity provider, tokens or sessions |
| [`sds-logging`](plugins/sds/skills/sds-logging/) | Log records, severities and types, the error code registry, and how records reach the project's log aggregator |
| [`sds-config`](plugins/sds/skills/sds-config/) | Configuration: one validated module, checked before the app does any work, by kind of project, every value declared, secrets kept out of logs, commits and clients |
| [`sds-commit`](plugins/sds/skills/sds-commit/) | Conventional commit format, a `Change-Id` on every commit, and the release version the commits imply |
| [`sds-planning`](plugins/sds/skills/sds-planning/) | Specifications and build planning: decisions with their status, owner and open question, build items with numbered acceptance criteria that every test cites, a build order of stages with checkable exit criteria, the stage plan, and a checker for the set and the tests' citations |
| [`sds-testing`](plugins/sds/skills/sds-testing/) | Testing: no behaviour change without a test seen failing for the missing behaviour, in the project's order, tests first or implementation first; acceptance tests blind to the code; how tests are written and run, and the contract tests every convention above requires |
| [`sds-database`](plugins/sds/skills/sds-database/) | Schemas and migrations: one source of truth, constraints that enforce the specification, forward-only migrations safe on a live database, transactions, parameterised and indexed queries, and disposable databases only |
| [`sds-project`](plugins/sds/skills/sds-project/) | A project's recorded choices: what kind of project it is, which decides the rules that apply; the git provider, the identity provider and the test order, and the services it relies on, each determined and then learned from the user, read before the first change and asked when missing; the risk level of a change, small, normal or high, which decides how much of the process it gets; where every document goes, with a script that creates the missing ones; and the comment limits, 5 lines a block and 30 words a line, with a checker for the facts and the comments |
| [`sds-reviewing`](plugins/sds/skills/sds-reviewing/) | Reviewing a change and recording the review: an independent reviewer's passes in priority order, every finding verified before it is reported, and a record in which no finding is lost |
| [`sds-ci`](plugins/sds/skills/sds-ci/) | CI and releases: where workflows live and who changes them, what a job on an unreviewed branch can reach, which secrets it gets, how a release is verified and deployed, what the jobs and the image hold, and how a failed run is read |

They are for any project, in any language, framework or system. A project records
what kind it is, a service, a job, an application, a library or something else, and
that decides which skills apply: `sds-api-design` and most of `sds-logging`, for
example, are for a service, and a command-line tool skips them. The table is in
[`sds-project`](plugins/sds/skills/sds-project/SKILL.md), **The kind**. A change also has a
risk level, so a small fix skips the plan, the separate tester and the recorded
review, and a high-risk one needs the user's agreement first. No skill
assumes a git provider, an identity provider or a build tool. The scripts need git
and Python 3.10 or later, whatever the project is written in. Skills refer to each other by paths relative to
`plugins/sds/skills/`, which resolve the same way once the plugin is installed.
MUST, SHOULD and MAY carry their RFC 2119 meanings.

## Installation

```
/plugin marketplace add TarikEren/development-skills
/plugin install sds@development-skills
```

Adding the marketplace only makes the plugin available. The second command
installs it.

## Using in a new project

[`project-kit/`](project-kit/) holds what a new project copies: a settings file
that enables this plugin at a pinned release, a project `CLAUDE.md`, a commit
hook, the role controls, and a CI file for GitHub or GitLab, with a script any
other provider's pipeline can call. It never copies
the skills. The pin works once `0.1.0` is released.

## Checks

`python3 scripts/check_invariants.py` checks that facts stated in several files
agree. `python3 scripts/check_names.py` fails when a file here names the company the
skills were first written for, or one of its apps: these skills are for any
project. CI runs both, with the tools' own tests, on every push and pull request.

## Licence

Copyright (c) 2026 Tarık Eren Tosun, all rights reserved. See
[LICENSE](LICENSE).
