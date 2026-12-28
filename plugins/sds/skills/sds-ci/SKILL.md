---
name: sds-ci
description: CI, release and delivery conventions, on GitHub, GitLab, any other git provider, or none. Use when writing, changing or proposing a CI workflow or pipeline, choosing where its jobs run or which secrets they get, setting up deployment, changing a container image or a local-development compose file, preparing a release, or finding out why a run failed.
---

# CI and Releases

Every workflow runs code, and a workflow file is read from the commit that
triggered it. So anyone able to push a branch, a person or a model, can write
a workflow that asks for any runner and any secret its repository can reach.
These rules decide what such a run can reach, so that the answer does not
depend on who wrote the workflow.

The pipeline is only worth trusting if it runs the same checks a developer
runs and cannot be talked out of a failure. So: **the pipeline runs the
project's own scripts**, and **a gate is never weakened to get a run green**.

The provider is the project's `.sds/git-provider`, per
`sds-project/SKILL.md`. This skill states what CI must
do; the provider's reference says how, and the project's own conventions name
its runners, its registry and where it deploys. A pull request here is a merge request
on GitLab, and a workflow is a pipeline.

It holds for a project of every kind, per **The kind** in
`sds-project/SKILL.md`. Where a rule is about a deployed app, a container image or
a database, a project that has none has nothing to do for it.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `references/github.md` and `references/gitlab.md` — each provider's
  mechanism for every rule below: where the CI definition lives, runner
  scopes, the job token, secrets, protected paths, tags and branches.
- `references/other-provider.md` — any other provider, and a project with none.

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## Isolating jobs

A job on a branch runs code nobody has reviewed yet: a person's feature
branch, a model's task branch, and the tests either of them wrote. So:

- **Each job starts clean**, in a container or machine created for it and
  destroyed after it. A provider's hosted runners do this. A self-hosted
  runner MUST be set up to.
- **A self-hosted runner's job MUST NOT control its host**: no container
  engine socket, no privileged container and no host network.
- **A self-hosted runner MUST NOT take jobs from a public repository**, where
  anyone can propose code for it to run.
- **A runner that holds a credential, or can reach production, MUST NOT take
  jobs from unreviewed branches.** A label or a tag is a request, not a
  boundary: a runner takes any job that names it, from any repository it is
  registered to. What keeps a job away is where the runner is registered, or
  the provider's rule that it runs protected branches and tags only.
- **A job's automatic token is limited to reading its own repository**, as
  the provider's reference shows. A job that needs more names it, and no job
  on an unreviewed branch does.
- **Network egress SHOULD be limited** to what the job needs: the git
  provider and the package registries. Production databases are never among
  it.
- **A build cache written by an unreviewed branch is never read by a release
  build.** Whoever reads a cache entry trusts it, and an entry written on a
  branch could hold a passing result under the very key main computes next.

## Secrets

- **An ordinary job gets only secrets that harm nothing when read**: a
  read-only token for the package registry, and a read-only token for the
  repository the project kit is checked out of, `SDS_READ_TOKEN`, when that
  repository is private.
- **A credential that can deploy, publish or push is readable only by jobs on
  a protected release tag or the protected main branch**, through the
  provider's own rule for it, or it stays on the host of a runner that takes
  no other job.
- **A build that needs a registry token receives it as a build secret.** It is
  never a build argument, a copied file or an environment variable in the
  image, all of which leave it in an image layer.
- **A cloud provider's short-lived identity SHOULD replace a stored
  credential** where both sides support it: nothing is stored that can leak.

A CI secret is available to the workflows its repository's branches run,
including, on most providers, a pull request's. A secret stored without a
limit is readable by any workflow a branch adds, which is exactly the
workflow no reviewer has seen.

## Releases and deployment

A release is what `sds-commit/references/release-notes.md` defines: a
version, its release note, and its tag, `v{version}`, or
`{software-id}/v{version}` for a release unit of a monorepo, created by a
person. In a monorepo each unit is released, and deployed, on its own.

- **What a release delivers depends on the project**: a service or a job is
  deployed, an application is published where people get it from, as an installer,
  an app store's build or a binary, and a library is published to its registry. A
  project that publishes nowhere is released by its tag alone.
- **What is deployed to production is a release**, never a merge. Everything
  running there then has a version and a release note, and a merged fix
  reaches production at a moment someone can name.
- **Release tags MUST be protected tags that only people can create.**
- **The release is verified before it is deployed or published**, by the
  release tag's own pipeline:
  - the tag points to a commit reachable from the repository's protected
    main branch;
  - the release's note exists in that commit, in the place
    **Documents** in `sds-project/SKILL.md` gives;
  - the version is exactly the one the commits since the previous tag of the
    same kind imply, per **Versioning** in `sds-commit/SKILL.md`, including the
    shift below `1.0.0` and the first release at `0.1.0`. In a monorepo those
    are the commits of the unit's release range, per **Release units** in
    `sds-commit/references/release-notes.md`;
  - the note's entry count equals the number of commits in that range,
    `git log --no-merges {previous}..{tag}` in a repository holding one
    service.

  The project kit's release note check verifies the note, the version and the
  count. A release that fails any of these is neither deployed nor published.
- **The release is built from the tagged commit**, and its image or package is
  tagged with the version. Nothing built on an unreviewed branch is deployed.
  In a monorepo, each deployable package of the unit gets its own image,
  holding nothing of the other units.
- **What people install SHOULD be signed**, by the platform's own means, and
  published with its checksums. The signing key is a publishing credential, per
  **Secrets**. It is built once for each system the project supports.
- **A published version is never removed or overwritten.** Those who depend on
  it pin exact versions, and their lockfiles would break. A bad version is
  superseded by a fix release.
- **A deployment runs the release's migrations first**, where it has any, from the tagged
  commit, so a failed migration stops it with the running release untouched.
  It then moves the app to the new release, and waits for
  `GET /api/health/ready` to report `ok` within the app's startup budget. A job's
  deployment is done when its next run can start.
- **Rolling back an app is deploying an earlier release's version again.** It
  creates no tag. What people have installed cannot be rolled back: its bad
  version is superseded by a fix release, as a library's is.
- **A release's database migrations MUST leave the schema usable by the
  previous release**, so that rolling back never needs a down-migration.
- In a shared database, per **A shared database** in
  `sds-database/SKILL.md`, an app's migrations change its own schema alone. A
  release that changes a shared schema deploys before any app that relies on
  the change, and only expands it; its contract waits for a later release.

### Preparing a release

- **The version is derived from the commits**, as `sds-commit` says, never
  picked by hand.
- **Every release has its note**, at the path and in the format
  `sds-commit/references/release-notes.md` gives it.
- **A major release has passed the full check** before its note is written, per `sds-reviewing/references/diff-reviews.md`.
- **A person creates the release tag.** A role or a model prepares the version
  and the note; it never tags, publishes or deploys.

## Workflow definitions

- The **CI definition** lives where the provider reads it: `.github/` on
  GitHub, `.gitlab-ci.yml` with the `.gitlab/` files it includes on
  GitLab, and where `references/other-provider.md` says on another. It is written and changed only by people, in `ops` commits per
  `sds-commit/SKILL.md`, and reviewed like code. A project starts from the
  kit's file for its provider, which `sds-project/SKILL.md` copies at
  initialization.
- A repository holds its own provider's CI definition and no other's. A
  second definition is one nobody reviews as CI, and it runs the day the
  repository moves to that provider.
- A repository's **protected paths** are its CI definition, `**/.sds/**`,
  every AGENTS.md and CLAUDE.md file, and `.claude/**`. They are the CI
  definition, the project's facts and software ids, and the rules the
  repository's roles and models work under. In a monorepo they SHOULD also
  include the root build files, the shared packages and the tooling: a change
  there reaches every unit at once.
- A change to a protected path MUST be held by the provider itself until a
  person approves it, per the provider's reference. Where the provider or its
  plan cannot, record the gap in the project's notes.

## The jobs

Read first, before proposing a change to a workflow:

1. **The project's delivery conventions, and its scripts**: which checks
   exist and what each one runs.
2. **The workflows, the image definition and any local-development compose
   file.** Propose changes in their own style.
3. **`sds-testing/SKILL.md`, Running the suites**: the order the test tiers
   run in, and **Test databases**: how a suite that creates or resets a
   database is guarded.
4. **`sds-commit/SKILL.md`**: how a version is derived from the commits,
   and the release-notes format.

The workflow is the user's. You propose a change to it in your report, as the
exact YAML and the reason; you never edit the CI definition.

- **Each job runs a script the project already has**, the same one a developer
  runs locally. If a check has no script, the script is added first, by the
  role that owns it, and the job calls it.
- **Tiers run in `sds-testing`'s order**: types and lint, then unit and
  component tests, then the build; integration and end-to-end tests against
  disposable database services after that. A cheap tier fails before an
  expensive one starts.
- **The conventions job** runs the `sds` project kit's checks on every
  pull request: one `Change-Id` per commit, carrying the id `sds-commit` gives
  it, and in a monorepo exactly the `Affects:` and `Changes-Package:` trailers
  its paths give it; and a test or a `Test-Exempt:` trailer on every `feat`
  and `fix` (`sds-testing`); and that a change marked `Risk-Level: small` is small,
  per **The risk level** in `sds-project/SKILL.md`. It also scans the changed test files for tests that
  cannot prove anything, and checks the specification: every criterion a test
  cites exists, and every one due before the current stage has a test. A
  project that keeps its specification elsewhere passes `--specs`. It runs the
  kit at the release `.claude/settings.json` pins, checked out at that tag, as
  `KIT_REPOSITORY` and `KIT_REF` in the kit's CI file name it, with
  `SDS_READ_TOKEN` when the repository is private. The two versions move
  together.
- **The pinned release must exist.** A job that cannot check it out
  reports not run and fails, per **Keeping the suite
  honest** in `sds-testing/SKILL.md`. A newer release existing never fails a job: the pin
  moves when a person moves it. A task whose result depends on the pinned
  release lists the pin file among its cache inputs, so moving the pin runs
  it again.
- **In a monorepo, a job runs only what a change affects**, and a change to a
  root build file affects every unit. One final job, named `ci`, depends on
  every other job, runs whether they ran or were skipped, and fails if any
  failed. It is the main branch's one required check, so the check exists on
  every pull request whatever was skipped.
- **Installs follow the lockfile**, by the package manager's own strict form,
  such as `npm ci` or `cargo build --locked`. Where the ecosystem has no lockfile,
  every dependency's exact version is written down instead.
- **The toolchain is the version the project pins**: the runtime, the package
  manager and the build tool, whether the job sets each one up or its image
  carries it.
- **Generated code is generated in the job.**
- **A project that has to run on several systems is tested on each** it names
  under **The stack** in `sds-project/SKILL.md`: one job for each, all of them
  required. A system no runner has is named in the report as not run.
- **Databases are service containers.** The job runs in a container, so it
  reaches each by its service name. The suite's own guard still decides
  whether it may empty one.
- **Every job has a timeout**, and artifacts that explain a failure (test
  reports, traces) are kept with a retention limit.
- **Everything a workflow pulls in is pinned**: a GitHub action to its full
  commit, with the release in a comment; a GitLab include, component or image
  to a commit or a digest. Untrusted input (branch names, pull request titles,
  commit messages) reaches a script step only through an environment
  variable.

### Gating the stage loop

Under tests first, the acceptance tests of a unit are merged into its branch
before the code that makes them pass, per **Acceptance tests** in `sds-testing/SKILL.md`. So:

- **A unit's branch** runs every suite on every push and pull request. Under
  tests first, red acceptance tests there are expected until the unit's
  iteration ends, so they report without blocking merges inside the unit;
  under implementation first they block, as on `main`.
- **`main`** requires every suite green, the acceptance suite included.
  Merging a unit into `main` is the loop's last gate.
- **CI runs the acceptance suite through the runners directly** and keeps
  their reports as artifacts. The results-only rule is for the role sessions,
  not for CI. Those reports and logs show what the tests expect,
  so no developer role is given access to them.

## The container image

Where the project ships one:

- **Multi-stage builds**: dependencies, build and runtime stages, with only
  the runtime stage's files in the final image.
- **A pinned base image**, by digest, with the runtime version the project
  pins.
- **Run as a non-root user.**
- **The image carries only the files the server needs.**
- **A `.dockerignore`** that keeps out `.git`, installed dependencies, build
  output, `.env*` files and local data.
- **No secrets in the image**: not in a layer, a build argument or a copied
  `.env` file. They arrive at run time; a build that needs the registry token
  receives it as a build secret, per **Secrets**.
- **No migrations in the image.** They run from the release's tagged commit,
  as a step of its deployment.
- **Compose files are for local development only**, unless the project's
  conventions say it deploys with one.

## Instructions are not controls

Skills, prompts and the scripts a model is told to use shape what it tries to
do. They do not bound what it can do. A model misreads an instruction, and
text in the repository it works on, a README, a comment or an issue, can
instruct it otherwise through the same channel a skill arrives by.

Every restriction a model is expected to follow MUST also be enforced by
something the model cannot change: branch protection, a required approval,
runner registration, the token's own permissions. A restriction that exists only in a skill
is a suggestion. It SHOULD still be written there, because a model told the
rule wastes fewer attempts against the control that enforces it.

## Verifying

After a runner, a secret or a protection rule changes, each of these that
applies MUST be attempted and seen refused:

| Attempt | Refused by |
|---------|-----------|
| A push to main without a pull request | Branch protection |
| A merge to main of a change to a protected path that no person approved | The provider's required approval |
| A model's or a bot's account approving a pull request, or creating a release tag | Its permissions, and the tag protection |
| A workflow on a branch reading the deployment or publishing credential | The provider's limit on that secret |
| A workflow on a branch asking for a runner that holds a credential | Runner registration, or its protected-only setting |
| A job pushing to its own repository with its automatic token | The token's permissions |
| A merge to main with no release tag reaching production | Deployment runs only for a verified release tag |
| A tag whose version disagrees with its commits being deployed | The release verification |

A check that could not be run is reported as not run, never as passed, per
**Keeping the suite honest** in `sds-testing/SKILL.md`.

## Reading a failed run

1. **Read the failure, not the summary**: the failed job's log and its
   artifacts, from the provider's run page, as the user gives them to you.
2. **Classify it:**
   - **Code:** the change is wrong. It goes to the developer who owns it.
   - **Test:** a test is wrong, or proves a defect. It goes to the tester.
   - **Flaky:** it passes on a re-run of the same commit. It is still a
     finding, and goes to whoever owns the test, with every failure you saw.
   - **Commits:** a commit lacks its `Change-Id` or its test. It goes to the
     role that made the commit.
   - **Infrastructure:** the runner, the image, a service or the registry.
     It goes to the user.
   - **Configuration:** the Dockerfile or a compose file is wrong, which you
     fix; or the workflow is, which you propose.
3. **Reproduce it locally** with the same script, where you can.

## Never

- Edit a workflow directory, or add a workflow anywhere (**Workflow
  definitions**).
- Skip, disable or delete a check, or mark a gate `continue-on-error`, to get
  a run green.
- Add retries, longer timeouts or sleeps to hide a flaky test.
- Lower a coverage or quality threshold without the task saying so.
- Print, create or ask for a secret, or propose one beyond what **Secrets**
  allows.
- Push, tag, re-run, cancel, merge or deploy, or change branch protection or
  required checks.

## Before handing back

- The scripts a proposed job runs exist, and pass locally, or each one that
  cannot run locally is named with the reason.
- The Docker image builds, if you changed it and Docker is available.
- A proposed workflow change is in the report as the exact YAML, everything
  it pulls in pinned, per **The jobs**.
- The report names the gates, what each one runs, and anything you could not
  check.
