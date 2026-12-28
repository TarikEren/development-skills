---
name: sds-project
description: Project facts, kind, services, document layout and comment limits, for a project in any language. Use at the start of work in a project that uses the sds skills, before the first change, to read the choices recorded under .sds/ — what kind of project it is, the git provider, the identity provider and the test order — and the services it relies on, such as a log aggregator or a shared database, and to ask the user for any that are missing; to learn which sds skills apply to this kind of project, and which rule wins when two disagree; to settle whether a change is small, normal or high-risk, which decides how much process it gets; when the user changes a fact or a service; when creating, finding or moving a project's documents — its specification, questions, stage plan, review record or release notes — to learn where each goes; and when writing or reviewing code comments, which are limited to 5 lines a block and 30 words a line.
---

# Project facts

A project records the choices other skills depend on, rather than
leaving each skill to assume them. Which git provider runs the project's CI,
which identity provider issues its tokens, whether a log aggregator receives
its records, which service sends its email: a skill that guessed would be
right for one project and silently wrong for the next, and nothing would flag
it.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `${CLAUDE_SKILL_DIR}/scripts/read_facts.py` — reads the facts and the
  services, and names the missing ones (**Initialization**).
- `${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py` — creates the documents a
  service is missing (**Documents**).
- `${CLAUDE_SKILL_DIR}/scripts/check_comments.py` — checks the comment limits
  (**Comments**).

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

The **estate**, in every skill of this plugin, is all the apps one person or
organisation runs on these conventions. It may be a single app.

In a skill that applies to every kind of project, **service** and **app** mean
the thing being built, a library or a command-line tool included, unless the
rule is about something only a running service has, such as an endpoint.

## The kind

What a project is decides which rules it needs. `.sds/project-kind` holds it:

| Kind | Is | For example |
|------|----|-------------|
| `service` | A process that keeps running where the project deploys it | A web app with its pages, an API, a queue's consumer |
| `job` | Work that starts, ends, and leaves no process between runs | A nightly import, a data pipeline |
| `application` | A program people install or start themselves | A command-line tool, a desktop or mobile app, a game, a device's firmware |
| `library` | Code other programs import or link | A package, an SDK, a plugin |
| `other` | None of these | Infrastructure definitions, a dataset, a set of documents |
| `monorepo` | A repository's root that holds several units, each with a kind of its own | The root alone, never a unit |

`sds-project`, `sds-planning`, `sds-testing`, `sds-reviewing`, `sds-commit`
and `sds-ci` apply to every kind. The others apply as this table says:

| Skill | `service` | `job` | `application` | `library`, `other` |
|-------|-----------|-------|---------------|--------------------|
| `sds-api-design` | All of it | `sds-api-design/references/service-calls.md`, where it calls a service | As a job | As a job |
| `sds-auth` | All of it | The credential it calls a service with | How it signs people in, and the credential it calls a service with | The credential it calls a service with |
| `sds-logging` | All of it | All of it | **What MUST NOT be logged** | **What MUST NOT be logged** |
| `sds-config` | All of it | All of it | All of it, per its **By kind** | As its **By kind** says |
| `sds-database` | Where it stores data | Where it stores data | Where it stores data | Where it stores data |

- **A rule whose skill does not apply is not a gap.** Nobody reports a
  command-line tool for having no health endpoint, or adds one.
- **A project MAY adopt more than its kind needs.** Its conventions then name
  the skill, or the part of it.
- **A repository that builds several kinds** holds one release unit for each,
  per **Release units** in `sds-commit/references/release-notes.md`, such as a
  mobile app and the service behind it. Where they release as one, the kind is
  the first of the table that is true of any part.

## Which rule wins

Highest first:

1. **A deviation the specification records as a decision**, per **Decisions**
   in `sds-planning/SKILL.md`. It names the rule it departs from, and why.
2. **The `sds-*` skills.** Where two overlap, each says which is normative.
3. **The project's own conventions**, such as its `/CLAUDE.md`. They decide what
   the skills leave open, and MAY be stricter than a skill. Where one is looser
   than a skill or contradicts it, the skill wins and the convention gets
   corrected, or becomes a decision under 1.
4. **The language's and the framework's own conventions**, for everything else.

A convention that quietly overrules a skill is found only by whoever relied on
the skill, which is why a deviation has to be written down as one.

## The risk level

A one-line fix and a change to who may approve an order do not need the same
process. One process for both is either too heavy, and gets skipped, or too light
for the change that does the damage. So every change has a level, settled before
its first edit, and the level decides its steps:

| Level | A change has it when |
|-------|----------------------|
| `small` | Every point under *Small* holds, and none under *High-risk* |
| `normal` | It is neither of the others |
| `high` | Any point under *High-risk* holds, whatever its size |

A **change** is what reaches the main branch together, such as a pull request. It
has one level, the highest any part of it needs. A stage is the exception: each
of its tasks has a level, `normal` or `high`, in the stage plan.

**High-risk.** It changes any of these:

- who may do what: sign-in, sessions, permissions, credentials, secrets,
  cryptography, a test seam;
- data already stored: a migration that drops, narrows, rewrites or locks it, a
  backfill, a deletion, a file format that existing files must survive, or a rule
  made stricter that data stored under the old one may break, such as a lower
  limit or a form no longer accepted, even where it is one number;
- money, personal data, or a record that a law or an audit relies on;
- a contract others depend on, in a way that breaks them, per **Breaking changes**
  in `sds-commit/references/release-notes.md`;
- what builds, deploys or publishes the project, or what checks it;
- anything whose effect cannot be taken back, such as a message sent to people
  or a machine that moves.

**Small.** All of these hold:

- No decision, build item, acceptance criterion or contract changes. The
  specification already says what the code will do after the change, or no
  behaviour changes, or only a value or a text that no rule states and no stored data is held to.
- No acceptance test changes, and no dependency is added.
- A bug's cause is known, and a test reproduces it.
- It has at most **50 changed lines**, added and removed together, outside
  tests, prose, lockfiles and generated files. The number is a judgement: about
  what one person reads closely in one sitting. A project MAY set a lower one.

| Step | `small` | `normal` | `high` |
|------|---------|----------|--------|
| Specification | Unchanged | Per `sds-planning/SKILL.md` | As normal |
| Plan | None | The stage plan | Also its **Risk** part, which the user agrees to before any code, and again once the way back was tried |
| Who writes | One author, the test and the code | A tester and a developer, each blind to the other | As normal |
| Tests | The author's own, per **A small change** in `sds-testing/SKILL.md` | Acceptance tests and the developer's own | As normal |
| Review | One reading by someone who did not write it, with no record | The full review, recorded | Also **A high-risk change** in `sds-reviewing/SKILL.md` |
| Before it reaches main | The checks pass | The stage's exit | Also the user's approval |

- **A level changes the steps, never the rules.** At every level, behaviour that
  changes has a test seen failing, error codes come from the registry, and every
  commit has its `Change-Id`.
- **Whoever starts the work settles the level**, and says which it is and why in
  one line before the first edit. In doubt between two, take the higher.
- **The user MAY raise a level.** A lower one than this section gives is a
  deviation, recorded as a decision, per **Which rule wins**.
- **A change that outgrows its level moves up**, the whole of it: the steps it
  skipped are done for what is already written too. It is never split to stay
  small, which is why the limit counts all its commits.
- **Each commit names its level** in a `Risk-Level:` trailer, per
  `sds-commit/SKILL.md`. The project kit's level check fails a change marked small
  that is a feature or breaking, exceeds the limit, touches the specification or a
  high-risk path, or changes as configuration a number of three or more digits that the specification states. The other points are the review's to check.

`.sds/high-risk-paths`, at the repository's root, lists the project's high-risk
paths, one glob a line, `#` for a comment. They add to those the check knows:
migrations, folders named `auth`, the CI definition, `.sds/`, `.claude/` and
`.githooks/`. A change to one is never small, and the check points it out to the
review when it does not say it is high-risk. No check can tell which code reads and
writes stored data, because it has no usual place. So propose its path to the user in
the change that first stores something, and a line whenever you meet other code
that belongs there, such as the module that takes payments. Without the file, the
check says so on every small change.

## The stack

These skills name no language, framework or system that a project must use, and
hold no skill for a particular one. Where a skill names the **stack's** skill,
or its UI, server or code skill, it means the one the project's conventions
name, and otherwise those conventions themselves. An example written in one
language or for one engine is an example: the rule beside it holds in any.

The project's conventions MUST name, because the other skills rely on it:

| What | Holds |
|------|-------|
| Languages and versions | The compiler's, the interpreter's or the engine's, as the project pins them |
| Systems | What the result has to run on: operating systems, processors, browsers, devices |
| Commands | How to install the dependencies, format, lint, check types, build, run, and run each test tier |
| Paths | Where the product code is, and where the acceptance tests are |

- **Read them from the repository first**: its manifests, its task runner and
  its CI file. Run each command once before recording it, and ask only for what
  the repository does not answer.
- **`none` is an answer.** A language without a type checker has no typecheck,
  and an interpreted one may have no build. A step a skill names is then met,
  and is not reported as not run. A tool the stack has and the project does not
  use yet is a question for the user, not a `none`.
- **The tools these skills ship need git and Python 3.10 or later**, whatever
  the project is written in. Where a command here says `python`, use the name
  that starts it on the machine, such as `python3`.

## The facts

Each fact is one file under `.sds/`, holding one value and nothing else;
surrounding whitespace is ignored.

| File | Values | Decides | Read by |
|------|--------|---------|---------|
| `software-id` | The app's id | Who the app is, in its records and its commits | Per **Allocating an id** in `sds-logging/references/log-record.md`, which is normative for it |
| `project-kind` | `service`, `job`, `application`, `library`, `other`, `monorepo` | Which rules apply | **The kind** above |
| `git-provider` | `github`, `gitlab`, `other`, `none` | The CI file, how protected paths and branches are enforced | `sds-ci/SKILL.md` |
| `identity-provider` | `entra-id`, `keycloak`, `other`, `none` | Who signs people and apps in, and what their claims are called. Asked of a service, a job and an application | `sds-auth/SKILL.md` |
| `test-order` | `tests-first`, `implementation-first` | Whether a behaviour's tests or its code come first | `sds-testing/SKILL.md` |

A fact is read from the nearest `.sds/{fact}` above the file at hand,
never looking past the repository's root, as the software id is. In a
monorepo the root's facts hold for every unit, and a unit MAY record its own
`test-order`. `git-provider` and `identity-provider` are the repository's,
recorded at its root only. `project-kind` is the exception: each unit records
its own, and the reader reports it missing rather than take the root's, because
a unit that took it silently would skip the rules it needs.

`other` names a provider these skills have no page for. The file
`.sds/services/{fact}.md` then describes it, as a used service, per
**Services**: `git-provider`'s is read by `sds-ci/references/other-provider.md`,
and `identity-provider`'s by `sds-auth/references/other-provider.md`. `none`
says there is no such provider, so nothing is asked twice.

`.sds/depends-on`, in a monorepo, lists what a unit is built from outside its
own directory. It is not a choice either; **Release units** in
`sds-commit/references/release-notes.md` says who needs one.

`.sds/test-paths`, the kit's list of test paths, is not a choice and is
never asked; the project kit's README describes it.

`.sds/time-zone` is optional too, and never asked. It holds the zone a
commit's `Change-Id` is stamped in, as `UTC` or a fixed offset such as
`+03:00`, at the repository's root only. Without it the zone is `UTC`. Record
one when the user wants the identifiers to read as local time, per **Change
identifiers** in `sds-commit/references/release-notes.md`.

## Services

A service is anything outside the app that the project may rely on: a log
aggregator, an email service, a shared database, file storage. None is
assumed. Each is settled in two steps, and recorded:

1. **Determine whether the project needs it.** Infer it from the
   specification when a decision states it, citing that decision; otherwise
   ask the user. A service the project does not need is recorded as
   `not used`, so the question is not asked twice.
2. **Learn it from the user**, only when it is needed: one question for each
   field below. Never guess one, and never carry one over from another
   project, for the reason a fact is never guessed.

Each service is the file `.sds/services/{capability}.md`, named after
what it provides, not who provides it: `email`, not `acme-mailer`. The file
opens with `Key: value` lines, one per field; notes MAY follow a blank line.

| Field | Given | Holds |
|-------|-------|-------|
| `Status` | Always | `used` or `not used` |
| `Answered by` | Always | The person who answered, or the decision the need was inferred from |
| `Service` | When used | Its name |
| `Purpose` | When used | What the project uses it for |
| `Reached by` | When used | How an app reaches it: an address, stdout, a database connection |
| `Configuration` | When it takes any | The variables an app is configured with for it, by name only, per `sds-config/SKILL.md`. Never a value, and never a secret |
| `Interface` | When used | Where its contract is documented: a link, or a path |

A skill that reads a capability MAY require fields of its own, and names them
where it reads them.

```
Status: used
Service: acme-mailer
Purpose: Sends the notifications the specification's decisions call for
Reached by: HTTPS, at EMAIL_URL
Configuration: EMAIL_URL
Interface: https://git.example.com/acme-mailer/README.md
Answered by: Jane Doe
```

- **When it is determined:** `log-aggregator` at initialization, for a service
  and a job, because each writes log records. Any other when the specification
  or the work first needs it, and before any code depends on it.
- **Where it is read:** from the nearest `.sds/services/` above the file
  at hand, as a fact is. In a monorepo the root's file holds for every unit,
  and a unit MAY record its own.
- **What it means:** an app relies on no service its project has not recorded
  as `used`. A call to one follows `sds-api-design/references/service-calls.md`.

## Initialization

Before the first change in a project, read every fact and service its kind
needs:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/read_facts.py
```

It prints each fact as `fact=value` and each service as
`services/{capability}=used` or `=not used`. It exits 0 when every one is
recorded, 1 when one holds a value or field outside its rules, and 2 when one
is missing, including a `log-aggregator` nobody has determined. A missing kind
is settled first: what else is needed depends on it.

1. **Ask the user for every missing fact**, in one question each, offering
   the values the table allows, and **settle every missing service** per
   **Services**. Never guess, and never carry a value over from another
   project: a guessed fact looks right, so nothing flags it.
2. **Record each answer** in its file, at the repository's root unless the
   user names a unit.
3. **Set up what the answer needs**, per the skill the table names: the CI
   file for the git provider, the authentication values for the identity
   provider, the transport's values when an aggregator is used.
4. **Name the stack** in the project's conventions, per **The stack**, where
   they do not name it yet.
5. **Create the missing documents**, per **Documents**.

A run nobody attends, such as an AI task in CI, cannot ask, and cannot write
`.sds/`, which `sds-ci/SKILL.md` protects. It reports each missing fact
or service as not run, and stops before changing anything.

## Changing a fact or a service

A fact or a service changes only when the user says so; a skill never
changes one to suit itself. Rewrite the file, then do what the change needs:

| Change | Then |
|--------|------|
| `project-kind` | Set up what the new kind needs, and take out what only the old one did, per **The kind** |
| `git-provider` | Replace the CI file with the new provider's, and move the protected-path and branch rules, per `sds-ci/SKILL.md` |
| `identity-provider` | Change the authentication values, per `sds-auth/SKILL.md`. Records keep the `user=` values they were written with |
| A service | Set or remove its configuration, and start or stop using it, per the skill that reads it; `log-aggregator`'s is `sds-logging/SKILL.md` |
| `test-order` | Nothing to set up. Work under way finishes in the order it began in; the next unit of work follows the new one |

## Documents

This table is the only place that says where a project's documents go. The
skill that owns a document says what it holds and when it changes, and refers
here for its place: a location written in two skills is two locations the day
one of them changes.

| Name | Document | Where | Created | What it holds |
|------|----------|-------|---------|---------------|
| `specification` | The specification: its README and area files | `/docs/specs/` | At initialization, its README | **The specification set** in `sds-planning/SKILL.md` |
| `questions` | The questions file | `/docs/questions.md` | With the first question | **Questions** in `sds-planning/SKILL.md` |
| `stage-plan` | The stage plan | `/docs/plans/test_plan.md` | With the first stage | **The stage plan** in `sds-planning/SKILL.md` |
| `review-record` | The review record, one folder per reviewer | `/docs/review_findings/{reviewer}/` | At initialization, each README | Part B of `sds-reviewing/SKILL.md` |
| `release-notes` | The release notes, one file per release | `/release-notes/{version}.md` | With each release | `sds-commit/references/release-notes.md` |
| `tests-readme` | The tests README, where the project keeps one | `/tests/README.md` | With the first helper or tier it describes | `sds-testing/SKILL.md` |

- **Each path starts at the unit's directory**: the repository's root, or
  in a monorepo the release unit's directory, per **Release units** in
  `sds-commit/references/release-notes.md`. An app's documents then travel
  with the app.
- **`{reviewer}` is `code-reviewer` or `db-reviewer`**, the two reviewers of
  **Who reviews what** in `sds-reviewing/SKILL.md`, whatever the stack.
- **The review record is kept from the developers and the tester.** The
  project MUST deny both read access to the whole of `/docs/review_findings/`,
  before a review is written there, for the reason **Keeping the sides apart**
  in `sds-reviewing/references/feedback.md` gives.
- **A project that already keeps a document elsewhere MAY leave it there.**
  Its own conventions MUST then name the place, which stands in for the one
  above in every skill, and a review record's read denial covers that place
  instead. It never keeps the same document in both. Release notes are the
  exception: the release checks read them from their place above.

Create what a service is missing, at initialization or when a document is
first needed:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py questions
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py --except review-record
```

1. **Read the project's own conventions first**, for a document it keeps
   elsewhere, and look for one they do not mention. Leave each out with
   `--except`.
2. **Run the script** in the unit's directory, or give it as `--path`. The
   first form creates what the table marks *At initialization*; naming
   `questions` or `stage-plan` creates that one. Each file is the skeleton its
   own skill gives, and a file that exists is never changed.
3. **Set the review record's read denial**, and check it: a developer or
   tester role that tries to read the folder is refused. The script cannot do
   this, and says so.

A created file is a skeleton, not yet a document: whoever owns it replaces
every placeholder before anything relies on it. The script exits 0 when every
document asked for exists, and 2 when it could not run and created nothing:
an unknown name, no software id, or a monorepo's root, which is no service.

## Comments

Every comment in a project's code, in any language, MUST hold:

- **at most 5 lines a block**: a run of lines holding only comments, a block
  comment's delimiter lines included, so a doc comment of 3 lines of text
  fits;
- **at most 30 words a line**.

Module headers and doc comments are comments, and hold to the same limits.

A comment says what the code cannot: why it is the way it is, and which item
or decision it implements, by its id, per **Citing** in
`sds-planning/SKILL.md`. A longer reason belongs in the specification, where
it is decided and kept true; a long comment is skipped by its readers, and
drifts from the code it describes without anyone noticing.

```bash
python ${CLAUDE_SKILL_DIR}/scripts/check_comments.py src
```

It reports each block over 5 lines and each line over 30 words, with its file
and line, and exits 0 when there is none, 1 when there is one, and 2 when a
path does not exist or it knows the language of no file it was given. It reads
the comments of most languages by their file names, and skips strings. It prints
the file types it does not know: the limits hold there too, and are the
review's to check.

## Before handing back

- Every fact and service the work depended on was read, and none was
  guessed.
- Every skill **The kind** gives this project was followed, and none it does not
  need was imposed.
- A service the work needed was determined, then learned, before any code
  depended on it.
- A fact or a service changed only on the user's word, with what the change
  needs done.
- The change's level was settled before the first edit, and still fits what it
  became.
- Every document you wrote is where **Documents** puts it, or where the
  project's own conventions do, and in one place only.
- The comment checker passes on every file you changed.
