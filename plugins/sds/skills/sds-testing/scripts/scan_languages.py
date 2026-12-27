"""The scan of scan_tests.py, for Go, Java, Kotlin, C#, Rust, Swift and PHP.

A test is found by its name or its attribute, and judged by its body's text, not
by a parser of the language, so the scan accuses only what it is sure of. A call
counts as an assertion when its name says it asserts, expects, verifies, checks,
requires, ensures, should or must, wherever it is defined, and so does a function
of the same file that asserts, and a Go function given the test's own t.

It is a part of scan_tests.py, which is what is run. It needs only the standard
library.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, NamedTuple

from scan_tests import (EXPECTED_TO_FAIL, IN_CATCH, SKIPPED, NO_ASSERTION, ONLY_LITERALS, Test,
                        blank, closing, only_in_catch, syntax_of)


class Language(NamedTuple):
    marker: re.Pattern            # what makes a function a test: its attribute, or its opening
    named: bool = False           # the marker ends at the parameters' bracket, after the name
    skipped: str = r"(?!)"        # in the attributes of a test or its class
    skips: str = r"(?!)"          # a call in the test's body
    asserts: str = r"(?!)"        # beside what SAYS_IT_ASSERTS finds
    promises: str = r"(?!)"       # in the attributes: the test has to throw
    spaced: bool = False          # a name in backticks may hold spaces and quotes
    in_class: bool = False        # a report names the test's class, after its file


JVM = Language(
    re.compile(r"@(?:\w+\.)*(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate"
               r"|Property)\b"),
    skipped=r"@(?:\w+\.)*(?:Disabled|Ignored?)\b|\benabled\s*=\s*false\b",
    skips=r"\bAssumptions\s*\.\s*abort\s*\(",
    asserts=r"\bassert\b|\bshould\w*\b|\bstatusCode\s*\(|\bfail\s*\(",
    promises=r"\bexpected\w*\s*=", spaced=True, in_class=True)
LANGUAGES = {
    ".go": Language(re.compile(r"\bfunc\s+((?:Test|Fuzz)\w*)\s*(?=\(\s*(\w+)\s+\*testing\.[TF]\b)"),
                    named=True, skips=r"\.\s*Skip(?:f|Now)?\s*\(",
                    asserts=r"\.\s*(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow)\s*\("),
    ".java": JVM, ".kt": JVM,
    ".cs": Language(
        re.compile(r"(?<=[\[,\s.])(?:\w*Fact|\w*Theory|Test|TestCase|TestCaseSource|TestMethod"
                   r"|DataTestMethod)(?=\s*[\](,])"),
        skipped=r"\bSkip\s*=(?!.*\bSkip(?:When|Unless)\b)|(?<=[\[,\s])Ignore(?=\s*[\](,])",
        skips=r"\bAssert\s*\.\s*(?:Skip|Ignore|Inconclusive)\s*\(",
        asserts=r"\b(?:Received|DidNotReceive|Fail)\w*\s*\(",
        promises=r"\bExpectedException\b", in_class=True),
    ".rs": Language(
        re.compile(r"#\[\s*(?:\w+::)*(?:test|rstest|test_case|wasm_bindgen_test|quickcheck)\b"),
        skipped=r"#\[\s*ignore\b",
        asserts=r"\.\s*unwrap(?:_err)?\s*\(|\bpanic!|\bunreachable!",
        promises=r"\bshould_panic\b|->\s*(?:\w+::)*Result\b"),
    ".swift": Language(
        re.compile(r"\bfunc\s+(?=test\w*\s*\(\s*\))|@Test\b"),
        skipped=r"\.disabled\s*\((?!\s*if\b)", skips=r"\bthrow\s+XCTSkip\b",
        asserts=r"\b(?:XCTFail|XCTUnwrap)\s*\(|\bIssue\s*\.\s*record\s*\(|#(?:expect|require)\s*\(",
        spaced=True, in_class=True),
    ".php": Language(
        re.compile(r"\bfunction\s+(?=test\w*\s*\()|#\[\s*(?:\\?\w+\\)*Test\b"),
        skips=r"\bmarkTest(?:Skipped|Incomplete)\s*\(", asserts=r"\bfail\s*\(", in_class=True),
}
SAYS_IT_ASSERTS = (r"\b(?:\w*(?:[Aa]ssert|ASSERT|[Ee]xpect|[Vv]erif|[Ee]nsure|[Rr]equire)\w*"
                   r"|(?:[Cc]heck|[Ss]hould|[Mm]ust)(?:[A-Z_]\w*)?)"
                   r"(?:\s*\.\s*\w+)*\s*!?\s*(?:<[^()]*>\s*)?(?=\()")
KNOWN_DEFECT = re.compile(r"\b(?:XCTExpectFailure|withKnownIssue)\b")
ATTRIBUTE = re.compile(r"\s*(?:(@(?:\w+\.)*\w+)\s*|#?(?=\[))")
NAME = re.compile(r"(`[^`]+`|[\w$]+)\s*(?:<[^()]*>\s*)?\(")
CALLED = re.compile(r"(`[^`]+`|[\w$]+)\s*(?=\()")
CLASS = re.compile(r"\b(?:class|struct|object|interface|actor|enum)\b")
AFTER_PARAMETERS = re.compile(r"[^;{}()=]*\{")
# A word that a bracket and a block follow without naming a function.
KEYWORDS = {"if", "for", "while", "switch", "catch", "func", "fn", "match", "when", "guard",
            "using", "lock", "foreach", "elseif", "function", "fun", "try", "return", "with"}
WORDS_OF_LITERALS = re.compile(r"\b(?:true|false|null|nil|TRUE|FALSE|NULL)\b"
                               r"|\b\d[\w.]*\b")
SHOWN = re.compile(r"\b(?:DisplayName|Description|TestDox)\s*(?:\(|=)\s*\"([^\"\n]+)\""
                   r"|\bdescription\s*=\s*\"([^\"\n]+)\"|@Test\s*\(\s*\"([^\"\n]+)\"")
# Rust keeps its unit tests inside the file they test.
TEST_MODULE = re.compile(r"#\[\s*cfg\s*\(\s*(?:any\s*\(|all\s*\()?\s*test\b")


def after_attributes(code: str, position: int) -> int:
    """The position after the attributes that start at position."""
    while match := ATTRIBUTE.match(code, position):
        end = match.end()
        if code.startswith(("(", "["), end):
            end = closing(code, end)
        if not end:
            break
        position = end
    return position


def header_start(code: str, position: int, floor: int) -> int:
    """Where the attributes before position begin: after the last statement or block."""
    depth = 0
    for i in range(position - 1, floor - 1, -1):
        if code[i] in ")]":
            depth += 1
        elif code[i] in "([":
            depth -= 1
        elif code[i] in ";{}" and depth <= 0:
            floor = i + 1
            break
    first = re.compile(r"@\w|#?\[").search(code, floor, position)
    return first.start() if first else position


def body_of(code: str, parameters: int) -> tuple[int, int] | None:
    """The span of a function's body, from the bracket of its parameters: a block, or
    the expression after an = or a =>."""
    after = closing(code, parameters)
    opening = re.compile(r"[{;=]").search(code, after) if after else None
    if not opening or opening.group() == ";":
        return None
    if opening.group() == "{":
        end = closing(code, opening.start())
        return (opening.start() + 1, end - 1) if end else None
    i = opening.end()
    while i < len(code) and code[i] != ";":
        if code[i] in "([{":
            i = closing(code, i) or len(code)
            continue
        if code[i] in ")}]" or (code[i] == "\n" and code[opening.end():i].strip("> \t\n")
                                and not code[i:].lstrip().startswith(("."))):
            break
        i += 1
    return opening.end(), i


def functions(code: str) -> Iterator[tuple[str, str]]:
    """Each function with a block for its body, by name, with the body's code."""
    for match in CALLED.finditer(code):
        end = closing(code, match.end())
        block = AFTER_PARAMETERS.match(code, end) if end else None
        if block and match.group(1) not in KEYWORDS:
            stop = closing(code, block.end() - 1)
            if stop:
                yield match.group(1), code[block.end():stop]


def assertions(code: str, pattern: re.Pattern, tester: str | None) -> list[tuple[int, bool]]:
    """Where each assertion is, and whether it compares only literals."""
    found = []
    for match in pattern.finditer(code):
        end = closing(code, match.end()) if code.startswith("(", match.end()) else None
        given = code[match.end() + 1:end - 1] if end else ""
        if tester:
            given = re.sub(rf"^\s*{tester}\s*(?:,|$)", "", given)
        literal = (bool(re.search(r"assert|require", match.group(), re.I)) and bool(given.strip())
                   and not re.search(r"[A-Za-z_$]", WORDS_OF_LITERALS.sub("", given)))
        found.append((match.start(), literal))
    return found


def at_top(code: str, pattern: str) -> bool:
    """Whether the body makes a call outside every block and bracket of its own."""
    return any(code.count("{", 0, m.start()) == code.count("}", 0, m.start())
               for m in re.finditer(pattern, code))


def skipped_classes(code: str, language: Language) -> list[tuple[int, int]]:
    spans = []
    for match in re.finditer(language.skipped, code):
        start = after_attributes(code, header_start(code, match.end(), 0))
        block = re.compile(r"[^;{}()]*").match(code, start)
        if CLASS.search(block.group()) and code.startswith("{", block.end()):
            spans.append((match.start(), closing(code, block.end()) or len(code)))
    return spans


def judge(language: Language, header: str, body: str, helpers: set[str],
          tester: str | None) -> str | None:
    if re.search(language.skipped, header) or at_top(body, language.skips):
        return SKIPPED
    parts = [SAYS_IT_ASSERTS, language.asserts]
    if helpers:
        parts.append(rf"(?<![\w$])(?:{'|'.join(map(re.escape, helpers))})\s*(?=\()")
    if tester:
        parts.append(rf"\b\w+(?=\(\s*{tester}\s*[,)])")
    found = assertions(body, re.compile("|".join(parts)), tester)
    if not re.search(language.promises, header):
        if not found:
            return NO_ASSERTION
        if all(literal for _, literal in found):
            return ONLY_LITERALS
        if only_in_catch(body, [start for start, _ in found]):
            return IN_CATCH
    return EXPECTED_TO_FAIL if KNOWN_DEFECT.search(body) else None


def read_language_tests(text: str, path: str) -> list[Test]:
    """Every test function of a source in one of LANGUAGES."""
    language = LANGUAGES[Path(path).suffix.lower()]
    source = text
    if language.spaced:  # one word to the scanner: a quote in a name opens no string
        source = re.sub(r"`[^`\n]+`", lambda m: f"`{re.sub(r'[^`]', '_', m.group()[1:-1])}`", text)
    bare, code = blank(source, syntax_of(path))
    says = re.compile(f"{SAYS_IT_ASSERTS}|{language.asserts}")
    helpers: set[str] = set()
    bodies = [(name, body) for name, body in functions(code)]
    while True:  # a helper may assert through another helper
        more = {name for name, body in bodies if name not in helpers and (
            says.search(body) or any(re.search(rf"(?<![\w$]){re.escape(h)}\s*\(", body)
                                     for h in helpers))}
        if not more:
            break
        helpers |= more
    skipped = skipped_classes(code, language)
    tests: list[Test] = []
    seen: set[int] = set()
    floor = 0
    for marker in language.marker.finditer(code):
        start = header_start(code, marker.start(), floor)
        attributes = after_attributes(code, start)
        name = NAME.search(code, marker.start(1) if language.named else
                           max(attributes, marker.end()) if attributes > marker.start()
                           else marker.end())
        if not name or name.start() in seen:
            continue
        seen.add(name.start())
        called = text[name.start(1):name.end(1)].strip("`")
        header = code[start:name.start()]
        body = body_of(code, name.end() - 1)
        tester = marker.group(2) if language.named else None
        inside = any(low <= marker.start() < high for low, high in skipped)
        why = (SKIPPED if inside else
               judge(language, header + (code[name.end():body[0]]), code[slice(*body)],
                     helpers - {called}, tester) if body else None)
        floor = body[1] + 1 if body else name.end()
        shown = SHOWN.search(bare, start, name.start())
        title = next(filter(None, shown.groups())) if shown else called
        tests.append(Test(title, text.count("\n", 0, name.start()) + 1, start,
                          min(floor, len(text)), False, why,
                          (Path(path).stem, called) if language.in_class else None))
    return tests


def only_tests(text: str, path: str) -> str:
    """A product file's text with all but its test modules and tests blanked."""
    code = blank(text, syntax_of(path))[1]
    spans = [(test.start, test.end) for test in read_language_tests(text, path)]
    for match in TEST_MODULE.finditer(code):
        opening = re.compile(r"[{;]").search(code, after_attributes(code, match.start()))
        if opening and opening.group() == "{":
            spans.append((match.start(), closing(code, opening.start()) or len(code)))
    return "".join(character if character == "\n" or any(low <= i < high for low, high in spans)
                   else " " for i, character in enumerate(text))
