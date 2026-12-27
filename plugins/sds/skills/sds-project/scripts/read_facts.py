#!/usr/bin/env python3
"""Read a project's recorded choices: its facts and its services, under .sds/.

    python read_facts.py [--path DIR] [NAME ...]

A NAME is a fact, such as test-order, or a service, as services/{capability}.
Each is read from the nearest .sds/ above DIR (the working directory by
default), never past the repository's root, per sds-project/SKILL.md. Unless
some are named, it reads every fact and service the project's kind needs, and
every other one recorded. A release unit's kind is its own: it is never taken
from the monorepo's root.

A fact prints as fact=value. A service is .sds/services/{capability}.md,
whose opening Key: value lines say whether it is used, and, when it is, what
was learned about it; it prints as services/{capability}=used or =not used.

It exits 0 when everything read is valid, 1 when something holds a value or
field outside the rules, and 2 when something is missing or a name is neither:
a missing fact or service is asked of the user, never guessed. It needs only
the standard library.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SOFTWARE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Each fact and its allowed values; None means a format instead of a list.
FACTS: dict[str, tuple[str, ...] | None] = {
    "software-id": None,
    "project-kind": ("service", "job", "application", "library", "other", "monorepo"),
    "git-provider": ("github", "gitlab", "other", "none"),
    "identity-provider": ("entra-id", "keycloak", "other", "none"),
    "test-order": ("tests-first", "implementation-first"),
}
KIND = "project-kind"
# The facts and services only some kinds need, per **The kind** in SKILL.md.
NEEDED_BY = {
    "identity-provider": ("service", "job", "application"),
    "log-aggregator": ("service", "job"),
}
# Whose value other names a provider that its service file describes.
DESCRIBED = ("git-provider", "identity-provider")
# Read when recorded, and never reported missing: without it the zone is UTC.
TIME_ZONE = "time-zone"
OFFSET = re.compile(r"^(?:UTC|[+-](?:0\d|1[0-4]):[0-5]\d)$")

CAPABILITY = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
SCHEMA = re.compile(r"^[a-z][a-z0-9_]*$")
FIELD = re.compile(r"^([A-Z][A-Za-z ]*?):\s*(.*?)\s*$")
STATUS = ("used", "not used")
WHEN_USED = ("Service", "Purpose", "Reached by", "Interface")
# The fields a capability adds when it is used, each with its allowed values;
# None means any text.
ADDED: dict[str, dict[str, tuple[str, ...] | None]] = {
    "log-aggregator": {"Delivery": ("collected", "pushed"), "Retention": ("meets", "short")},
    "database": {"Shared": ("yes", "no")},
    "identity-provider": {"Issues": ("tokens", "sessions"), "Principal key": None},
}


def repository_root(start: Path) -> Path | None:
    """The nearest directory at or above start holding .git, if any."""
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder
    return None


def find(name: str, start: Path) -> Path | None:
    """The nearest .sds/{name} at or above start, never past the root."""
    root = repository_root(start)
    for folder in (start, *start.parents):
        candidate = folder / ".sds" / name
        if candidate.is_file():
            return candidate
        if folder == root:
            return None
    return None


def find_kind(start: Path) -> Path | None:
    """The kind's file, unless a release unit lies between it and start: the unit's
    own kind is then missing, and the one above is the monorepo's."""
    kind, unit = find(KIND, start), find("software-id", start)
    if kind and unit and kind.parent != unit.parent and kind.parent.parent in unit.parents:
        return None
    return kind


def kind_of(start: Path) -> str | None:
    """The project's kind, when it is recorded and valid."""
    path = find_kind(start)
    value = path.read_text(encoding="utf-8").strip() if path else None
    return value if value in FACTS[KIND] else None


def is_needed(name: str, kind: str | None) -> bool:
    """Whether a kind of project needs a fact or a service. Nothing that depends on
    the kind is asked before the kind is known."""
    return name not in NEEDED_BY or kind in NEEDED_BY[name]


def capabilities(start: Path, kind: str | None) -> list[str]:
    """Every capability a services file above start names, and the ones needed."""
    root = repository_root(start)
    found = {"log-aggregator"} if is_needed("log-aggregator", kind) else set()
    for fact in DESCRIBED:
        path = find(fact, start)
        if path and path.read_text(encoding="utf-8").strip() == "other":
            found.add(fact)
    for folder in (start, *start.parents):
        services = folder / ".sds" / "services"
        if services.is_dir():
            found |= {path.stem for path in services.glob("*.md")}
        if folder == root:
            break
    return sorted(found)


def problem(fact: str, value: str) -> str | None:
    if fact == TIME_ZONE:
        return None if OFFSET.match(value) else "is neither UTC nor a fixed offset such as +03:00"
    allowed = FACTS[fact]
    if allowed is None:
        if len(value) > 63 or not SOFTWARE_ID.match(value):
            return "is not a software id: lowercase words joined by '-', at most 63 characters"
        return None
    if value not in allowed:
        return f"is not one of {', '.join(allowed)}"
    return None


def fields(text: str) -> tuple[dict[str, str], list[str]]:
    """The opening Key: value lines, up to the first blank line, and any malformed ones."""
    found: dict[str, str] = {}
    wrong = []
    for line in text.strip().splitlines():
        if not line.strip():
            break
        match = FIELD.match(line)
        if not match:
            wrong.append(f"{line.strip()!r} is not a 'Key: value' line")
        elif match.group(1) in found:
            wrong.append(f"{match.group(1)} is given twice")
        else:
            found[match.group(1)] = match.group(2)
    return found, wrong


def service_problems(capability: str, found: dict[str, str]) -> list[str]:
    wrong = []
    status = found.get("Status")
    if capability in DESCRIBED and status == "not used":
        wrong.append(f"a {capability} that is not used is the fact {capability}=none")
    if status not in STATUS:
        wrong.append(f"Status {status!r} is not one of {', '.join(STATUS)}")
    if not found.get("Answered by"):
        wrong.append("Answered by is missing: the person, or the decision it was inferred from")
    if status != "used":
        return wrong
    for name in WHEN_USED:
        if not found.get(name):
            wrong.append(f"{name} is missing, which a used service needs")
    for name, allowed in ADDED.get(capability, {}).items():
        if allowed is None:
            wrong += [] if found.get(name) else [f"{name} is missing, which {capability} needs"]
        elif found.get(name) not in allowed:
            wrong.append(f"{name} {found.get(name)!r} is not one of {', '.join(allowed)}")
    # A shared database names the one schema the app owns, per sds-database.
    if capability == "database" and found.get("Shared") == "yes":
        if not SCHEMA.match(found.get("Schema", "")):
            wrong.append(f"Schema {found.get('Schema')!r} is not a schema name: "
                         "lowercase letters, digits and '_', which a shared database needs")
    return wrong


def read_service(capability: str, start: Path) -> tuple[str, str]:
    """('ok', status), ('invalid', problems) or ('missing', advice) for one service."""
    path = find(f"services/{capability}.md", start)
    if path is None:
        return "missing", (f"services/{capability}: missing - determine whether the project "
                           "needs it, from its specification or by asking the user, and record "
                           f"the answer in .sds/services/{capability}.md")
    found, wrong = fields(path.read_text(encoding="utf-8"))
    wrong += service_problems(capability, found)
    if wrong:
        return "invalid", "\n".join(f"services/{capability}: {w}, in {path}" for w in wrong)
    return "ok", f"services/{capability}={found['Status']}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read a project's facts and services under .sds/.")
    parser.add_argument("--path", type=Path, default=Path.cwd(),
                        help="where to read from: a file or folder of the project")
    parser.add_argument("names", nargs="*",
                        help=f"facts ({', '.join(FACTS)}) or services/{{capability}}")
    args = parser.parse_args(argv)

    start = args.path.resolve()
    if start.is_file():
        start = start.parent
    facts, services, unknown = [], [], []
    for name in args.names:
        capability = name.removeprefix("services/")
        if name == capability:
            if name in FACTS or name == TIME_ZONE:
                facts.append(name)
            else:
                unknown.append(f"{name} is not a fact: {', '.join(FACTS)}")
        elif CAPABILITY.match(capability):
            services.append(capability)
        else:
            unknown.append(f"{capability!r} is not a capability: lowercase words joined by '-'")
    if unknown:
        print(f"NOT RUN - {'; '.join(unknown)}")
        return 2
    if not args.names:
        kind = kind_of(start)
        facts = [fact for fact in FACTS if is_needed(fact, kind) or find(fact, start)]
        services = capabilities(start, kind)
        if find(TIME_ZONE, start):
            facts.append(TIME_ZONE)

    missing = invalid = 0
    for fact in facts:
        path = find_kind(start) if fact == KIND else find(fact, start)
        if path is None and fact == TIME_ZONE:
            print("time-zone=UTC")
            continue
        if path is None:
            print(f"{fact}: missing - ask the user, and record the answer in .sds/{fact}")
            missing += 1
            continue
        value = path.read_text(encoding="utf-8").strip()
        wrong = problem(fact, value)
        if fact == KIND and value == "monorepo" and path.parent.parent != repository_root(start):
            wrong = "is the kind of a repository's root alone: record what this unit is"
        if wrong:
            print(f"{fact}: {value!r} in {path} {wrong}")
            invalid += 1
        else:
            print(f"{fact}={value}")
    for capability in services:
        outcome, text = read_service(capability, start)
        print(text)
        missing += outcome == "missing"
        invalid += outcome == "invalid"
    return 2 if missing else 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
