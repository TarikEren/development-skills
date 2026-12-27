#!/usr/bin/env python3
"""Check a project's code comments against sds-project's limits.

    python check_comments.py PATH [PATH ...]

A comment block holds at most 5 lines, and a comment line at most 30 words,
per **Comments** in sds-project/SKILL.md. A block is a run of lines holding
only comments: line comments in a row, or one block comment, its delimiters'
lines included. A trailing comment beside code is a block of its own.

It knows a language by its file's name, and skips strings, so that "https://"
or "#fff" is not taken for a comment. The types it does not know are printed:
their comments are the review's to read. Prose and data are passed over.
Folders are walked, except dependencies and build output.

It exits 0 when every comment is within the limits, 1 when one is not, each
reported with its file and line, and 2 when a path does not exist or it knows
no language it was given. It needs only the standard library.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import NamedTuple

MAX_LINES = 5
MAX_WORDS = 30
SKIPPED_DIRS = {".git", "node_modules", ".next", "dist", "build", "coverage", "vendor",
                ".venv", "venv", "__pycache__", "target", ".turbo"}
# A word of a comment is anything but the markers around it.
MARKER = re.compile(r"^(?:[*/#-]+|<!--|-->)$")


class Syntax(NamedTuple):
    line: tuple[str, ...]
    block: tuple[str, str] | None
    quotes: tuple[str, ...]  # string delimiters, the longest first
    hash_needs_space: bool = False
    raw: str = ""            # a delimiter whose strings take no escape
    characters: bool = False  # '"' is a character, and a lone ' opens no string
    attributes: bool = False  # #[ opens an attribute, not a comment


SLASHES = ("//",)
STARS = ("/*", "*/")
C_LIKE = Syntax(SLASHES, STARS, ("`", '"', "'"))  # JavaScript's, with its templates and patterns
C = Syntax(SLASHES, STARS, ('"', "'"))
TRIPLE = Syntax(SLASHES, STARS, ('"""', '"', "'"))
DART = Syntax(SLASHES, STARS, ('"""', "'''", '"', "'"))
GO = Syntax(SLASHES, STARS, ("`", '"', "'"), raw="`")
RUST = Syntax(SLASHES, STARS, ('"',), characters=True)
SWIFT = Syntax(SLASHES, STARS, ('"""', '"'))
PHP = Syntax(("//", "#"), STARS, ('"', "'"), attributes=True)
VERILOG = Syntax(SLASHES, STARS, ('"',))
HASH = Syntax(("#",), None, ('"""', "'''", '"', "'"), hash_needs_space=True)
HASH_AND_STARS = Syntax(("#", "//"), STARS, ('"',), hash_needs_space=True)
SQL = Syntax(("--",), STARS, ("'", '"'))
LUA = Syntax(("--",), ("--[[", "]]"), ('"', "'"))
HASKELL = Syntax(("--",), ("{-", "-}"), ('"',))
DASHES = Syntax(("--",), None, ('"',))
LISP = Syntax((";",), None, ('"',))
ERLANG = Syntax(("%",), None, ('"',))
FORTRAN = Syntax(("!",), None, ('"', "'"))
BASIC = Syntax(("'",), None, ('"',))
FSHARP = Syntax(SLASHES, ("(*", "*)"), ('"""', '"'))
OCAML = Syntax((), ("(*", "*)"), ('"',))
PASCAL = Syntax(SLASHES, ("{", "}"), ("'",))
CSS = Syntax((), STARS, ('"', "'"))
MARKUP = Syntax((), ("<!--", "-->"), ())

SUFFIXES = {
    f".{suffix}": syntax for names, syntax in (
        ("ts tsx mts cts js jsx mjs cjs", C_LIKE),
        ("c h cc cpp cxx hh hpp ino mm proto sol zig glsl hlsl metal wgsl cu", C),
        ("java kt kts scala groovy gradle cs", TRIPLE),
        ("dart", DART), ("go", GO), ("rs", RUST), ("swift", SWIFT), ("php", PHP),
        ("v sv svh", VERILOG),
        ("py pyi sh bash zsh fish rb rake yml yaml toml ps1 psm1 r pl pm ex exs jl nim cr gd "
         "cmake graphql gql bzl", HASH),
        ("tf tfvars hcl nix", HASH_AND_STARS),
        ("sql", SQL), ("lua", LUA), ("hs elm", HASKELL), ("ada adb ads vhd vhdl", DASHES),
        ("clj cljs cljc el lisp scm rkt asm", LISP), ("erl hrl", ERLANG),
        ("f90 f95 f03 f08", FORTRAN), ("vb bas", BASIC), ("fs fsi fsx", FSHARP),
        ("ml mli", OCAML), ("pas", PASCAL), ("css scss less", CSS), ("html htm xml svg", MARKUP),
    ) for suffix in names.split()
}
NAMES = {**dict.fromkeys(("Dockerfile", "Containerfile", "Makefile", "Rakefile", "Gemfile",
                          "Justfile", "justfile", "Vagrantfile", "CMakeLists.txt", "BUILD",
                          "BUILD.bazel", "WORKSPACE"), HASH), "Jenkinsfile": TRIPLE}
# Prose, data and assets: no comment of theirs is code's, so nobody is told they were not read.
NOT_CODE = {f".{suffix}" for suffix in (
    "md mdx rst adoc txt json jsonc json5 csv tsv lock snap log ini cfg conf env properties "
    "png jpg jpeg gif ico webp avif bmp pdf woff woff2 ttf otf eot mp3 mp4 wav ogg zip gz jar "
    "map sum mod xlsx docx parquet sqlite db bin").split()}
CHARACTER = re.compile(r"'(?:\\[^\n]{1,9}?|[^'\\\n])'")
BLOCK = object()  # the scanner's state inside a block comment


class Line(NamedTuple):
    code: bool              # anything but whitespace and comments
    comment: str | None     # the comment text on the line, None when there is none


def comment_marker(text: str, i: int, syntax: Syntax) -> str | None:
    """The line comment's marker that opens at i, if one does."""
    marker = next((m for m in syntax.line if text.startswith(m, i)), None)
    if marker == "#" and (syntax.hash_needs_space and i and not text[i - 1].isspace()
                          or syntax.attributes and text.startswith("#[", i)):
        return None
    return marker


def character_end(text: str, i: int, syntax: Syntax) -> int | None:
    """The position after the character literal at i, in a language where ' does more."""
    match = CHARACTER.match(text, i) if syntax.characters else None
    return match.end() if match else None


def scan(text: str, syntax: Syntax) -> list[Line]:
    """Each line's code and comment text, carrying block comments and long
    strings across lines."""
    lines: list[Line] = []
    state: object | str | None = None
    for number, raw in enumerate(text.split("\n")):
        code, parts = False, []
        if state is BLOCK:
            parts.append("")
        i = 0
        if number == 0 and syntax is HASH and raw.startswith("#!"):
            code, i = True, len(raw)  # a shebang is not a comment
        while i < len(raw):
            if state is BLOCK:
                end = raw.find(syntax.block[1], i)
                parts.append(raw[i:] if end < 0 else raw[i:end])
                i, state = (len(raw), BLOCK) if end < 0 else (end + len(syntax.block[1]), None)
                continue
            if isinstance(state, str):
                j = i
                while j < len(raw) and not raw.startswith(state, j):
                    j += 2 if raw[j] == "\\" and state != syntax.raw else 1
                code = True
                i, state = (len(raw), state) if j >= len(raw) else (j + len(state), None)
                continue
            if syntax.block and raw.startswith(syntax.block[0], i):
                state, i = BLOCK, i + len(syntax.block[0])
                parts.append("")
                continue
            marker = comment_marker(raw, i, syntax)
            if marker:
                parts.append(raw[i + len(marker):])
                break
            character = character_end(raw, i, syntax)
            if character:
                code, i = True, character
                continue
            quote = next((q for q in syntax.quotes if raw.startswith(q, i)), None)
            if quote:
                state, code, i = quote, True, i + len(quote)
                continue
            code = code or not raw[i].isspace()
            i += 1
        if isinstance(state, str) and len(state) == 1 and state != "`":
            state = None  # a one-line string ends with its line
        lines.append(Line(code, " ".join(parts) if parts else None))
    return lines


def findings(path: Path, syntax: Syntax) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    found, run = [], 0
    lines = scan(text, syntax) + [Line(True, None)]
    for number, line in enumerate(lines, 1):
        if line.comment is not None:
            count = len([w for w in line.comment.split() if not MARKER.match(w)])
            if count > MAX_WORDS:
                found.append(f"{path}:{number}: a comment line of {count} words; at most "
                             f"{MAX_WORDS}")
        if line.comment is not None and not line.code:
            run += 1
            continue
        if run > MAX_LINES:
            found.append(f"{path}:{number - run}: a comment block of {run} lines; at most "
                         f"{MAX_LINES}")
        run = 0
    return sorted(found, key=lambda f: int(f.rsplit(":", 2)[-2]))


def files(paths: list[Path]) -> tuple[list[tuple[Path, Syntax]], list[Path]]:
    """The files it can read, each with its language, and those of a type it does not know."""
    found, unknown = [], []
    for path in paths:
        candidates = [path] if path.is_file() else sorted(
            p for p in path.rglob("*")
            if p.is_file() and not SKIPPED_DIRS & set(p.relative_to(path).parts))
        for candidate in candidates:
            syntax = NAMES.get(candidate.name) or SUFFIXES.get(candidate.suffix.lower())
            if syntax:
                found.append((candidate, syntax))
            elif candidate.suffix and candidate.suffix.lower() not in NOT_CODE:
                unknown.append(candidate)
    return found, unknown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check code comments against sds-project's "
                                                 "limits.")
    parser.add_argument("paths", nargs="+", type=Path, help="files or folders to check")
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.paths if not path.exists()]
    if missing:
        print(f"NOT RUN - {', '.join(missing)} does not exist")
        return 2
    checked, unknown = files(args.paths)
    if unknown:
        types = ", ".join(sorted({path.suffix for path in unknown}))
        print(f"Not read, for the review: {len(unknown)} files of a type this does not know "
              f"({types})")
        if not checked:
            print("NOT RUN - it knows the language of no file it was given")
            return 2
    problems = [problem for path, syntax in checked for problem in findings(path, syntax)]
    for problem in problems:
        print(problem)
    if problems:
        print(f"FAIL - {len(problems)} comment{'s' if len(problems) != 1 else ''} over the "
              "limits")
        return 1
    print(f"OK - {len(checked)} files, every comment block within {MAX_LINES} lines and every "
          f"comment line within {MAX_WORDS} words")
    return 0


if __name__ == "__main__":
    sys.exit(main())
