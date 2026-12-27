#!/usr/bin/env python3
"""Fail when a file names the company these skills were first written for.

    python3 scripts/check_names.py [--root DIR]

The skills here are for any project. A company name, or an app named with the
company's prefix, tells an assistant that a rule belongs to somebody else.

It reads every file git tracks or would add, and each file's path. It exits 0
when none holds a name, 1 when one does, naming each line, and 2 when it found
no file to read. It needs only git and the standard library.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

# Assembled, so that this file passes its own check.
PREFIX = "bio"
NAMES = re.compile(rf"{PREFIX}[\s_-]?eksen|(?<![a-z0-9]){PREFIX}[-_](?=[a-z])")


def plain(text: str) -> str:
    """Lower case, without accents, and with the Turkish dotless i as i."""
    letters = unicodedata.normalize("NFKD", text)
    return "".join(c for c in letters if not unicodedata.combining(c)).lower().replace("\u0131", "i")


def files(root: Path) -> list[str]:
    """Every path git tracks, and every new one it does not ignore."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=root, capture_output=True, check=True).stdout
    return sorted({path for path in out.decode("utf-8", "replace").split("\0")
                   if path and (root / path).is_file()})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that no file names the company.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    root = parser.parse_args(argv).root
    try:
        paths = files(root)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"NOT RUN - git could not list the files of {root}: {exc}")
        return 2
    if not paths:
        print(f"NOT RUN - {root} holds no file to read")
        return 2
    found = []
    for path in paths:
        if NAMES.search(plain(path)):
            found.append(f"{path}: its path")
        text = (root / path).read_bytes().decode("utf-8", "replace")
        found += [f"{path}:{number}: {line.strip()[:120]}"
                  for number, line in enumerate(text.splitlines(), 1) if NAMES.search(plain(line))]
    if found:
        print(f"FAILED - {len(found)} place(s) name the company or one of its apps:")
        print("\n".join(f"  {place}" for place in found))
        return 1
    print(f"OK - none of {len(paths)} files names the company or one of its apps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
