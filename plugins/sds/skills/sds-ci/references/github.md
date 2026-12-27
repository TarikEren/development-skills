# GitHub

How a project whose `.sds/git-provider` is `github` carries out
`SKILL.md`. Where a feature depends on the GitHub plan, this says so. A rule
the plan cannot enforce is recorded as a gap in the project's notes, because
nothing else then holds it.

## The CI definition

- Workflows live under `.github/workflows/`. The kit's `sds.yml` is
  copied there at initialization, per `sds-project/SKILL.md`. The protected
  paths include `.github/**`.
- Every workflow sets `permissions: contents: read` at its top, so the
  automatic `GITHUB_TOKEN` reads its repository and writes nothing. A job
  that needs more names it in its own `permissions`; no job on an unreviewed branch does.
- Actions are pinned to a full commit, the release in a comment.
- A pull request's commits are `github.event.pull_request.base.sha..head.sha`.
  A push to main's are `github.event.before..github.sha`, unless `before` is
  all zeros, which is a new branch.

## Runners

- GitHub-hosted runners start each job on a fresh machine, and are the kit's
  default, `runs-on: ubuntu-latest`.
- A self-hosted runner that holds a credential or reaches production is
  registered to one repository, never to the organisation or the enterprise,
  where every repository's workflows can request it. Labels choose among the
  runners a repository can reach; registration decides which those are.

## Secrets

- A repository secret reaches every workflow run from the repository's own
  branches, a pull request's included; a workflow run for a fork's pull
  request gets none.
- A deployment or publishing credential is an **environment secret**, on an
  environment whose deployment branches and tags are limited to release tags.
  Environments on a private repository depend on the plan; where it has none,
  record the gap.
- `SDS_READ_TOKEN` is a fine-grained token with read-only access to the
  contents of the kit's repository, and to nothing else.

## Protected paths, branches and tags

- **`.github/CODEOWNERS`** names people for every protected path, and the
  branch ruleset requires a code owner's review, so such a change reaches
  `main` only with a person's approval.
- **A branch ruleset** on `main` requires a pull request, a person's
  approval and the project's checks, and refuses force pushes and deletion. No
  bot account is in its bypass list. Rulesets on a private repository depend
  on the plan; where it has none, record the gap.
- **A tag ruleset** on `v*` and `*/v*` lets only the people in its bypass
  list create a matching tag; neither a bot account nor the automatic token
  can.
- Verify each rule per **Verifying** in `SKILL.md`.

## Pull requests

- Allow rebase merges or merge commits. A squash merge builds its message by
  concatenating the commits', so it holds every commit's `Change-Id:`; edit
  it as **Merging** in `sds-commit/SKILL.md` requires.
- A heading's anchor is its text in lower case, punctuation removed and each
  space a hyphen: `### R-001 — A defect` is `#r-001--a-defect`.
