#!/usr/bin/env python3
"""Deterministic proof-hygiene, non-vacuity, and frozen-spec gate.

Scans formal models, proof modules, and solver scripts (.lean, .dfy, .rs, .tla,
.cfg, .qnt, .als, .c, .h, .py, .sh) for proof-bypass loopholes, vacuity traps,
and unauthorized specification edits after stripping comments and strings:

  FV000 (BLOCKING)  Inline `fv-gate: allow` waiver missing `-- <reason>`
  FV001 (BLOCKING)  Lean 4 `sorry` or `admit` proof hole
  FV002 (BLOCKING)  Lean 4 `axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, or `debug.skipKernelTC`
  FV003 (CHECK)     Lean 4 `native_decide` (expands TCB to native compiler/runtime)
  FV004 (BLOCKING)  Dafny `assume`, `{:axiom}`, `{:verify false}`, or bodyless `lemma`/`method`
  FV005 (BLOCKING)  Rust (Verus/Creusot/Prusti) `admit`, `assume`, `assume_specification`, `external*`, `#[trusted]`, or `todo!`/`unimplemented!`
  FV006 (BLOCKING)  Rust (Kani) `kani::assume(false)` vacuous path kill
  FV007 (BLOCKING)  TLA+ `OMITTED` proof or `.cfg` with no `INVARIANT`/`PROPERTY`
  FV008 (CHECK)     TLA+ `.cfg` `CHECK_DEADLOCK FALSE` without inline `\\*` rationale
  FV009 (CHECK)     Alloy `.als` has `check` command(s) but zero `run` non-vacuity witnesses
  FV010 (BLOCKING)  CBMC invocation without `--unwinding-assertions` or ACSL `admit` / `assumes \\false`
  FV011 (CHECK)     Z3 Python script checks `unsat` without any `sat` non-vacuity check
  FV012 (CHECK)     Lean 4 `elab`/`macro`/`notation`/`local instance` override or `Classical.choose` in `def`
  FV013 (BLOCKING)  Frozen specification contract modified or deleted (`--check-frozen`)

Uses only the Python standard library.
Exit codes:
  0  No BLOCKING findings (and no CHECK findings when --strict is set).
  1  At least one BLOCKING finding (or CHECK finding under --strict).
  2  CLI usage or filesystem input error.
"""

import argparse
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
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

VERSION: Final = "1.1.0"
MAX_FILE_BYTES: Final = 8 * 1024 * 1024  # 8 MiB safety cap per file
DEFAULT_FROZEN_PATH: Final = ".fv-frozen.json"

_SUPPORTED_SUFFIXES: Final = frozenset({
    ".lean",
    ".dfy",
    ".rs",
    ".tla",
    ".cfg",
    ".qnt",
    ".als",
    ".c",
    ".h",
    ".py",
    ".sh",
})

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

    def to_dict(self) -> dict[str, str | int]:
        """Serialize finding as a stable JSON-ready dictionary."""
        return {
            "code": self.code,
            "severity": str(self.severity),
            "path": self.path,
            "line": self.line,
            "message": self.message,
            "snippet": self.snippet,
        }


RULES: Final[tuple[RuleSpec, ...]] = (
    RuleSpec("FV000", Severity.BLOCKING, "all", "Waiver `fv-gate: allow <RULE>` must include `-- <reason>`."),
    RuleSpec("FV001", Severity.BLOCKING, ".lean", "Lean proof contains `sorry` or `admit`."),
    RuleSpec(
        "FV002",
        Severity.BLOCKING,
        ".lean",
        "Lean module uses `axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, `run_cmd`, or `debug.skipKernelTC`.",
    ),
    RuleSpec("FV003", Severity.CHECK, ".lean", "Lean proof uses `native_decide` (bypasses kernel proof certificate)."),
    RuleSpec(
        "FV004",
        Severity.BLOCKING,
        ".dfy",
        "Dafny module contains `assume`, `{:axiom}`, `{:verify false}`, or bodyless `lemma`/`method`.",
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
        ".c,.h,.sh",
        "CBMC command omits `--unwinding-assertions`, or ACSL annotation uses `admit` / `assumes \\false`.",
    ),
    RuleSpec(
        "FV011",
        Severity.CHECK,
        ".py",
        "Z3 Python script checks `unsat` without any `sat` non-vacuity check on preconditions.",
    ),
    RuleSpec(
        "FV012",
        Severity.CHECK,
        ".lean",
        "Lean module defines custom `elab`/`macro`/`notation`/`local instance` or uses `Classical.choose`.",
    ),
    RuleSpec(
        "FV013",
        Severity.BLOCKING,
        "all",
        "Frozen specification signature, contract, or theorem statement was modified (`--check-frozen`).",
    ),
)

_WAIVER_RE: Final = re.compile(r"fv-gate:\s*allow\s+(FV\d{3})\b(.*)$")

# Lean patterns
_LEAN_HOLE_RE: Final = re.compile(r"\b(?:sorry|admit)\b")
_LEAN_AXIOM_RE: Final = re.compile(
    r"(?:^\s*(?:private\s+|protected\s+|noncomputable\s+)*(?:axiom|unsafe)\b|"
    r"@\[\s*(?:extern|implemented_by)\b|"
    r"^\s*(?:#exit|run_cmd)\b|"
    r"\bdebug\.skipKernelTC\b)"
)
_LEAN_NATIVE_DECIDE_RE: Final = re.compile(r"\bnative_decide\b")
_LEAN_META_OR_CHOOSE_RE: Final = re.compile(
    r"(?:^\s*(?:local\s+|scoped\s+)?(?:elab|macro|macro_rules|notation|infix[lr]?|prefix|postfix)\b|"
    r"^\s*local\s+instance\b|"
    r"\bClassical\.choose\b)"
)

# Dafny patterns
_DAFNY_BYPASS_RE: Final = re.compile(
    r"(?:\bassume\b|\{:axiom\b|\{:verify\s+false\s*\})"
)
_DAFNY_TRAIT_DECL_RE: Final = re.compile(r"\btrait\s+\w+")
_DAFNY_BODYLESS_HEAD_RE: Final = re.compile(
    r"^\s*(?:ghost\s+|twostate\s+|least\s+|greatest\s+|static\s+)*(?:lemma|method)\s+([A-Za-z_]\w*)"
)
_DAFNY_TOP_CONTINUATION_RE: Final = re.compile(
    r"^\s*(?:(?:ghost|twostate|least|greatest|static|opaque)\s+)*"
    r"(?:lemma|method|function|predicate|datatype|codatatype|class|module|trait|newtype|type|const|import|include)\b"
)

# Rust (Verus / Creusot / Prusti / Kani) patterns
_RUST_BYPASS_RE: Final = re.compile(
    r"(?:\badmit\s*\(\s*\)|"
    r"\bassume_specification\b|"
    r"#\[\s*verifier\s*::\s*(?:external_body|external_fn_specification|external_type_specification|external|admit|truncate)\b|"
    r"#\[\s*(?:creusot\s*::\s*)?trusted\s*\])"
)
_RUST_VERUS_ASSUME_RE: Final = re.compile(r"(?<![:\w])assume\s*\(")
_RUST_UNIMPL_RE: Final = re.compile(r"\b(?:unimplemented|todo)\s*!")
_RUST_KANI_FALSE_RE: Final = re.compile(r"\bkani\s*::\s*assume\s*\(\s*false\s*\)")

# TLA+ / TLC patterns
_TLA_OMITTED_RE: Final = re.compile(r"\bOMITTED\b")
_CFG_INV_OR_PROP_RE: Final = re.compile(r"(?m)^\s*(?:INVARIANTS?|PROPERT(?:Y|IES))\b")
_CFG_SPEC_OR_NEXT_RE: Final = re.compile(r"(?m)^\s*(?:SPECIFICATION|NEXT)\b")
_CFG_NO_DEADLOCK_RE: Final = re.compile(r"^\s*CHECK_DEADLOCK\s+FALSE\b")

# Alloy patterns
_ALLOY_CHECK_RE: Final = re.compile(r"(?m)^\s*(?:[\w]+\s*:\s*)?check\b")
_ALLOY_RUN_RE: Final = re.compile(r"(?m)^\s*(?:[\w]+\s*:\s*)?run\b")

# C / ACSL / CBMC patterns
_ACSL_BLOCK_RE: Final = re.compile(r"/\*@(.*?)\*/", re.DOTALL)
_ACSL_BYPASS_RE: Final = re.compile(r"(?:\badmit\b|\bassumes\s+\\false\b)")
_CBMC_CMD_RE: Final = re.compile(r"\bcbmc\b")

# Z3 Python patterns
_Z3_IMPORT_RE: Final = re.compile(r"\b(?:import\s+z3|from\s+z3\s+import)\b")
_Z3_UNSAT_RE: Final = re.compile(r"\bunsat\b")
_Z3_SAT_RE: Final = re.compile(r"\bsat\b")


def strip_code_preserving_lines(text: str, suffix: str) -> list[str]:
    """Replace comments and string literals with spaces while preserving line count."""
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

        if suffix in {".py", ".sh"} and ch in {'"', "'"}:
            quote3 = ch * 3
            if suffix == ".py" and text.startswith(quote3, i):
                out.append("   ")
                i += 3
                while i < n and not text.startswith(quote3, i):
                    if text[i] == "\\" and i + 1 < n:
                        out.append("\n" if text[i] == "\n" else " ")
                        out.append("\n" if text[i + 1] == "\n" else " ")
                        i += 2
                        continue
                    out.append("\n" if text[i] == "\n" else " ")
                    i += 1
                if i < n:
                    out.append("   ")
                    i += 3
                continue
            q = ch
            out.append(" ")
            i += 1
            while i < n and text[i] != q and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] != "\n":
                    out.append("  ")
                    i += 2
                    continue
                out.append(" ")
                i += 1
            if i < n and text[i] == q:
                out.append(" ")
                i += 1
            continue

        if ch == '"':
            out.append(" ")
            i += 1
            while i < n and text[i] != '"' and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] != "\n":
                    out.append("  ")
                    i += 2
                    continue
                out.append(" ")
                i += 1
            if i < n and text[i] == '"':
                out.append(" ")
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

        if suffix in {".py", ".sh"} and ch == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out).splitlines()


def _extract_waivers(raw_lines: Sequence[str], rel_path: str) -> tuple[dict[tuple[int, str], str], list[Finding]]:
    """Parse `fv-gate: allow FVxxx -- <reason>` waivers and flag reasonless waivers."""
    waivers: dict[tuple[int, str], str] = {}
    errors: list[Finding] = []
    for idx, raw in enumerate(raw_lines, start=1):
        m = _WAIVER_RE.search(raw)
        if m is None:
            continue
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


def _emit_if_not_waived(
    findings: list[Finding],
    waivers: dict[tuple[int, str], str],
    *,
    code: str,
    severity: Severity,
    path: str,
    line: int,
    message: str,
    snippet: str,
) -> None:
    if (line, code) in waivers:
        return
    findings.append(
        Finding(
            code=code,
            severity=severity,
            path=path,
            line=line,
            message=message,
            snippet=snippet.strip(),
        )
    )


def _check_dafny_bodyless_decls(
    clean_lines: Sequence[str],
    raw_lines: Sequence[str],
    waivers: dict[tuple[int, str], str],
    findings: list[Finding],
    display_path: str,
) -> None:
    """Detect Dafny `lemma` or `method` declarations lacking a `{ ... }` body outside `trait`s."""
    joined = "\n".join(clean_lines)
    if _DAFNY_TRAIT_DECL_RE.search(joined):
        return  # Trait declarations legitimately allow bodyless abstract methods/lemmas.

    n = len(clean_lines)
    idx = 0
    while idx < n:
        line = clean_lines[idx]
        m = _DAFNY_BODYLESS_HEAD_RE.match(line)
        if m is None:
            idx += 1
            continue

        decl_line = idx + 1
        name = m.group(1)
        found_brace = "{" in line
        scan = idx + 1
        while not found_brace and scan < n:
            sline = clean_lines[scan]
            if not sline.strip():
                scan += 1
                continue
            if "{" in sline:
                found_brace = True
                break
            if _DAFNY_TOP_CONTINUATION_RE.match(sline) or sline.strip() == "}":
                break
            scan += 1

        if not found_brace:
            _emit_if_not_waived(
                findings,
                waivers,
                code="FV004",
                severity=Severity.BLOCKING,
                path=display_path,
                line=decl_line,
                message=f"Bodyless Dafny declaration `{name}` acts as an unproved axiom; add a `{{ ... }}` proof body.",
                snippet=raw_lines[decl_line - 1],
            )
        idx = max(idx + 1, scan)


def audit_text(text: str, *, suffix: str, display_path: str) -> list[Finding]:
    """Audit the contents of a single verification file."""
    raw_lines = text.splitlines()
    clean_lines = strip_code_preserving_lines(text, suffix)
    waivers, findings = _extract_waivers(raw_lines, display_path)

    if suffix == ".lean":
        for idx, clean in enumerate(clean_lines, start=1):
            raw = raw_lines[idx - 1]
            if _LEAN_HOLE_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV001",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="Unproven `sorry` or `admit` hole leaves proof incomplete.",
                    snippet=raw,
                )
            if _LEAN_AXIOM_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV002",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="Bypass (`axiom`, `unsafe`, `@[extern]`, `@[implemented_by]`, `#exit`, `run_cmd`, or `debug.skipKernelTC`) subverts kernel verification.",
                    snippet=raw,
                )
            if _LEAN_NATIVE_DECIDE_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV003",
                    severity=Severity.CHECK,
                    path=display_path,
                    line=idx,
                    message="`native_decide` trusts the native compiler/runtime; prefer `decide`, `omega`, or `bv_decide`.",
                    snippet=raw,
                )
            if _LEAN_META_OR_CHOOSE_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV012",
                    severity=Severity.CHECK,
                    path=display_path,
                    line=idx,
                    message="Custom `elab`/`macro`/`notation`, `local instance`, or `Classical.choose` can alter spec elaboration or synthesize non-executable witnesses.",
                    snippet=raw,
                )

    elif suffix == ".dfy":
        for idx, clean in enumerate(clean_lines, start=1):
            if _DAFNY_BYPASS_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV004",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="Unchecked `assume`, `{:axiom}`, or `{:verify false}` weakens Dafny verification.",
                    snippet=raw_lines[idx - 1],
                )
        _check_dafny_bodyless_decls(clean_lines, raw_lines, waivers, findings, display_path)

    elif suffix == ".rs":
        has_verus_or_kani = (
            "verus!" in text
            or "#[verifier::" in text
            or "proof fn" in text
            or "#[kani::" in text
            or "kani::" in text
        )
        for idx, clean in enumerate(clean_lines, start=1):
            raw = raw_lines[idx - 1]
            if _RUST_KANI_FALSE_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV006",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="`kani::assume(false)` prunes all execution paths, making assertions vacuous.",
                    snippet=raw,
                )
            if (
                _RUST_BYPASS_RE.search(clean)
                or (has_verus_or_kani and _RUST_VERUS_ASSUME_RE.search(clean))
                or (has_verus_or_kani and _RUST_UNIMPL_RE.search(clean))
            ):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV005",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="Unproven proof assumption, stub, or trusted body (`admit`, `assume`, `assume_specification`, `external*`, `#[trusted]`, `todo!`/`unimplemented!`).",
                    snippet=raw,
                )

    elif suffix == ".tla":
        for idx, clean in enumerate(clean_lines, start=1):
            if _TLA_OMITTED_RE.search(clean):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV007",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=idx,
                    message="TLAPS proof step marked `OMITTED` is unverified.",
                    snippet=raw_lines[idx - 1],
                )

    elif suffix == ".cfg":
        joined_clean = "\n".join(clean_lines)
        if _CFG_SPEC_OR_NEXT_RE.search(joined_clean) and not _CFG_INV_OR_PROP_RE.search(joined_clean):
            _emit_if_not_waived(
                findings,
                waivers,
                code="FV007",
                severity=Severity.BLOCKING,
                path=display_path,
                line=1,
                message="TLC `.cfg` defines `SPECIFICATION`/`NEXT` without any `INVARIANT` or `PROPERTY`.",
                snippet=raw_lines[0] if raw_lines else "",
            )
        for idx, clean in enumerate(clean_lines, start=1):
            raw = raw_lines[idx - 1]
            if _CFG_NO_DEADLOCK_RE.search(clean) and "\\*" not in raw:
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV008",
                    severity=Severity.CHECK,
                    path=display_path,
                    line=idx,
                    message="`CHECK_DEADLOCK FALSE` without inline `\\*` rationale can mask real protocol deadlocks.",
                    snippet=raw,
                )

    elif suffix == ".als":
        joined_clean = "\n".join(clean_lines)
        check_match = _ALLOY_CHECK_RE.search(joined_clean)
        if check_match is not None and _ALLOY_RUN_RE.search(joined_clean) is None:
            line_no = joined_clean.count("\n", 0, check_match.start()) + 1
            _emit_if_not_waived(
                findings,
                waivers,
                code="FV009",
                severity=Severity.CHECK,
                path=display_path,
                line=line_no,
                message="Alloy module runs `check` with zero `run` blocks; inconsistent `fact`s pass `check` vacuously.",
                snippet=raw_lines[line_no - 1] if line_no <= len(raw_lines) else "check ...",
            )

    elif suffix in {".c", ".h"}:
        for m in _ACSL_BLOCK_RE.finditer(text):
            block = m.group(1)
            sub = _ACSL_BYPASS_RE.search(block)
            if sub is not None:
                line_no = text.count("\n", 0, m.start(1) + sub.start()) + 1
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV010",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=line_no,
                    message="ACSL annotation contains unproven `admit` or vacuous `assumes \\false`.",
                    snippet=raw_lines[line_no - 1] if line_no <= len(raw_lines) else sub.group(0),
                )

    elif suffix == ".sh":
        idx = 0
        while idx < len(clean_lines):
            start_line = idx + 1
            cmd = clean_lines[idx]
            while cmd.rstrip().endswith("\\") and idx + 1 < len(clean_lines):
                idx += 1
                cmd = cmd.rstrip()[:-1] + " " + clean_lines[idx]
            if (
                _CBMC_CMD_RE.search(cmd)
                and "--unwinding-assertions" not in cmd
                and "--version" not in cmd
                and "--help" not in cmd
            ):
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV010",
                    severity=Severity.BLOCKING,
                    path=display_path,
                    line=start_line,
                    message="`cbmc` invocation omits `--unwinding-assertions`; deeper loop iterations are silently skipped.",
                    snippet=raw_lines[start_line - 1],
                )
            idx += 1

    elif suffix == ".py":
        joined_clean = "\n".join(clean_lines)
        if _Z3_IMPORT_RE.search(joined_clean):
            unsat_match = _Z3_UNSAT_RE.search(joined_clean)
            if unsat_match is not None and _Z3_SAT_RE.search(joined_clean) is None:
                line_no = joined_clean.count("\n", 0, unsat_match.start()) + 1
                _emit_if_not_waived(
                    findings,
                    waivers,
                    code="FV011",
                    severity=Severity.CHECK,
                    path=display_path,
                    line=line_no,
                    message="Z3 script checks `unsat` without asserting `sat` non-vacuity on preconditions.",
                    snippet=raw_lines[line_no - 1] if line_no <= len(raw_lines) else "",
                )

    return findings


# --- Frozen Specification Extraction & Comparison ---

_LEAN_SPEC_START_RE: Final = re.compile(
    r"^\s*(?:private\s+|protected\s+)?(theorem|lemma|structure|inductive|class|abbrev|def)\s+([A-Za-z_][\w']*)"
)
_DAFNY_SPEC_START_RE: Final = re.compile(
    r"^\s*(?:ghost\s+|twostate\s+|opaque\s+)*(?:function|predicate|datatype|codatatype|lemma|method)\s+([A-Za-z_]\w*)"
)
_SPEC_DEF_NAME_RE: Final = re.compile(
    r"(?:[Ss]pec|[Pp]re|[Pp]recond|[Pp]ost|[Pp]ostcond|[Ii]nv|[Vv]alid\w*)$"
)
_LEAN_PROP_RETURN_RE: Final = re.compile(r"(?:^|→|->|,)\s*Prop$")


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
    ret_type = " ".join(head[colon_pos:end_pos].split())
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


def extract_spec_items(text: str, suffix: str) -> dict[str, str]:
    """Extract normalized specification items so proof-body edits pass while spec edits fail."""
    clean_lines = strip_code_preserving_lines(text, suffix)
    items: dict[str, str] = {}

    if suffix == ".lean":
        n = len(clean_lines)
        i = 0
        while i < n:
            m = _LEAN_SPEC_START_RE.match(clean_lines[i])
            if m is None:
                i += 1
                continue
            kind = m.group(1)
            name = m.group(2)
            buf: list[str] = [clean_lines[i]]
            i += 1
            while i < n:
                nxt_line = clean_lines[i]
                if nxt_line and not nxt_line[0].isspace():
                    break
                buf.append(nxt_line)
                i += 1
            block = "\n".join(buf)
            head, _ = _split_top_level_lean_body(block)
            norm_head = " ".join(head.split())
            norm_full = " ".join(block.split())

            if kind in {"theorem", "lemma"}:
                items[name] = norm_head
            elif kind in {"structure", "inductive", "class", "abbrev"}:
                items[name] = norm_full
            elif kind == "def":
                # Freeze `Prop`-valued predicates and `*Spec/*Pre/*Post/*Inv/*Valid*` defs!
                if _lean_def_returns_prop(head) or _SPEC_DEF_NAME_RE.search(name):
                    items[name] = norm_full
        return items

    if suffix == ".dfy":
        n = len(clean_lines)
        i = 0
        while i < n:
            m = _DAFNY_SPEC_START_RE.match(clean_lines[i])
            if m is None:
                i += 1
                continue
            name = m.group(1)
            is_callable_proof = any(
                kw in clean_lines[i] for kw in ("lemma ", "method ")
            )
            buf = []
            while i < n:
                line = clean_lines[i]
                if is_callable_proof and "{" in line and not line.lstrip().startswith("{:"):
                    head, _, _ = line.partition("{")
                    buf.append(head)
                    i += 1
                    break
                buf.append(line)
                i += 1
                if not is_callable_proof and "}" in line:
                    break
            items[name] = " ".join(" ".join(buf).split())
        return items

    # Default for dedicated property/config files (.tla, .cfg, .als, .qnt): normalize non-comment text
    normalized = " ".join(" ".join(clean_lines).split())
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    items["__module__"] = f"sha256:{digest}:{normalized[:240]}"
    return items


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


def _load_git_baseline(fpath: pathlib.Path, rev: str) -> dict[str, str] | None:
    """Load and extract spec items for `fpath` from a git revision (`HEAD`, etc.)."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=fpath.parent,
            capture_output=True,
            text=True,
            check=True,
            timeout=5.0,
        ).stdout.strip()
        rel = fpath.resolve().relative_to(pathlib.Path(top).resolve()).as_posix()
        res = subprocess.run(
            ["git", "show", f"{rev}:{rel}"],
            cwd=top,
            capture_output=True,
            text=True,
            check=True,
            timeout=5.0,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return extract_spec_items(res.stdout, fpath.suffix)


def check_frozen_specs(
    files: Sequence[pathlib.Path],
    *,
    frozen_file: pathlib.Path,
    git_rev: str | None,
    cwd: pathlib.Path,
) -> list[Finding]:
    """Compare current spec skeletons against `.fv-frozen.json` or a git revision."""
    findings: list[Finding] = []
    manifest: dict[str, dict[str, str]] | None = None

    if git_rev is None and frozen_file.exists():
        raw_obj = json.loads(_read_bounded_utf8(frozen_file))
        if isinstance(raw_obj, dict) and isinstance(raw_obj.get("files"), dict):
            manifest = raw_obj["files"]

    effective_rev = git_rev if git_rev is not None else ("HEAD" if manifest is None else None)

    for fpath in files:
        try:
            display = str(fpath.resolve().relative_to(cwd.resolve()))
        except ValueError:
            display = str(fpath)

        current_items = extract_spec_items(_read_bounded_utf8(fpath), fpath.suffix)

        baseline_items: dict[str, str] | None = None
        if manifest is not None:
            baseline_items = manifest.get(display)
        elif effective_rev is not None:
            baseline_items = _load_git_baseline(fpath, effective_rev)

        if baseline_items is None:
            continue

        for name, expected_sig in baseline_items.items():
            actual_sig = current_items.get(name)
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
    return findings


def iter_target_files(targets: Sequence[pathlib.Path]) -> Iterator[pathlib.Path]:
    """Yield supported verification files deterministically in sorted order."""
    for target in targets:
        if target.is_file():
            if target.suffix in _SUPPORTED_SUFFIXES:
                yield target
            continue
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
            root_path = pathlib.Path(root)
            for fname in sorted(files):
                fpath = root_path / fname
                if fpath.suffix in _SUPPORTED_SUFFIXES and not fpath.is_symlink():
                    yield fpath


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


def _format_human(findings: Sequence[Finding], *, files_checked: int, color: bool) -> str:
    red = "\033[31m" if color else ""
    yellow = "\033[33m" if color else ""
    green = "\033[32m" if color else ""
    reset = "\033[0m" if color else ""

    if not findings:
        return f"{green}OK{reset} Checked {files_checked} file(s): 0 findings.\n"

    lines: list[str] = []
    blocking = sum(1 for f in findings if f.severity is Severity.BLOCKING)
    checks = len(findings) - blocking
    for f in findings:
        tag = f"{red}✗ BLOCKING{reset}" if f.severity is Severity.BLOCKING else f"{yellow}! CHECK{reset}"
        lines.append(f"{tag} [{f.code}] {f.path}:{f.line}: {f.message}")
        if f.snippet:
            lines.append(f"    {f.snippet}")
    lines.append(
        f"Checked {files_checked} file(s): {blocking} BLOCKING, {checks} CHECK finding(s)."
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
        "  python3 proof_gate.py --freeze proofs/Order.lean\n"
        "  python3 proof_gate.py --strict --check-frozen proofs/Order.lean\n"
        "  python3 proof_gate.py --json --check-frozen --base-git HEAD proofs/\n"
        "  python3 proof_gate.py --list-rules\n"
    )
    parser = _FriendlyArgumentParser(
        prog="proof_gate.py",
        description="Audit formal verification specs, proofs, and solver scripts for loopholes, vacuity, and spec drift.",
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Files or directories to scan (.lean, .dfy, .rs, .tla, .cfg, .qnt, .als, .c, .h, .py, .sh).",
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
        help="Emit machine-readable JSON report to stdout.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Emit headerless tab-separated lines (SEVERITY, CODE, PATH, LINE, MESSAGE).",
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
    cwd = pathlib.Path.cwd()
    frozen_path = pathlib.Path(args.frozen_file)

    if args.freeze:
        files_map: dict[str, dict[str, str]] = {}
        for fpath in files:
            try:
                content = _read_bounded_utf8(fpath)
            except (OSError, UnicodeDecodeError, ValueError) as err:
                sys.stderr.write(f"error: failed to read '{fpath}': {err}.\n")
                return 2
            try:
                display = str(fpath.resolve().relative_to(cwd.resolve()))
            except ValueError:
                display = str(fpath)
            files_map[display] = extract_spec_items(content, fpath.suffix)
        _atomic_write_json(frozen_path, {"version": 1, "files": files_map})
        if args.json:
            sys.stdout.write(json.dumps({"frozen_file": str(frozen_path), "files_frozen": len(files_map)}) + "\n")
        else:
            sys.stdout.write(f"Frozen {len(files_map)} file(s) to {frozen_path}.\n")
        return 0

    all_findings: list[Finding] = []
    for fpath in files:
        try:
            content = _read_bounded_utf8(fpath)
        except (OSError, UnicodeDecodeError, ValueError) as err:
            sys.stderr.write(
                f"error: failed to read '{fpath}': {err}.\n"
                "Ensure files are UTF-8 readable text within the size limit.\n"
            )
            return 2

        try:
            display = str(fpath.resolve().relative_to(cwd.resolve()))
        except ValueError:
            display = str(fpath)

        all_findings.extend(audit_text(content, suffix=fpath.suffix, display_path=display))

    if args.check_frozen:
        try:
            all_findings.extend(
                check_frozen_specs(files, frozen_file=frozen_path, git_rev=args.base_git, cwd=cwd)
            )
        except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError) as err:
            sys.stderr.write(
                f"error: failed to check frozen specs using '{frozen_path}': {err}.\n"
                "Re-run '--freeze' or pass a valid '--frozen-file'.\n"
            )
            return 2

    blocking_count = sum(1 for f in all_findings if f.severity is Severity.BLOCKING)
    check_count = len(all_findings) - blocking_count

    if args.json:
        report: dict[str, object] = {
            "files_checked": len(files),
            "blocking_count": blocking_count,
            "check_count": check_count,
            "findings": [f.to_dict() for f in all_findings],
        }
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    elif args.plain:
        sys.stdout.write(_format_plain(all_findings))
    else:
        sys.stdout.write(
            _format_human(all_findings, files_checked=len(files), color=_use_color(args.color))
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
