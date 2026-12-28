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
  lines, added and removed, outside tests, prose, lockfiles and generated files.

A commit that changes a high-risk path and does not say it is high-risk is
noted, not failed, and so is a range that holds small commits beside others.
Whether a change alters who may do what, or a rule nobody wrote down, is the
review's to say: this check cannot.
"""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath

from change_id import repo_root
from check_tests import changes, exemption, is_test, read_patterns
from commit_msg import RISK_LEVELS, SUBJECT, clean, paragraphs
from exemptions import git, is_generated, is_prose
from units import predates_monorepo

PATHS_FILE = Path(".sds") / "high-risk-paths"
SMALL_LINES = 50
SPECIFICATION = "docs/specs"
# Stored data, who may do what, and what holds the project to its own rules.
HIGH_RISK = ("migrations/*", "auth/*", ".github/workflows/*", ".github/actions/*",
             ".gitlab-ci.yml", ".gitlab/*", "sds-checks.sh", ".sds/*", ".claude/*", ".githooks/*")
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


def product_lines(root: Path, sha: str, changed, patterns: list[str]) -> int:
    """The changed lines that count towards the limit of a small change."""
    counts = line_counts(root, sha)
    total = 0
    for before, after in changed:
        path = after or before or ""
        name = PurePosixPath(path).name
        if (is_test(path, patterns) or is_prose(path) or name in LOCKFILES
                or name.endswith(".lock")
                or is_generated(root, sha if after else f"{sha}^", path)):
            continue
        total += counts.get(path, 0)
    return total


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
        lines += product_lines(root, sha, changed, tests)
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
        failures += [f"{where}: is not small: {reason}" for reason in why]
    if lines > SMALL_LINES:
        failures.append(f"the small commits of {revisions} change {lines} lines together, and a "
                        f"small change has at most {SMALL_LINES}")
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
