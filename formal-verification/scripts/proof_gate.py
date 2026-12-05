#!/usr/bin/env python3
"""Deterministic proof-hygiene, non-vacuity, and frozen-spec gate.

Scans formal models, proof modules, solver scripts, and prover run commands
(.lean, .dfy, .rs, .tla, .cfg, .qnt, .als, .c, .h, .py, .sh, .mk, .yml, .yaml,
.toml, Makefile, justfile) for proof-bypass loopholes, vacuity traps, and
unauthorized specification edits. Comments are stripped first; string literals
are stripped in source files but kept in run commands, where flags often live
in quoted variables.

  FV000 (BLOCKING)  Inline `fv-gate: allow` waiver missing `-- <reason>`
  FV001 (BLOCKING)  Lean 4 `sorry`, `admit`, or `sorryAx` proof hole
  FV002 (BLOCKING)  Lean 4 `axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, `run_cmd`, or `debug.skipKernelTC`
  FV003 (CHECK)     Lean 4 `native_decide`, `Lean.ofReduceBool`, or `Lean.trustCompiler` (trusts compiled code)
  FV004 (BLOCKING)  Dafny `assume`, `{:axiom}`, `{:verify false}`, bodyless `lemma`/`method`, or bodyless `function`/`predicate` with `ensures`
  FV005 (BLOCKING)  Rust (Verus/Creusot/Prusti) `admit`, `assume`, `assume_specification`, `external*`, `#[trusted]`, or `todo!`/`unimplemented!`
  FV006 (BLOCKING)  Rust (Kani) `kani::assume(false)` vacuous path kill
  FV007 (BLOCKING)  TLA+ `OMITTED` proof or `.cfg` with no `INVARIANT`/`PROPERTY`
  FV008 (CHECK)     TLA+ `.cfg` `CHECK_DEADLOCK FALSE` without inline `\\*` rationale
  FV009 (CHECK)     Alloy `.als` has `check` command(s) but zero `run` non-vacuity witnesses
  FV010 (BLOCKING)  Unwinding checks disabled (`--no-unwinding-assertions`, `--partial-loops`, `--no-unwinding-checks`) or ACSL `admit` / `assumes \\false`
  FV011 (CHECK)     Z3 Python script proves (`unsat` / `prove`) without an asserted `sat` non-vacuity witness
  FV012 (CHECK)     Lean 4 `elab`/`macro`/`notation`/local-instance override, or `Classical.choose` outside a theorem
  FV013 (BLOCKING)  Frozen specification item or frozen file modified or deleted (`--check-frozen`)
  FV014 (CHECK)     `cbmc` run without explicit `--unwinding-assertions` (default only since CBMC 6), or default checks disabled

Waived findings (`fv-gate: allow FVxxx -- <reason>`) are never silent: they are
listed in every report so a human can approve or reject each waiver.

Uses only the Python standard library.
Exit codes:
  0  No BLOCKING findings (and no CHECK findings when --strict is set).
  1  At least one BLOCKING finding (or CHECK finding under --strict).
  2  CLI usage error, unreadable input, no supported files, or no usable baseline.
"""

import argparse
import ast
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
import difflib
import enum
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from typing import Final, Never, override

VERSION: Final = "1.3.0"
MAX_FILE_BYTES: Final = 8 * 1024 * 1024  # 8 MiB safety cap per file
DEFAULT_FROZEN_PATH: Final = ".fv-frozen.json"
MANIFEST_VERSION: Final = 3

_SOURCE_KINDS: Final = frozenset({".lean", ".dfy", ".rs", ".tla", ".cfg", ".qnt", ".als", ".c", ".h", ".py"})
_COMMAND_KINDS: Final = frozenset({".sh", ".mk", ".yml", ".yaml", ".toml"})
_COMMAND_NAMES: Final = frozenset({"Makefile", "GNUmakefile", "makefile", "justfile"})

_SKIP_DIRS: Final = frozenset({
    ".git",
    ".lake",
    ".venv",
    "venv",
    "node_modules",
    "target",
    "__pycache__",
    "build",
    "dist",
})


def file_kind(path: pathlib.Path) -> str | None:
    """Return the scanner kind for `path` (its suffix, or `.mk` for Makefiles), or None."""
    if path.name in _COMMAND_NAMES:
        return ".mk"
    if path.suffix in _SOURCE_KINDS or path.suffix in _COMMAND_KINDS:
        return path.suffix
    return None


class Severity(enum.StrEnum):
    """Severity level for a proof-hygiene finding."""

    BLOCKING = "BLOCKING"
    CHECK = "CHECK"


@dataclass(slots=True, frozen=True)
class RuleSpec:
    """Metadata describing a single lint rule."""

    code: str
    severity: Severity
    targets: str
    summary: str


@dataclass(slots=True, frozen=True)
class Finding:
    """A single proof-hygiene, vacuity, or frozen-spec finding."""

    code: str
    severity: Severity
    path: str
    line: int
    message: str
    snippet: str
    waiver: str = ""

    def to_dict(self) -> dict[str, str | int]:
        """Serialize finding as a stable JSON-ready dictionary."""
        out: dict[str, str | int] = {
            "code": self.code,
            "severity": str(self.severity),
            "path": self.path,
            "line": self.line,
            "message": self.message,
            "snippet": self.snippet,
        }
        if self.waiver:
            out["waiver"] = self.waiver
        return out


RULES: Final[tuple[RuleSpec, ...]] = (
    RuleSpec("FV000", Severity.BLOCKING, "all", "Waiver `fv-gate: allow <RULE>` must include `-- <reason>`."),
    RuleSpec("FV001", Severity.BLOCKING, ".lean", "Lean proof contains `sorry`, `admit`, or `sorryAx`."),
    RuleSpec(
        "FV002",
        Severity.BLOCKING,
        ".lean",
        "Lean module uses `axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, `run_cmd`, or `debug.skipKernelTC`.",
    ),
    RuleSpec(
        "FV003",
        Severity.CHECK,
        ".lean",
        "Lean proof uses `native_decide`, `Lean.ofReduceBool`, or `Lean.trustCompiler` (trusts compiled code).",
    ),
    RuleSpec(
        "FV004",
        Severity.BLOCKING,
        ".dfy",
        "Dafny module contains `assume`, `{:axiom}`, `{:verify false}`, a bodyless `lemma`/`method`, "
        "or a bodyless `function`/`predicate` with `ensures` (outside `trait`s and abstract modules).",
    ),
    RuleSpec(
        "FV005",
        Severity.BLOCKING,
        ".rs",
        "Rust proof uses `admit`, `assume`, `assume_specification`, `verifier::external*`, `#[trusted]`, or `todo!`/`unimplemented!`.",
    ),
    RuleSpec("FV006", Severity.BLOCKING, ".rs", "Kani harness calls `kani::assume(false)`, making checks vacuous."),
    RuleSpec(
        "FV007",
        Severity.BLOCKING,
        ".tla,.cfg",
        "TLA+ proof contains `OMITTED` or `.cfg` specifies neither `INVARIANT` nor `PROPERTY`.",
    ),
    RuleSpec(
        "FV008",
        Severity.CHECK,
        ".cfg",
        "TLC `.cfg` sets `CHECK_DEADLOCK FALSE` without an inline `\\*` justification comment.",
    ),
    RuleSpec(
        "FV009",
        Severity.CHECK,
        ".als",
        "Alloy module has `check` assertion(s) but zero `run` non-vacuity witnesses.",
    ),
    RuleSpec(
        "FV010",
        Severity.BLOCKING,
        ".c,.h,run commands",
        "Run command disables unwinding checks (`--no-unwinding-assertions`, `--partial-loops`, Kani "
        "`--no-unwinding-checks`), or ACSL annotation uses `admit` / `assumes \\false`.",
    ),
    RuleSpec(
        "FV011",
        Severity.CHECK,
        ".py",
        "Z3 Python script proves (`unsat` / `prove`) without an `assert ... == sat` non-vacuity witness.",
    ),
    RuleSpec(
        "FV012",
        Severity.CHECK,
        ".lean",
        "Lean module defines custom `elab`/`macro`/`notation`/local instance, or uses `Classical.choose` outside a theorem.",
    ),
    RuleSpec(
        "FV013",
        Severity.BLOCKING,
        "all",
        "Frozen specification item or frozen file was modified or deleted (`--check-frozen`).",
    ),
    RuleSpec(
        "FV014",
        Severity.CHECK,
        "run commands",
        "`cbmc` run without explicit `--unwinding-assertions` (default only since CBMC 6), or "
        "`--no-standard-checks` / Kani `--no-default-checks`.",
    ),
)

_WAIVER_RE: Final = re.compile(r"fv-gate:\s*allow\s+(FV\d{3})\b(.*)$")

# Lean patterns
_LEAN_DECL_RE: Final = re.compile(
    r"^(?P<indent>\s*)(?:@\[[^\]]*\]\s*)*"
    r"(?:(?:private|protected|noncomputable|nonrec|partial|unsafe|scoped|local)\s+)*"
    r"(?P<kind>theorem|lemma|example|def|abbrev|instance|structure|inductive|class|opaque|axiom)\b"
    r"(?:[ \t]+(?P<name>[^\s(){}\[\]:⦃⦄]+))?"
)
_LEAN_SCOPE_RE: Final = re.compile(r"^\s*(?:noncomputable\s+)?(namespace|section|end)(?:\s+(\S+))?\s*$")
_LEAN_PROOF_KINDS: Final = frozenset({"theorem", "lemma", "example"})
_LEAN_HOLE_RE: Final = re.compile(r"\b(?:sorry|admit|sorryAx)\b")
_LEAN_AXIOM_RE: Final = re.compile(
    r"(?:^\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|noncomputable)\s+)*(?:axiom|unsafe)\b|"
    r"@\[\s*(?:extern|implemented_by)\b|"
    r"^\s*(?:#exit|run_cmd)\b|"
    r"\bdebug\.skipKernelTC\b)"
)
_LEAN_NATIVE_RE: Final = re.compile(r"\b(?:native_decide|Lean\.ofReduceBool|Lean\.trustCompiler)\b")
_LEAN_META_RE: Final = re.compile(
    r"(?:^\s*(?:local\s+|scoped\s+)?(?:elab|macro|macro_rules|notation|infix[lr]?|prefix|postfix)\b|"
    r"^\s*local\s+instance\b|"
    r"^\s*attribute\s*\[\s*(?:local\s+|scoped\s+)?instance\b)"
)
_LEAN_CHOOSE_RE: Final = re.compile(r"\bClassical\.choose\b")

# Dafny patterns
_DAFNY_ATTRS: Final = r"(?:\{:[^}]*\}\s*)*"
_DAFNY_MODS: Final = r"(?:(?:ghost|twostate|least|greatest|static|opaque)\s+)*"
_DAFNY_BYPASS_RE: Final = re.compile(r"(?:\bassume\b|\{:axiom\b|\{:verify\s+false\s*\})")
_DAFNY_CALLABLE_RE: Final = re.compile(
    rf"^\s*{_DAFNY_MODS}(?P<kind>lemma|method|function|predicate)\s+(?:method\s+)?{_DAFNY_ATTRS}(?P<name>[A-Za-z_]\w*)"
)
_DAFNY_SPEC_START_RE: Final = re.compile(
    rf"^\s*{_DAFNY_MODS}(?P<kind>function|predicate|datatype|codatatype|lemma|method)\s+(?:method\s+)?"
    rf"{_DAFNY_ATTRS}(?P<name>[A-Za-z_]\w*)"
)
_DAFNY_ABSTRACT_SCOPE_RE: Final = re.compile(r"\b(?:trait\s+\w+|abstract\s+module\s+[\w.]+)")
_DAFNY_TOP_CONTINUATION_RE: Final = re.compile(
    r"^\s*(?:(?:ghost|twostate|least|greatest|static|opaque|abstract)\s+)*"
    r"(?:lemma|method|function|predicate|datatype|codatatype|class|module|trait|newtype|type|const|import|include)\b"
)
_BODY_BRACE_RE: Final = re.compile(r"\{(?!:)")

# Rust (Verus / Creusot / Prusti / Kani) patterns
_RUST_BYPASS_RE: Final = re.compile(
    r"(?:\badmit\s*\(\s*\)|"
    r"\bassume_specification\b|"
    r"#\[\s*verifier\s*(?:::\s*|\(\s*)(?:external_body|external_fn_specification|external_type_specification|external|admit|truncate)\b|"
    r"#\[\s*(?:creusot\s*::\s*)?trusted\s*\])"
)
_RUST_VERUS_ASSUME_RE: Final = re.compile(r"(?<![:\w])assume\s*\(")
_RUST_UNIMPL_RE: Final = re.compile(r"\b(?:unimplemented|todo)\s*!")
_RUST_KANI_FALSE_RE: Final = re.compile(r"\bkani\s*::\s*assume\s*\(\s*false\s*\)")
_RUST_FN_RE: Final = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:(?:open|closed|default|const|async|unsafe|extern)\s+)*"
    r"(?:(?P<mode>spec|proof|exec)\s+)?fn\s+(?P<name>[A-Za-z_]\w*)"
)
_RUST_CONTRACT_RE: Final = re.compile(
    r"\b(?:requires|ensures|recommends|decreases|modifies|"
    r"kani\s*::\s*(?:requires|ensures|modifies|proof_for_contract))\b"
)
_RUST_HARNESS_RE: Final = re.compile(r"kani\s*::\s*proof\b")

# TLA+ / TLC patterns
_TLA_OMITTED_RE: Final = re.compile(r"\bOMITTED\b")
_CFG_INV_OR_PROP_RE: Final = re.compile(r"(?m)^\s*(?:INVARIANTS?|PROPERT(?:Y|IES))\b")
_CFG_SPEC_OR_NEXT_RE: Final = re.compile(r"(?m)^\s*(?:SPECIFICATION|NEXT)\b")
_CFG_NO_DEADLOCK_RE: Final = re.compile(r"^\s*CHECK_DEADLOCK\s+FALSE\b")
_TLA_DEF_RE: Final = re.compile(r"^(?:LOCAL\s+)?(?P<name>[A-Za-z_]\w*)\s*(?:\([^)]*\)|\[[^\]]*\])?\s*==")
_TLA_THEOREM_RE: Final = re.compile(
    r"^(?:THEOREM|LEMMA|COROLLARY|PROPOSITION)\b\s*(?:(?P<name>[A-Za-z_]\w*)\s*==)?"
)
_TLA_KEYWORD_RE: Final = re.compile(
    r"^(?P<kw>VARIABLES?|CONSTANTS?|EXTENDS|ASSUME|ASSUMPTION|AXIOM|RECURSIVE|INSTANCE)\b"
)
_TLA_PROOF_START_RE: Final = re.compile(r"^\s*(?:PROOF|BY|OBVIOUS|OMITTED|<\d+>)")

# Quint and Alloy item starts (for per-item freezing)
_QNT_ITEM_RE: Final = re.compile(
    r"^(?P<indent>\s*)(?:pure\s+)?(?P<kind>val|def|action|temporal|run|var|const|assume|type|import|export)\b"
    r"\s*(?P<name>[A-Za-z_]\w*)?"
)
_ALS_ITEM_RE: Final = re.compile(
    r"^(?P<indent>\s*)(?:(?:abstract|one|lone|some|var|private)\s+)*"
    r"(?P<kind>sig|fact|pred|fun|assert|run|check|open|module|enum)\b\s*(?P<name>[A-Za-z_][\w']*)?"
)

# Proof scaffolding that may change after freezing (convention documented in SKILL.md):
# inductive-invariant strengthenings, helpers, auxiliary definitions, and lemmas. Only
# definitions qualify, and only while no frozen item refers to them (`_close_over_exempt`).
_INTERNAL_NAME_RE: Final = re.compile(r"(?i)^(?:indinv|iinv|inductive|aux|lemma)|helper")
_IDENT_RE: Final = re.compile(r"[A-Za-z_]\w*")
_QNT_EXEMPTABLE: Final = frozenset({"val", "def", "action", "temporal"})
_ALS_EXEMPTABLE: Final = frozenset({"pred", "fun"})

# Item kinds that constrain or import, so adding a new one after the freeze can weaken a check.
_ACSL_CONSTRAINT_KINDS: Final = frozenset({"acsl:axiom", "acsl:axiomatic"})
_CONSTRAINT_KINDS: Final[dict[str, frozenset[str]]] = {
    ".tla": frozenset({"AXIOM", "ASSUME", "EXTENDS", "INSTANCE"}),
    ".qnt": frozenset({"assume", "import", "export"}),
    ".als": frozenset({"fact", "sig", "open"}),
    ".c": _ACSL_CONSTRAINT_KINDS,
    ".h": _ACSL_CONSTRAINT_KINDS,
}
_ITEM_KIND_RE: Final = re.compile(r"[^\s@#]+")

# Alloy patterns
_ALLOY_CHECK_RE: Final = re.compile(r"(?m)^\s*(?:[\w]+\s*:\s*)?check\b")
_ALLOY_RUN_RE: Final = re.compile(r"(?m)^\s*(?:[\w]+\s*:\s*)?run\b")

# C / ACSL patterns
_ACSL_BLOCK_RE: Final = re.compile(r"/\*@(.*?)\*/|((?://@[^\n]*(?:\n[ \t]*//@[^\n]*)*))", re.DOTALL)
_ACSL_BYPASS_RE: Final = re.compile(r"(?:\badmit\b|\bassumes\s+\\false\b)")
_ACSL_INTERNAL_RE: Final = re.compile(r"^\s*(?:loop|assert|check|ghost|invariant)\b")
_ACSL_CONTRACT_RE: Final = re.compile(
    r"\b(?:requires|ensures|assigns|behavior|predicate|logic|lemma|axiomatic|axiom|inductive|"
    r"global\s+invariant|type\s+invariant|terminates|decreases|frees|allocates)\b"
)
_ACSL_GLOBAL_NAME_RE: Final = re.compile(r"\b(predicate|lemma|axiomatic|axiom|inductive)\s+([A-Za-z_]\w*)")
_ACSL_LOGIC_NAME_RE: Final = re.compile(r"\blogic\s+[\w\s*<>]*?\b([A-Za-z_]\w*)\s*[({=]")
_C_FN_DEF_RE: Final = re.compile(
    r"(?m)^[A-Za-z_][\w \t\*]*?\b(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^;{}]*)\)\s*\{"
)
_C_KEYWORDS: Final = frozenset({"if", "for", "while", "switch", "return", "else", "do", "sizeof"})

# Run-command patterns (shell, Makefile, CI YAML, TOML)
_BMC_DISABLE_RE: Final = re.compile(
    r"(?<![\w-])(?:--no-unwinding-assertions|--partial-loops|--no-unwinding-checks)\b|"
    r"(?<![\w-])no-unwinding-checks\s*=\s*true\b"
)
_BMC_WEAK_RE: Final = re.compile(r"(?<![\w-])--(?:no-standard-checks|no-default-checks)\b")
_CBMC_CMD_RE: Final = re.compile(r"(?:^|[\s;&|(/])cbmc(?=\s|$)")
_CBMC_EXPLICIT_UNWIND_RE: Final = re.compile(r"(?<![\w-])--unwinding-assertions\b")
_CMD_SEPARATOR_RE: Final = re.compile(r"&&|\|\||;|\||(?<![<>])&(?!>)")
_CMD_ASSIGN_RE: Final = re.compile(
    r"^\s*(?:-\s+)?(?:export\s+|override\s+|readonly\s+|local\s+)?(?P<name>[A-Za-z_]\w*)\s*"
    r"(?:[:?+!]?=|:(?=\s|$))\s*(?P<value>.*)$"
)
_CMD_VAR_REF_RE: Final = re.compile(
    r"\$\{\{\s*(?:[A-Za-z_]\w*\.)*(?P<gh>[A-Za-z_]\w*)\s*\}\}|\$[{(](?P<br>[A-Za-z_]\w*)|\$(?P<bare>[A-Za-z_]\w*)"
)

# Z3 Python patterns (regex fallback when the file does not parse)
_Z3_IMPORT_RE: Final = re.compile(r"\b(?:import\s+z3|from\s+z3\s+import)\b")
_Z3_UNSAT_RE: Final = re.compile(r"\bunsat\b")
_Z3_SAT_RE: Final = re.compile(r"\bsat\b")
_Z3_SOLVER_CTORS: Final = frozenset({"Solver", "SolverFor", "SimpleSolver", "Optimize"})
_Z3_ASSERT_METHODS: Final = frozenset({"add", "append", "insert", "assert_exprs", "assert_and_track"})
_PY_SPEC_NAME_RE: Final = re.compile(
    r"(?i)(?:^|_)(?:pre|post|spec|inv|invariant|prop|property|safety|precond|postcond|"
    r"precondition|postcondition|valid|requires|ensures)(?:_|$)"
)


def _strip_hash_comments(text: str) -> list[str]:
    """Blank `#` comments that start a word outside quotes (shell, Make, YAML, TOML); keep strings.

    Quote state resets at every line, so a stray apostrophe can only keep more text (fail closed).
    """
    out: list[str] = []
    for line in text.splitlines():
        cut = len(line)
        quote = ""
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "\\" and quote != "'":
                i += 2  # Escaped character, inside double quotes or unquoted.
                continue
            if quote:
                if ch == quote:
                    quote = ""
            elif ch in "'\"":
                quote = ch
            elif ch == "#" and (i == 0 or line[i - 1].isspace()):
                cut = i
                break
            i += 1
        out.append(line[:cut] + " " * (len(line) - cut))
    return out


def _logical_commands(lines: Sequence[str]) -> list[tuple[int, str]]:
    """Join backslash-continued lines; return `(first line number, command text)` pairs."""
    commands: list[tuple[int, str]] = []
    buf: list[str] = []
    start = 1
    for idx, line in enumerate(lines, start=1):
        if not buf:
            start = idx
        body = line.rstrip()
        if body.endswith("\\"):
            buf.append(body[:-1])
            continue
        buf.append(line)
        commands.append((start, " ".join(buf)))
        buf = []
    if buf:
        commands.append((start, " ".join(buf)))
    return commands


def _command_assignments(commands: Sequence[tuple[int, str]]) -> dict[str, list[str]]:
    """Map variable names to every value assigned to them (shell, Make, YAML `env:`, TOML)."""
    assignments: dict[str, list[str]] = {}
    for _, command in commands:
        m = _CMD_ASSIGN_RE.match(command)
        if m is not None:
            assignments.setdefault(m.group("name"), []).append(m.group("value"))
    return assignments


def _passes_explicit_unwind(segment: str, assignments: dict[str, list[str]], seen: set[str]) -> bool:
    """True if this one `cbmc` invocation passes `--unwinding-assertions`, directly or through a variable."""
    if _CBMC_EXPLICIT_UNWIND_RE.search(segment):
        return True
    for m in _CMD_VAR_REF_RE.finditer(segment):
        name = m.group("gh") or m.group("br") or m.group("bare")
        if name in seen:
            continue
        seen.add(name)
        if any(_passes_explicit_unwind(value, assignments, seen) for value in assignments.get(name, ())):
            return True
    return False


def strip_code_preserving_lines(text: str, suffix: str, *, keep_strings: bool = False) -> list[str]:
    """Replace comments (and, unless `keep_strings`, string literals in source files) with spaces, preserving lines."""
    if suffix in _COMMAND_KINDS:
        return _strip_hash_comments(text)

    def _keep(chunk: str) -> str:
        """String-literal text: kept verbatim with `keep_strings`, else blanked (newlines preserved)."""
        return chunk if keep_strings else "".join("\n" if c == "\n" else " " for c in chunk)

    n = len(text)
    out: list[str] = []
    i = 0
    in_tla_header = suffix == ".tla"

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_tla_header:
            eol = text.find("\n", i)
            line_end = n if eol == -1 else eol
            if text.startswith("----", i) and "MODULE" in text[i:line_end]:
                in_tla_header = False
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
                continue

        if ch == "\n":
            out.append("\n")
            i += 1
            continue

        if suffix == ".py" and ch in {'"', "'"}:
            quote3 = ch * 3
            if text.startswith(quote3, i):
                out.append(_keep(quote3))
                i += 3
                while i < n and not text.startswith(quote3, i):
                    if text[i] == "\\" and i + 1 < n:
                        out.append(_keep(text[i]))
                        out.append(_keep(text[i + 1]))
                        i += 2
                        continue
                    out.append(_keep(text[i]))
                    i += 1
                if i < n:
                    out.append(_keep(quote3))
                    i += 3
                continue
            q = ch
            out.append(_keep(q))
            i += 1
            while i < n and text[i] != q and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] != "\n":
                    out.append(_keep(text[i : i + 2]))
                    i += 2
                    continue
                out.append(_keep(text[i]))
                i += 1
            if i < n and text[i] == q:
                out.append(_keep(q))
                i += 1
            continue

        if ch == '"':
            out.append(_keep('"'))
            i += 1
            while i < n and text[i] != '"' and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] != "\n":
                    out.append(_keep(text[i : i + 2]))
                    i += 2
                    continue
                out.append(_keep(text[i]))
                i += 1
            if i < n and text[i] == '"':
                out.append(_keep('"'))
                i += 1
            continue

        if suffix == ".lean":
            if ch == "-" and nxt == "-":
                while i < n and text[i] != "\n":
                    out.append(" ")
                    i += 1
                continue
            if ch == "/" and nxt == "-":
                depth = 1
                out.append("  ")
                i += 2
                while i < n and depth > 0:
                    if text[i] == "/" and i + 1 < n and text[i + 1] == "-":
                        depth += 1
                        out.append("  ")
                        i += 2
                    elif text[i] == "-" and i + 1 < n and text[i + 1] == "/":
                        depth -= 1
                        out.append("  ")
                        i += 2
                    else:
                        out.append("\n" if text[i] == "\n" else " ")
                        i += 1
                continue

        if suffix in {".tla", ".cfg"}:
            if ch == "\\" and nxt == "*":
                while i < n and text[i] != "\n":
                    out.append(" ")
                    i += 1
                continue
            if ch == "(" and nxt == "*":
                depth = 1
                out.append("  ")
                i += 2
                while i < n and depth > 0:
                    if text[i] == "(" and i + 1 < n and text[i + 1] == "*":
                        depth += 1
                        out.append("  ")
                        i += 2
                    elif text[i] == "*" and i + 1 < n and text[i + 1] == ")":
                        depth -= 1
                        out.append("  ")
                        i += 2
                    else:
                        out.append("\n" if text[i] == "\n" else " ")
                        i += 1
                continue

        if suffix in {".dfy", ".rs", ".qnt", ".als", ".c", ".h"}:
            if (ch == "/" and nxt == "/") or (suffix == ".als" and ch == "-" and nxt == "-"):
                while i < n and text[i] != "\n":
                    out.append(" ")
                    i += 1
                continue
            if ch == "/" and nxt == "*":
                out.append("  ")
                i += 2
                while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                    out.append("\n" if text[i] == "\n" else " ")
                    i += 1
                if i < n:
                    out.append("  ")
                    i += 2
                continue

        if suffix == ".py" and ch == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out).splitlines()


def _extract_waivers(
    raw_lines: Sequence[str], comment_lines: Sequence[str], rel_path: str
) -> tuple[dict[tuple[int, str], str], list[Finding]]:
    """Parse `fv-gate: allow FVxxx -- <reason>` waivers written in comments; flag reasonless waivers.

    `comment_lines` is the text with only comments blanked, so a waiver counts only
    where its position was blanked, never inside a string literal or code.
    """
    waivers: dict[tuple[int, str], str] = {}
    errors: list[Finding] = []
    for idx, raw in enumerate(raw_lines, start=1):
        m = _WAIVER_RE.search(raw)
        if m is None:
            continue
        masked = comment_lines[idx - 1] if idx <= len(comment_lines) else ""
        if m.start() < len(masked) and not masked[m.start()].isspace():
            continue  # Not in a comment (e.g., test data inside a string literal).
        code = m.group(1)
        tail = m.group(2).strip()
        if not tail.startswith("--") or not tail[2:].strip():
            errors.append(
                Finding(
                    code="FV000",
                    severity=Severity.BLOCKING,
                    path=rel_path,
                    line=idx,
                    message=f"Waiver for {code} must include `-- <justification>`.",
                    snippet=raw.strip(),
                )
            )
            continue
        reason = tail[2:].strip()
        waivers[(idx, code)] = reason
        waivers[(idx + 1, code)] = reason
    return waivers, errors


@dataclass(slots=True)
class _Emitter:
    """Collects findings for one file, diverting waived ones into a separate list."""

    path: str
    raw_lines: Sequence[str]
    waivers: dict[tuple[int, str], str]
    findings: list[Finding] = field(default_factory=list)
    waived: list[Finding] = field(default_factory=list)

    def emit(self, code: str, severity: Severity, line: int, message: str, snippet: str | None = None) -> None:
        if snippet is None:
            snippet = self.raw_lines[line - 1] if 0 < line <= len(self.raw_lines) else ""
        reason = self.waivers.get((line, code))
        finding = Finding(
            code=code,
            severity=severity,
            path=self.path,
            line=line,
            message=message,
            snippet=snippet.strip(),
            waiver=reason or "",
        )
        (self.waived if reason is not None else self.findings).append(finding)


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _match_brace(text: str, open_idx: int) -> int:
    """Return the index of the `}` matching the `{` at `open_idx` (or len(text) - 1 if unbalanced)."""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(text) - 1


def _dafny_abstract_lines(joined: str) -> set[int]:
    """Line numbers inside `trait` and `abstract module` bodies, where bodyless members are legitimate."""
    lines: set[int] = set()
    for m in _DAFNY_ABSTRACT_SCOPE_RE.finditer(joined):
        brace = _BODY_BRACE_RE.search(joined, m.end())
        if brace is None:
            continue
        end = _match_brace(joined, brace.start())
        lines.update(range(_line_of(joined, m.start()), _line_of(joined, end) + 1))
    return lines


def _check_dafny_bodyless_decls(clean_lines: Sequence[str], emitter: _Emitter) -> None:
    """Flag bodyless `lemma`/`method`, and bodyless `function`/`predicate` with `ensures`, outside abstract scopes."""
    exempt = _dafny_abstract_lines("\n".join(clean_lines))
    n = len(clean_lines)
    idx = 0
    while idx < n:
        line = clean_lines[idx]
        m = _DAFNY_CALLABLE_RE.match(line)
        if m is None or (idx + 1) in exempt:
            idx += 1
            continue

        kind = m.group("kind")
        name = m.group("name")
        header = [line[m.end():]]
        found_body = _BODY_BRACE_RE.search(line, m.end()) is not None
        scan = idx + 1
        while not found_body and scan < n:
            sline = clean_lines[scan]
            if not sline.strip():
                scan += 1
                continue
            if _DAFNY_TOP_CONTINUATION_RE.match(sline) or sline.strip() == "}":
                break
            header.append(sline)
            if _BODY_BRACE_RE.search(sline):
                found_body = True
                break
            scan += 1

        if not found_body:
            is_axiom = kind in {"lemma", "method"} or re.search(r"\bensures\b", " ".join(header))
            if is_axiom:
                emitter.emit(
                    "FV004",
                    Severity.BLOCKING,
                    idx + 1,
                    f"Bodyless Dafny {kind} `{name}` acts as an unproved axiom; add a `{{ ... }}` body.",
                )
        idx = max(idx + 1, scan)


def _terminal_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _compares_to_sat(test: ast.AST, positive: bool) -> bool:
    if not isinstance(test, ast.Compare):
        return False
    ops = (ast.Eq, ast.Is) if positive else (ast.NotEq, ast.IsNot)
    if not any(isinstance(op, ops) for op in test.ops):
        return False
    return any(_terminal_name(x) == "sat" for x in (test.left, *test.comparators))


def _imports_z3(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "z3" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "z3":
            return True
    return False


def _z3_vacuity_line(text: str, clean_joined: str) -> int | None:
    """Return the line of the first proof step when a Z3 script never asserts a `sat` witness."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        if not _Z3_IMPORT_RE.search(clean_joined):
            return None
        m = _Z3_UNSAT_RE.search(clean_joined)
        if m is not None and _Z3_SAT_RE.search(clean_joined) is None:
            return _line_of(clean_joined, m.start())
        return None

    if not _imports_z3(tree):
        return None
    proof_lines: list[int] = []
    has_witness = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)) and _terminal_name(node) == "unsat":
            proof_lines.append(node.lineno)
        elif isinstance(node, ast.Call) and _terminal_name(node.func) == "prove":
            proof_lines.append(node.lineno)
        elif isinstance(node, ast.Assert) and _compares_to_sat(node.test, positive=True):
            has_witness = True
        elif (
            isinstance(node, ast.If)
            and _compares_to_sat(node.test, positive=False)
            and any(isinstance(s, ast.Raise) for s in node.body)
        ):
            has_witness = True
    if proof_lines and not has_witness:
        return min(proof_lines)
    return None


def audit_text_detailed(text: str, *, suffix: str, display_path: str) -> tuple[list[Finding], list[Finding]]:
    """Audit one verification file; return `(findings, waived_findings)`."""
    raw_lines = text.splitlines()
    clean_lines = strip_code_preserving_lines(text, suffix)
    comment_lines = strip_code_preserving_lines(text, suffix, keep_strings=True)
    waivers, waiver_errors = _extract_waivers(raw_lines, comment_lines, display_path)
    em = _Emitter(display_path, raw_lines, waivers)
    em.findings.extend(waiver_errors)

    if suffix == ".lean":
        current_kind: str | None = None
        for idx, clean in enumerate(clean_lines, start=1):
            decl = _LEAN_DECL_RE.match(clean)
            if decl is not None:
                current_kind = decl.group("kind")
            if _LEAN_HOLE_RE.search(clean):
                em.emit("FV001", Severity.BLOCKING, idx, "Unproven `sorry`, `admit`, or `sorryAx` hole leaves proof incomplete.")
            if _LEAN_AXIOM_RE.search(clean):
                em.emit(
                    "FV002",
                    Severity.BLOCKING,
                    idx,
                    "Bypass (`axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, `run_cmd`, or `debug.skipKernelTC`) subverts kernel verification.",
                )
            if _LEAN_NATIVE_RE.search(clean):
                em.emit(
                    "FV003",
                    Severity.CHECK,
                    idx,
                    "Native evaluation trusts the compiler and runtime (`<thm>._native.*` axioms); prefer `decide`, `omega`, or `bv_decide`.",
                )
            if _LEAN_META_RE.search(clean) or (
                _LEAN_CHOOSE_RE.search(clean) and current_kind not in _LEAN_PROOF_KINDS
            ):
                em.emit(
                    "FV012",
                    Severity.CHECK,
                    idx,
                    "Custom `elab`/`macro`/`notation`, local instance, or `Classical.choose` in a definition can alter spec elaboration or compute nothing.",
                )

    elif suffix == ".dfy":
        for idx, clean in enumerate(clean_lines, start=1):
            if _DAFNY_BYPASS_RE.search(clean):
                em.emit(
                    "FV004",
                    Severity.BLOCKING,
                    idx,
                    "Unchecked `assume`, `{:axiom}`, or `{:verify false}` weakens Dafny verification.",
                )
        _check_dafny_bodyless_decls(clean_lines, em)

    elif suffix == ".rs":
        has_verus_or_kani = (
            "verus!" in text
            or "#[verifier" in text
            or "proof fn" in text
            or "kani::" in text
        )
        for idx, clean in enumerate(clean_lines, start=1):
            if _RUST_KANI_FALSE_RE.search(clean):
                em.emit(
                    "FV006",
                    Severity.BLOCKING,
                    idx,
                    "`kani::assume(false)` prunes all execution paths, making assertions vacuous.",
                )
            if (
                _RUST_BYPASS_RE.search(clean)
                or (has_verus_or_kani and _RUST_VERUS_ASSUME_RE.search(clean))
                or (has_verus_or_kani and _RUST_UNIMPL_RE.search(clean))
            ):
                em.emit(
                    "FV005",
                    Severity.BLOCKING,
                    idx,
                    "Unproven proof assumption, stub, or trusted body (`admit`, `assume`, `assume_specification`, `external*`, `#[trusted]`, `todo!`/`unimplemented!`).",
                )

    elif suffix == ".tla":
        for idx, clean in enumerate(clean_lines, start=1):
            if _TLA_OMITTED_RE.search(clean):
                em.emit("FV007", Severity.BLOCKING, idx, "TLAPS proof step marked `OMITTED` is unverified.")

    elif suffix == ".cfg":
        joined_clean = "\n".join(clean_lines)
        if _CFG_SPEC_OR_NEXT_RE.search(joined_clean) and not _CFG_INV_OR_PROP_RE.search(joined_clean):
            em.emit(
                "FV007",
                Severity.BLOCKING,
                1,
                "TLC `.cfg` defines `SPECIFICATION`/`NEXT` without any `INVARIANT` or `PROPERTY`.",
            )
        for idx, clean in enumerate(clean_lines, start=1):
            if _CFG_NO_DEADLOCK_RE.search(clean) and "\\*" not in raw_lines[idx - 1]:
                em.emit(
                    "FV008",
                    Severity.CHECK,
                    idx,
                    "`CHECK_DEADLOCK FALSE` without inline `\\*` rationale can mask real protocol deadlocks.",
                )

    elif suffix == ".als":
        joined_clean = "\n".join(clean_lines)
        check_match = _ALLOY_CHECK_RE.search(joined_clean)
        if check_match is not None and _ALLOY_RUN_RE.search(joined_clean) is None:
            em.emit(
                "FV009",
                Severity.CHECK,
                _line_of(joined_clean, check_match.start()),
                "Alloy module runs `check` with zero `run` blocks; inconsistent `fact`s pass `check` vacuously.",
            )

    elif suffix in {".c", ".h"}:
        for m in _ACSL_BLOCK_RE.finditer(text):
            block = m.group(1) if m.group(1) is not None else m.group(2)
            block_start = m.start(1) if m.group(1) is not None else m.start(2)
            sub = _ACSL_BYPASS_RE.search(block)
            if sub is not None:
                em.emit(
                    "FV010",
                    Severity.BLOCKING,
                    _line_of(text, block_start + sub.start()),
                    "ACSL annotation contains unproven `admit` or vacuous `assumes \\false`.",
                )

    elif suffix in _COMMAND_KINDS:
        # Disabling flags are matched on the raw line: no quoting trick can hide one inside a "comment".
        for idx, (raw, clean) in enumerate(zip(raw_lines, clean_lines), start=1):
            if _BMC_DISABLE_RE.search(raw):
                note = "" if _BMC_DISABLE_RE.search(clean) else " (here only in a comment: reword the comment)"
                em.emit(
                    "FV010",
                    Severity.BLOCKING,
                    idx,
                    f"Run command disables unwinding checks; loop iterations past the bound go unchecked{note}.",
                )
            if _BMC_WEAK_RE.search(raw):
                em.emit(
                    "FV014",
                    Severity.CHECK,
                    idx,
                    "Run command disables the default memory-safety and overflow checks.",
                )
        commands = _logical_commands(clean_lines)
        assignments = _command_assignments(commands)
        for start, command in commands:
            for m in _CBMC_CMD_RE.finditer(command):
                segment = _CMD_SEPARATOR_RE.split(command[m.end() :], maxsplit=1)[0]
                if (
                    _BMC_DISABLE_RE.search(segment)
                    or "--version" in segment
                    or "--help" in segment
                    or _passes_explicit_unwind(segment, assignments, set())
                ):
                    continue
                em.emit(
                    "FV014",
                    Severity.CHECK,
                    start,
                    "`cbmc` run without explicit `--unwinding-assertions` (off by default before CBMC 6).",
                )

    elif suffix == ".py":
        line_no = _z3_vacuity_line(text, "\n".join(clean_lines))
        if line_no is not None:
            em.emit(
                "FV011",
                Severity.CHECK,
                line_no,
                "Z3 script proves `unsat` / `prove(...)` without asserting a `sat` witness for its preconditions.",
            )

    return em.findings, em.waived


def audit_text(text: str, *, suffix: str, display_path: str) -> list[Finding]:
    """Audit the contents of a single verification file; return unwaived findings."""
    findings, _ = audit_text_detailed(text, suffix=suffix, display_path=display_path)
    return findings


# --- Frozen Specification Extraction & Comparison ---

_SPEC_DEF_NAME_RE: Final = re.compile(
    r"(?:[Ss]pec|[Pp]re|[Pp]recond|[Pp]ost|[Pp]ostcond|[Ii]nv|[Vv]alid\w*)$"
)
_LEAN_PROP_RETURN_RE: Final = re.compile(r"(?:^|→|->|,)\s*Prop$")


def _norm(text: str) -> str:
    return " ".join(text.split())


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _put(items: dict[str, str], key: str, value: str) -> None:
    """Insert `key`, disambiguating duplicates as `key#2`, `key#3`, ..."""
    final = key
    n = 2
    while final in items:
        final = f"{key}#{n}"
        n += 1
    items[final] = value


def _lean_def_returns_prop(head: str) -> bool:
    """Return True if a Lean `def` signature head has top-level return type `Prop`."""
    depth = 0
    colon_pos: int | None = None
    end_pos = len(head)
    i = 0
    while i < len(head):
        ch = head[i]
        nxt = head[i + 1] if i + 1 < len(head) else ""
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if ch == ":" and nxt not in {":", "="} and (i == 0 or head[i - 1] != ":"):
                if colon_pos is None:
                    colon_pos = i + 1
            elif colon_pos is not None and ch == "|" and nxt != "|" and (i == 0 or head[i - 1] != "|"):
                end_pos = i
                break
        i += 1
    if colon_pos is None:
        return False
    ret_type = _norm(head[colon_pos:end_pos])
    return _LEAN_PROP_RETURN_RE.search(ret_type) is not None


def _split_top_level_lean_body(decl_text: str) -> tuple[str, bool]:
    """Split a Lean declaration into `(signature_head, has_body)` outside `()`, `[]`, `{}`."""
    depth = 0
    n = len(decl_text)
    i = 0
    while i < n:
        ch = decl_text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if decl_text.startswith(":=", i):
                return decl_text[:i], True
            if (
                decl_text.startswith("where", i)
                and (i == 0 or not (decl_text[i - 1].isalnum() or decl_text[i - 1] == "_"))
                and (i + 5 == n or not (decl_text[i + 5].isalnum() or decl_text[i + 5] == "_"))
            ):
                return decl_text[:i], True
        i += 1
    return decl_text, False


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _extract_lean(clean_lines: Sequence[str]) -> dict[str, str]:
    """Freeze theorem statements, structures/inductives/classes/abbrevs, and Prop-valued or spec-named defs."""
    items: dict[str, str] = {}
    scopes: list[tuple[str, str | None]] = []
    n = len(clean_lines)
    i = 0
    while i < n:
        line = clean_lines[i]
        scope = _LEAN_SCOPE_RE.match(line)
        if scope is not None:
            kw, nm = scope.group(1), scope.group(2)
            if kw == "end":
                if scopes:
                    scopes.pop()
            else:
                scopes.append((kw, nm))
            i += 1
            continue
        m = _LEAN_DECL_RE.match(line)
        if m is None:
            i += 1
            continue
        kind = m.group("kind")
        name = m.group("name")
        decl_indent = len(m.group("indent"))
        buf = [line[m.start("kind"):]]
        i += 1
        while i < n:
            nxt = clean_lines[i]
            if nxt.strip() and _indent(nxt) <= decl_indent:
                break
            buf.append(nxt)
            i += 1
        if name is None or kind in {"instance", "example"}:
            continue
        if name.startswith("_root_."):
            full_name = name[len("_root_."):]
        else:
            prefix = ".".join(nm for kw, nm in scopes if kw == "namespace" and nm)
            full_name = f"{prefix}.{name}" if prefix else name
        block = "\n".join(buf)
        head, _ = _split_top_level_lean_body(block)
        if kind in {"theorem", "lemma", "axiom"}:
            _put(items, full_name, _norm(head))
        elif kind in {"structure", "inductive", "class", "abbrev"}:
            _put(items, full_name, _norm(block))
        elif _lean_def_returns_prop(head) or _SPEC_DEF_NAME_RE.search(full_name):
            _put(items, full_name, _norm(block))
    return items


def _extract_dafny(clean_lines: Sequence[str]) -> dict[str, str]:
    """Freeze lemma/method contracts (head up to the body) and full function/predicate/datatype definitions."""
    items: dict[str, str] = {}
    joined = "\n".join(clean_lines)
    offsets = [0]
    for line in clean_lines:
        offsets.append(offsets[-1] + len(line) + 1)
    starts = [idx for idx, line in enumerate(clean_lines) if _DAFNY_TOP_CONTINUATION_RE.match(line)]
    for idx, line in enumerate(clean_lines):
        m = _DAFNY_SPEC_START_RE.match(line)
        if m is None:
            continue
        kind, name = m.group("kind"), m.group("name")
        start = offsets[idx]
        later = [s for s in starts if s > idx]
        limit = offsets[later[0]] if later else len(joined)
        segment = joined[start:limit]
        brace = _BODY_BRACE_RE.search(segment, m.end())
        if kind in {"lemma", "method"}:
            value = segment[: brace.start()] if brace is not None else segment
        elif brace is not None:
            end = _match_brace(joined, start + brace.start())
            value = joined[start : end + 1]
        else:
            value = segment
        _put(items, name, _norm(value))
    return items


def _rust_head_and_body(joined: str, start: int) -> tuple[int, int | None]:
    """From a `fn` at `start`, return `(head_end, body_end)`; body_end is None for bodyless items."""
    depth = 0
    i = start
    while i < len(joined):
        ch = joined[i]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and ch == ";":
            return i, None
        elif depth == 0 and ch == "{":
            return i, _match_brace(joined, i)
        i += 1
    return len(joined), None


def _extract_rust(clean_lines: Sequence[str]) -> dict[str, str]:
    """Freeze Verus `spec fn` bodies, Kani harnesses, and the contract heads of functions with requires/ensures."""
    items: dict[str, str] = {}
    joined = "\n".join(clean_lines)
    offsets = [0]
    for line in clean_lines:
        offsets.append(offsets[-1] + len(line) + 1)
    for idx, line in enumerate(clean_lines):
        m = _RUST_FN_RE.match(line)
        if m is None:
            continue
        attrs: list[str] = []
        j = idx - 1
        while j >= 0 and clean_lines[j].strip().startswith("#["):
            attrs.insert(0, clean_lines[j].strip())
            j -= 1
        attr_text = " ".join(attrs)
        start = offsets[idx]
        head_end, body_end = _rust_head_and_body(joined, start)
        head = joined[start:head_end]
        mode = m.group("mode")
        if mode == "spec" or _RUST_HARNESS_RE.search(attr_text):
            end = body_end + 1 if body_end is not None else head_end
            value = f"{attr_text} {joined[start:end]}"
        elif mode == "proof" or _RUST_CONTRACT_RE.search(head) or _RUST_CONTRACT_RE.search(attr_text):
            value = f"{attr_text} {head}"
        else:
            continue
        _put(items, f"fn {m.group('name')}", _norm(value))
    return items


def _extract_c(text: str, clean_lines: Sequence[str]) -> dict[str, str]:
    """Freeze ACSL function contracts and logic declarations, and CBMC harness functions (`__CPROVER_*`)."""
    items: dict[str, str] = {}
    for m in _ACSL_BLOCK_RE.finditer(text):
        if m.group(1) is not None:
            body = m.group(1)
        else:
            body = re.sub(r"(?m)^[ \t]*//@", " ", m.group(2))
        if _ACSL_INTERNAL_RE.match(body) or not _ACSL_CONTRACT_RE.search(body):
            continue
        glob = _ACSL_GLOBAL_NAME_RE.search(body)
        logic = _ACSL_LOGIC_NAME_RE.search(body)
        if glob is not None:
            key = f"acsl:{glob.group(1)} {glob.group(2)}"
        elif logic is not None:
            key = f"acsl:logic {logic.group(1)}"
        else:
            after = re.match(r"\s*(?:/\*@.*?\*/\s*)*([^;{]*?)\b([A-Za-z_]\w*)\s*\(", text[m.end() : m.end() + 600], re.DOTALL)
            key = f"acsl:contract {after.group(2)}" if after is not None else f"acsl:block {_short_hash(_norm(body))}"
        _put(items, key, _norm(body))

    joined = "\n".join(clean_lines)
    for m in _C_FN_DEF_RE.finditer(joined):
        name = m.group("name")
        if name in _C_KEYWORDS:
            continue
        end = _match_brace(joined, m.end() - 1)
        fn_text = joined[m.start() : end + 1]
        if "__CPROVER_" in fn_text:
            _put(items, f"harness {name}", _norm(fn_text))
    return items


def _extract_python(text: str) -> dict[str, str] | None:
    """Freeze spec-named functions and assignments, and the constraints added to Z3 solvers; None if unparsable."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    items: dict[str, str] = {}
    uses_z3 = _imports_z3(tree)
    solver_names: set[str] = set()
    if uses_z3:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Call)
                and _terminal_name(node.value.func) in _Z3_SOLVER_CTORS
            ):
                solver_names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    solver_adds: dict[str, list[str]] = {}

    def visit(body: Sequence[ast.stmt], scope: str) -> None:
        for stmt in body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not isinstance(stmt, ast.ClassDef) and _PY_SPEC_NAME_RE.search(stmt.name):
                    _put(items, f"{scope}{stmt.name}", _norm(ast.unparse(stmt)))
                    continue
                visit(stmt.body, f"{scope}{stmt.name}.")
                continue
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    if isinstance(target, ast.Name) and _PY_SPEC_NAME_RE.search(target.id):
                        _put(items, f"{scope}{target.id}", _norm(ast.unparse(stmt.value)))
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                if isinstance(stmt.target, ast.Name) and _PY_SPEC_NAME_RE.search(stmt.target.id):
                    _put(items, f"{scope}{stmt.target.id}", _norm(ast.unparse(stmt.value)))
            elif (
                uses_z3
                and isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and isinstance(stmt.value.func, ast.Attribute)
                and stmt.value.func.attr in _Z3_ASSERT_METHODS
                and isinstance(stmt.value.func.value, ast.Name)
                and stmt.value.func.value.id in solver_names
            ):
                key = f"{scope}{stmt.value.func.value.id}.add"
                solver_adds.setdefault(key, []).append(_norm(ast.unparse(stmt.value)))
            for child in ("body", "orelse", "finalbody", "handlers"):
                nested = getattr(stmt, child, None)
                if isinstance(nested, list) and nested and isinstance(nested[0], ast.stmt):
                    visit(nested, scope)

    visit(tree.body, "")
    for key, calls in solver_adds.items():
        _put(items, key, " | ".join(sorted(calls)))
    return items


def _extract_column0_items(
    clean_lines: Sequence[str],
    key_of: Callable[[str], str | None],
    *,
    truncate: Callable[[str], bool] | None = None,
) -> dict[str, str]:
    """Split a module into items that start at column 0; `key_of` names an item or returns None to skip it."""
    items: dict[str, str] = {}
    n = len(clean_lines)
    i = 0
    while i < n:
        line = clean_lines[i]
        if not line.strip() or line[0].isspace() or line.startswith("---") or line.startswith("===="):
            if line.startswith("===="):
                break
            i += 1
            continue
        buf = [line]
        i += 1
        stopped = False
        while i < n:
            nxt = clean_lines[i]
            if nxt.strip() and not nxt[0].isspace():
                break
            if truncate is not None and not stopped and truncate(nxt):
                stopped = True
            if not stopped:
                buf.append(nxt)
            i += 1
        key = key_of(line)
        if key is not None:
            _put(items, key, _norm("\n".join(buf)))
    return items


def _tla_key(line: str) -> str | None:
    thm = _TLA_THEOREM_RE.match(line)
    if thm is not None:
        name = thm.group("name")
        return f"THEOREM {name}" if name else f"THEOREM@{_short_hash(_norm(line))}"
    kw = _TLA_KEYWORD_RE.match(line)
    if kw is not None:
        word = kw.group("kw")
        return {"VARIABLES": "VARIABLE", "CONSTANTS": "CONSTANT", "ASSUMPTION": "ASSUME"}.get(word, word)
    d = _TLA_DEF_RE.match(line)
    if d is not None:
        return d.group("name")
    return f"item@{_short_hash(_norm(line))}"


def _close_over_exempt(frozen: dict[str, str], exempt: dict[str, tuple[str, str]]) -> dict[str, str]:
    """Also freeze scaffolding that a frozen item refers to, directly or through other scaffolding.

    `exempt` maps a scaffolding name to its `(key, text)`. Scaffolding stays editable only
    while no frozen definition, property, or theorem statement depends on it.
    """
    pending = list(frozen.values())
    while pending and exempt:
        for ident in set(_IDENT_RE.findall(pending.pop())):
            hit = exempt.pop(ident, None)
            if hit is not None:
                _put(frozen, hit[0], hit[1])
                pending.append(hit[1])
    return frozen


def _extract_tla(clean_lines: Sequence[str]) -> dict[str, str]:
    """Freeze TLA+ definitions, declarations, and theorem statements; unreferenced scaffolding stays editable."""
    items = _extract_column0_items(clean_lines, _tla_key, truncate=lambda ln: bool(_TLA_PROOF_START_RE.match(ln)))
    exempt = {
        key: (key, items.pop(key))
        for key in list(items)
        if _IDENT_RE.fullmatch(key) and _INTERNAL_NAME_RE.search(key)
    }
    return _close_over_exempt(items, exempt)


def _extract_by_item_regex(
    clean_lines: Sequence[str], item_re: re.Pattern[str], exemptable: frozenset[str]
) -> dict[str, str]:
    """Split a Quint/Alloy module at its outermost item starts; freeze all but unreferenced scaffolding.

    Only definition kinds in `exemptable` can be scaffolding; facts, signatures, assumptions, and
    imports are always frozen. Unnamed items are keyed by content, so reordering them is harmless.
    """
    starts = [(idx, m) for idx, line in enumerate(clean_lines) if (m := item_re.match(line)) is not None]
    if not starts:
        return {}
    outer = min(len(m.group("indent")) for _, m in starts)
    starts = [(idx, m) for idx, m in starts if len(m.group("indent")) == outer]
    items: dict[str, str] = {}
    exempt: dict[str, tuple[str, str]] = {}
    for pos, (idx, m) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(clean_lines)
        kind, name = m.group("kind"), m.group("name")
        text = _norm("\n".join(clean_lines[idx:end]))
        if name is None:
            _put(items, f"{kind}@{_short_hash(text)}", text)
        elif kind in exemptable and _INTERNAL_NAME_RE.search(name) and name not in exempt:
            exempt[name] = (f"{kind} {name}", text)
        else:
            _put(items, f"{kind} {name}", text)
    return _close_over_exempt(items, exempt)


def _whole_file_item(clean_lines: Sequence[str]) -> dict[str, str]:
    normalized = _norm(" ".join(clean_lines))
    return {"__module__": f"sha256:{_short_hash(normalized)}:{normalized[:240]}"}


def extract_spec_items(text: str, suffix: str) -> dict[str, str]:
    """Extract normalized specification items so proof and implementation edits pass while spec edits fail."""
    if suffix in _COMMAND_KINDS:
        return {}  # Run commands are covered by FV010/FV014, not by freezing.
    clean_lines = strip_code_preserving_lines(text, suffix)
    if suffix == ".lean":
        return _extract_lean(clean_lines)
    if suffix == ".dfy":
        return _extract_dafny(clean_lines)
    if suffix == ".rs":
        return _extract_rust(clean_lines)
    if suffix in {".c", ".h"}:
        return _extract_c(text, clean_lines)
    if suffix == ".py":
        py_items = _extract_python(text)
        return py_items if py_items is not None else _whole_file_item(clean_lines)
    if suffix == ".tla":
        return _extract_tla(clean_lines)
    if suffix == ".qnt":
        return _extract_by_item_regex(clean_lines, _QNT_ITEM_RE, _QNT_EXEMPTABLE)
    if suffix == ".als":
        return _extract_by_item_regex(clean_lines, _ALS_ITEM_RE, _ALS_EXEMPTABLE)
    return _whole_file_item(clean_lines)  # .cfg: constants, invariants, and properties checked


def _read_bounded_utf8(fpath: pathlib.Path) -> str:
    """Read a UTF-8 text file after enforcing `MAX_FILE_BYTES`."""
    size = fpath.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(
            f"'{fpath}' ({size} bytes) exceeds {MAX_FILE_BYTES}-byte limit; "
            "pass individual formal spec/proof files instead of large generated artifacts"
        )
    return fpath.read_text(encoding="utf-8")


def _atomic_write_json(target: pathlib.Path, payload: dict[str, object]) -> None:
    """Write JSON atomically (`temp + fsync + os.replace`) so interrupted runs never corrupt state."""
    target.parent.mkdir(parents=True, exist_ok=True)
    serialized = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".fv-tmp-", delete=False) as tmp:
        tmp_path = pathlib.Path(tmp.name)
        try:
            tmp.write(serialized)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
    os.replace(tmp_path, target)


def _display(fpath: pathlib.Path, cwd: pathlib.Path) -> str:
    try:
        return str(fpath.resolve().relative_to(cwd.resolve()))
    except ValueError:
        return str(fpath)


def _display_lexical(path: pathlib.Path, cwd: pathlib.Path) -> str:
    """Display a path without following symlinks (for findings about the link itself)."""
    rel = os.path.relpath(path, cwd.resolve())
    return str(path) if rel.startswith("..") else rel


def _lexical_abs(path: pathlib.Path) -> pathlib.Path:
    """Absolute path with the parent resolved but the last component kept, even if it is a symlink."""
    absolute = pathlib.Path(os.path.abspath(path))
    return absolute.parent.resolve() / absolute.name if absolute.name else absolute.resolve()


def _manifest_key(fpath: pathlib.Path, manifest_dir: pathlib.Path) -> str:
    """Key a file by its path relative to the snapshot's directory, so checks work from any cwd."""
    return pathlib.Path(os.path.relpath(fpath.resolve(), manifest_dir)).as_posix()


def _within(path: pathlib.Path, roots: Sequence[pathlib.Path]) -> bool:
    return any(path == root or root in path.parents for root in roots)


def _scope_roots(targets: Sequence[pathlib.Path]) -> list[pathlib.Path]:
    """Both the resolved and the as-written form of each target, so a target that is a symlink stays in scope."""
    roots: list[pathlib.Path] = []
    for target in targets:
        for root in (target.resolve(), _lexical_abs(target)):
            if root not in roots:
                roots.append(root)
    return roots


def _item_kind(key: str) -> str:
    m = _ITEM_KIND_RE.match(key)
    return m.group(0) if m is not None else key


def _compare_items(display: str, baseline: dict[str, str], current: dict[str, str], kind: str) -> list[Finding]:
    findings: list[Finding] = []
    for name, expected_sig in baseline.items():
        actual_sig = current.get(name)
        if actual_sig is None:
            findings.append(
                Finding(
                    code="FV013",
                    severity=Severity.BLOCKING,
                    path=display,
                    line=1,
                    message=f"Frozen specification item `{name}` was deleted or renamed.",
                    snippet=expected_sig[:120],
                )
            )
        elif actual_sig != expected_sig:
            findings.append(
                Finding(
                    code="FV013",
                    severity=Severity.BLOCKING,
                    path=display,
                    line=1,
                    message=f"Frozen specification item `{name}` was modified without re-approval.",
                    snippet=f"was: {expected_sig[:80]} | now: {actual_sig[:80]}",
                )
            )
    constraint_kinds = _CONSTRAINT_KINDS.get(kind, frozenset())
    for name in sorted(current.keys() - baseline.keys()):
        if _item_kind(name) in constraint_kinds:
            findings.append(
                Finding(
                    code="FV013",
                    severity=Severity.BLOCKING,
                    path=display,
                    line=1,
                    message=f"New `{name}` added after the freeze; new facts, assumptions, and imports need re-approval.",
                    snippet=current[name][:120],
                )
            )
    return findings


def _deleted_file_finding(display: str) -> Finding:
    return Finding(
        code="FV013",
        severity=Severity.BLOCKING,
        path=display,
        line=1,
        message="Frozen file was deleted or renamed.",
        snippet="",
    )


def _symlinked_file_finding(display: str) -> Finding:
    return Finding(
        code="FV013",
        severity=Severity.BLOCKING,
        path=display,
        line=1,
        message="Frozen file is now a symlink or sits under a symlinked directory; restore the real file.",
        snippet="",
    )


def _git(args: Sequence[str], cwd: pathlib.Path) -> str | None:
    """Run `git`; return stdout, or None if git is missing or the command fails."""
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=10.0,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


def _check_against_manifest(
    targets: Sequence[pathlib.Path],
    files: Sequence[pathlib.Path],
    manifest: dict[str, dict[str, str]],
    manifest_dir: pathlib.Path,
    cwd: pathlib.Path,
) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[str] = set()
    for fpath in files:
        if fpath.is_symlink():
            continue  # An explicit symlink target: judged below by the path it replaces.
        key = _manifest_key(fpath, manifest_dir)
        seen.add(key)
        baseline = manifest.get(key)
        if baseline is None:
            continue
        kind = file_kind(fpath) or fpath.suffix
        current = extract_spec_items(_read_bounded_utf8(fpath), kind)
        findings.extend(_compare_items(_display(fpath, cwd), baseline, current, kind))

    roots = _scope_roots(targets)
    for key, baseline in sorted(manifest.items()):
        if key in seen:
            continue
        path = pathlib.Path(os.path.normpath(manifest_dir / key))  # Lexical: never follow a substituted link.
        if not _within(path, roots):
            continue
        display = _display_lexical(path, cwd)
        if path.resolve() != path:
            findings.append(_symlinked_file_finding(display))
        elif path.is_file():
            kind = file_kind(path) or path.suffix
            current = extract_spec_items(_read_bounded_utf8(path), kind)
            findings.extend(_compare_items(display, baseline, current, kind))
        else:
            findings.append(_deleted_file_finding(display))
    return findings


def _check_against_git(
    targets: Sequence[pathlib.Path],
    files: Sequence[pathlib.Path],
    rev: str,
    cwd: pathlib.Path,
    frozen_file: pathlib.Path,
) -> list[Finding]:
    top_out = _git(["rev-parse", "--show-toplevel"], cwd)
    if top_out is None:
        raise ValueError(
            f"no snapshot at '{frozen_file}' and '{cwd}' is not inside a git repository; "
            "run '--freeze' first or pass '--frozen-file'"
        )
    top = pathlib.Path(top_out.strip()).resolve()
    if _git(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], top) is None:
        raise ValueError(f"git revision '{rev}' does not exist; pass an existing '--base-git' revision")

    findings: list[Finding] = []
    compared: set[str] = set()
    for fpath in files:
        if fpath.is_symlink():
            continue  # An explicit symlink target: judged below by the path it replaces.
        rel = os.path.relpath(fpath.resolve(), top)
        if rel.startswith(".."):
            continue
        rel_posix = pathlib.Path(rel).as_posix()
        compared.add(rel_posix)
        old = _git(["show", f"{rev}:{rel_posix}"], top)
        if old is None:
            continue  # New since `rev`: nothing frozen yet.
        kind = file_kind(fpath) or fpath.suffix
        findings.extend(
            _compare_items(
                _display(fpath, cwd),
                extract_spec_items(old, kind),
                extract_spec_items(_read_bounded_utf8(fpath), kind),
                kind,
            )
        )

    for root in _scope_roots(targets):
        rel_t = os.path.relpath(root, top)
        if rel_t.startswith(".."):
            continue
        listing = _git(["ls-tree", "-r", rev, "--", pathlib.Path(rel_t).as_posix()], top)
        for entry in (listing or "").splitlines():
            meta, _, rel = entry.partition("\t")
            if rel in compared or meta.split(" ")[0] not in {"100644", "100755"}:
                continue  # Already compared, or not a regular file at `rev` (e.g. a symlink then too).
            compared.add(rel)
            path = top / rel
            old_kind = file_kind(path)
            if old_kind is None or any(part in _SKIP_DIRS for part in pathlib.PurePosixPath(rel).parts):
                continue
            display = _display_lexical(path, cwd)
            old = _git(["show", f"{rev}:{rel}"], top)
            if old is None or not extract_spec_items(old, old_kind):
                continue
            if path.resolve() != path:
                findings.append(_symlinked_file_finding(display))
            elif path.is_file():
                findings.extend(
                    _compare_items(
                        display,
                        extract_spec_items(old, old_kind),
                        extract_spec_items(_read_bounded_utf8(path), old_kind),
                        old_kind,
                    )
                )
            else:
                findings.append(_deleted_file_finding(display))
    return findings


def check_frozen_specs(
    targets: Sequence[pathlib.Path],
    files: Sequence[pathlib.Path],
    *,
    frozen_file: pathlib.Path,
    git_rev: str | None,
    cwd: pathlib.Path,
) -> list[Finding]:
    """Compare current spec items against `.fv-frozen.json` or a git revision; fail closed on missing baselines."""
    if git_rev is None and frozen_file.exists():
        raw_obj = json.loads(_read_bounded_utf8(frozen_file))
        if not isinstance(raw_obj, dict) or not isinstance(raw_obj.get("files"), dict):
            raise ValueError(f"'{frozen_file}' is not a proof_gate snapshot")
        if raw_obj.get("version") != MANIFEST_VERSION:
            raise ValueError(
                f"'{frozen_file}' has snapshot version {raw_obj.get('version')}, expected {MANIFEST_VERSION}; "
                "re-run '--freeze' after a human re-approves the specs"
            )
        manifest_dir = frozen_file.resolve().parent
        return _check_against_manifest(targets, files, raw_obj["files"], manifest_dir, cwd)
    return _check_against_git(targets, files, git_rev or "HEAD", cwd, frozen_file)


def iter_target_files(targets: Sequence[pathlib.Path]) -> Iterator[pathlib.Path]:
    """Yield supported verification files deterministically in sorted order."""
    for target in targets:
        if target.is_file():
            if file_kind(target) is not None:
                yield target
            else:
                sys.stderr.write(f"warning: skipping unsupported file '{target}'.\n")
            continue
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
            root_path = pathlib.Path(root)
            for fname in sorted(files):
                fpath = root_path / fname
                if file_kind(fpath) is not None:
                    yield fpath  # Symlinked files too: their content is audited; --check-frozen flags them.


class _FriendlyArgumentParser(argparse.ArgumentParser):
    """ArgumentParser emitting concise 3-part errors and flag typo hints to stderr."""

    @override
    def error(self, message: str) -> Never:
        hint = ""
        bad_opt = re.search(r"unrecognized arguments:\s*(--?[A-Za-z0-9_-]+)", message)
        if bad_opt is not None:
            known: list[str] = []
            for action in self._actions:
                known.extend(action.option_strings)
            matches = difflib.get_close_matches(bad_opt.group(1), known, n=1, cutoff=0.6)
            if matches:
                hint = f" Did you mean '{matches[0]}'?"
        sys.stderr.write(
            f"error: {message}.{hint}\n"
            f"Run '{self.prog} --help' to see usage and examples.\n"
        )
        raise SystemExit(2)


def _use_color(mode: str) -> bool:
    if mode == "never":
        return False
    if os.environ.get("NO_COLOR", "") != "" or os.environ.get("TERM") == "dumb":
        return False
    if mode == "always":
        return True
    return sys.stdout.isatty()


def _format_human(
    findings: Sequence[Finding], waived: Sequence[Finding], *, files_checked: int, color: bool
) -> str:
    red = "\033[31m" if color else ""
    yellow = "\033[33m" if color else ""
    green = "\033[32m" if color else ""
    reset = "\033[0m" if color else ""

    lines: list[str] = []
    for f in findings:
        tag = f"{red}✗ BLOCKING{reset}" if f.severity is Severity.BLOCKING else f"{yellow}! CHECK{reset}"
        lines.append(f"{tag} [{f.code}] {f.path}:{f.line}: {f.message}")
        if f.snippet:
            lines.append(f"    {f.snippet}")
    for f in waived:
        lines.append(f"~ WAIVED [{f.code}] {f.path}:{f.line}: {f.waiver}")
    blocking = sum(1 for f in findings if f.severity is Severity.BLOCKING)
    checks = len(findings) - blocking
    waived_note = f", {len(waived)} waived (needs human approval)" if waived else ""
    if not findings:
        lines.append(f"{green}OK{reset} Checked {files_checked} file(s): 0 findings{waived_note}.")
    else:
        lines.append(
            f"Checked {files_checked} file(s): {blocking} BLOCKING, {checks} CHECK finding(s){waived_note}."
        )
    return "\n".join(lines) + "\n"


def _format_plain(findings: Sequence[Finding]) -> str:
    return "".join(
        f"{f.severity}\t{f.code}\t{f.path}\t{f.line}\t{f.message}\n" for f in findings
    )


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser with examples first."""
    examples = (
        "Examples:\n"
        "  python3 proof_gate.py specs/ proofs/\n"
        "  python3 proof_gate.py --freeze proofs/\n"
        "  python3 proof_gate.py --strict --check-frozen proofs/\n"
        "  python3 proof_gate.py --json --check-frozen --base-git main proofs/\n"
        "  python3 proof_gate.py --list-rules\n"
    )
    parser = _FriendlyArgumentParser(
        prog="proof_gate.py",
        description="Audit formal verification specs, proofs, solver scripts, and prover run commands for loopholes, vacuity, and spec drift.",
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Files or directories to scan (.lean .dfy .rs .tla .cfg .qnt .als .c .h .py; run commands in .sh .mk .yml .yaml .toml, Makefile, justfile).",
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help=f"Snapshot normalized spec contracts to {DEFAULT_FROZEN_PATH} (or --frozen-file) and exit 0.",
    )
    parser.add_argument(
        "--check-frozen",
        action="store_true",
        help=f"Verify spec contracts match {DEFAULT_FROZEN_PATH} (or --base-git <rev>, default HEAD if no snapshot file).",
    )
    parser.add_argument(
        "--frozen-file",
        default=DEFAULT_FROZEN_PATH,
        help=f"Path to frozen spec snapshot JSON (default: {DEFAULT_FROZEN_PATH}).",
    )
    parser.add_argument(
        "--base-git",
        default=None,
        metavar="REV",
        help="Git revision (`HEAD`, `main`, etc.) to compare spec contracts against under --check-frozen.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail (exit 1) on CHECK findings in addition to BLOCKING findings.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON report (findings and waived findings) to stdout.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Emit headerless tab-separated findings (SEVERITY, CODE, PATH, LINE, MESSAGE); waivers are omitted.",
    )
    parser.add_argument(
        "--list-rules",
        action="store_true",
        help="Print the rule catalog and exit 0.",
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="Colorize human TTY output (default: auto; honors NO_COLOR).",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
    )
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return a deterministic POSIX exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.json and args.plain:
        sys.stderr.write("error: '--json' and '--plain' cannot be combined.\nPass only one output format flag.\n")
        return 2

    if args.freeze and args.check_frozen:
        sys.stderr.write("error: '--freeze' and '--check-frozen' cannot be combined.\nFreeze before editing, then run '--check-frozen' after.\n")
        return 2

    if args.list_rules:
        if args.json:
            payload = [
                {"code": r.code, "severity": str(r.severity), "targets": r.targets, "summary": r.summary}
                for r in RULES
            ]
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            for r in RULES:
                sys.stdout.write(f"{r.code}\t{r.severity}\t{r.targets}\t{r.summary}\n")
        return 0

    if not args.paths:
        sys.stderr.write(
            "error: no input paths provided.\n"
            "Pass one or more files or directories, e.g. 'python3 proof_gate.py specs/', or '--list-rules'.\n"
        )
        return 2

    resolved_targets: list[pathlib.Path] = []
    for raw_p in args.paths:
        p = pathlib.Path(raw_p)
        if not p.exists():
            sys.stderr.write(
                f"error: path '{raw_p}' does not exist.\n"
                "Verify the file or directory path and re-run.\n"
            )
            return 2
        resolved_targets.append(p)

    files = list(iter_target_files(resolved_targets))
    no_files_error = (
        "error: no supported files found under the given paths.\n"
        "Point the gate at the spec, proof, or run-command files (see --help for supported types).\n"
    )
    if not files and not args.check_frozen:
        sys.stderr.write(no_files_error)
        return 2
    cwd = pathlib.Path.cwd()
    frozen_path = pathlib.Path(args.frozen_file)

    if args.freeze:
        manifest_dir = frozen_path.resolve().parent
        files_map: dict[str, dict[str, str]] = {}
        for fpath in files:
            if fpath.is_symlink():
                sys.stderr.write(f"warning: not freezing symlink '{fpath}'; freeze the real file instead.\n")
                continue
            try:
                content = _read_bounded_utf8(fpath)
            except (OSError, UnicodeDecodeError, ValueError) as err:
                sys.stderr.write(f"error: failed to read '{fpath}': {err}.\n")
                return 2
            spec_items = extract_spec_items(content, file_kind(fpath) or fpath.suffix)
            if spec_items:
                files_map[_manifest_key(fpath, manifest_dir)] = spec_items
        _atomic_write_json(frozen_path, {"version": MANIFEST_VERSION, "files": files_map})
        if args.json:
            sys.stdout.write(json.dumps({"frozen_file": str(frozen_path), "files_frozen": len(files_map)}) + "\n")
        else:
            sys.stdout.write(f"Frozen {len(files_map)} file(s) to {frozen_path}.\n")
        return 0

    all_findings: list[Finding] = []
    all_waived: list[Finding] = []
    for fpath in files:
        try:
            content = _read_bounded_utf8(fpath)
        except (OSError, UnicodeDecodeError, ValueError) as err:
            sys.stderr.write(
                f"error: failed to read '{fpath}': {err}.\n"
                "Ensure files are UTF-8 readable text within the size limit.\n"
            )
            return 2
        found, waived = audit_text_detailed(
            content, suffix=file_kind(fpath) or fpath.suffix, display_path=_display(fpath, cwd)
        )
        all_findings.extend(found)
        all_waived.extend(waived)

    if args.check_frozen:
        try:
            all_findings.extend(
                check_frozen_specs(
                    resolved_targets, files, frozen_file=frozen_path, git_rev=args.base_git, cwd=cwd
                )
            )
        except (OSError, UnicodeDecodeError, ValueError) as err:
            sys.stderr.write(f"error: cannot check frozen specs: {err}.\n")
            return 2
        if not files and not all_findings:
            sys.stderr.write(no_files_error)  # Nothing walked and nothing frozen in scope: never a silent pass.
            return 2

    blocking_count = sum(1 for f in all_findings if f.severity is Severity.BLOCKING)
    check_count = len(all_findings) - blocking_count

    if args.json:
        report: dict[str, object] = {
            "files_checked": len(files),
            "blocking_count": blocking_count,
            "check_count": check_count,
            "waived_count": len(all_waived),
            "findings": [f.to_dict() for f in all_findings],
            "waived": [f.to_dict() for f in all_waived],
        }
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    elif args.plain:
        sys.stdout.write(_format_plain(all_findings))
    else:
        sys.stdout.write(
            _format_human(all_findings, all_waived, files_checked=len(files), color=_use_color(args.color))
        )

    if blocking_count > 0 or (args.strict and check_count > 0):
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point guarding SIGINT cleanly."""
    try:
        return run(argv)
    except KeyboardInterrupt:
        sys.stderr.write("\nInterrupted.\n")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
