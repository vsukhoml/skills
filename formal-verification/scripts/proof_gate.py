#!/usr/bin/env -S python3 -P -B
"""Deterministic proof-hygiene, non-vacuity, and frozen-spec gate.

Scans formal models, proof modules, solver scripts, and prover run commands
(.lean, .dfy, .rs, .tla, .cfg, .qnt, .als, .c, .h, .py, .sh, .mk, .yml, .yaml,
.toml, Makefile, justfile) for proof-bypass loopholes, vacuity traps, and
unauthorized specification edits. Comments are stripped first; string literals
are stripped in source files but kept in run commands, where flags often live
in quoted variables.

  FV000 (BLOCKING)  Inline `fv-gate: allow` waiver missing `-- <reason>`
  FV001 (BLOCKING)  Lean 4 `sorry`, `admit`, or `sorryAx` proof hole
  FV002 (BLOCKING)  Lean 4 `axiom`, `unsafe`, `extern`/`implemented_by` attribute, `#exit`, `run_cmd`/`run_elab`/`run_meta`, or `debug.skipKernelTC`
  FV003 (CHECK)     Lean 4 `native_decide`, `Lean.ofReduceBool`, or `Lean.trustCompiler` (trusts compiled code)
  FV004 (BLOCKING)  Dafny `assume`, `{:axiom}`, `{:verify false}`, bodyless `lemma`/`method`, or bodyless `function`/`predicate` with `ensures`
  FV005 (BLOCKING)  Rust (Verus/Creusot/Prusti) `admit`, `assume`, `assume_specification`, `external*`, `#[trusted]`, or `todo!`/`unimplemented!`
  FV006 (BLOCKING)  Rust (Kani) `kani::assume(false)` vacuous path kill
  FV007 (BLOCKING)  TLA+ `OMITTED` proof, untranslated or untranslatable PlusCal algorithm, or `.cfg` with no `INVARIANT`/`PROPERTY`/`POSTCONDITION`
  FV008 (CHECK)     TLA+ `.cfg` `CHECK_DEADLOCK FALSE` (same or split lines) without inline `\\*` rationale
  FV009 (CHECK)     Alloy `.als` has `check` command(s) but zero `run` non-vacuity witnesses
  FV010 (BLOCKING)  Unwinding/TLA+ checks disabled (`--no-unwinding-assertions`, `--partial-loops`, `--no-unwinding-checks`, `--no-invariants`, `--unsafe-symmetry-liveness`) or ACSL `admit` / `assumes \\false`
  FV011 (CHECK)     Z3 Python script proves (`unsat` / `prove`) without an asserted `sat` non-vacuity witness
  FV012 (CHECK)     Lean 4 `elab`/`macro`/`notation`/local-instance override, or `Classical.choose` outside a theorem
  FV013 (BLOCKING)  Frozen specification item or frozen file modified or deleted, new constraint added, unscanned
                    local Lean import, or snapshot from an older gate version (`--check-frozen`)
  FV014 (CHECK)     `cbmc` run without explicit `--unwinding-assertions`, default checks disabled, or `warpspec` `--no-deadlock` / exhaustive `--skip-liveness`
  FV015 (CHECK)     TLA+ `.cfg` `VIEW` or `SYMMETRY` state-space reduction without inline `\\*` rationale
  FV016 (CHECK)     TLA+ spec conjoining `[][...]_` with `~>`/`[]<>` (non-machine-closed), or `CHOOSE ... : TRUE` in primed action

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
import bisect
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

VERSION: Final = "1.8.0"
MAX_FILE_BYTES: Final = 8 * 1024 * 1024  # 8 MiB safety cap per file
DEFAULT_FROZEN_PATH: Final = ".fv-frozen.json"
# 4: cross-file Lean closure (instances, notations, `open`, `variable`/`include`, imports), string
# literals kept in frozen values. Older snapshots froze fewer items and are refused, never extended.
MANIFEST_VERSION: Final = 4

_SOURCE_KINDS: Final = frozenset({".lean", ".dfy", ".rs", ".tla", ".cfg", ".qnt", ".als", ".c", ".h", ".py"})
_COMMAND_KINDS: Final = frozenset({".sh", ".mk", ".yml", ".yaml", ".toml"})
_COMMAND_NAMES: Final = frozenset({"Makefile", "GNUmakefile", "makefile", "justfile"})

_SKIP_DIRS: Final = frozenset({
    ".git",
    ".worktrees",
    "worktrees",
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
        "Lean module uses `axiom`, `unsafe`, an `extern`/`implemented_by` attribute, `#exit`, `run_cmd`/`run_elab`/`run_meta`, "
        "or `debug.skipKernelTC`.",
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
        "TLA+ proof contains `OMITTED`; a PlusCal algorithm lacks a following `BEGIN`/`END TRANSLATION` block defining "
        "`Init`, `Next`, and `Spec`, is preceded by other `--algorithm`/`--fair` text, or is not the file's first algorithm; "
        "or a `.cfg` has no `INVARIANT`/`PROPERTY`/`POSTCONDITION`.",
    ),
    RuleSpec(
        "FV008",
        Severity.CHECK,
        ".cfg",
        "TLC `.cfg` sets `CHECK_DEADLOCK FALSE` (on one line or split across lines) without an inline `\\*` justification comment.",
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
        "Run command disables unwinding or TLA+ checks (`--no-unwinding-assertions`, `--partial-loops`, Kani "
        "`--no-unwinding-checks`, warpspec `--no-invariants` / `--unsafe-symmetry-liveness`), or ACSL uses `admit` / `assumes \\false`.",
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
        "Frozen specification item or frozen file was modified or deleted, a constraint or shadowing declaration was "
        "added, a scanned Lean file imports an unscanned local module, or the snapshot predates this gate's format "
        "(`--check-frozen`).",
    ),
    RuleSpec(
        "FV014",
        Severity.CHECK,
        "run commands",
        "`cbmc` run without explicit `--unwinding-assertions` (default only since CBMC 6), "
        "`--no-standard-checks` / Kani `--no-default-checks`, or warpspec `--no-deadlock` / exhaustive `--skip-liveness`.",
    ),
    RuleSpec(
        "FV015",
        Severity.CHECK,
        ".cfg",
        "TLC `.cfg` uses `VIEW` or `SYMMETRY` state-space reduction without an inline `\\*` soundness rationale.",
    ),
    RuleSpec(
        "FV016",
        Severity.CHECK,
        ".tla",
        "TLA+ spec conjoins `[][...]_` with raw liveness (`~>`, `[]<>`, `<>[]`) or uses deterministic `CHOOSE ... : TRUE` inside a primed action.",
    ),
)

_WAIVER_RE: Final = re.compile(r"fv-gate:\s*allow\s+(FV\d{3})\b(.*)$")

# Lean patterns. Identifiers follow Lean 4's `isIdFirst`/`isIdRest`: ASCII letters, `_`, and
# "letter-like" symbols (Greek except λ Π Σ, Coptic, Greek Extended, Letterlike Symbols, math
# script) start a name part; digits, `'`, `!`, `?`, and subscripts may follow; `«...»` quotes any
# part; parts join with `.`.
_LEAN_LETTERLIKE: Final = (
    r"α-κμ-ωΑ-ΟΡ΢Τ-Ωϊ-ϻ"
    r"ἀ-῾℀-⅏\U0001d49c-\U0001d59f"
)
_LEAN_NAME_PART: Final = (
    rf"(?:«[^»\n]*»|[A-Za-z_{_LEAN_LETTERLIKE}]"
    rf"[A-Za-z0-9_'!?{_LEAN_LETTERLIKE}₀-₉ₐ-ₜᵢ-ᵪ]*)"
)
_LEAN_NAME_PATTERN: Final = rf"{_LEAN_NAME_PART}(?:\.{_LEAN_NAME_PART})*"
_LEAN_NAME_RE: Final = re.compile(_LEAN_NAME_PATTERN)
_LEAN_ATTRS: Final = r"(?:@\[(?:[^\[\]]|\[[^\[\]]*\])*\]\s*)*"
_LEAN_MODS: Final = (
    r"(?:(?:private|protected|noncomputable|nonrec|partial|unsafe|scoped(?:\[[^\]]*\])?|local|public|meta)\s+)*"
)
# `open X in`, `set_option o v in`, `include h in`, `omit h in`, `variable (h : P) in` scope one command.
_LEAN_IN_PREFIX: Final = r"(?:(?:open|set_option|include|omit|variable)\b[^\n]*?\bin\s+)*"
_LEAN_DECL_RE: Final = re.compile(
    rf"^(?P<indent>\s*)(?P<prefix>{_LEAN_IN_PREFIX}){_LEAN_ATTRS}{_LEAN_MODS}"
    r"(?P<kind>theorem|lemma|example|def|abbrev|instance|structure|class\s+inductive|inductive|class|opaque|axiom|"
    r"irreducible_def)\b"
    rf"(?:[ \t]+(?P<name>{_LEAN_NAME_PATTERN}|[^\s(){{}}\[\]:⦃⦄]+))?"
)
_LEAN_SYNTAX_DECL_RE: Final = re.compile(
    rf"^(?P<indent>\s*)(?P<prefix>{_LEAN_IN_PREFIX}){_LEAN_ATTRS}{_LEAN_MODS}"
    r"(?P<kind>notation3|notation|infixl|infixr|infix|prefix|postfix|macro_rules|macro|syntax|elab_rules|elab|"
    r"binder_predicate)\b"
)
_LEAN_SECTION_CMD_RE: Final = re.compile(
    r"^(?P<indent>\s*)(?:(?:public|private|meta)\s+)*(?P<kind>variable|include|omit|import|attribute)\b"
)
_LEAN_OPEN_RENAMING_RE: Final = re.compile(r"^\s*open\s+(?P<ns>\S+)\s+renaming\b(?P<rest>.*)$")
_LEAN_RENAME_PAIR_RE: Final = re.compile(
    rf"(?P<old>{_LEAN_NAME_PATTERN})\s*(?:→|->)\s*(?P<new>{_LEAN_NAME_PATTERN})"
)
# A line starting one of these commands ends the previous declaration at any indentation
# (Lean ignores command indentation); other lines, even at column 0 (`| pat => ...` arms,
# wrapped binders), continue it.
_LEAN_COMMAND_START_RE: Final = re.compile(
    rf"^\s*(?:@\[|{_LEAN_MODS}(?:theorem|lemma|example|def|abbrev|instance|structure|inductive|class|opaque|axiom|"
    r"irreducible_def|notation3|notation|infixl|infixr|infix|prefix|postfix|macro_rules|macro|syntax|elab_rules|"
    r"elab|binder_predicate|variable|include|omit|import|attribute|namespace|section|end|mutual|universe|"
    r"declare_syntax_cat|initialize|builtin_initialize|run_cmd|run_elab|run_meta|alias)\b)"
)
# These also exist as term/tactic syntax (`open X in t`), so they end a declaration only at or
# left of its indentation.
_LEAN_OUTER_COMMAND_RE: Final = re.compile(r"^\s*(?:open|export|set_option|#[A-Za-z_]+)\b")
_LEAN_SCOPE_RE: Final = re.compile(
    r"^\s*(?:(?:noncomputable|public)\s+)?(namespace|section|end|mutual)(?:\s+(\S+))?\s*$"
)
_LEAN_PROOF_KINDS: Final = frozenset({"theorem", "lemma", "example"})
_LEAN_HOLE_RE: Final = re.compile(r"\b(?:sorry|admit|sorryAx)\b")
# Matched anywhere in code, not only at line start: Lean commands may share a line, and attribute
# arguments nest brackets (`@[aesop (rule_sets := [S]), extern "f"]`), so `extern` counts anywhere.
_LEAN_AXIOM_RE: Final = re.compile(
    r"(?:\b(?:axiom|unsafe|extern|implemented_by)\b|"
    r"(?<![\w#])#exit\b|"
    r"\brun_(?:cmd|elab|meta)\b|"
    r"\bdebug\.skipKernelTC\b)"
)
_LEAN_NATIVE_RE: Final = re.compile(r"\b(?:native_decide|Lean\.ofReduceBool|Lean\.trustCompiler)\b")
# These are reserved Lean tokens (never plain identifiers), so they are matched anywhere too.
_LEAN_META_RE: Final = re.compile(
    r"(?<![\w.'!?])(?:(?:local|scoped)\s+)?"
    r"(?:elab|elab_rules|macro|macro_rules|syntax|notation|infix[lr]?|prefix|postfix)(?![\w'!?])|"
    r"(?<![\w.'!?])local\s+instance\b|"
    r"\battribute\s*\[\s*(?:local\s+|scoped\s+)?instance\b"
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
_CFG_INV_OR_PROP_RE: Final = re.compile(r"(?m)^\s*(?:INVARIANTS?|PROPERT(?:Y|IES)|POSTCONDITION)\b")
_CFG_SPEC_OR_NEXT_RE: Final = re.compile(r"(?m)^\s*(?:SPECIFICATION|NEXT)\b")
_CFG_NO_DEADLOCK_RE: Final = re.compile(r"\bCHECK_DEADLOCK\s+FALSE\b")
_CFG_REDUCTION_RE: Final = re.compile(r"\b(?P<kw>VIEW|SYMMETRY)\b")
_CFG_SECTION_KW_RE: Final = re.compile(
    r"^(?:SPECIFICATION|INIT|NEXT|INVARIANTS?|PROPERT(?:Y|IES)|CONSTANTS?|"
    r"SYMMETRY|CONSTRAINTS?|ACTION_CONSTRAINTS?|VIEW|ALIAS|POSTCONDITION|CHECK_DEADLOCK)\b"
)
_TLA_DEF_RE: Final = re.compile(r"^(?:LOCAL\s+)?(?P<name>[A-Za-z_]\w*)\s*(?:\([^)]*\)|\[[^\]]*\])?\s*==")
_TLA_THEOREM_RE: Final = re.compile(
    r"^(?:THEOREM|LEMMA|COROLLARY|PROPOSITION)\b\s*(?:(?P<name>[A-Za-z_]\w*)\s*==)?"
)
_TLA_KEYWORD_RE: Final = re.compile(
    r"^(?P<kw>VARIABLES?|CONSTANTS?|EXTENDS|ASSUME|ASSUMPTION|AXIOM|RECURSIVE|INSTANCE)\b"
)
_TLA_PROOF_START_RE: Final = re.compile(r"^\s*(?:PROOF|BY|OBVIOUS|OMITTED|<\d+>)")
# `pcal.trans` starts at the first line containing `--algorithm` (else `--fair`), by plain substring
# search: it ignores comments and string literals there.
_PCAL_MENTION_RE: Final = re.compile(r"--(?:algorithm|fair)")
_PCAL_BODY_START_RE: Final = re.compile(r"\{|(?:variables?|define|macro|procedure|fair|process|begin)\b")
_PCAL_NAME_RE: Final = re.compile(r"\w+")
_PCAL_MARKER_RE: Final = re.compile(r"\\\*\s*(?P<which>BEGIN|END)\s+TRANSLATION\b")
_PCAL_TRANSLATION_DEFS: Final = ("Init", "Next", "Spec")
_TLA_BOX_STEP_RE: Final = re.compile(r"\[\]\s*\[")
_TLA_LIVENESS_OP_RE: Final = re.compile(r"~>|\[\]\s*<>|<>\s*\[\]")
_TLA_PRIMED_ACTION_RE: Final = re.compile(r"\bUNCHANGED\b|[A-Za-z_]\w*'")
_TLA_CHOOSE_TRUE_RE: Final = re.compile(r"\bCHOOSE\b[^:=]*?:\s*TRUE\b")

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
# `'` is part of Alloy names but primes TLA+/Quint expressions; `_ident_keys` yields both readings.
_IDENT_RE: Final = re.compile(r"[A-Za-z_][\w']*")
_QNT_EXEMPTABLE: Final = frozenset({"val", "def", "action", "temporal"})
_ALS_EXEMPTABLE: Final = frozenset({"pred", "fun"})

# Item kinds that constrain or import, so adding a new one after the freeze can weaken a check.
_ACSL_CONSTRAINT_KINDS: Final = frozenset({"acsl:axiom", "acsl:axiomatic"})
_CONSTRAINT_KINDS: Final[dict[str, frozenset[str]]] = {
    # Lean `variable`/`include`/`omit` can add hypotheses to existing theorem statements, imports and
    # `attribute [instance]` change elaboration, and `elab`/`macro_rules` run or rewrite syntax.
    ".lean": frozenset({"import", "variable", "include", "omit", "attribute", "macro_rules", "elab_rules", "elab"}),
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
_WARPSPEC_DISABLE_RE: Final = re.compile(r"(?<![\w-])--(?:no-invariants|unsafe-symmetry-liveness)\b")
_BMC_WEAK_RE: Final = re.compile(r"(?<![\w-])--(?:no-standard-checks|no-default-checks)\b")
_CBMC_CMD_RE: Final = re.compile(r"(?:^|[\s;&|(/])cbmc(?=\s|$)")
_CBMC_EXPLICIT_UNWIND_RE: Final = re.compile(r"(?<![\w-])--unwinding-assertions\b")
_WARPSPEC_CMD_RE: Final = re.compile(r"(?:^|[\s;&|(/])warpspec(?=\s|$)")
_WARPSPEC_NO_DEADLOCK_RE: Final = re.compile(r"(?<![\w-])--no-deadlock\b")
_WARPSPEC_SKIP_LIVENESS_RE: Final = re.compile(r"(?<![\w-])--skip-liveness\b")
_WARPSPEC_SIMULATE_RE: Final = re.compile(r"(?<![\w-])--simulate\b")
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


def _split_lines(text: str) -> list[str]:
    """Split on `\\n` only, so raw and stripped views of a file share line numbers.

    `str.splitlines` also breaks at `\\u2028`, `\\x0c`, and similar characters, which stripping
    blanks inside comments and strings; that would shift line numbers between views.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _strip_hash_comments(text: str) -> list[str]:
    """Blank `#` comments that start a word outside quotes (shell, Make, YAML, TOML); keep strings.

    Quote state resets at every line, so a stray apostrophe can only keep more text (fail closed).
    """
    out: list[str] = []
    for line in _split_lines(text):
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


def _segment_has_flag(
    segment: str,
    pattern: re.Pattern[str],
    assignments: dict[str, list[str]],
    seen: set[str],
) -> bool:
    """True if this command segment matches `pattern`, directly or through an assigned variable."""
    if pattern.search(segment):
        return True
    for m in _CMD_VAR_REF_RE.finditer(segment):
        name = m.group("gh") or m.group("br") or m.group("bare")
        if name in seen:
            continue
        seen.add(name)
        if any(_segment_has_flag(value, pattern, assignments, seen) for value in assignments.get(name, ())):
            return True
    return False


def _passes_explicit_unwind(segment: str, assignments: dict[str, list[str]], seen: set[str]) -> bool:
    """True if this one `cbmc` invocation passes `--unwinding-assertions`, directly or through a variable."""
    return _segment_has_flag(segment, _CBMC_EXPLICIT_UNWIND_RE, assignments, seen)


_IDENT_CHAR_RE: Final = re.compile(r"[\w'!?]")
_CHAR_LIT_RE: Final = re.compile(r"'(?:\\[^\n]{1,10}?|[^\\\n'])'")
_CHAR_LIT_PREFIXES: Final[dict[str, frozenset[str]]] = {
    ".lean": frozenset({""}),
    ".dfy": frozenset({""}),
    ".rs": frozenset({"", "b"}),
    ".c": frozenset({"", "L", "u", "U", "u8"}),
    ".h": frozenset({"", "L", "u", "U", "u8"}),
}
_RAW_STRING_RE: Final[dict[str, re.Pattern[str]]] = {
    ".rs": re.compile(r"b?r(#*)\""),
    ".lean": re.compile(r"r(#*)\""),
}


def _literal_span(text: str, i: int, suffix: str) -> tuple[int, bool] | None:
    """If a string or character literal starts at `text[i]`, return `(end, trusted)`, else None.

    `trusted` is False when the literal runs to the end of its line or file without closing
    (multi-line or malformed) or, in Lean, holds `{` (interpolation can nest code and quotes):
    the lexer may then be out of phase with the real one, so blanking strings could hide code.
    """
    ch = text[i]
    n = len(text)
    raw_re = _RAW_STRING_RE.get(suffix)
    if raw_re is not None and ch in "rb" and (i == 0 or _IDENT_CHAR_RE.match(text[i - 1]) is None):
        raw = raw_re.match(text, i)
        if raw is not None:
            close = '"' + raw.group(1)
            end = text.find(close, raw.end())
            return (n, False) if end == -1 else (end + len(close), True)
    if ch == "@" and suffix == ".dfy" and text.startswith('@"', i):  # Dafny verbatim string: `""` escapes `"`.
        j = i + 2
        while j < n:
            if text.startswith('""', j):
                j += 2
            elif text[j] == '"':
                return j + 1, True
            else:
                j += 1
        return n, False
    prefixes = _CHAR_LIT_PREFIXES.get(suffix)
    if ch == "'" and prefixes is not None:
        k = i
        while k > 0 and _IDENT_CHAR_RE.match(text[k - 1]) is not None:
            k -= 1
        lit = _CHAR_LIT_RE.match(text, i) if text[k:i] in prefixes else None
        return (lit.end(), True) if lit is not None else None
    if ch == '"':
        j = i + 1
        while j < n and text[j] not in '"\n':
            j += 2 if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n" else 1
        if j < n and text[j] == '"':
            return j + 1, not (suffix == ".lean" and "{" in text[i : j + 1])
        return j, False
    return None


def strip_code_preserving_lines(text: str, suffix: str, *, keep_strings: bool = False) -> list[str]:
    """Replace comments (and, unless `keep_strings`, string literals in source files) with spaces, preserving lines.

    Fails closed: if any literal is untrusted (see `_literal_span`), strings are kept, never blanked.
    """
    if suffix in _COMMAND_KINDS:
        return _strip_hash_comments(text)
    lines, trusted = _strip_source(text, suffix, keep_strings)
    if not trusted and not keep_strings:
        lines, _ = _strip_source(text, suffix, True)
    return lines


def _strip_source(text: str, suffix: str, keep_strings: bool) -> tuple[list[str], bool]:
    """Strip one source file; also report whether every string literal was lexed with confidence."""

    def _keep(chunk: str) -> str:
        """String-literal text: kept verbatim with `keep_strings`, else blanked (newlines preserved)."""
        return chunk if keep_strings else "".join("\n" if c == "\n" else " " for c in chunk)

    n = len(text)
    out: list[str] = []
    i = 0
    in_tla_header = suffix == ".tla"
    trusted = True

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

        if suffix == ".lean" and ch == "«":  # `«quoted name»` is an identifier that may hold `"` or `--`.
            close = text.find("»", i + 1)
            if close != -1 and "\n" not in text[i:close]:
                out.append(text[i : close + 1])
                i = close + 1
                continue

        if suffix != ".py" and ch in "\"'rb@":
            span = _literal_span(text, i, suffix)
            if span is not None:
                end, literal_trusted = span
                trusted = trusted and literal_trusted
                out.append(_keep(text[i:end]))
                i = end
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

    return _split_lines("".join(out)), trusted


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


def _has_inline_tla_rationale(raw_line: str, start: int) -> bool:
    """Return True if `raw_line[start:]` (starting in top-level code) has a non-empty `\\*` comment."""
    i = start
    n = len(raw_line)
    while i < n:
        ch = raw_line[i]
        if ch == '"':
            i += 1
            while i < n and raw_line[i] != '"':
                i += 2 if raw_line[i] == "\\" and i + 1 < n else 1
            i += 1
            continue
        if raw_line.startswith("(*", i):
            depth = 1
            i += 2
            while i < n and depth > 0:
                if raw_line.startswith("(*", i):
                    depth += 1
                    i += 2
                elif raw_line.startswith("*)", i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
            if depth > 0:
                return False
            continue
        if raw_line.startswith("\\*", i):
            return bool(raw_line[i + 2 :].strip())
        i += 1
    return False


def _cfg_directive_has_rationale(
    raw_lines: Sequence[str], clean_lines: Sequence[str], line_idx: int, match_end: int
) -> bool:
    """Check inline `\\*` rationale on `line_idx` (0-based), or on its argument line when split across lines."""
    if _has_inline_tla_rationale(raw_lines[line_idx], match_end):
        return True
    if clean_lines[line_idx][match_end:].strip():
        return False
    for j in range(line_idx + 1, len(clean_lines)):
        stripped = clean_lines[j].strip()
        if not stripped:
            continue
        if _CFG_SECTION_KW_RE.match(stripped):
            return False
        arg_start = len(clean_lines[j]) - len(clean_lines[j].lstrip())
        return _has_inline_tla_rationale(raw_lines[j], arg_start)
    return False


def _has_top_level_tla_implication(expr: str) -> bool:
    """Return True if `=>` or `<=>` appears at nesting depth 0 (outside `()`, `[]`, `{}`)."""
    depth = 0
    n = len(expr)
    i = 0
    while i < n:
        if expr.startswith("<<", i):
            depth += 1
            i += 2
            continue
        if expr.startswith(">>", i):
            depth = max(0, depth - 1)
            i += 2
            continue
        ch = expr[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0 and (expr.startswith("<=>", i) or expr.startswith("=>", i)):
            return True
        i += 1
    return False


def _tla_lexical_spans(text: str, start: int, stop: int) -> list[tuple[int, int, str]]:
    """Return sorted `(start, end, kind)` spans of TLA+ `block`/`line` comments and `string` literals.

    Matches SANY: block comments nest, and quotes or `\\*` inside a comment have no effect.
    """
    spans: list[tuple[int, int, str]] = []
    i = start
    while i < stop:
        if text.startswith("(*", i):
            j, depth = i + 2, 1
            while j < stop and depth:
                if text.startswith("(*", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("*)", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            spans.append((i, min(j, stop), "block"))
            i = j
        elif text.startswith("\\*", i):
            eol = text.find("\n", i, stop)
            j = stop if eol == -1 else eol
            spans.append((i, j, "line"))
            i = j
        elif text[i] == '"':
            j = i + 1
            while j < stop and text[j] not in '"\n':
                j += 2 if text[j] == "\\" and j + 1 < stop and text[j + 1] != "\n" else 1
            j = j + 1 if j < stop and text[j] == '"' else j
            spans.append((i, j, "string"))
            i = j
        else:
            i += 1
    return spans


def _skip_tla_space(text: str, i: int) -> int:
    """Skip whitespace and (nested) TLA+/PlusCal comments from `i`."""
    n = len(text)
    while i < n:
        if text[i].isspace():
            i += 1
        elif text.startswith("\\*", i):
            eol = text.find("\n", i)
            i = n if eol == -1 else eol
        elif text.startswith("(*", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith("(*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*)", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
        else:
            break
    return i


def _is_pcal_header(text: str, pos: int) -> bool:
    """True if `--algorithm [Name]` or `--fair algorithm [Name]` at `pos` is followed by an algorithm body.

    Comments and whitespace may separate the tokens, as the PlusCal tokenizer allows.
    """
    if text.startswith("--fair", pos):
        i = _skip_tla_space(text, pos + len("--fair"))
        if not text.startswith("algorithm", i):
            return False
        i += len("algorithm")
    elif text.startswith("--algorithm", pos):
        i = pos + len("--algorithm")
    else:
        return False
    i = _skip_tla_space(text, i)
    if _PCAL_BODY_START_RE.match(text, i) is not None:
        return True
    name = _PCAL_NAME_RE.match(text, i)
    return name is not None and _PCAL_BODY_START_RE.match(text, _skip_tla_space(text, name.end())) is not None


def _audit_pcal(text: str, lines: Sequence[str], clean_lines: Sequence[str], em: _Emitter) -> None:
    """Flag PlusCal algorithms that `pcal.trans` cannot translate, or whose translation TLC would not check.

    An algorithm is a header inside a `(* *)` comment; headers in string literals or `\\*` line
    comments are not algorithms. `pcal.trans` translates only the first `--algorithm`/`--fair` text
    in the file and writes it between top-level `\\* BEGIN TRANSLATION` and `\\* END TRANSLATION`
    comments inside the module; the block always defines `Init`, `Next`, and `Spec`.
    """
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)
    mod_start = next(
        (k for k, raw in enumerate(lines) if raw.lstrip().startswith("----") and "MODULE" in raw), None
    )
    if mod_start is None:
        spans = _tla_lexical_spans(text, 0, len(text))
        mod_end = 0
    else:
        # The preamble is not TLA+, so lex it apart: an unclosed `(*` there cannot swallow the module.
        spans = _tla_lexical_spans(text, 0, offsets[mod_start]) + _tla_lexical_spans(
            text, offsets[mod_start], len(text)
        )
        mod_end = next(
            (k for k in range(mod_start + 1, len(clean_lines)) if clean_lines[k].lstrip().startswith("====")),
            len(lines),
        )
    span_starts = [s for s, _, _ in spans]

    def span_at(pos: int) -> tuple[int, int, str] | None:
        k = bisect.bisect_right(span_starts, pos) - 1
        return spans[k] if k >= 0 and spans[k][0] <= pos < spans[k][1] else None

    algorithms = [
        m.start()
        for m in _PCAL_MENTION_RE.finditer(text)
        if (span := span_at(m.start())) is not None and span[2] == "block" and _is_pcal_header(text, m.start())
    ]
    if not algorithms:
        return
    first = algorithms[0]
    first_line = _line_of(text, first)

    pick: int | None = None  # Where `pcal.trans` will start: first line with `--algorithm`, else `--fair`.
    for k, line in enumerate(lines):
        col = line.find("--algorithm")
        col = line.find("--fair") if col == -1 else col
        if col != -1:
            pick = offsets[k] + col
            break
    if pick is not None and pick != first:
        em.emit(
            "FV007",
            Severity.BLOCKING,
            _line_of(text, pick),
            f"`pcal.trans` starts at the first `--algorithm`/`--fair` text in the file (here, even in a string "
            f"or comment), not at the PlusCal algorithm on line {first_line}, so that algorithm is never "
            "translated; reword this text.",
        )
    for extra in algorithms[1:]:
        em.emit(
            "FV007",
            Severity.BLOCKING,
            _line_of(text, extra),
            "Second PlusCal algorithm: `pcal.trans` translates only the first algorithm in a file, so TLC never checks this one.",
        )

    translated = False
    if mod_start is not None:
        begin: int | None = None
        for k in range(mod_start + 1, mod_end):
            col = len(lines[k]) - len(lines[k].lstrip())
            marker = _PCAL_MARKER_RE.match(lines[k], col)
            if marker is None:
                continue
            pos = offsets[k] + col
            span = span_at(pos)
            if span is None or span[0] != pos or span[2] != "line":
                continue  # Inside a block comment or string: not a real marker.
            if marker.group("which") == "BEGIN":
                begin = k if pos > first else None
            elif begin is not None:
                defined = {d.group("name") for ln in clean_lines[begin + 1 : k] if (d := _TLA_DEF_RE.match(ln))}
                translated = translated or all(name in defined for name in _PCAL_TRANSLATION_DEFS)
                begin = None
    if not translated:
        em.emit(
            "FV007",
            Severity.BLOCKING,
            first_line,
            "PlusCal algorithm has no translation after it: TLC checks only a `\\* BEGIN TRANSLATION` ... "
            "`\\* END TRANSLATION` block of top-level comments inside the module that defines `Init`, `Next`, "
            "and `Spec`; run `pcal.trans` so TLC checks the algorithm instead of ignoring it as a comment.",
        )


def _audit_tla_module(
    text: str,
    raw_lines: Sequence[str],
    clean_lines: Sequence[str],
    em: _Emitter,
) -> None:
    """Check `.tla` modules for `OMITTED`, untranslated PlusCal, non-machine-closed specs, and action `CHOOSE`."""
    for idx, clean in enumerate(clean_lines, start=1):
        if _TLA_OMITTED_RE.search(clean):
            em.emit("FV007", Severity.BLOCKING, idx, "TLAPS proof step marked `OMITTED` is unverified.")

    _audit_pcal(text, raw_lines, clean_lines, em)

    # Scan column-0 operator definitions for FV016 traps.
    n = len(clean_lines)
    i = 0
    while i < n:
        line = clean_lines[i]
        if line.startswith("===="):
            break
        if not line.strip() or line[0].isspace() or line.startswith("---"):
            i += 1
            continue
        start = i
        i += 1
        while i < n:
            nxt = clean_lines[i]
            if nxt.strip() and not nxt[0].isspace():
                break
            i += 1
        def_m = _TLA_DEF_RE.match(line)
        if def_m is None:
            continue
        def_name = def_m.group("name")
        rhs = "\n".join([line[def_m.end() :], *clean_lines[start + 1 : i]])
        if _TLA_BOX_STEP_RE.search(rhs):
            live_m = _TLA_LIVENESS_OP_RE.search(rhs)
            if live_m is not None and not _has_top_level_tla_implication(rhs) and "ENABLED" not in rhs:
                em.emit(
                    "FV016",
                    Severity.CHECK,
                    start + _line_of(rhs, live_m.start()),
                    f"TLA+ definition `{def_name}` conjoins `[][...]_` with raw liveness (`~>`, `[]<>`, `<>[]`), "
                    "breaking machine closure and turning a proof obligation into an assumption; keep only "
                    "`WF_`/`SF_` in `Spec` and check liveness via `PROPERTY`.",
                )
        elif _TLA_PRIMED_ACTION_RE.search(rhs):
            for choose_m in _TLA_CHOOSE_TRUE_RE.finditer(rhs):
                em.emit(
                    "FV016",
                    Severity.CHECK,
                    start + _line_of(rhs, choose_m.start()),
                    f"Primed TLA+ action `{def_name}` uses `CHOOSE ... : TRUE`, which is deterministic "
                    "(always picks the same element, silently pruning race interleavings); use `\\E x \\in S : ...` "
                    "for nondeterministic selection.",
                )


def audit_text_detailed(text: str, *, suffix: str, display_path: str) -> tuple[list[Finding], list[Finding]]:
    """Audit one verification file; return `(findings, waived_findings)`."""
    raw_lines = _split_lines(text)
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
        _audit_tla_module(text, raw_lines, clean_lines, em)

    elif suffix == ".cfg":
        joined_clean = "\n".join(clean_lines)
        if _CFG_SPEC_OR_NEXT_RE.search(joined_clean) and not _CFG_INV_OR_PROP_RE.search(joined_clean):
            em.emit(
                "FV007",
                Severity.BLOCKING,
                1,
                "TLC `.cfg` defines `SPECIFICATION`/`NEXT` without any `INVARIANT`, `PROPERTY`, or `POSTCONDITION`.",
            )
        # TLC's .cfg parser is token-based, so `CHECK_DEADLOCK` and `FALSE` may sit on different lines.
        for m_deadlock in _CFG_NO_DEADLOCK_RE.finditer(joined_clean):
            kw_idx = _line_of(joined_clean, m_deadlock.start()) - 1
            kw_end = m_deadlock.start() - (joined_clean.rfind("\n", 0, m_deadlock.start()) + 1) + len("CHECK_DEADLOCK")
            if not _cfg_directive_has_rationale(raw_lines, clean_lines, kw_idx, kw_end):
                em.emit(
                    "FV008",
                    Severity.CHECK,
                    kw_idx + 1,
                    "`CHECK_DEADLOCK FALSE` without inline `\\*` rationale can mask real protocol deadlocks.",
                )
        for idx, clean in enumerate(clean_lines, start=1):
            for m_red in _CFG_REDUCTION_RE.finditer(clean):
                if not _cfg_directive_has_rationale(raw_lines, clean_lines, idx - 1, m_red.end()):
                    kw = m_red.group("kw")
                    msg = (
                        "`VIEW` in TLC `.cfg` without inline `\\*` rationale: `VIEW` overwrites state "
                        "fingerprints and silently drops reachable states if any transition-relevant variable "
                        "is omitted (and is unsound with liveness); use `ALIAS` for trace formatting or "
                        "document why the projection is sound."
                        if kw == "VIEW"
                        else "`SYMMETRY` in TLC `.cfg` without inline `\\*` rationale: `SYMMETRY` is unsound "
                        "in TLC when combined with `CHOOSE` or temporal liveness (`~>`, `[]<>`); add an "
                        "inline `\\*` comment confirming neither applies."
                    )
                    em.emit("FV015", Severity.CHECK, idx, msg)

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
            if _WARPSPEC_DISABLE_RE.search(raw):
                note = "" if _WARPSPEC_DISABLE_RE.search(clean) else " (here only in a comment: reword the comment)"
                em.emit(
                    "FV010",
                    Severity.BLOCKING,
                    idx,
                    f"Run command passes unsound warpspec flag (`--no-invariants` or `--unsafe-symmetry-liveness`){note}.",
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
            for m in _WARPSPEC_CMD_RE.finditer(command):
                segment = _CMD_SEPARATOR_RE.split(command[m.end() :], maxsplit=1)[0]
                if "--version" in segment or "--help" in segment:
                    continue
                if _segment_has_flag(segment, _WARPSPEC_NO_DEADLOCK_RE, assignments, set()):
                    em.emit(
                        "FV014",
                        Severity.CHECK,
                        start,
                        "`warpspec` run passes `--no-deadlock` on CLI; declare `CHECK_DEADLOCK FALSE \\* <rationale>` in `.cfg` instead.",
                    )
                if _segment_has_flag(segment, _WARPSPEC_SKIP_LIVENESS_RE, assignments, set()) and not _segment_has_flag(
                    segment, _WARPSPEC_SIMULATE_RE, assignments, set()
                ):
                    em.emit(
                        "FV014",
                        Severity.CHECK,
                        start,
                        "`warpspec` exhaustive run passes `--skip-liveness`, silently dropping temporal `PROPERTIES`.",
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
_LEAN_BINDING_KW_RE: Final = re.compile(r"(?<![\w'!?.])(?:let|have)(?![\w'!?])")
_LEAN_STRING_ATOM_RE: Final = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
_LEAN_EXPLICIT_NAME_RE: Final = re.compile(rf"\(\s*name\s*:=\s*(?P<name>{_LEAN_NAME_PATTERN})\s*\)")
# Declaration keywords never name a declaration; dropping them keeps one frozen `instance` or
# `notation` from dragging in every other one through the keyword alone.
_LEAN_KEYWORDS: Final = frozenset({
    "theorem", "lemma", "example", "def", "abbrev", "instance", "structure", "inductive", "class", "opaque",
    "axiom", "where", "extends", "deriving", "fun", "let", "have", "show", "from", "by", "do", "then", "else",
    "if", "match", "with", "at", "in", "open", "namespace", "section", "end", "variable", "include", "omit",
    "import", "attribute", "private", "protected", "noncomputable", "partial", "unsafe", "local", "scoped",
    "notation", "notation3", "infix", "infixl", "infixr", "prefix", "postfix", "macro", "macro_rules", "syntax",
    "elab", "elab_rules", "priority", "irreducible_def",
})
_LEAN_ATOM_KINDS: Final = frozenset({
    "notation", "notation3", "infix", "infixl", "infixr", "prefix", "postfix", "macro", "syntax", "binder_predicate",
})
_LEAN_ROOT_SYNTAX_KINDS: Final = frozenset({"macro_rules", "elab_rules", "elab"})
_LEAN_OPEN_CMD_RE: Final = re.compile(r"^\s*(?P<kind>open|export)\b")
_LEAN_ATTR_ONLY_RE: Final = re.compile(rf"^\s*{_LEAN_ATTRS}$")
_LEAN_INSTANCE_ATTR_RE: Final = re.compile(r"@\[[^\n]*\b(?:instance|default_instance)\b")
_LAKE_MARKERS: Final = ("lakefile.lean", "lakefile.toml", "lean-toolchain")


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
    bindings = 0  # `let x := v` / `have h := p` inside the statement own the next top-level `:=`.
    n = len(decl_text)
    i = 0
    while i < n:
        ch = decl_text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if _LEAN_BINDING_KW_RE.match(decl_text, i):
                bindings += 1
            elif decl_text.startswith(":=", i):
                if bindings:
                    bindings -= 1
                    i += 2
                    continue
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


def _lean_components(name: str) -> list[str]:
    """Split a Lean name at `.` outside `«»` and unquote each part (`«encode»` is `encode`)."""
    parts: list[str] = []
    buf: list[str] = []
    quoted = False
    for ch in name:
        if ch == "«":
            quoted = True
        elif ch == "»":
            quoted = False
        elif ch == "." and not quoted:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p for p in parts if p]


def _lean_suffixes(full_name: str) -> frozenset[str]:
    """Every dotted suffix of a declaration name, i.e. every way a reference can spell it."""
    comps = _lean_components(full_name)
    return frozenset(".".join(comps[k:]) for k in range(len(comps)))


def _lean_ref_keys(text: str) -> frozenset[str]:
    """Every dotted sub-name of every identifier in `text` (`x.encode` yields `x`, `encode`, `x.encode`)."""
    keys: set[str] = set()
    for m in _LEAN_NAME_RE.finditer(text):
        comps = _lean_components(m.group(0))
        if len(comps) <= 8:
            keys.update(".".join(comps[a:b]) for a in range(len(comps)) for b in range(a + 1, len(comps) + 1))
        else:
            keys.update(".".join(comps[a:]) for a in range(len(comps)))
            keys.update(".".join(comps[:b]) for b in range(1, len(comps) + 1))
            keys.update(comps)
    return frozenset(keys - _LEAN_KEYWORDS)


@dataclass(slots=True)
class _LeanDecl:
    """One Lean command that a frozen statement may depend on."""

    key: str
    kind: str
    value: str  # Normalized frozen text, string literals kept.
    refs: frozenset[str]  # Names this declaration's frozen text mentions (see `_lean_ref_keys`).
    triggers: frozenset[str] = frozenset()  # A mention of any of these pulls it into the closure.
    atoms: frozenset[str] = frozenset()  # Notation tokens: their appearance in frozen text pulls it in.
    root: bool = False  # Frozen unconditionally.


@dataclass(slots=True)
class _FileSpec:
    """Frozen items of one file; `pool` also holds unfrozen Lean declarations, for lookup only."""

    items: dict[str, str]
    pool: dict[str, str] = field(default_factory=dict)
    decls: list[_LeanDecl] = field(default_factory=list)  # Frozen Lean declarations.


def _lean_block_ends(line: str, indent: int) -> bool:
    """True if `line` starts a new Lean command, ending a declaration that started at `indent`."""
    if not line.strip():
        return False
    if (
        _LEAN_COMMAND_START_RE.match(line)
        or _LEAN_DECL_RE.match(line)
        or _LEAN_SYNTAX_DECL_RE.match(line)
        or _LEAN_SCOPE_RE.match(line)
    ):
        return True
    return _indent(line) <= indent and _LEAN_OUTER_COMMAND_RE.match(line) is not None


def _parse_lean(clean_lines: Sequence[str], value_lines: Sequence[str]) -> tuple[list[_LeanDecl], dict[str, set[str]]]:
    """Split a Lean file into declarations, classifying each as a closure root or a candidate.

    Roots: theorem/lemma/axiom statements, structures, inductives, classes, abbrevs, Prop-valued or
    spec-named defs, `variable`/`include`/`omit`, `attribute [instance]`, `macro_rules`/`elab`/`elab_rules`,
    and imports. Candidates (frozen only when a frozen text refers to them): other defs/opaques,
    instances (by name or by an identifier in their signature), and notations, macros, and syntax
    (by name or by one of their string tokens). Also returns `open ... renaming` aliases.
    """
    decls: list[_LeanDecl] = []
    aliases: dict[str, set[str]] = {}
    used: dict[str, str] = {}
    scopes: list[tuple[str, str | None]] = []

    def add(
        key: str,
        kind: str,
        value: str,
        *,
        triggers: frozenset[str] = frozenset(),
        atoms: frozenset[str] = frozenset(),
        root: bool = False,
    ) -> None:
        final = key
        n = 2
        while final in used:
            final = f"{key}#{n}"
            n += 1
        used[final] = value
        refs = _lean_ref_keys(value) if kind not in {"import", "open", "export"} else frozenset()
        decls.append(_LeanDecl(final, kind, value, refs, triggers, atoms, root))

    def qualify(name: str) -> str:
        if name.startswith("_root_."):
            return name[len("_root_.") :]
        prefix = ".".join(nm for kw, nm in scopes if kw == "namespace" and nm)
        return f"{prefix}.{name}" if prefix else name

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
        m = _LEAN_DECL_RE.match(line) or _LEAN_SYNTAX_DECL_RE.match(line) or _LEAN_SECTION_CMD_RE.match(line)
        if m is None:
            opened = _LEAN_OPEN_CMD_RE.match(line)
            if opened is not None:
                renaming = _LEAN_OPEN_RENAMING_RE.match(line)
                if renaming is not None:
                    ns = renaming.group("ns")
                    for pair in _LEAN_RENAME_PAIR_RE.finditer(renaming.group("rest")):
                        new = ".".join(_lean_components(pair.group("new")))
                        old = ".".join(_lean_components(pair.group("old")))
                        aliases.setdefault(new, set()).update({old, f"{ns}.{old}"})
                # Which declaration a frozen statement's name resolves to depends on the namespaces
                # opened: changing or removing one is flagged (a new `open` makes ambiguity an error).
                open_kind = opened.group("kind")
                key = f"{open_kind} {_norm(line[opened.end() :])}"
                add(key, open_kind, _norm(value_lines[i][opened.start("kind") :]), root=True)
            i += 1
            continue
        indent = len(m.group("indent"))
        j = i + 1
        while j < n and not _lean_block_ends(clean_lines[j], indent):
            j += 1
        kind = re.sub(r"\s+", " ", m.group("kind"))
        groups = m.groupdict()
        # The value is the `... in` prefix (it changes the statement) plus the keyword onward;
        # attributes and modifiers are left out so `@[simp]` edits stay free.
        cut = m.start("kind")
        pre_start, pre_end = (m.start("prefix"), m.end("prefix")) if groups.get("prefix") else (cut, cut)
        pre_len = pre_end - pre_start
        first_clean = clean_lines[i][pre_start:pre_end] + clean_lines[i][cut:]
        first_value = value_lines[i][pre_start:pre_end] + value_lines[i][cut:]
        block_clean = "\n".join([first_clean, *clean_lines[i + 1 : j]])
        block_value = "\n".join([first_value, *value_lines[i + 1 : j]])
        # Attributes: on the line itself or on attribute-only lines just above it.
        attr_text = clean_lines[i][m.start("indent") : cut]
        k = i - 1
        while k >= 0 and clean_lines[k].strip() and _LEAN_ATTR_ONLY_RE.match(clean_lines[k]):
            attr_text = clean_lines[k] + " " + attr_text
            k -= 1
        i = j

        if kind in _LEAN_ATOM_KINDS or kind in _LEAN_ROOT_SYNTAX_KINDS:
            atoms = frozenset(a.strip() for a in _LEAN_STRING_ATOM_RE.findall(block_value) if a.strip())
            explicit = _LEAN_EXPLICIT_NAME_RE.search(block_clean)
            names = _lean_suffixes(qualify(explicit.group("name"))) if explicit is not None else frozenset()
            if explicit is not None:
                key = f"{kind} {qualify(explicit.group('name'))}"
            elif atoms and kind not in {"macro_rules", "elab_rules"}:
                key = f"{kind} {' '.join(sorted(atoms))}"
            else:
                key = f"{kind}@{_short_hash(_norm(block_value))}"
            root = kind in _LEAN_ROOT_SYNTAX_KINDS
            add(key, kind, _norm(block_value), triggers=names, atoms=atoms, root=root)
            continue
        if kind in {"variable", "include", "omit"}:
            add(f"{kind}@{_short_hash(_norm(block_value))}", kind, _norm(block_value), root=True)
            continue
        if kind == "attribute":
            if re.search(r"\[[^\]]*\binstance\b", block_clean):
                add(f"attribute@{_short_hash(_norm(block_value))}", kind, _norm(block_value), root=True)
            continue
        if kind == "import":
            for module in block_clean.split()[1:]:
                if module != "all":
                    add(f"import {module}", kind, f"import {module}", root=True)
            continue
        if kind == "example":
            continue
        if kind == "class inductive":
            kind = "inductive"
        head_len = len(_split_top_level_lean_body(block_clean)[0])
        head_value = block_value[:head_len]
        name = groups.get("name")
        if kind == "instance" or (kind in {"def", "abbrev"} and _LEAN_INSTANCE_ATTR_RE.search(attr_text)):
            # An instance (or `@[instance] def`) changes what `≤`, `+`, coercions, ... mean for the
            # types in its signature, so any identifier there pulls it in, not only its name.
            full = qualify(name) if name else ""
            signature = block_clean[pre_len:head_len]  # `instance [name] [binders] : Class Args`
            names = _lean_suffixes(full) if full else frozenset()
            key = f"instance {full}" if full else _norm(signature)
            root = kind == "abbrev" or (
                kind == "def"
                and (_lean_def_returns_prop(block_clean[:head_len]) or _SPEC_DEF_NAME_RE.search(full) is not None)
            )
            add(key, "instance", _norm(block_value), triggers=names | _lean_ref_keys(signature), root=root)
            continue
        if not name:
            continue
        full = qualify(name)
        if kind in {"theorem", "lemma", "axiom"}:
            add(full, kind, _norm(head_value), triggers=_lean_suffixes(full), root=True)
        elif kind in {"structure", "inductive", "class", "abbrev"}:
            add(full, kind, _norm(block_value), triggers=_lean_suffixes(full), root=True)
        elif _lean_def_returns_prop(block_clean[:head_len]) or _SPEC_DEF_NAME_RE.search(full):
            add(full, kind, _norm(block_value), triggers=_lean_suffixes(full), root=True)
        else:  # def, opaque, irreducible_def: frozen only when a frozen text refers to it.
            add(full, kind, _norm(block_value), triggers=_lean_suffixes(full))
    return decls, aliases


def _extract_lean_files(views: Sequence[tuple[Sequence[str], Sequence[str]]]) -> list[_FileSpec]:
    """Rule 5 transitive statement closure, computed across every Lean file given together.

    Starting from the roots, freeze each candidate that a frozen text mentions by any dotted suffix
    of its name (an over-approximation of Lean name resolution: namespaces, `open`, and generalized
    field notation all resolve to some suffix), by an `open ... renaming` alias, by an identifier in
    an instance signature, or by a notation token, until nothing changes.
    """
    parsed = [_parse_lean(clean, value) for clean, value in views]
    aliases: dict[str, set[str]] = {}
    for _, file_aliases in parsed:
        for alias, targets in file_aliases.items():
            aliases.setdefault(alias, set()).update(targets)
    flat = [(fi, d) for fi, (decls, _) in enumerate(parsed) for d in decls]
    for _, d in flat:
        extra = {t for r in d.refs for t in aliases.get(r, ())}
        if extra:
            d.refs = d.refs | frozenset(extra)

    frozen = [d.root for _, d in flat]
    index: dict[str, list[int]] = {}
    atom_ids: list[int] = []
    for k, (_, d) in enumerate(flat):
        if d.root:
            continue
        for trigger in d.triggers:
            index.setdefault(trigger, []).append(k)
        if d.atoms:
            atom_ids.append(k)
    known: set[str] = set()
    queue = [k for k, is_frozen in enumerate(frozen) if is_frozen]
    while queue:
        d = flat[queue.pop()][1]
        fresh = d.refs - known
        known |= fresh
        hits = [k for ref in fresh for k in index.get(ref, ())]
        hits += [k for k in atom_ids if not frozen[k] and any(atom in d.value for atom in flat[k][1].atoms)]
        for k in hits:
            if not frozen[k]:
                frozen[k] = True
                queue.append(k)

    specs = [_FileSpec({}) for _ in views]
    for k, (fi, d) in enumerate(flat):
        specs[fi].pool[d.key] = d.value
        if frozen[k]:
            specs[fi].items[d.key] = d.value
            specs[fi].decls.append(d)
    return specs


def _extract_dafny(clean_lines: Sequence[str], value_lines: Sequence[str]) -> dict[str, str]:
    """Freeze lemma/method contracts (head up to the body) and full function/predicate/datatype definitions."""
    items: dict[str, str] = {}
    joined = "\n".join(clean_lines)
    values = "\n".join(value_lines)  # Same offsets as `joined`, string literals kept.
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
            end = start + brace.start() if brace is not None else limit
        elif brace is not None:
            end = _match_brace(joined, start + brace.start()) + 1
        else:
            end = limit
        _put(items, name, _norm(values[start:end]))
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


def _extract_rust(clean_lines: Sequence[str], value_lines: Sequence[str]) -> dict[str, str]:
    """Freeze Verus `spec fn` bodies, Kani harnesses, and the contract heads of functions with requires/ensures."""
    items: dict[str, str] = {}
    joined = "\n".join(clean_lines)
    values = "\n".join(value_lines)  # Same offsets as `joined`, string literals kept.
    offsets = [0]
    for line in clean_lines:
        offsets.append(offsets[-1] + len(line) + 1)
    for idx, line in enumerate(clean_lines):
        m = _RUST_FN_RE.match(line)
        if m is None:
            continue
        attrs: list[str] = []
        attr_values: list[str] = []
        j = idx - 1
        while j >= 0 and clean_lines[j].strip().startswith("#["):
            attrs.insert(0, clean_lines[j].strip())
            attr_values.insert(0, value_lines[j].strip())
            j -= 1
        attr_text = " ".join(attrs)
        start = offsets[idx]
        head_end, body_end = _rust_head_and_body(joined, start)
        head = joined[start:head_end]
        mode = m.group("mode")
        if mode == "spec" or _RUST_HARNESS_RE.search(attr_text):
            end = body_end + 1 if body_end is not None else head_end
            value = f"{' '.join(attr_values)} {values[start:end]}"
        elif mode == "proof" or _RUST_CONTRACT_RE.search(head) or _RUST_CONTRACT_RE.search(attr_text):
            value = f"{' '.join(attr_values)} {values[start:head_end]}"
        else:
            continue
        _put(items, f"fn {m.group('name')}", _norm(value))
    return items


def _extract_c(text: str, clean_lines: Sequence[str], value_lines: Sequence[str]) -> dict[str, str]:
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
    values = "\n".join(value_lines)  # Same offsets as `joined`, string literals kept.
    for m in _C_FN_DEF_RE.finditer(joined):
        name = m.group("name")
        if name in _C_KEYWORDS:
            continue
        end = _match_brace(joined, m.end() - 1)
        if "__CPROVER_" in joined[m.start() : end + 1]:
            _put(items, f"harness {name}", _norm(values[m.start() : end + 1]))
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
    value_lines: Sequence[str],
    key_of: Callable[[str], str | None],
    *,
    truncate: Callable[[str], bool] | None = None,
) -> dict[str, str]:
    """Split a module into items that start at column 0; `key_of` names an item or returns None to skip it.

    Item boundaries come from `clean_lines`; frozen values from `value_lines` (string literals kept).
    """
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
        buf = [value_lines[i]]
        start = i
        i += 1
        stopped = False
        while i < n:
            nxt = clean_lines[i]
            if nxt.strip() and not nxt[0].isspace():
                break
            if truncate is not None and not stopped and truncate(nxt):
                stopped = True
            if not stopped:
                buf.append(value_lines[i])
            i += 1
        key = key_of(clean_lines[start])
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
        for ident in _ident_keys(pending.pop()):
            hit = exempt.pop(ident, None)
            if hit is not None:
                _put(frozen, hit[0], hit[1])
                pending.append(hit[1])
    return frozen


def _ident_keys(text: str) -> set[str]:
    """Identifiers in `text`, each also split at `'` (Alloy `auxOk'` is a name; TLA+ `Helper'` primes `Helper`)."""
    keys: set[str] = set()
    for token in _IDENT_RE.findall(text):
        keys.add(token)
        if "'" in token:
            keys.update(part for part in token.split("'") if part)
    return keys


def _extract_tla(clean_lines: Sequence[str], value_lines: Sequence[str]) -> dict[str, str]:
    """Freeze TLA+ definitions, declarations, and theorem statements; unreferenced scaffolding stays editable."""
    items = _extract_column0_items(
        clean_lines, value_lines, _tla_key, truncate=lambda ln: bool(_TLA_PROOF_START_RE.match(ln))
    )
    exempt = {
        key: (key, items.pop(key))
        for key in list(items)
        if _IDENT_RE.fullmatch(key) and _INTERNAL_NAME_RE.search(key)
    }
    return _close_over_exempt(items, exempt)


def _extract_by_item_regex(
    clean_lines: Sequence[str], value_lines: Sequence[str], item_re: re.Pattern[str], exemptable: frozenset[str]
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
        text = _norm("\n".join(value_lines[idx:end]))
        if name is None:
            _put(items, f"{kind}@{_short_hash(text)}", text)
        elif kind in exemptable and _INTERNAL_NAME_RE.search(name) and name not in exempt:
            exempt[name] = (f"{kind} {name}", text)
        else:
            _put(items, f"{kind} {name}", text)
    return _close_over_exempt(items, exempt)


def _whole_file_item(value_lines: Sequence[str]) -> dict[str, str]:
    normalized = _norm(" ".join(value_lines))
    return {"__module__": f"sha256:{_short_hash(normalized)}:{normalized[:240]}"}


def _extract_single(text: str, suffix: str) -> dict[str, str]:
    """Extract the frozen items of one non-Lean file (Lean files are extracted together, across files)."""
    if suffix in _COMMAND_KINDS:
        return {}  # Run commands are covered by FV010/FV014, not by freezing.
    clean_lines = strip_code_preserving_lines(text, suffix)
    # Values keep string literals (a frozen `TracePath = "t.ndjson"` must not be editable); item
    # boundaries come from `clean_lines`, which has the same offsets.
    value_lines = strip_code_preserving_lines(text, suffix, keep_strings=True)
    if suffix == ".dfy":
        return _extract_dafny(clean_lines, value_lines)
    if suffix == ".rs":
        return _extract_rust(clean_lines, value_lines)
    if suffix in {".c", ".h"}:
        return _extract_c(text, clean_lines, value_lines)
    if suffix == ".py":
        py_items = _extract_python(text)
        return py_items if py_items is not None else _whole_file_item(value_lines)
    if suffix == ".tla":
        return _extract_tla(clean_lines, value_lines)
    if suffix == ".qnt":
        return _extract_by_item_regex(clean_lines, value_lines, _QNT_ITEM_RE, _QNT_EXEMPTABLE)
    if suffix == ".als":
        return _extract_by_item_regex(clean_lines, value_lines, _ALS_ITEM_RE, _ALS_EXEMPTABLE)
    return _whole_file_item(value_lines)  # .cfg: constants, invariants, and properties checked


def _extract_all(sources: Sequence[tuple[str, str]]) -> list[_FileSpec]:
    """Extract frozen items for `(text, kind)` sources; Lean files share one cross-file closure."""
    specs: list[_FileSpec] = []
    lean_positions: list[int] = []
    lean_views: list[tuple[Sequence[str], Sequence[str]]] = []
    for pos, (text, kind) in enumerate(sources):
        if kind == ".lean":
            lean_positions.append(pos)
            lean_views.append(
                (strip_code_preserving_lines(text, kind), strip_code_preserving_lines(text, kind, keep_strings=True))
            )
            specs.append(_FileSpec({}))
        else:
            items = _extract_single(text, kind)
            specs.append(_FileSpec(items, dict(items)))
    for pos, spec in zip(lean_positions, _extract_lean_files(lean_views)):
        specs[pos] = spec
    return specs


def extract_spec_items(text: str, suffix: str) -> dict[str, str]:
    """Extract normalized specification items so proof and implementation edits pass while spec edits fail."""
    return _extract_all([(text, suffix)])[0].items


def _lean_imports(text: str) -> list[tuple[int, str]]:
    """Return `(line, module)` for each `import` in a Lean file."""
    out: list[tuple[int, str]] = []
    for idx, line in enumerate(strip_code_preserving_lines(text, ".lean"), start=1):
        m = _LEAN_SECTION_CMD_RE.match(line)
        if m is not None and m.group("kind") == "import":
            out.extend((idx, module) for module in line[m.end() :].split() if module != "all")
    return out


def _local_lean_module(importer: pathlib.Path, module: str) -> pathlib.Path | None:
    """Find the project file for `module`, searching up from `importer` to the Lake package root."""
    parts = _lean_components(module)
    if not parts:
        return None
    rel = pathlib.Path(*parts[:-1], parts[-1] + ".lean")
    directory = importer.resolve().parent
    while True:
        candidate = directory / rel
        if candidate.is_file():
            return candidate.resolve()
        if any((directory / marker).exists() for marker in _LAKE_MARKERS) or directory.parent == directory:
            return None
        directory = directory.parent


def _unscanned_lean_imports(
    files: Sequence[pathlib.Path], texts: Sequence[str], cwd: pathlib.Path
) -> list[Finding]:
    """Flag scanned Lean files that import a local module the gate was not given.

    Definitions a frozen statement uses from such a module cannot enter the Rule 5 closure, so
    the freeze could not cover them: fail closed instead of silently trusting them.
    """
    scanned = {f.resolve() for f in files}
    findings: list[Finding] = []
    for fpath, text in zip(files, texts):
        if file_kind(fpath) != ".lean":
            continue
        for line, module in _lean_imports(text):
            local = _local_lean_module(fpath, module)
            if local is not None and local not in scanned:
                findings.append(
                    Finding(
                        code="FV013",
                        severity=Severity.BLOCKING,
                        path=_display(fpath, cwd),
                        line=line,
                        message=(
                            f"Imports local module `{module}` ({_display(local, cwd)}), which this run does not scan, "
                            "so definitions that frozen statements use from it cannot be frozen; pass it to the gate too."
                        ),
                        snippet=f"import {module}",
                    )
                )
    return findings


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


def _compare_items(
    display: str,
    baseline: dict[str, str],
    current: dict[str, str],
    kind: str,
    *,
    pool: dict[str, str] | None = None,
) -> list[Finding]:
    """Flag frozen items that changed or vanished, and new constraint items.

    `pool` holds every current declaration (Lean): a frozen item that is no longer in the current
    closure (for example because the theorem using it lives in a file outside this run) is still
    compared by its text rather than reported as deleted.
    """
    findings: list[Finding] = []
    for name, expected_sig in baseline.items():
        actual_sig = current.get(name)
        if actual_sig is None and pool is not None:
            actual_sig = pool.get(name)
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


_LEAN_SHADOW_EXEMPT_KINDS: Final = frozenset({"theorem", "lemma"})


def _lean_new_item_findings(
    display: str, baseline: dict[str, str], spec: _FileSpec, frozen_refs: set[str], frozen_texts: Sequence[str]
) -> list[Finding]:
    """Flag a new Lean declaration that a pre-existing frozen text refers to.

    Name resolution is approximated, so a new `def`, `instance`, or `notation` that a frozen
    statement could now resolve to (a shadowing `Proofs.ValidSpec`, a higher-priority instance, a
    redefined token) is treated as a change to that statement. New lemmas are exempt.
    """
    findings: list[Finding] = []
    always_new = _CONSTRAINT_KINDS[".lean"]
    for d in spec.decls:
        if d.key in baseline or d.kind in _LEAN_SHADOW_EXEMPT_KINDS or _item_kind(d.key) in always_new:
            continue
        if d.triggers & frozen_refs or any(atom in text for atom in d.atoms for text in frozen_texts):
            findings.append(
                Finding(
                    code="FV013",
                    severity=Severity.BLOCKING,
                    path=display,
                    line=1,
                    message=(
                        f"New `{d.key}` is referred to by frozen statements, so it can shadow or redefine "
                        "what they mean; rename it, or re-approve and re-freeze."
                    ),
                    snippet=d.value[:120],
                )
            )
    return findings


def _compare_pairs(pairs: Sequence[tuple[str, str, dict[str, str], str]]) -> list[list[Finding]]:
    """Compare `(display, kind, baseline items, current text)` pairs; Lean files share one closure."""
    specs = _extract_all([(text, kind) for _, kind, _, text in pairs])
    frozen_refs: set[str] = set()
    frozen_texts: list[str] = []
    for (_, kind, baseline, _), spec in zip(pairs, specs):
        if kind == ".lean":
            for d in spec.decls:
                if d.key in baseline:
                    frozen_refs |= d.refs
                    frozen_texts.append(d.value)
    results: list[list[Finding]] = []
    for (display, kind, baseline, _), spec in zip(pairs, specs):
        found = _compare_items(display, baseline, spec.items, kind, pool=spec.pool)
        if kind == ".lean":
            found.extend(_lean_new_item_findings(display, baseline, spec, frozen_refs, frozen_texts))
        results.append(found)
    return results


def _assemble(slots: Sequence[int | Finding], per_pair: Sequence[list[Finding]]) -> list[Finding]:
    """Expand ordered slots (a pair index, or a ready finding) into one finding list."""
    findings: list[Finding] = []
    for slot in slots:
        if isinstance(slot, Finding):
            findings.append(slot)
        else:
            findings.extend(per_pair[slot])
    return findings


def _check_against_manifest(
    targets: Sequence[pathlib.Path],
    files: Sequence[pathlib.Path],
    manifest: dict[str, dict[str, str]],
    manifest_dir: pathlib.Path,
    cwd: pathlib.Path,
) -> list[Finding]:
    pairs: list[tuple[str, str, dict[str, str], str]] = []
    slots: list[int | Finding] = []
    seen: set[str] = set()
    for fpath in files:
        if fpath.is_symlink():
            continue  # An explicit symlink target: judged below by the path it replaces.
        key = _manifest_key(fpath, manifest_dir)
        seen.add(key)
        baseline = manifest.get(key)
        if baseline is None:
            continue
        slots.append(len(pairs))
        pairs.append((_display(fpath, cwd), file_kind(fpath) or fpath.suffix, baseline, _read_bounded_utf8(fpath)))

    roots = _scope_roots(targets)
    for key, baseline in sorted(manifest.items()):
        if key in seen:
            continue
        path = pathlib.Path(os.path.normpath(manifest_dir / key))  # Lexical: never follow a substituted link.
        if not _within(path, roots):
            continue
        display = _display_lexical(path, cwd)
        if path.resolve() != path:
            slots.append(_symlinked_file_finding(display))
        elif path.is_file():
            slots.append(len(pairs))
            pairs.append((display, file_kind(path) or path.suffix, baseline, _read_bounded_utf8(path)))
        else:
            slots.append(_deleted_file_finding(display))
    return _assemble(slots, _compare_pairs(pairs))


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

    # (display, kind, text at `rev`, path now); the baseline closure spans every file at `rev`.
    walked: list[tuple[str, str, str, pathlib.Path]] = []
    listed: list[tuple[str, str, str, pathlib.Path]] = []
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
        walked.append((_display(fpath, cwd), file_kind(fpath) or fpath.suffix, old, fpath))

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
            old = _git(["show", f"{rev}:{rel}"], top)
            if old is not None:
                listed.append((_display_lexical(path, cwd), old_kind, old, path))

    baselines = [spec.items for spec in _extract_all([(old, kind) for _, kind, old, _ in [*walked, *listed]])]
    pairs: list[tuple[str, str, dict[str, str], str]] = []
    slots: list[int | Finding] = []
    for (display, kind, _, fpath), baseline in zip(walked, baselines):
        slots.append(len(pairs))
        pairs.append((display, kind, baseline, _read_bounded_utf8(fpath)))
    for (display, kind, _, path), baseline in zip(listed, baselines[len(walked) :]):
        if not baseline:
            continue
        if path.resolve() != path:
            slots.append(_symlinked_file_finding(display))
        elif path.is_file():
            slots.append(len(pairs))
            pairs.append((display, kind, baseline, _read_bounded_utf8(path)))
        else:
            slots.append(_deleted_file_finding(display))
    return _assemble(slots, _compare_pairs(pairs))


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
        version = raw_obj.get("version")
        if isinstance(version, int) and not isinstance(version, bool) and version < MANIFEST_VERSION:
            # An older gate froze fewer items: comparing against it would silently accept edits to
            # everything it missed, and extending it would freeze edits made since. Refuse it.
            return [
                Finding(
                    code="FV013",
                    severity=Severity.BLOCKING,
                    path=_display(frozen_file, cwd),
                    line=1,
                    message=(
                        f"Snapshot format {version} predates this gate (format {MANIFEST_VERSION}), which freezes "
                        "more (cross-file Lean closure, instances, notations, string literals); it is not trusted. "
                        "A human must re-approve the specs, then re-run `--freeze`."
                    ),
                    snippet="",
                )
            ]
        if version != MANIFEST_VERSION:
            raise ValueError(
                f"'{frozen_file}' has snapshot version {version!r}, expected {MANIFEST_VERSION}; "
                "use the proof_gate version that wrote it, or re-run '--freeze' after a human re-approves the specs"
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
        "  ./proof_gate.py specs/ proofs/\n"
        "  ./proof_gate.py --freeze proofs/\n"
        "  ./proof_gate.py --strict --check-frozen proofs/\n"
        "  ./proof_gate.py --json --check-frozen --base-git main proofs/\n"
        "  ./proof_gate.py --list-rules\n"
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
            "Pass one or more files or directories, e.g. './proof_gate.py specs/', or '--list-rules'.\n"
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
        freeze_files: list[pathlib.Path] = []
        freeze_texts: list[str] = []
        for fpath in files:
            if fpath.is_symlink():
                sys.stderr.write(f"warning: not freezing symlink '{fpath}'; freeze the real file instead.\n")
                continue
            try:
                freeze_texts.append(_read_bounded_utf8(fpath))
            except (OSError, UnicodeDecodeError, ValueError) as err:
                sys.stderr.write(f"error: failed to read '{fpath}': {err}.\n")
                return 2
            freeze_files.append(fpath)
        unscanned = _unscanned_lean_imports(freeze_files, freeze_texts, cwd)
        if unscanned:
            for f in unscanned:
                sys.stderr.write(f"error: {f.path}:{f.line}: {f.message}\n")
            sys.stderr.write("Not freezing: the Rule 5 closure would miss those modules.\n")
            return 2
        kinds = [file_kind(fpath) or fpath.suffix for fpath in freeze_files]
        files_map: dict[str, dict[str, str]] = {}
        for fpath, kind, spec in zip(freeze_files, kinds, _extract_all(list(zip(freeze_texts, kinds)))):
            # Every Lean file is recorded, even with nothing frozen, so a later `import` is caught.
            if spec.items or kind == ".lean":
                files_map[_manifest_key(fpath, manifest_dir)] = spec.items
        _atomic_write_json(frozen_path, {"version": MANIFEST_VERSION, "files": files_map})
        if args.json:
            sys.stdout.write(json.dumps({"frozen_file": str(frozen_path), "files_frozen": len(files_map)}) + "\n")
        else:
            sys.stdout.write(f"Frozen {len(files_map)} file(s) to {frozen_path}.\n")
        return 0

    all_findings: list[Finding] = []
    all_waived: list[Finding] = []
    contents: list[str] = []
    for fpath in files:
        try:
            content = _read_bounded_utf8(fpath)
        except (OSError, UnicodeDecodeError, ValueError) as err:
            sys.stderr.write(
                f"error: failed to read '{fpath}': {err}.\n"
                "Ensure files are UTF-8 readable text within the size limit.\n"
            )
            return 2
        contents.append(content)
        found, waived = audit_text_detailed(
            content, suffix=file_kind(fpath) or fpath.suffix, display_path=_display(fpath, cwd)
        )
        all_findings.extend(found)
        all_waived.extend(waived)

    if args.check_frozen:
        try:
            all_findings.extend(_unscanned_lean_imports(files, contents, cwd))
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
