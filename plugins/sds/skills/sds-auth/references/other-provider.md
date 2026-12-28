# Another provider, or none

How a project whose `.sds/identity-provider` is `other` or `none` carries out
`SKILL.md`. `other` covers a provider these skills have no page for: another
OpenID Connect provider, a directory such as LDAP, or accounts the app keeps
itself.

## What the project records

`/.sds/services/identity-provider.md` describes it, per **Services** in
`sds-project/SKILL.md`, with two fields more:

| Field | Holds |
|-------|-------|
| `Issues` | `tokens`, when each request carries a signed token an app verifies itself, or `sessions`, when it carries an identifier the app looks up |
| `Principal key` | The value a person or an app is stored, compared and logged under: a claim's name, or the account's id. Never an email address or a user name, which change and are given to somebody else. Where it is not a lowercase UUID, a log record carries the one the app gives, per **An app's own users** in `credentials.md` |

Accounts the app keeps itself are a provider too: `Service` names the framework
or library that keeps them. An app that signs people in elsewhere and then keeps
its own session has `sessions`: what a request carries is what an app checks.

## A provider that issues tokens

`credentials.md` holds in full. Its page is the provider's own documentation,
and the notes in `/.sds/services/identity-provider.md` answer what `entra-id.md`
and `keycloak.md` answer for theirs:

- which claim holds the principal key, the roles, the scope and the calling
  client, where a name differs from `credentials.md`'s;
- which claims tell an app's token from a person's;
- how the provider keeps a role assignable to people only, or to apps only;
- how a person without any of the app's roles is refused.

Where the provider cannot meet a rule, that is a deviation, recorded as a
decision per **Which rule wins** in `sds-project/SKILL.md`. A provider whose
access tokens an app cannot read, so that each is sent back to be checked, is
the common one: the expiry then comes from the provider's answer, and
`AUTH-5500` is returned whenever it cannot be reached.

## Sessions

The principals, the roles, the order of the checks and the codes stay as
`SKILL.md` gives them. What carries the credential changes:

- **A session's identifier travels in a cookie**, which takes the place of the
  `Authorization` header for a person in a browser. It MUST be `HttpOnly`,
  `Secure` and `SameSite=Lax` or `Strict`. An app that calls another still
  presents its credential in the header.
- **The identifier is random, at least 128 bits, and says nothing.** The server
  keeps what it stands for, and issues a new one when a person signs in, so an
  identifier planted before then is worth nothing.
- **A browser sends a cookie whoever asked it to**, so every request that
  changes something MUST be shown to come from the app's own pages: by its
  `Origin`, which is step 7 and `PERM-4153`, or by the framework's own
  request-forgery token, whose failure takes the same code.
- **Signing out, disabling an account and changing a password each end its
  sessions** at the server. The revocation window of `credentials.md` is then
  zero, which is the one advantage sessions have.
- **Passwords are hashed by the framework's or a maintained library's
  memory-hard function**, such as Argon2id or scrypt, never by code written for
  the project. A project SHOULD prefer a provider to keeping passwords.
- **Roles are read from the server's own record of the account**, on every
  request, and `operator` is one of them, held by people only. That record is
  the single source `credentials.md` asks for.

| Step | With a session |
|------|----------------|
| 2, `AUTH-4100` | No session cookie |
| 3, `AUTH-4103` | A cookie that is not in the form the app issues |
| 4, `AUTH-4102` | A session past its lifetime. The server keeps an ended session's identifier for as long as it can tell the two apart |
| 5, `AUTH-4101` | No such session, or its account is disabled |
| 6, `AUTH-5500` | The session store is a service of its own, and cannot be reached. An app that keeps them in its database answers as **Database failures** in `sds-logging/references/code-prefixes.md` says |

An operator's tool that is no browser signs in as `credentials.md` says, or is
given a credential the app issues to one account, with an expiry, sent as
`Authorization: Bearer`.

None of the `AUTH_*` variables of `credentials.md` that name an issuer apply.
Those the framework needs, such as the key its cookies are signed with, are
declared per `sds-config/SKILL.md`, and are secrets.

## No provider

`none` says nobody signs in, and no app calls this one as itself: a tool on one
person's machine, a public read-only site, or a service only its own host can
reach.

- **Every endpoint of the app's own is public.** The specification says so for
  each, and an endpoint that changes something for anyone who can reach it is a
  question for the user, not a default.
- **The operator endpoints still exist, and refuse everyone**: nobody can be an
  operator, so `GET /api/health` and `GET /api/admin/logs` answer 401 with
  `AUTH-4100`, or `AUTH-4101` when a token is sent. No one could have issued it,
  so it is refused whatever it looks like. Serving them unprotected would hand every record to whoever found the
  address.
- **The people who run it read the health report and the records on its
  host**, or in the log aggregator.
- **The conformance check is run with `--no-operator`**, which checks that
  refusal in place of what an operator would be answered.

The day somebody has to sign in, the fact changes first, per **Changing a fact
or a service** in `sds-project/SKILL.md`.
