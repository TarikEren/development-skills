---
name: sds-config
description: Configuration conventions. Use when adding, reading or validating a configuration value, an environment variable or a secret, or deciding what an app does when one is missing or unusable.
---

# Configuration

Configuration is what changes between deployments of an app while its code
stays the same: connection strings, credentials, endpoints, and the empirical
values the other `sds-*` skills let an app override. Two things make it an
concern beyond one codebase. Whoever starts an app, a load balancer or a
person, trusts it to say when it cannot work, which an app running on a
configuration it cannot use breaks. And a secret that leaks out of one app's
configuration is everyone's incident.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## By kind

What this skill asks for depends on the project's kind, per **The kind** in
`sds-project/SKILL.md`:

| Kind | Configuration comes from | An unusable value |
|------|--------------------------|-------------------|
| `service` | The environment, or what its platform supplies instead | It never reports ready, per **When it is validated** |
| `job` | The same | The run fails before any work |
| `application` | Its command line, its environment, its settings file and the settings a person changes in it. The project documents which wins | It says which value is wrong and what would be right. A command then exits with a non-zero status; a program with a screen offers the setting to correct, or its default |
| `library` | Its caller, as arguments. It MUST NOT read the environment or a file its caller did not name | It is refused where it is passed in, by the language's usual error |
| `other` | Whatever its tools read | Its own check fails before anything is applied |

A library that reads the environment gives the program using it a setting that
program does not know it has, and two users of the library in one process cannot
differ.

The `CFG-*` codes are for a project that writes log records, and the rest of
this skill holds for every kind that reads configuration. A program on a
person's device holds no secret of the project's: whoever has the program has
the secret. It uses the person's own credentials, kept in the system's
credential store where it has one.

## One module

An app MUST read its configuration in one module. It reads the sources its kind
has, per **By kind**, validates every value against a
schema, and exports typed values, or
checked ones where the language has no types. No other code reads those
sources.

A value read in five places is validated in none of them, and a rename
reaches four. One module is where a reviewer sees everything the app depends
on, and the only place each value's type is decided.

## When it is validated

Every value MUST be validated at startup, before the app does any work. In a
service, that is before it reports ready:

- A required value that is absent is `CFG-5000`, and a value present but
  unusable is `CFG-5001`. Both are `FATAL`, per **Derived attributes** in
  `sds-logging/references/code-prefixes.md`.
- While either holds, the app MUST NOT report ready: `GET /api/health/ready`
  answers 503 with the body `status` `fail`, per
  `sds-api-design/references/standard-api-endpoints.md`. Configuration does
  not recover by itself, so it is a failure, not `not-ready`.

A component that runs only inside jobs has no readiness probe, per
`sds-api-design/references/standard-api-endpoints.md`. While either code
holds, it does no work: it writes the `FATAL` record and fails its run, so the
failed job is what reports it.

Validation MUST NOT be deferred to first use. Where a framework's build step
loads the code without the runtime configuration, as some web
frameworks' builds do, the values are validated when the process starts: not at build time, where they
are absent, and not on the first request that needs one. Deferred, a startup
`FATAL` becomes one failed request hours later, on one code path, while the
probe has been reporting ready all along.

## Declaring every value

Every value the app reads MUST be listed in an example file committed with the
code, such as `.env.example`, a sample settings file or the platform's
equivalent, marked required or
optional, and with no real value. It is the one place a person setting up a
deployment learns what the app needs; a value missing from it is found only
when the app refuses to start. An application lists what a person can set in its
help or its manual instead.

## Secrets

A credential, a key, or a connection string carrying a password is a secret.
A secret:

- MUST NOT be committed, the example file included.
- MUST NOT appear in a log record, an error `message`, a `details` entry or a
  health response; see the forbidden list in `sds-logging/SKILL.md`. A failed
  validation names the variable, never its value.
- MUST NOT reach a browser or a client bundle. A variable a framework exposes
  to the client by its name, such as one with a `PUBLIC_` prefix, never
  carries one. The same holds for anything built into a program people install.

## Test-only settings

A setting that opens a test seam, such as the key a test sign-in is checked
with, MUST be refused in production: the app fails at startup with
`CFG-5001`. A production app that started with one set would accept identities
nobody issued. The seams themselves are in `sds-testing/SKILL.md`.

## Overriding an empirical value

The values the other skills call empirical are configuration: timeouts,
attempt counts, breaker thresholds, the 60 seconds before `DB-5501` is
`FATAL`, a request body limit. An app that overrides one MUST record the
override and its reason where its configuration lives, per
`sds-api-design/references/service-calls.md`, which is in this module, beside
the value.

## Names other skills fix

The lowest severity an app logs is configuration under the name
`sds-logging/SKILL.md` gives it, `LOG_LEVEL`, so an operator can change it on
any app without first finding what that app calls it.

Authentication values take the names in `sds-auth/references/credentials.md`,
**Configuration**, and the log transport's values take the names in
`sds-logging/SKILL.md`, **Transport**.

## Not configuration

The software id is not configuration. It is allocated once, never changed, and
read from the nearest `.sds/software-id` above the app's code, per
`sds-logging/references/log-record.md`.
An environment variable would let one deployment change it, which severs that
deployment's records from every record the app wrote before.

## Tests

The cases a service's or a job's tests MUST contain for these rules are the
Configuration table in `sds-testing/references/contract-tests.md`. Any other kind
tests its row of **By kind**: a missing value, an unusable one, and for an
application which source wins.
