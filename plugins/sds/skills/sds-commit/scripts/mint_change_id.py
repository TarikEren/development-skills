#!/usr/bin/env python3
"""Mint a change identifier for a commit's Change-Id trailer.

    python mint_change_id.py [--root DIR]

Prints {software-id}-{timestamp}-{random}, e.g.
sds-20261002T131500Z-4c1e, in the format
references/release-notes.md defines. The timestamp is UTC,
ending in Z, unless .sds/time-zone at the root names a fixed offset such as
+03:00; it then has no suffix. Run it from anywhere inside the repository the commit belongs
to, after staging the commit.

The software id is read from .sds/software-id, where
sds-logging/references/log-record.md says it is stored. It is never written
into this script and never guessed: this script ships with the plugin and
runs for every project, so a built-in id would label every other project's
commits as one project's. When a file it needs is missing, empty or
malformed the script exits non-zero and says so — ask for the id, write it
there, and run again.

In a repository holding one service, the id is the one at the root. In a
monorepo, whose release units each hold their own id below the root, the
script works out which units the staged changes affect, per **Release units**
in references/release-notes.md: from pnpm's workspace, and from each unit's own
.sds/depends-on, which a unit pnpm knows nothing of has to have. It mints with that unit's id when they
affect exactly one, and otherwise with the monorepo's id from the root,
printing after it the Affects: and Changes-Package: trailers the commit
carries, one per line.

Minting is local by rule and makes no network call. The four random hex
characters keep two identifiers minted in the same second distinct.
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import NamedTuple

# SoftwareId in sds-api-design/references/openapi.yaml.
SOFTWARE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SOFTWARE_ID_MAX = 63
# A fixed offset rather than a named zone: it never shifts or repeats an hour.
OFFSET = re.compile(r"^(?P<sign>[+-])(?P<hours>0\d|1[0-4]):(?P<minutes>[0-5]\d)$")
# {software-id}-{YYYYMMDDTHHMMSS}-{four or more random characters}. A Z marks
# a UTC time; without one the time is in the project's own offset.
CHANGE_ID = re.compile(
    r"^(?P<software_id>[a-z0-9]+(?:-[a-z0-9]+)*)-(?P<timestamp>\d{8}T\d{6}Z?)-(?P<random>[a-z0-9]{4,})$")
ID_FILE = Path(".sds") / "software-id"
ZONE_FILE = Path(".sds") / "time-zone"
# What a unit is built from outside its directory, one path of the repository a line.
DEPENDS_FILE = Path(".sds") / "depends-on"
WORKSPACE_FILE = "pnpm-workspace.yaml"
# The root files every unit's closure holds, per **Root files** in release-notes.md;
# root tsconfig*.json files join them.
ROOT_BUILD_FILES = frozenset({
    "package.json", WORKSPACE_FILE, "turbo.json", "nx.json", "lerna.json", ".npmrc",
    ".yarnrc.yml", "bunfig.toml", "deno.json", ".nvmrc", ".node-version",
    "pyproject.toml", "Pipfile", ".python-version",
    "Cargo.toml", "rust-toolchain", "rust-toolchain.toml", "go.work", "go.mod",
    "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle",
    "settings.gradle.kts", "gradle.properties", ".java-version", "build.sbt",
    "Directory.Build.props", "Directory.Build.targets", "Directory.Packages.props",
    "global.json", "nuget.config", "Gemfile", ".ruby-version", "composer.json",
    "Package.swift", "pubspec.yaml", "mix.exs",
    "CMakeLists.txt", "CMakePresets.json", "meson.build", "conanfile.txt",
    "conanfile.py", "vcpkg.json", "Makefile", "justfile", "Taskfile.yml",
    "MODULE.bazel", "WORKSPACE", "WORKSPACE.bazel", ".bazelrc", ".bazelversion",
    "BUILD", "BUILD.bazel", "flake.nix", "flake.lock", ".tool-versions", "mise.toml"})
ROOT_BUILD_DIRS = ("gradle", "buildSrc", ".mvn", ".cargo")
# A root lockfile, and the manifests whose change it follows.
LOCKFILES = {
    **dict.fromkeys(("pnpm-lock.yaml", "package-lock.json", "npm-shrinkwrap.json",
                     "yarn.lock", "bun.lock", "bun.lockb"), ("package.json",)),
    "deno.lock": ("deno.json", "package.json"),
    **dict.fromkeys(("uv.lock", "poetry.lock", "pdm.lock"), ("pyproject.toml",)),
    "Pipfile.lock": ("Pipfile",),
    "Cargo.lock": ("Cargo.toml",),
    **dict.fromkeys(("go.sum", "go.work.sum"), ("go.mod",)),
    "gradle.lockfile": ("build.gradle", "build.gradle.kts"),
    "Gemfile.lock": ("Gemfile",),
    "composer.lock": ("composer.json",),
    "Package.resolved": ("Package.swift",),
    "pubspec.lock": ("pubspec.yaml",),
    "mix.lock": ("mix.exs",),
    "conan.lock": ("conanfile.txt", "conanfile.py"),
    "MODULE.bazel.lock": ("MODULE.bazel",),
}
ROOT_TSCONFIG = re.compile(r"^tsconfig[^/]*\.json$")
DEPENDENCY_FIELDS = ("dependencies", "devDependencies", "peerDependencies",
                     "optionalDependencies")


class Attribution(NamedTuple):
    """The id a commit's Change-Id carries, and the trailers that go beside it."""
    software_id: str
    affects: tuple[str, ...] = ()
    packages: tuple[str, ...] = ()
    monorepo: bool = False

    def trailers(self) -> list[str]:
        return ([f"Affects: {unit}" for unit in self.affects]
                + [f"Changes-Package: {name}" for name in self.packages])


def repo_root(start: Path) -> Path:
    """The enclosing git repository's root, or start when there is none."""
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return start
    return Path(out.stdout.strip())


def parse_id(value: str | None, where: object) -> str:
    """A stored id, stripped and checked, or exit explaining what is wrong."""
    if value is None:
        raise SystemExit(f"{where} does not exist. The software id is supplied by the "
                         "project and never guessed: ask for it, then write it there.")
    value = value.strip()
    if not value:
        raise SystemExit(f"{where} is empty. The software id is supplied by the project "
                         "and never guessed: ask for it, then write it there.")
    if not SOFTWARE_ID.match(value) or len(value) > SOFTWARE_ID_MAX:
        raise SystemExit(f"{where} holds {value!r}, which is not a software id: lowercase "
                         f"letters and digits in hyphen-separated words, at most "
                         f"{SOFTWARE_ID_MAX} characters.")
    return value


def software_id(root: Path) -> str:
    """The id stored in .sds/software-id, or exit explaining what is wrong."""
    path = root / ID_FILE
    try:
        value = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        value = None
    return parse_id(value, path)


def time_zone(root: Path) -> timezone:
    """The offset in .sds/time-zone, UTC when there is none, or exit when it is wrong."""
    path = root / ZONE_FILE
    try:
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return timezone.utc
    if value == "UTC":
        return timezone.utc
    match = OFFSET.match(value)
    if not match:
        raise SystemExit(f"{path} holds {value!r}, which is neither UTC nor a fixed offset "
                         "such as +03:00.")
    offset = timedelta(hours=int(match["hours"]), minutes=int(match["minutes"]))
    return timezone(-offset if match["sign"] == "-" else offset)


def mint(software: str, now: datetime | None = None, zone: timezone = timezone.utc) -> str:
    """An identifier for now, or for the given aware datetime, in the given zone."""
    moment = (now or datetime.now(timezone.utc)).astimezone(zone)
    suffix = "Z" if zone.utcoffset(None) == timedelta(0) else ""
    return (f"{software}-{moment.strftime('%Y%m%dT%H%M%S')}{suffix}"
            f"-{secrets.token_hex(2)}")


# --- Release units -----------------------------------------------------------

def unit_dirs(tree: list[str]) -> list[str]:
    """The directories below the root that hold an id: the release units."""
    marker = "/" + ID_FILE.as_posix()
    return sorted(path[:-len(marker)] for path in tree if path.endswith(marker))


def needed_files(tree: list[str]) -> list[str]:
    """The files attribute() reads: the ids, the lists, and pnpm's workspace file and
    manifests where there is a workspace."""
    marker, depends = ID_FILE.as_posix(), DEPENDS_FILE.as_posix()
    manifests = ([path for path in tree if path.endswith("/package.json")]
                 if WORKSPACE_FILE in tree else [])
    return [marker, WORKSPACE_FILE, *manifests,
            *(f"{unit}/{name}" for unit in unit_dirs(tree) for name in (marker, depends))]


def _workspace_globs(text: str) -> list[str]:
    """The packages list of a pnpm workspace file: block or flow style, quoted or not."""
    globs: list[str] = []
    inside = False
    for raw in text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw).rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not raw[0].isspace():
            key, _, rest = line.partition(":")
            inside = key.strip() == "packages"
            rest = rest.strip()
            if inside and rest.startswith("["):
                globs += [item.strip().strip("'\"") for item in rest.strip("[]").split(",")
                          if item.strip()]
                inside = False
        elif inside and line.strip().startswith("-"):
            globs.append(line.strip()[1:].strip().strip("'\""))
    return globs


def _glob(pattern: str) -> re.Pattern[str]:
    """A workspace glob as a regular expression over a directory path.

    * and ? stay within one path segment; a ** segment spans any number of
    them, none included, so apps/** matches apps itself.
    """
    parts = pattern.strip().removeprefix("./").rstrip("/").split("/")
    if parts == ["**"]:
        return re.compile(r"^.*$")
    regex = ""
    for index, part in enumerate(parts):
        if part == "**":
            # Leading, it consumes "segment/" pairs; elsewhere "/segment" ones.
            regex += "(?:[^/]+/)*" if index == 0 else "(?:/[^/]+)*"
            continue
        if index and not (index == 1 and parts[0] == "**"):
            regex += "/"
        regex += "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
                         for c in part)
    return re.compile(f"^{regex}$")


def _inside(path: str, directory: str) -> bool:
    return path == directory or path.startswith(directory + "/")


def _listed(text: str, where: str, tree: list[str]) -> list[str]:
    """The paths a unit's .sds/depends-on lists, or exit explaining what is wrong."""
    paths = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        path = line.removeprefix("./").rstrip("/")
        if (line.startswith("/") or any(part in ("", ".", "..") for part in path.split("/"))
                or set(path) & set("*?[")):
            raise SystemExit(f"{where} lists {line!r}: each line is one folder or file, from "
                             "the repository's root, with no pattern and no leading /.")
        if not any(_inside(known, path) for known in tree):
            raise SystemExit(f"{where} lists {line!r}, and the repository holds nothing "
                             "there. Correct the path, or take the line out.")
        paths.append(path)
    return paths


def attribute(tree: list[str], contents: dict[str, str | None], changed: list[str],
              where: str = "") -> Attribution:
    """Who a change belongs to in a monorepo, per **Release units**.

    tree is every path in the repository as of the change, contents the
    needed_files() among them (None where absent), and changed the paths the
    change makes. where says, in an error, which state the files were read in.
    """
    marker = ID_FILE.as_posix()
    units = unit_dirs(tree)
    for outer in units:
        for inner in units:
            if inner != outer and _inside(inner, outer):
                raise SystemExit(f"{inner}/{marker} is inside the release unit {outer}/: "
                                 "a unit holds one id, and units do not nest.")
    ids = {unit: parse_id(contents.get(f"{unit}/{marker}"), f"{unit}/{marker}{where}")
           for unit in units}
    monorepo_id = parse_id(contents.get(marker), f"{marker}{where}")

    globs = _workspace_globs(contents.get(WORKSPACE_FILE) or "")
    include = [_glob(g) for g in globs if not g.startswith("!")]
    exclude = [_glob(g[1:]) for g in globs if g.startswith("!")]
    dirs_by_name: dict[str, str] = {}
    deps: dict[str, set[str]] = {}
    for manifest in (path for path in tree if path.endswith("/package.json")):
        directory = manifest[:-len("/package.json")]
        if (not any(p.match(directory) for p in include)
                or any(p.match(directory) for p in exclude)):
            continue
        try:
            data = json.loads(contents.get(manifest) or "")
            name = data["name"]
        except (ValueError, KeyError, TypeError):
            raise SystemExit(f"{manifest}{where} is not a package.json with a name, so "
                             "its dependencies cannot be followed.")
        dirs_by_name[name] = directory
        deps[directory] = {dep for field in DEPENDENCY_FIELDS
                           for dep, spec in (data.get(field) or {}).items()
                           if isinstance(spec, str) and spec.startswith("workspace:")}

    # What each unit lists. pnpm's manifests can say it instead; nothing else here can.
    lists: dict[str, list[str]] = {}
    for unit in units:
        file = f"{unit}/{DEPENDS_FILE.as_posix()}"
        text = contents.get(file)
        if text is None and not any(_inside(d, unit) for d in deps):
            raise SystemExit(
                f"{file}{where} does not exist, so a change to a folder {unit}/ shares would "
                "be credited to nobody. List there each folder or file outside "
                f"{unit}/ that it is built from, one a line, or leave the file empty when "
                "there is none.")
        lists[unit] = _listed(text or "", f"{file}{where}", tree)

    root_change = any(path in ROOT_BUILD_FILES or ROOT_TSCONFIG.match(path)
                      or any(_inside(path, d) for d in ROOT_BUILD_DIRS)
                      for path in changed)
    # A lockfile belongs to the units whose own manifest the change edits, which
    # their closures already reach, or to every unit when it edits none.
    names = {PurePosixPath(path).name for path in changed}
    lockfile_alone = any(path in LOCKFILES and not names.intersection(LOCKFILES[path])
                         for path in changed)
    affected: list[str] = []
    for unit in units:
        # The unit's directory, what it lists, and every package and list those reach.
        reached: set[str] = set()
        queue = [unit]
        while queue:
            path = queue.pop()
            if path in reached:
                continue
            reached.add(path)
            for directory in deps:
                if _inside(directory, path):
                    queue += [dirs_by_name[name] for name in deps[directory]
                              if name in dirs_by_name]
            for other in units:
                if _inside(path, other) or _inside(other, path):
                    queue += lists[other]
        if (root_change or lockfile_alone
                or any(_inside(path, d) for path in changed for d in reached)):
            affected.append(ids[unit])
    affected.sort()
    # Each shared path, by its package's name or as the closest list names it.
    shared: set[str] = set()
    listed = sorted({path for paths in lists.values() for path in paths}, key=len)
    for path in changed:
        if any(_inside(path, unit) for unit in units):
            continue
        packages = [name for name, d in dirs_by_name.items() if _inside(path, d)]
        shared.update(packages or [p for p in listed if _inside(path, p)][-1:])
    if len(affected) == 1:
        return Attribution(affected[0], (), (), True)
    return Attribution(monorepo_id, tuple(affected), tuple(sorted(shared)), True)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def _staged_contents(root: Path, paths: list[str]) -> dict[str, str | None]:
    """Each path's staged content, or None where the index has none."""
    request = "".join(f":{path}\n" for path in paths).encode("utf-8")
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=request,
                         capture_output=True, check=True).stdout
    found: dict[str, str | None] = {}
    position = 0
    for path in paths:
        end = out.index(b"\n", position)
        header = out[position:end].decode("utf-8")
        position = end + 1
        if header.endswith((" missing", " ambiguous")):
            found[path] = None
            continue
        size = int(header.rsplit(" ", 1)[1])
        found[path] = out[position:position + size].decode("utf-8")
        position += size + 1
    return found


def attribution(root: Path) -> Attribution:
    """Who the staged change belongs to: the root's id in a repository holding one
    service, and per **Release units** in a monorepo."""
    try:
        at_top = not _git(root, "rev-parse", "--show-prefix").strip()
        tree = [path for path in _git(root, "ls-files", "-z").split("\0") if path]
    except (OSError, subprocess.CalledProcessError):
        at_top, tree = False, []
    if not at_top or not unit_dirs(tree):
        return Attribution(software_id(root))
    changed = [path for path in _git(root, "diff", "--cached", "--name-only",
                                     "--no-renames", "-z").split("\0") if path]
    return attribute(tree, _staged_contents(root, needed_files(tree)), changed,
                     " in the index")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mint a change identifier.")
    parser.add_argument("--root", type=Path,
                        help="repository root (default: the enclosing git repository)")
    args = parser.parse_args(argv)
    root = args.root or repo_root(Path.cwd())
    found = attribution(root)
    print(mint(found.software_id, zone=time_zone(root)))
    for trailer in found.trailers():
        print(trailer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
