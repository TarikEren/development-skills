#!/usr/bin/env python3
"""Check that a change marked small is small, per The risk level in sds-project.

    python check_levels.py --range A..B [--specs DIR]

A commit whose final paragraph carries Risk-Level: small skips most of the
process, so the claim is held to what can be measured:

- it is no feature, unless Test-Exempt: config says it changes only a value,
  which check_tests.py verifies, and no breaking change;
- it changes no specification, though a docs commit that does is only noted,
  because correcting its wording changes no rule;
- it changes no high-risk path: the ones below, and the project's own in
  .sds/high-risk-paths, one glob a line, which add to them;
- with every other small commit of the range, it changes at most SMALL_LINES
  lines, added and removed, outside tests, prose, lockfiles and generated files;
- under Test-Exempt: config, it changes no number the specification states, such
  as a limit, unless to another that it states. A number of one or two digits is
  only noted, because a specification holds it for many reasons, and so is any
  number a commit with a test, or another exemption, changes.

A commit that changes a high-risk path and does not say it is high-risk is
noted, not failed, and so is a range that holds small commits beside others.
A range with small commits is told when the
project has no .sds/high-risk-paths: the code that reads stored data has no usual
place, so only that file can name it. Whether a change alters who may do what, or
a rule nobody wrote down, is the review's to say: this check cannot.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path, PurePosixPath

from change_id import repo_root
from check_tests import changes, exemption, is_test, read_patterns
from commit_msg import RISK_LEVELS, SUBJECT, clean, paragraphs
from exemptions import content, git, is_generated, is_prose
from units import predates_monorepo

PATHS_FILE = Path(".sds") / "high-risk-paths"
SMALL_LINES = 50
SPECIFICATION = "docs/specs"
# Stored data, who may do what, and what holds the project to its own rules.
HIGH_RISK = ("migrations/*", "auth/*", ".github/workflows/*", ".github/actions/*",
             ".gitlab-ci.yml", ".gitlab/*", "sds-checks.sh", ".sds/*", ".claude/*", ".githooks/*")
# A number of its own, and not part of an id, a name or another number.
STATED = re.compile(r"(?<![\w.])(?<![A-Za-z]-)\d+(?:[,_]\d{3})*(?![\w]|[.,]\d)")
SHORT = 2  # digits
LOCKFILES = {"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "bun.lockb", "go.sum",
             "go.work.sum", "Package.resolved", "gradle.lockfile"}


def high_risk_paths(root: Path) -> list[str]:
    """The built-in globs and the project's own, which can only add to them."""
    path = root / PATHS_FILE
    own = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [*HIGH_RISK, *(line.strip() for line in own
                          if line.strip() and not line.strip().startswith("#"))]


def level(message: str) -> str | None:
    """The level a message names in its final paragraph, if a known one."""
    blocks = paragraphs(clean(message))
    for line in blocks[-1] if len(blocks) > 1 else []:
        if line.startswith("Risk-Level:"):
            value = line.partition(":")[2].strip()
            return value if value in RISK_LEVELS else None
    return None


def line_counts(root: Path, sha: str) -> dict[str, int]:
    """The lines a commit adds and removes in each file, by its new name; a binary has none."""
    fields = iter(git(root, "diff-tree", "--root", "--no-commit-id", "--numstat", "-r", "-M", "-z",
                      sha).split("\0"))
    counts = {}
    for field in fields:
        if not field:
            continue
        added, removed, path = field.split("\t", 2)
        if not path:  # a moved file: its old name, then its new one
            next(fields)
            path = next(fields)
        counts[path] = 0 if added == "-" else int(added) + int(removed)
    return counts


def is_specification(path: str, place: str) -> bool:
    return f"/{place.strip('/')}/" in f"/{path}"


def product_files(root: Path, sha: str, changed, patterns: list[str]) -> list[str]:
    """The changed files whose lines count towards the limit of a small change."""
    found = []
    for before, after in changed:
        path = after or before or ""
        name = PurePosixPath(path).name
        if (is_test(path, patterns) or is_prose(path) or name in LOCKFILES
                or name.endswith(".lock")
                or is_generated(root, sha if after else f"{sha}^", path)):
            continue
        found.append(path)
    return found


def numbers(text: str) -> set[str]:
    return {re.sub(r"[,_]", "", number) for number in STATED.findall(text)}


def stated_values(root: Path, sha: str, files: list[str], specs: str) -> list[tuple[str, str]]:
    """Each number a commit takes out of the product's files that the specification
    states, and where. None when what replaces it is stated too, as a correction is."""
    if not files:
        return []
    diff = git(root, "show", "--format=", "--unified=0", "--no-color", "--no-ext-diff",
               "--no-renames", sha, "--", *(f":(literal){path}" for path in files))
    removed, added = (numbers("\n".join(line[1:] for line in diff.splitlines()
                                        if line.startswith(sign) and not line.startswith(sign * 3)))
                      for sign in "-+")
    stated: dict[str, str] = {}
    for path in git(root, "ls-tree", "-r", "-z", "--name-only", sha).split("\0"):
        if is_specification(path, specs) and is_prose(path):
            for count, line in enumerate(content(root, sha, path).splitlines(), 1):
                for number in numbers(line):
                    stated.setdefault(number, f"{path}:{count}")
    gone, new = removed - added, added - removed
    if new and new <= stated.keys():
        return []
    return [(number, stated[number]) for number in sorted(gone & stated.keys())]


def findings(root: Path, revisions: str,
             specs: str = SPECIFICATION) -> tuple[list[str], list[str], int]:
    """(failures, notices, commits checked) for the non-merge commits in range."""
    tests = read_patterns(root)
    risky = high_risk_paths(root)
    failures: list[str] = []
    notices: list[str] = []
    checked = small = lines = 0
    log = git(root, "log", "--no-merges", "--format=%H%x00%B%x1e", revisions)
    for record in filter(str.strip, log.split("\x1e")):
        sha, _, body = record.strip("\n").partition("\x00")
        if predates_monorepo(root, sha):
            continue
        checked += 1
        subject = body.splitlines()[0] if body else ""
        where = f"{sha[:10]} {subject}"
        claimed = level(body)
        changed = changes(root, sha)
        paths = sorted({path for pair in changed for path in pair if path})
        exposed = [path for path in paths if is_test(path, risky) and not is_prose(path)]
        if claimed != "small":
            if exposed and claimed != "high":
                notices.append(f"{where}: changes {', '.join(exposed)}, a high-risk path, without "
                               "Risk-Level: high: the review decides whether it is")
            continue
        small += 1
        files = product_files(root, sha, changed, tests)
        counts = line_counts(root, sha)
        lines += sum(counts.get(path, 0) for path in files)
        parsed = SUBJECT.match(subject)
        kind = parsed["type"] if parsed else ""
        why = []
        if kind == "feat" and exemption(body) != "config":
            why.append("it is a feat, and only one that changes a value, "
                       "Test-Exempt: config, can be small")
        if parsed and parsed["breaking"]:
            why.append("it is a breaking change")
        if exposed:
            why.append(f"it changes {', '.join(exposed)}, a high-risk path")
        specified = [path for path in paths if is_specification(path, specs)]
        if specified and kind == "docs":
            notices.append(f"{where}: is small and changes {', '.join(specified)}: only its "
                           "wording may change")
        elif specified:
            why.append(f"it changes the specification, {', '.join(specified)}")
        for number, place in stated_values(root, sha, files, specs):
            if exemption(body) == "config" and len(number) > SHORT:
                why.append(f"it changes {number}, which {place} states, so this is a rule and no "
                           "configuration value")
            else:
                notices.append(f"{where}: changes {number}, which {place} states: if that is the "
                               "same value, a rule changes and it is not small")
        failures += [f"{where}: is not small: {reason}" for reason in why]
    if lines > SMALL_LINES:
        failures.append(f"the small commits of {revisions} change {lines} lines together, and a "
                        f"small change has at most {SMALL_LINES}")
    if small and not (root / PATHS_FILE).is_file():
        notices.append(f"this project has no {PATHS_FILE.as_posix()}, so no check knows which code "
                       "reads stored data or takes money: the review asks whether a small commit "
                       "touches it")
    if small and small < checked:
        notices.append(f"{small} of {checked} commits are small: a change has one level, the "
                       "highest any of its commits needs")
    return failures, notices, checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that a change marked small is small.")
    parser.add_argument("--range", required=True, metavar="A..B",
                        help="the revision range to check, the whole change")
    parser.add_argument("--specs", default=SPECIFICATION,
                        help="where a service keeps its specification, when its conventions "
                             "name another place")
    parser.add_argument("--root", type=Path,
                        help="repository root (default: the enclosing git repository)")
    args = parser.parse_args(argv)
    failures, notices, checked = findings(args.root or repo_root(Path.cwd()), args.range,
                                          args.specs)
    for notice in notices:
        print(f"note: {notice}")
    for failure in failures:
        print(f"{failure} (see The risk level in sds-project)")
    print(f"FAIL - {len(failures)} problems with the risk levels of {args.range}" if failures
          else f"{checked} commits in {args.range} pass the risk level check")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
