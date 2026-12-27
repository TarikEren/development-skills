# Another provider, or none

How a project whose `.sds/git-provider` is `other` or `none` carries out
`SKILL.md`. `other` covers any provider without a page here, whether it hosts
the repository and runs its CI or leaves CI to another system: Bitbucket,
Azure DevOps, Gitea, Forgejo, Jenkins, Buildkite and the rest.

## What the project records

`/.sds/services/git-provider.md` describes it, per **Services** in
`sds-project/SKILL.md`. Its notes answer, from the provider's documentation,
what `github.md` and `gitlab.md` answer for theirs:

| Question | Why it is asked |
|----------|-----------------|
| Which files define the pipeline | They are protected paths, and only people change them |
| How a job is kept from a runner that holds a credential | **Isolating jobs** |
| What a job's automatic token may do | It may read its own repository, and nothing more |
| How a secret is limited to protected branches and tags | **Secrets** |
| How a change to a protected path is held for a person | **Workflow definitions** |
| How `main` and release tags are protected | **Releases and deployment** |

A rule the provider cannot enforce is recorded there as a gap, because nothing
else then holds it.

## The kit's checks

The project kit's `ci/other/sds-checks.sh` runs every check the two CI files
run, on any system with a POSIX shell, git and Python 3.10 or later. It is
copied to the project's root as `sds-checks.sh`, and is a protected path, being
part of the CI definition. The pipeline calls it with full history fetched:

```sh
sh sds-checks.sh range "$BASE" "$HEAD"   # a pull request, or a push to main
sh sds-checks.sh tag "v1.4.0"            # a release tag's pipeline
```

`BASE` is the commit the pull request leaves the main branch at, or what `main`
pointed to before the push, and `HEAD` its tip. `SDS_MAIN` names the main branch
where it is not `origin/main`. The script checks the kit out at the release it
pins, with `SDS_READ_TOKEN` when the repository is private, and stops at a check
that fails.

## No provider

`none` says the repository is hosted nowhere, or somewhere that runs nothing.
There is no pipeline, so **the same checks are run by hand**: the project's own
suites and `sds-checks.sh`, before a branch is merged and before a release is
tagged, on a clean checkout. The person who merges says they ran, in the words
the scripts printed.

Nothing then holds a protected path, a branch or a tag, and the project's notes
record that as one gap. Everything in `SKILL.md` about runners, job tokens and
CI secrets has nothing to apply to, until the project moves to a provider and
its fact changes.
