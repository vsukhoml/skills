#!/usr/bin/env -S python3 -P -B
"""Deterministic specification, decision-log, impact-cascade, and WBS DAG controller.

Manages capability-scoped living specifications (`docs/specs/<capability>/spec.md`),
an append-only two-tier decision log (`docs/DECISIONS.md` + optional MADR files) whose
entries start `proposed` until the user's verdict is recorded with `resolve`,
explicit `suspect` invalidation cascades (with Git-native `impact` detection),
a git-backed Work Breakdown DAG (`docs/dag.jsonl` -> generated `docs/BACKLOG.md`)
with a deterministic `plan-check`, structural traceability verification
(`SP001`--`SP014`), compact active context briefs (`brief`) for execution
slices, and a one-call session start (`status` names the next step). A spec
becomes `implemented` on its own once its DAG work is done or skipped and its
REQ/INV items are covered by citing tests or declarative `Verification:` clauses.

Uses only the Python 3.14+ standard library.
Exit codes:
  0  Command succeeded / zero BLOCKING findings.
  1  Verification failed (BLOCKING finding, or CHECK under --strict) or gate failed.
  2  CLI usage, schema, cycle, or path-containment error.
  130 Interrupted via SIGINT.
"""

import argparse
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
import concurrent.futures
import contextlib
import dataclasses
from dataclasses import dataclass
import datetime as dt
import difflib
import enum
import errno
import fcntl
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import Final, Never, TextIO, override

VERSION: Final = "1.8.0"
MAX_FILE_BYTES: Final = 4 * 1024 * 1024  # 4 MiB per file read cap
_SCRIPT_PATH: Final = str(pathlib.Path(__file__).resolve())

_CAPABILITY_RE: Final = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
_DEC_ID_RE: Final = re.compile(r"^DEC-(\d{4})$")
_ITEM_HEADING_RE: Final = re.compile(
    r"^###\s+((?:REQ|INV|ASM)-(?:[a-z0-9-]+-)?\d{4}):\s+(.+?)\s*$"
)
# A one-line item: `- **Title (REQ-cap-0001):** statement`. The bold is optional, because a
# short lean spec made of bold-labeled bullets exceeds doc_lint's bold share (R18).
_ITEM_BULLET_RE: Final = re.compile(
    r"^-\s+(?:\*\*)?([^*]+?)\s+\(((?:REQ|INV|ASM)-(?:[a-z0-9-]+-)?\d{4})\):(?:\*\*)?\s*(.+)$"
)
_DEC_HEADING_RE: Final = re.compile(r"^##\s+(DEC-\d{4}):\s+(.+?)\s*$")
_DEC_FIELD_RE: Final = re.compile(r"^-\s+(?:\*\*([A-Za-z -]+):\*\*|([A-Za-z -]+):)\s*(.*)$")
_ID_TOKEN_RE: Final = re.compile(
    r"\b((?:SPEC|DESIGN|DEC|ADR)-\d{4}|(?:REQ|INV|ASM)-(?:[a-z0-9-]+-)?\d{4})\b"
)
_GOVERNING_COMMENT_RE: Final = re.compile(
    r"^\s*(?:/{2,}[!/]?|#+|--+|/\*+|\*+)\s*Governing:\s*([^\n*]+)"
)
_AMBIGUOUS_MODAL_RE: Final = re.compile(r"\b(should|may|could|would)\b", re.IGNORECASE)
_OPEN_MARKER_RE: Final = re.compile(r"(?:\bTBD\b|\[Open:)")
# Fill-in text that `init`, `spec-new`, and `decide --tier 2` write. A spec or decision
# that still holds one was never written, so `ack`, `resolve`, and SP005 refuse it.
# specctl_test.py checks that every fragment still appears in a fresh template.
_TEMPLATE_PLACEHOLDERS: Final[tuple[str, ...]] = (
    # spec-new: capability spec
    "Replace draft placeholders and pass `specs` Grill Mode before promoting status",
    "State the observable failure, latency, or correctness constraint governing this capability",
    "Define measurable capability target with units.",
    "State adjacent responsibilities owned by other capabilities.",
    "must enforce its contract within bounded latency and reject malformed inputs.",
    # spec-new --with-design
    "Define public module signatures, preconditions, and error returns here.",
    # init: SPEC-0000 product spine
    "Unstructured development lets edge cases and cross-module invariants fail in production",
    "| Primary end-to-end walking skeleton |",
    "| Hardened production capabilities |",
    "must deliver its observable result end to end.",
    # init: DEC-0001 Foundational Blueprint (log entry and MADR)
    "fills in the stack, language, build, and repo conventions before approval",
    # spec-new: capability spec invariant and assumption, and the hardened failure table
    "Failed operations leave committed",
    "Caller payloads fit within configured memory limits",
    "| Process stops mid-operation | Uncommitted state rolls back cleanly. |",
    "| Payload violates schema or bounds | Entry gate returns typed validation error. |",
    # decide --tier 2: MADR drivers
    "Satisfy capability invariants without cross-spec contradiction.",
    "Three-gate architectural choice requiring durable rationale.",
)
_MUST_MODAL_RE: Final = re.compile(r"\bmust(?:\s+not)?\b")
# One Enforcement/Verification detector for heading and bullet items: a labeled
# `**Enforcement:** <text>` clause or prose `Enforced by <text>` on the same line.
_ENFORCEMENT_CLAUSE_RE: Final = re.compile(
    r"(?:\*\*Enforcement:\*\*|\bEnforcement:|\bEnforced\s+(?:by|at|in|via)\b)[ \t]*[^\s*]",
    re.IGNORECASE,
)
_VERIFICATION_CLAUSE_RE: Final = re.compile(
    r"(?:\*\*Verification:\*\*|\bVerification:|\bVerified\s+(?:by|at|in|via)\b)[ \t]*[^\s*]",
    re.IGNORECASE,
)
# Explicit non-code enforcement / verification markers so negative, type-system,
# linker, config, or CI-gate invariants do not force dummy `# Governing:` comments.
_DECLARATIVE_ENFORCEMENT_RE: Final = re.compile(
    r"\b(?:gate:[a-z0-9._-]+|config:[^\s,;)]+|type-system|compiler-enforced|ci-gate|linker-script)\b",
    re.IGNORECASE,
)
_DECLARATIVE_VERIFICATION_RE: Final = re.compile(
    r"\b(?:gate:[a-z0-9._-]+|ci-gate)\b",
    re.IGNORECASE,
)
_REVISIT_BY_RE: Final = re.compile(r"\brevisit[_ -]by\s*:\s*(\d{4}-\d{2}-\d{2})\b", re.IGNORECASE)
_ISO_DATE_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DEC_STATUS_FIELD_RE: Final = re.compile(
    r"^(\s*-\s+(?:\*\*\s*status\s*:\*\*|status\s*:)[ \t]*)(.*?)([ \t]*)$",
    re.IGNORECASE,
)
_VALID_DEC_STATUS_RE: Final = re.compile(
    r"^(?:proposed|proposed \(blocked\)|accepted|rejected|superseded by (DEC-\d{4}))$",
    re.IGNORECASE,
)
DEC_STATUS_PROPOSED: Final = "proposed"
DEC_STATUS_BLOCKED: Final = "proposed (blocked)"
DEC_STATUS_ACCEPTED: Final = "accepted"
DEC_STATUS_REJECTED: Final = "rejected"
_RESOLVABLE_DEC_STATUSES: Final = frozenset({DEC_STATUS_PROPOSED, DEC_STATUS_BLOCKED})
_RESOLVE_TARGET_STATUS: Final[Mapping[str, str]] = {
    "accepted": DEC_STATUS_ACCEPTED,
    "rejected": DEC_STATUS_REJECTED,
    "blocked": DEC_STATUS_BLOCKED,
}
_BLUEPRINT_DEC_ID: Final = "DEC-0001"
_BLUEPRINT_TITLE: Final = "Foundational Blueprint: stack, language, build, and repo conventions"
_BLUEPRINT_MADR_REL: Final = "decisions/DEC-0001-foundational-blueprint.md"
_BLUEPRINT_PROBLEM: Final = (
    "Every spec, gate, and slice builds on one stack, build, and repo layout. Left "
    "unrecorded, each session picks its own."
)
_BLUEPRINT_DECISION: Final = (
    "`specs` Explore fills in the stack, language, build, and repo conventions before approval."
)
_BLUEPRINT_REJECTED: Final = "Choosing a stack per capability (disqualified: inconsistent toolchains and gates)."
_BLUEPRINT_COST: Final = (
    "Changing the stack later takes a superseding DEC and re-verification of finished work."
)
# Generated views, relative to the docs dir. specctl rebuilds them after each write that
# changes what they show, and `init` keeps them out of git.
_BACKLOG_REL: Final = "BACKLOG.md"
_INDEX_REL: Final = "specs/index.md"
_GITIGNORE_GENERATED: Final = (_BACKLOG_REL, _INDEX_REL)
# The only rigor tracks. A spec without `track: lean` gets the hardened rules, so a
# missing or misspelled value never relaxes traceability.
TRACK_LEAN: Final = "lean"
TRACK_HARDENED: Final = "hardened"
_TRACKS: Final = (TRACK_LEAN, TRACK_HARDENED)

_SKIP_SCAN_DIRS: Final = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".claude",
    ".agents",
    ".agent",
    "_agents",
    "_agent",
    ".codex",
    ".gemini",
    ".worktrees",
    "worktrees",
    ".venv",
    "venv",
    "node_modules",
    "target",
    "build",
    "dist",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".specctl",
    "spikes",
})

_CODE_SUFFIXES: Final = frozenset({
    ".py",
    ".rs",
    ".go",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".kt",
    ".kts",
    ".java",
    ".swift",
    ".cs",
    ".rb",
    ".sh",
    ".sql",
    ".qnt",
    ".tla",
    ".als",
    ".lean",
    ".dfy",
})


class SpecctlError(Exception):
    """Base error for deterministic CLI validation and usage failures (exit 2)."""

    def __init__(self, message: str, *, why: str = "", next_cmd: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.why = why
        self.next_cmd = next_cmd


class Severity(enum.StrEnum):
    """Severity level for verification findings."""

    BLOCKING = "BLOCKING"
    CHECK = "CHECK"


class NodeKind(enum.StrEnum):
    """Supported Work Breakdown DAG node kinds."""

    SPIKE = "spike"
    SPEC = "spec"
    FORMAL = "formal"
    BRAKE = "brake"
    CODE = "code"
    REVIEW = "review"


class NodeStatus(enum.StrEnum):
    """Supported Work Breakdown DAG node lifecycle states."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    SUSPECT = "suspect"


# Legal `transition` moves. `done` has no exits: only a `decide` cascade reopens it as
# `suspect`, so finished work is never re-acknowledged without re-verification.
ALLOWED_TRANSITIONS: Final[Mapping[NodeStatus, frozenset[NodeStatus]]] = {
    NodeStatus.PENDING: frozenset({NodeStatus.IN_PROGRESS, NodeStatus.BLOCKED, NodeStatus.SKIPPED}),
    NodeStatus.IN_PROGRESS: frozenset({NodeStatus.DONE, NodeStatus.BLOCKED, NodeStatus.PENDING}),
    NodeStatus.BLOCKED: frozenset({NodeStatus.PENDING, NodeStatus.IN_PROGRESS, NodeStatus.SKIPPED}),
    # Resuming suspect work goes through `ack`, after the user approves the re-aligned spec.
    NodeStatus.SUSPECT: frozenset({NodeStatus.BLOCKED, NodeStatus.SKIPPED}),
    NodeStatus.SKIPPED: frozenset({NodeStatus.PENDING}),
    NodeStatus.DONE: frozenset(),
}

# Statuses `ack` may give a suspect DAG node. Never `done`, or `ack` would bypass
# re-verification.
ACK_DAG_TARGETS: Final[frozenset[NodeStatus]] = ALLOWED_TRANSITIONS[NodeStatus.SUSPECT] | {
    NodeStatus.PENDING,
    NodeStatus.IN_PROGRESS,
}


class VerificationTier(enum.StrEnum):
    """Verification rigor tier for a capability or DAG slice."""

    STANDARD = "standard"
    PROPERTY = "property"
    FORMAL = "formal"


@dataclass(slots=True, frozen=True)
class RuleSpec:
    """Metadata describing a verification rule."""

    code: str
    severity: Severity
    summary: str


RULES: Final[tuple[RuleSpec, ...]] = (
    RuleSpec("SP001", Severity.BLOCKING, "Duplicate SPEC, DESIGN, DEC, REQ, INV, ASM, or DAG node ID"),
    RuleSpec("SP002", Severity.BLOCKING, "Broken cross-reference in spec, decision log, or DAG"),
    RuleSpec("SP003", Severity.BLOCKING, "Dependency cycle in SPEC graph or Work Breakdown DAG"),
    RuleSpec("SP004", Severity.BLOCKING, "Unresolved suspect status on SPEC or DAG node"),
    RuleSpec(
        "SP005",
        Severity.BLOCKING,
        "Approved/implemented REQ or INV uses should/may/could/would, or doc contains TBD/[Open:] "
        "or unedited template text",
    ),
    RuleSpec("SP006", Severity.BLOCKING, "Approved/implemented REQ or INV missing Enforcement or Verification clause"),
    RuleSpec("SP007", Severity.BLOCKING, "Governing code/test comment cites unknown or deleted ID"),
    RuleSpec("SP008", Severity.BLOCKING, "Implemented spec has REQ or INV missing test or declarative Verification coverage"),
    RuleSpec("SP009", Severity.BLOCKING, "Formal-tier code node marked done without a completed formal model node"),
    RuleSpec("SP010", Severity.CHECK, "Committed docs/specs/index.md or docs/BACKLOG.md is out of sync"),
    RuleSpec(
        "SP011",
        Severity.CHECK,
        "Tier-2 DEC missing MADR file, unknown DEC Status, or approved spec cites superseded/rejected DEC",
    ),
    RuleSpec("SP012", Severity.CHECK, "Approved REQ statement lacks unambiguous 'must' or 'must not' clause"),
    RuleSpec("SP013", Severity.BLOCKING, "Accepted decision has an invalid or expired revisit_by waiver date"),
    RuleSpec("SP014", Severity.CHECK, "Spec declares a track other than lean or hardened (gets hardened rules)"),
)


@dataclass(slots=True, frozen=True)
class Finding:
    """A single structural or traceability finding emitted by `verify`."""

    code: str
    severity: Severity
    path: str
    line: int
    message: str

    def to_dict(self) -> dict[str, str | int]:
        """Convert finding into a JSON-serializable dictionary."""
        return {
            "code": self.code,
            "severity": str(self.severity),
            "path": self.path,
            "line": self.line,
            "message": self.message,
        }


@dataclass(slots=True, frozen=True)
class NormativeItem:
    """Parsed REQ, INV, or ASM item inside a capability specification."""

    item_id: str
    kind: str  # REQ | INV | ASM
    title: str
    spec_id: str
    rel_path: str
    line: int
    body: str
    has_enforcement: bool
    has_verification: bool
    declarative_enforcement: bool = False
    declarative_verification: bool = False


@dataclass(slots=True, frozen=True)
class SpecDoc:
    """Parsed capability specification or companion design document."""

    doc_id: str
    kind: str  # SPEC | DESIGN
    capability: str
    title: str
    summary: str
    status: str
    tier: str
    rel_path: str
    track: str = ""  # declared `track:` value, lowercased; "" when the field is absent
    consumes: tuple[str, ...] = ()
    produces: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()
    composes_with: tuple[str, ...] = ()
    governed_by: tuple[str, ...] = ()
    governing: str = ""
    items: tuple[NormativeItem, ...] = ()
    # (1-based line number, raw line) for every body line outside fenced code blocks.
    prose_lines: tuple[tuple[int, str], ...] = ()

    @property
    def effective_track(self) -> str:
        """Return `lean` only for an explicit `track: lean`; anything else gets the hardened rules."""
        return TRACK_LEAN if self.track == TRACK_LEAN else TRACK_HARDENED


@dataclass(slots=True, frozen=True)
class DecisionRecord:
    """Parsed unified decision record (`DEC-NNNN`) from `docs/DECISIONS.md`."""

    dec_id: str
    title: str
    date: str
    status: str
    tier: int
    trigger: str
    impacts: tuple[str, ...]
    supersedes: tuple[str, ...]
    detail_path: str
    summary: str
    line: int
    status_line: int = 0  # 1-based line of the Status field in DECISIONS.md; 0 if absent
    revisit_by: str = ""  # optional ISO YYYY-MM-DD expiry for security/risk waivers


@dataclass(slots=True, frozen=True)
class Requeue:
    """Why accepted decisions reopened a node: what they changed, and what the node was then.

    The suspect cascade writes it, `ack` keeps it, and the node's next move to done or
    skipped clears it, so a handoff can say what changed instead of restating everything.
    """

    decisions: tuple[str, ...]
    items: tuple[str, ...]  # the node's governing IDs the change reaches; empty when only upstream work changed
    was: str  # the node's status when it first turned suspect
    at: str  # UTC minute of the latest change; a slice needs a commit after it

    def to_dict(self) -> dict[str, object]:
        return {"decisions": list(self.decisions), "items": list(self.items), "was": self.was, "at": self.at}

    @classmethod
    def of(cls, raw: object) -> "Requeue | None":
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise ValueError(f"requeue must be an object, got {raw!r}")
        return cls(
            _as_str_tuple(raw.get("decisions")),
            _as_str_tuple(raw.get("items")),
            str(raw.get("was", "")).strip(),
            str(raw.get("at", "")).strip(),
        )

    def merged(self, dec_id: str, items: Iterable[str], at: str) -> "Requeue":
        """Add a later decision's change, keeping what the node was when it first reopened."""
        return Requeue(
            tuple(dict.fromkeys([*self.decisions, dec_id])), tuple(dict.fromkeys([*self.items, *items])), self.was, at
        )


@dataclass(slots=True, frozen=True)
class DagNode:
    """A single typed node in `docs/dag.jsonl`."""

    node_id: str
    kind: NodeKind
    title: str
    status: NodeStatus
    tier: VerificationTier = VerificationTier.STANDARD
    governing: tuple[str, ...] = ()
    blocked_by: tuple[str, ...] = ()
    targets: tuple[str, ...] = ()
    verify_cmd: str = ""
    notes: tuple[str, ...] = ()
    updated: str = ""
    milestone: str = ""
    priority: int = 1  # 0 (P0 critical path) .. 3 (P3 low)
    claimed_by: str = ""  # agent label recorded by `claim`; cleared when the node leaves in_progress
    claimed_at: str = ""  # UTC minute (YYYY-MM-DDTHH:MMZ) the node entered in_progress
    disputed: tuple[str, ...] = ()  # IDs a blocked node disputes; cleared when it leaves blocked
    # Delivery record that `status` turns into first-pass yield; kept across status changes.
    started_at: str = ""  # UTC minute the node first entered in_progress
    finished_at: str = ""  # UTC minute the node last reached done
    gate_failures: int = 0  # failed gate runs: transition, slice-check --run-gates, and the stop cord
    escalations: int = 0  # times the user approved a slice-check escalation
    requeue: Requeue | None = None  # set while accepted decisions have reopened the node

    def to_dict(self) -> dict[str, object]:
        """Serialize DAG node to deterministic JSON dictionary."""
        out: dict[str, object] = {
            "id": self.node_id,
            "kind": str(self.kind),
            "title": self.title,
            "status": str(self.status),
            "tier": str(self.tier),
            "governing": list(self.governing),
            "blocked_by": list(self.blocked_by),
            "targets": list(self.targets),
            "verify_cmd": self.verify_cmd,
            "notes": list(self.notes),
            "updated": self.updated,
        }
        if self.milestone:
            out["milestone"] = self.milestone
        if self.priority != 1:
            out["priority"] = self.priority
        if self.claimed_by:
            out["claimed_by"] = self.claimed_by
        if self.claimed_at:
            out["claimed_at"] = self.claimed_at
        if self.disputed:
            out["disputed"] = list(self.disputed)
        for key, val in (
            ("started_at", self.started_at),
            ("finished_at", self.finished_at),
            ("gate_failures", self.gate_failures),
            ("escalations", self.escalations),
        ):
            if val:
                out[key] = val
        if self.requeue is not None:
            out["requeue"] = self.requeue.to_dict()
        return out


@dataclass(slots=True, frozen=True)
class GoverningSite:
    """A source or test file line carrying a `Governing:` traceability comment."""

    rel_path: str
    line: int
    ids: tuple[str, ...]
    is_test: bool

    def to_dict(self) -> dict[str, object]:
        """Serialize site to JSON dictionary."""
        return {
            "path": self.rel_path,
            "line": self.line,
            "ids": list(self.ids),
            "is_test": self.is_test,
        }


# ---------------------------------------------------------------------------
# Path Safety & Atomic File I/O Helpers
# ---------------------------------------------------------------------------


def today_utc() -> str:
    """Return the current UTC date formatted as YYYY-MM-DD."""
    return dt.datetime.now(dt.UTC).date().isoformat()


def now_utc_minute() -> str:
    """Return the current UTC time to the minute, formatted as YYYY-MM-DDTHH:MMZ."""
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ")


def resolve_contained_path(root: pathlib.Path, rel_or_sub: str | pathlib.Path) -> pathlib.Path:
    """Resolve `rel_or_sub` inside `root`, rejecting path traversal or symlink components."""
    base = root.resolve()
    raw_path = pathlib.Path(rel_or_sub)
    candidate = raw_path if raw_path.is_absolute() else (base / raw_path)

    # Reject symlinks anywhere along the un-resolved path inside `base`.
    probe = candidate
    checked_parts: list[pathlib.Path] = []
    while probe != probe.parent:
        checked_parts.append(probe)
        if probe == base:
            break
        probe = probe.parent
    for part in reversed(checked_parts):
        try:
            if part.is_symlink():
                raise SpecctlError(
                    f"refusing symlinked artifact '{rel_or_sub}'",
                    why="Managed specification files and directories must be regular paths inside --root.",
                )
        except OSError as exc:
            raise SpecctlError(f"cannot stat '{rel_or_sub}'", why=str(exc)) from exc

    resolved = candidate.resolve()
    if not resolved.is_relative_to(base):
        raise SpecctlError(
            f"path '{rel_or_sub}' escapes repository root '{base}'",
            why="All managed specification artifacts must stay inside the project root.",
            next_cmd="Pass a relative path inside --root.",
        )
    return resolved


def safe_read_text(root: pathlib.Path, path: pathlib.Path) -> str:
    """Read UTF-8 text after verifying root containment, regular file type, and byte cap."""
    resolved = resolve_contained_path(root, path)
    if not resolved.is_file():
        raise SpecctlError(
            f"artifact '{path}' is not a regular file",
            why="Expected a readable UTF-8 text file.",
        )
    try:
        with resolved.open("r", encoding="utf-8") as fh:
            data = fh.read(MAX_FILE_BYTES + 1)
    except UnicodeDecodeError as exc:
        raise SpecctlError(
            f"file '{path}' is not valid UTF-8",
            why=f"specctl reads every artifact as UTF-8 text ({exc.reason} at byte {exc.start}).",
        ) from exc
    if len(data) > MAX_FILE_BYTES:
        raise SpecctlError(
            f"file '{path}' exceeds {MAX_FILE_BYTES} chars",
            why="Bounded reads prevent accidental binary or generated-blob ingestion.",
        )
    return data


def _current_umask() -> int:
    """Return the process umask (os.umask is set-and-return, so restore it immediately)."""
    mask = os.umask(0o022)
    os.umask(mask)
    return mask


def atomic_write_text(root: pathlib.Path, path: pathlib.Path, content: str, *, dry_run: bool) -> None:
    """Atomically write UTF-8 text via temp file + fsync + replace inside `root`.

    The replacement keeps the existing file's permission bits; a new file gets
    `0o666 & ~umask`, like a plain `open(..., "w")`, instead of mkstemp's 0600.
    """
    resolved = resolve_contained_path(root, path)
    if dry_run:
        return
    resolved.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = stat.S_IMODE(resolved.stat().st_mode)
    except FileNotFoundError:
        mode = 0o666 & ~_current_umask()
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{resolved.name}.",
        suffix=".tmp",
        dir=str(resolved.parent),
    )
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            os.fchmod(fh.fileno(), mode)
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, resolved)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


@contextlib.contextmanager
def workspace_lock(root: pathlib.Path, *, dry_run: bool = False) -> Iterator[None]:
    """Acquire an advisory exclusive flock on the workspace root directory (zero lockfiles)."""
    if dry_run:
        yield
        return
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    dir_fd = os.open(str(root.resolve()), flags)
    try:
        fcntl.flock(dir_fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(dir_fd, fcntl.LOCK_UN)
        finally:
            os.close(dir_fd)


def validate_capability_slug(slug: str) -> str:
    """Validate capability directory slug (`[a-z0-9][a-z0-9-]{0,47}`)."""
    cleaned = slug.strip()
    if not _CAPABILITY_RE.match(cleaned):
        raise SpecctlError(
            f"invalid capability slug '{slug}'",
            why="Capability slugs must match ^[a-z0-9][a-z0-9-]{0,47}$ with no slashes or '..'.",
            next_cmd=f"{_SCRIPT_PATH} spec-new auth --title 'Session authentication'",
        )
    return cleaned


def slugify(title: str) -> str:
    """Convert a human title into a kebab-case filename slug."""
    lowered = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return lowered[:48] or "decision"


def fenced_line_mask(lines: Sequence[str], start: int = 0) -> list[bool]:
    """Flag each line that is a ```/~~~ fence delimiter or sits inside a fenced block.

    Lines before `start` (for example YAML frontmatter) are never flagged.
    """
    mask = [False] * len(lines)
    in_fence = False
    for idx in range(max(start, 0), len(lines)):
        if lines[idx].strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            mask[idx] = True
        elif in_fence:
            mask[idx] = True
    return mask


def _next_sequential_id(existing_ids: Iterable[str], prefix: str, *, width: int = 4) -> str:
    """Return `<prefix>-<max+1>` zero-padded to `width` digits (SPEC/DESIGN/DEC: 4, DAG: 3).

    Counts both bare (`T-004`) and suffixed (`T-004-quote-check`) IDs monotonically.
    """
    pat = re.compile(rf"^{re.escape(prefix)}-(\d+)(?:-[A-Za-z0-9_-]+)?$")
    max_num = 0
    for raw_id in existing_ids:
        m = pat.match(raw_id)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}-{max_num + 1:0{width}d}"


_SLUG_STOPWORDS: Final = frozenset({
    "implement", "add", "create", "build", "write", "wire", "setup", "set", "up",
    "update", "fix", "support", "handle", "enable", "ensure", "run",
    "the", "a", "an", "and", "or", "of", "for", "with", "into", "from", "to", "in", "on", "by", "as", "via",
})
_KIND_SLUG_STOPWORDS: Final[Mapping[str, frozenset[str]]] = {
    "review": frozenset({"closeout", "review", "traceability", "audit"}),
    "formal": frozenset({"model", "formal", "prove", "verify"}),
    "brake": frozenset({"verify", "guardrails", "guardrail", "brake"}),
    "spike": frozenset({"spike", "probe"}),
}


def _dag_slug(title: str, kind: NodeKind, *, max_len: int = 24) -> str:
    """Build a concise 2–3 word lowercase kebab slug from a DAG node title."""
    raw_tokens = re.findall(r"[a-z0-9]+", title.lower())
    if not raw_tokens:
        return ""
    skip = _SLUG_STOPWORDS | _KIND_SLUG_STOPWORDS.get(kind.value, frozenset())
    meaningful = [tok for tok in raw_tokens if tok not in skip]
    tokens = meaningful or raw_tokens
    parts: list[str] = []
    seen: set[str] = set()
    used_len = 0
    for tok in tokens:
        if tok in seen:
            continue
        seen.add(tok)
        sep = 1 if parts else 0
        if not parts:
            parts.append(tok[:max_len])
            used_len = len(parts[0])
        elif len(parts) < 3 and used_len + sep + len(tok) <= max_len:
            parts.append(tok)
            used_len += sep + len(tok)
        else:
            break
        if len(parts) >= 3:
            break
    return "-".join(parts).strip("-")


def _next_dag_id(existing_ids: Iterable[str], kind: NodeKind, title: str) -> str:
    """Return a concise readable DAG node ID: `<PREFIX>-<NNN>-<slug>` (<= 32 chars)."""
    base = _next_sequential_id(existing_ids, _KIND_PREFIX[kind], width=3)
    max_slug = 32 - len(base) - 1
    slug = _dag_slug(title, kind, max_len=min(24, max_slug)) if max_slug >= 2 else ""
    return f"{base}-{slug}" if slug else base


# ---------------------------------------------------------------------------
# Frontmatter & Markdown Artifact Parsers
# ---------------------------------------------------------------------------


def _parse_yaml_list_or_scalar(raw: str) -> tuple[str, ...]:
    """Parse minimal inline YAML scalar or `[a, b]` list values."""
    val = raw.strip()
    if not val or val in ("[]", "none", "~", "null"):
        return ()
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return ()
        parts = [p.strip().strip("'\"") for p in inner.split(",")]
        return tuple(p for p in parts if p)
    cleaned = val.strip("'\"")
    if cleaned.startswith("<") and cleaned.endswith(">"):
        return ()
    return tuple(p.strip() for p in cleaned.split(",") if p.strip())


def _strip_yaml_comment(raw_val: str) -> str:
    """Strip inline YAML `#` comment only when outside single or double quotes."""
    in_single = False
    in_double = False
    for i, ch in enumerate(raw_val):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if i == 0 or raw_val[i - 1].isspace():
                return raw_val[:i].strip()
    return raw_val.strip()


def parse_frontmatter(text: str) -> tuple[dict[str, str], int]:
    """Parse leading `---` YAML frontmatter block, returning `(fields, body_start_line)`."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, 1
    fields: dict[str, str] = {}
    for idx in range(1, len(lines)):
        line = lines[idx]
        if line.strip() == "---":
            return fields, idx + 2  # 1-based line number after closing ---
        if ":" in line and not line.lstrip().startswith("#"):
            key, _, val = line.partition(":")
            fields[key.strip()] = _strip_yaml_comment(val)
    return {}, 1


def parse_spec_file(root: pathlib.Path, path: pathlib.Path) -> SpecDoc | None:
    """Parse a `spec.md` or `design.md` file into a `SpecDoc`."""
    resolved = resolve_contained_path(root, path)
    rel_path = resolved.relative_to(root.resolve()).as_posix()
    return parse_spec_text(safe_read_text(root, resolved), rel_path)


def parse_spec_text(text: str, rel_path: str) -> SpecDoc | None:
    """Parse the text of a `spec.md` or `design.md` at `rel_path` into a `SpecDoc`."""
    fm, body_start_line = parse_frontmatter(text)
    doc_id = fm.get("id", "").strip()
    if not doc_id:
        return None
    kind = "DESIGN" if doc_id.startswith("DESIGN-") else "SPEC"
    capability = fm.get("capability", "").strip() or pathlib.PurePosixPath(rel_path).parent.name
    status = fm.get("status", "draft").strip()
    tier = fm.get("tier", "standard").strip()
    track = fm.get("track", "").strip().lower()

    lines = text.splitlines()
    title = doc_id
    summary_lines: list[str] = []
    seen_h1 = False
    for idx in range(body_start_line - 1, len(lines)):
        stripped = lines[idx].strip()
        if not seen_h1:
            if stripped.startswith("# "):
                raw_h1 = stripped[2:].strip()
                if ":" in raw_h1:
                    _, _, after = raw_h1.partition(":")
                    title = after.strip() or raw_h1
                else:
                    title = raw_h1
                seen_h1 = True
            continue
        if stripped.startswith("## "):
            break
        if stripped and not stripped.startswith("<"):
            summary_lines.append(stripped)

    summary = " ".join(summary_lines)[:240]
    items: list[NormativeItem] = []
    fenced = fenced_line_mask(lines, body_start_line - 1)

    if kind == "SPEC":
        idx = body_start_line - 1
        while idx < len(lines):
            if fenced[idx]:
                idx += 1
                continue
            stripped = lines[idx].strip()

            m_head = _ITEM_HEADING_RE.match(stripped)
            if m_head:
                start_line = idx + 1
                block_lines: list[str] = []
                idx += 1
                while idx < len(lines):
                    s_next = lines[idx].strip()
                    if not fenced[idx] and s_next.startswith(("### ", "## ")):
                        break
                    block_lines.append(lines[idx])
                    idx += 1
                items.append(
                    _build_normative_item(
                        item_id=m_head.group(1),
                        title=m_head.group(2),
                        body="\n".join(block_lines).strip(),
                        spec_id=doc_id,
                        rel_path=rel_path,
                        line=start_line,
                    )
                )
                continue

            m_bul = _ITEM_BULLET_RE.match(stripped)
            if m_bul:
                start_line = idx + 1
                cont_lines = [m_bul.group(3).strip()]
                idx += 1
                while idx < len(lines):
                    nxt = lines[idx]
                    if nxt.startswith("  ") and not _ITEM_BULLET_RE.match(nxt.strip()):
                        cont_lines.append(nxt.strip())
                        idx += 1
                    else:
                        break
                items.append(
                    _build_normative_item(
                        item_id=m_bul.group(2).strip(),
                        title=m_bul.group(1).strip(),
                        body=" ".join(cont_lines).strip(),
                        spec_id=doc_id,
                        rel_path=rel_path,
                        line=start_line,
                    )
                )
                continue

            idx += 1

    prose_lines = tuple(
        (idx + 1, lines[idx])
        for idx in range(max(body_start_line - 1, 0), len(lines))
        if not fenced[idx]
    )
    consumes = _parse_yaml_list_or_scalar(fm.get("consumes", ""))
    produces = _parse_yaml_list_or_scalar(fm.get("produces", ""))
    depends_on = _parse_yaml_list_or_scalar(fm.get("depends-on", ""))
    composes_with = _parse_yaml_list_or_scalar(fm.get("composes-with", ""))
    governed_by = _parse_yaml_list_or_scalar(fm.get("governed-by", ""))
    governing = fm.get("governing", "").strip()
    return SpecDoc(
        doc_id=doc_id,
        kind=kind,
        capability=capability,
        title=title,
        summary=summary,
        status=status,
        tier=tier,
        rel_path=rel_path,
        track=track,
        consumes=consumes,
        produces=produces,
        depends_on=depends_on,
        composes_with=composes_with,
        governed_by=governed_by,
        governing=governing,
        items=tuple(items),
        prose_lines=prose_lines,
    )


def _build_normative_item(
    *,
    item_id: str,
    title: str,
    body: str,
    spec_id: str,
    rel_path: str,
    line: int,
) -> NormativeItem:
    """Build a REQ/INV/ASM item with one Enforcement/Verification rule for every item form."""
    enf_match = _ENFORCEMENT_CLAUSE_RE.search(body)
    ver_match = _VERIFICATION_CLAUSE_RE.search(body)
    enf_segment = _extract_clause_segment(body, "enforcement")
    ver_segment = _extract_clause_segment(body, "verification")
    return NormativeItem(
        item_id=item_id,
        kind=item_id.split("-", 1)[0],
        title=title,
        spec_id=spec_id,
        rel_path=rel_path,
        line=line,
        body=body,
        has_enforcement=bool(enf_match),
        has_verification=bool(ver_match),
        declarative_enforcement=bool(enf_segment and _DECLARATIVE_ENFORCEMENT_RE.search(enf_segment)),
        declarative_verification=bool(ver_segment and _DECLARATIVE_VERIFICATION_RE.search(ver_segment)),
    )


def _extract_clause_segment(body: str, label: str) -> str:
    """Return the Enforcement or Verification text segment from a heading or bullet item body."""
    prefix_re = re.compile(rf"^\s*-\s+\*\*{label}:\*\*\s*(.+)$", re.IGNORECASE)
    lines = body.splitlines()
    for idx, ln in enumerate(lines):
        m = prefix_re.match(ln)
        if m:
            parts = [m.group(1).strip()]
            for cont in lines[idx + 1 :]:
                stripped = cont.strip()
                if not stripped or re.match(r"^\s*(?:[-*+]\s|\d+\.\s|#)", cont):
                    break
                parts.append(stripped)
            return " ".join(parts)
    if label == "enforcement":
        m_inline = re.search(
            r"(?:\bEnforcement:|\bEnforced\s+(?:by|at|in|via)\b)\s*(.+?)(?:(?:\band\s+)?\bVerified\b|\bVerification:|$)",
            body,
            re.IGNORECASE | re.DOTALL,
        )
    else:
        m_inline = re.search(
            r"(?:\bVerification:|\bVerified\s+(?:by|at|in|via)\b)\s*(.+)$",
            body,
            re.IGNORECASE | re.DOTALL,
        )
    return m_inline.group(1).strip() if m_inline else ""


def load_all_specs(root: pathlib.Path, docs_dir: pathlib.Path) -> list[SpecDoc]:
    """Load all `spec.md` and `design.md` documents under `docs/specs/`."""
    specs_root = docs_dir / "specs"
    if specs_root.is_symlink():
        resolve_contained_path(root, specs_root)
    if not specs_root.is_dir():
        return []
    docs: list[SpecDoc] = []
    for dirpath, dirnames, filenames in os.walk(specs_root):
        cur_dir = pathlib.Path(dirpath)
        for d in dirnames:
            if (cur_dir / d).is_symlink():
                resolve_contained_path(root, cur_dir / d)
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_SCAN_DIRS)
        for fname in sorted(filenames):
            if fname in ("spec.md", "design.md"):
                parsed = parse_spec_file(root, cur_dir / fname)
                if parsed is not None:
                    docs.append(parsed)
    docs.sort(key=lambda d: (0 if d.kind == "SPEC" else 1, d.doc_id))
    return docs


def _is_pipe_field_line(stripped: str) -> bool:
    """Return True for the compact `Date: ... | Status: ... | Tier: ...` DEC field line."""
    return "|" in stripped and not stripped.startswith("-") and ":" in stripped


# Rejected and superseded entries that `archive-decisions` moved out of DECISIONS.md. It
# sits beside the log, so each entry's relative `Detail:` link still resolves.
_DEC_ARCHIVE_REL: Final = "DECISIONS-ARCHIVE.md"


def _archived_decisions(root: pathlib.Path, docs_dir: pathlib.Path) -> list[DecisionRecord]:
    arch_file = docs_dir / _DEC_ARCHIVE_REL
    return parse_decisions_text(safe_read_text(root, arch_file)) if arch_file.is_file() else []


def parse_decisions_log(root: pathlib.Path, docs_dir: pathlib.Path) -> list[DecisionRecord]:
    """Parse `DEC-NNNN` entries from `docs/DECISIONS.md`, then the archived ones.

    Archived IDs stay known, so references to them resolve and no new DEC reuses one.
    """
    dec_file = docs_dir / "DECISIONS.md"
    live = parse_decisions_text(safe_read_text(root, dec_file)) if dec_file.is_file() else []
    return [*live, *_archived_decisions(root, docs_dir)]


def _split_decision_blocks(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Split decision-log text into its preamble and one `(DEC-ID, block)` per entry."""
    lines = text.splitlines(keepends=True)
    fenced = fenced_line_mask([ln.rstrip("\n") for ln in lines])
    starts = [
        (idx, m.group(1))
        for idx, ln in enumerate(lines)
        if not fenced[idx] and (m := _DEC_HEADING_RE.match(ln.strip()))
    ]
    if not starts:
        return text, []
    ends = [idx for idx, _ in starts[1:]] + [len(lines)]
    blocks = [(dec_id, "".join(lines[idx:end])) for (idx, dec_id), end in zip(starts, ends, strict=True)]
    return "".join(lines[: starts[0][0]]), blocks


def parse_decisions_text(text: str) -> list[DecisionRecord]:
    """Parse `DEC-NNNN` entries from decision-log text, ignoring fenced code blocks."""
    lines = text.splitlines()
    fenced = fenced_line_mask(lines)
    records: list[DecisionRecord] = []
    idx = 0
    while idx < len(lines):
        m_head = None if fenced[idx] else _DEC_HEADING_RE.match(lines[idx].strip())
        if not m_head:
            idx += 1
            continue
        dec_id = m_head.group(1)
        title = m_head.group(2)
        head_line = idx + 1
        idx += 1
        fields: dict[str, str] = {}
        status_line = 0
        raw_block: list[str] = []
        while idx < len(lines):
            s_line = lines[idx].strip()
            if not fenced[idx] and _DEC_HEADING_RE.match(s_line):
                break
            raw_block.append(lines[idx])
            if fenced[idx]:
                idx += 1
                continue
            if _is_pipe_field_line(s_line):
                for seg in s_line.split("|"):
                    if ":" in seg:
                        k_seg, _, v_seg = seg.partition(":")
                        fields[k_seg.strip().lower()] = v_seg.strip()
                        if k_seg.strip().lower() == "status":
                            status_line = idx + 1
            else:
                m_field = _DEC_FIELD_RE.match(s_line)
                if m_field:
                    f_key = (m_field.group(1) or m_field.group(2) or "").strip().lower()
                    fields[f_key] = m_field.group(3).strip()
                    if f_key == "status":
                        status_line = idx + 1
            idx += 1
        tier_raw = fields.get("tier", "1").strip()
        tier = 2 if tier_raw.startswith("2") else 1
        impacts = _parse_yaml_list_or_scalar(fields.get("impacts", ""))
        supersedes = _parse_yaml_list_or_scalar(fields.get("supersedes", ""))
        detail_raw = fields.get("detail", "").strip()
        detail_match = re.search(r"\(([^)]+\.md)\)", detail_raw)
        detail_path = detail_match.group(1) if detail_match else detail_raw
        if detail_path in ("none", "-"):
            detail_path = ""
        revisit_by = (
            fields.get("revisit-by", "")
            or fields.get("revisit_by", "")
            or fields.get("revisit by", "")
        ).strip()
        if not revisit_by:
            m_rev = _REVISIT_BY_RE.search("\n".join(raw_block))
            if m_rev:
                revisit_by = m_rev.group(1)
        if revisit_by.lower() in ("none", "-"):
            revisit_by = ""
        records.append(
            DecisionRecord(
                dec_id=dec_id,
                title=title,
                date=fields.get("date", ""),
                status=fields.get("status", "accepted"),
                tier=tier,
                trigger=fields.get("trigger", "architecture"),
                impacts=impacts,
                supersedes=supersedes,
                detail_path=detail_path,
                summary=fields.get("decision", ""),
                line=head_line,
                status_line=status_line,
                revisit_by=revisit_by,
            )
        )
    return records


def _replace_status_value(raw_line: str, new_status: str) -> str:
    """Swap the Status value in one DEC field line, mirroring `parse_decisions_text`."""
    if _is_pipe_field_line(raw_line.strip()):
        segs = raw_line.split("|")
        for i in range(len(segs) - 1, -1, -1):  # parser keeps the last Status segment
            key, sep, val = segs[i].partition(":")
            if sep and key.strip().lower() == "status":
                lead = val[: len(val) - len(val.lstrip())] or " "
                trail = val[len(val.rstrip()):] if val.strip() else " "
                segs[i] = f"{key}:{lead}{new_status}{trail}"
                return "|".join(segs)
        return raw_line
    return _DEC_STATUS_FIELD_RE.sub(lambda m: f"{m.group(1)}{new_status}{m.group(3)}", raw_line, count=1)


def rewrite_decision_statuses(text: str, updates: Mapping[str, str]) -> tuple[str, list[str]]:
    """Rewrite the Status field of each DEC in `updates`; return `(new_text, rewritten_ids)`.

    Uses the same parser as every other reader, so fenced examples are never touched.
    """
    records = parse_decisions_text(text)
    lines = text.splitlines(keepends=True)
    rewritten: list[str] = []
    for rec in records:
        new_status = updates.get(rec.dec_id)
        if new_status is None:
            continue
        if rec.status_line <= 0:
            raise SpecctlError(
                f"{rec.dec_id} has no Status field to rewrite",
                why="Each DEC entry needs 'Status:' in its 'Date: ... | Status: ... |' line.",
                next_cmd=f"Add 'Status: {rec.status}' to {rec.dec_id} in DECISIONS.md, then retry.",
            )
        raw = lines[rec.status_line - 1]
        body = raw.rstrip("\r\n")
        lines[rec.status_line - 1] = _replace_status_value(body, new_status) + raw[len(body):]
        if rec.dec_id not in rewritten:
            rewritten.append(rec.dec_id)
    missing = sorted(set(updates) - set(rewritten))
    if missing:
        raise SpecctlError(
            f"unknown decision(s) {', '.join(missing)} in DECISIONS.md",
            why="Supersession and resolution can only rewrite existing DEC entries.",
        )
    return "".join(lines), rewritten


def _replace_frontmatter_status(text: str, new_status: str) -> str | None:
    """Return `text` with its frontmatter `status:` value replaced, or None if absent."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return None
        if re.match(r"^status\s*:", lines[idx]):
            body = lines[idx].rstrip("\r\n")
            lines[idx] = f"status: {new_status}{lines[idx][len(body):]}"
            return "".join(lines)
    return None


def sync_madr_status(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    rec: DecisionRecord,
    new_status: str,
    *,
    dry_run: bool,
) -> bool:
    """Mirror a DEC status rewrite into its Tier-2 MADR frontmatter, if the file exists."""
    if not rec.detail_path:
        return False
    try:
        madr_path = resolve_contained_path(docs_dir, rec.detail_path)
    except SpecctlError:
        return False  # verify reports invalid detail paths (SP002)
    if not madr_path.is_file():
        return False
    updated = _replace_frontmatter_status(safe_read_text(root, madr_path), new_status)
    if updated is None:
        return False
    atomic_write_text(root, madr_path, updated, dry_run=dry_run)
    return True


def load_dag_nodes(root: pathlib.Path, docs_dir: pathlib.Path) -> list[DagNode]:
    """Load `docs/dag.jsonl` into validated `DagNode` objects."""
    dag_path = docs_dir / "dag.jsonl"
    if not dag_path.is_file():
        return []
    text = safe_read_text(root, dag_path)
    nodes: list[DagNode] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise SpecctlError(
                f"malformed JSON in {dag_path.name}:{line_no}",
                why=str(exc),
            ) from exc
        if not isinstance(obj, dict):
            raise SpecctlError(f"expected JSON object in {dag_path.name}:{line_no}")
        try:
            raw_prio = obj.get("priority", 1)
            if isinstance(raw_prio, bool) or not isinstance(raw_prio, int) or not (0 <= raw_prio <= 3):
                raise ValueError(f"priority must be integer 0..3, got {raw_prio!r}")
            raw_kind = str(obj["kind"])
            node = DagNode(
                node_id=str(obj["id"]),
                # specctl <= 1.4 had a `realign` kind; a suspect node now re-runs its own
                # gates after `ack`, so an old realign node is ordinary code work.
                kind=NodeKind.CODE if raw_kind == "realign" else NodeKind(raw_kind),
                title=str(obj["title"]),
                status=NodeStatus(str(obj.get("status", "pending"))),
                tier=VerificationTier(str(obj.get("tier", "standard"))),
                governing=_as_str_tuple(obj.get("governing")),
                blocked_by=_as_str_tuple(obj.get("blocked_by")),
                targets=_as_str_tuple(obj.get("targets")),
                verify_cmd=str(obj.get("verify_cmd", "")),
                notes=_as_str_tuple(obj.get("notes")),
                updated=str(obj.get("updated", "")),
                milestone=str(obj.get("milestone", "")).strip(),
                priority=raw_prio,
                claimed_by=str(obj.get("claimed_by", "")).strip(),
                claimed_at=str(obj.get("claimed_at", "")).strip(),
                disputed=_as_str_tuple(obj.get("disputed")),
                started_at=str(obj.get("started_at", "")).strip(),
                finished_at=str(obj.get("finished_at", "")).strip(),
                gate_failures=_count_field(obj, "gate_failures"),
                escalations=_count_field(obj, "escalations"),
                requeue=Requeue.of(obj.get("requeue")),
            )
        except (KeyError, ValueError) as exc:
            raise SpecctlError(
                f"invalid DAG node schema at {dag_path.name}:{line_no}",
                why=str(exc),
            ) from exc
        nodes.append(node)
    return nodes


def _as_str_tuple(raw: object) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, list):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    if isinstance(raw, str) and raw.strip():
        return (raw.strip(),)
    return ()


def _count_field(obj: Mapping[str, object], key: str) -> int:
    """Return a DAG node's non-negative counter, or raise ValueError for any other value."""
    raw = obj.get(key, 0)
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise ValueError(f"{key} must be a non-negative integer, got {raw!r}")
    return raw


def save_dag_nodes(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    nodes: Sequence[DagNode],
    *,
    dry_run: bool,
) -> None:
    """Write `docs/dag.jsonl` deterministically (one JSON object per line)."""
    lines = [json.dumps(n.to_dict(), sort_keys=False) for n in nodes]
    payload = ("\n".join(lines) + "\n") if lines else ""
    atomic_write_text(root, docs_dir / "dag.jsonl", payload, dry_run=dry_run)


# ---------------------------------------------------------------------------
# Markdown Index / Backlog Renderers
# ---------------------------------------------------------------------------


def render_specs_index(specs: Sequence[SpecDoc], docs_dir_rel: str) -> str:
    """Render `docs/specs/index.md` as a scannable capability catalog."""
    only_specs = [s for s in specs if s.kind == "SPEC"]
    designs_by_spec = {d.governing: d for d in specs if d.kind == "DESIGN" and d.governing}
    lines = [
        "# Capability specifications",
        "",
        "This index lists every canonical capability specification, its review status, "
        "and its bounded scope. Generated by `specctl.py`. Run `specctl.py render` after changes.",
        "",
        "Table 1 maps each capability ID to its specification path, status, and scope.",
        "",
        "| ID | Capability | Status | Tier | Scope |",
        "| --- | --- | --- | --- | --- |",
    ]
    if not only_specs:
        lines.append("| - | none | - | - | No capability specifications registered yet. |")
    else:
        for s in only_specs:
            rel_from_specs = pathlib.PurePosixPath(s.rel_path)
            prefix = pathlib.PurePosixPath(docs_dir_rel) / "specs"
            try:
                link_target = rel_from_specs.relative_to(prefix).as_posix()
            except ValueError:
                link_target = s.rel_path
            design_doc = designs_by_spec.get(s.doc_id)
            cap_cell = f"[{s.capability}]({link_target})"
            if design_doc is not None:
                try:
                    d_link = pathlib.PurePosixPath(design_doc.rel_path).relative_to(prefix).as_posix()
                except ValueError:
                    d_link = design_doc.rel_path
                cap_cell += f" ([design]({d_link}))"
            short_scope = _truncate_words(s.title, 12)
            lines.append(f"| {s.doc_id} | {cap_cell} | `{s.status}` | `{s.tier}` | {short_scope} |")
    lines.extend([
        "",
        f"*Table 1: {len(only_specs)} capability specification(s) tracked in present-tense state.*",
        "",
    ])
    return "\n".join(lines)


def render_backlog_markdown(nodes: Sequence[DagNode]) -> str:
    """Render `docs/BACKLOG.md` from `docs/dag.jsonl` (<= 5 columns per R10)."""
    done_count = sum(1 for n in nodes if n.status == NodeStatus.DONE)
    suspect_count = sum(1 for n in nodes if n.status == NodeStatus.SUSPECT)
    lines = [
        "# Work breakdown backlog",
        "",
        f"This view summarizes the git-backed Work Breakdown DAG (`dag.jsonl`): "
        f"{len(nodes)} total node(s), {done_count} done, and {suspect_count} suspect. "
        "Update nodes through `specctl.py` rather than manual edits.",
        "",
        "Table 1 lists every DAG node in execution order with its blockers and scope.",
        "",
        "| Node | Kind | Status | Blocked by | Scope |",
        "| --- | --- | --- | --- | --- |",
    ]
    if not nodes:
        lines.append("| - | - | - | none | No tasks scheduled yet. |")
    else:
        for n in nodes:
            blk = ", ".join(n.blocked_by) if n.blocked_by else "none"
            kind_cell = f"`{n.kind}`" if n.tier == VerificationTier.STANDARD else f"`{n.kind}` ({n.tier})"
            short_title = _truncate_words(n.title, 9)
            lines.append(
                f"| {n.node_id} | {kind_cell} | `{n.status}` | {blk} | {short_title} |"
            )
    lines.extend([
        "",
        f"*Table 1: {done_count} of {len(nodes)} scheduled node(s) completed.*",
        "",
    ])
    if 3 <= len(nodes) <= 9 and any(n.blocked_by for n in nodes):
        lines.extend([
            "## Dependency graph",
            "",
            "Figure 1 shows blocking dependencies from prerequisite nodes to downstream slices.",
            "",
            "```mermaid",
            "flowchart TD",
        ])
        for n in nodes:
            safe_label = re.sub(r'["\[\]()]', "", _truncate_words(n.title, 4))
            lines.append(f'  {n.node_id.replace("-", "_")}["{safe_label}"]')
        edge_count = 0
        for n in nodes:
            for dep in n.blocked_by:
                if edge_count < 12:
                    lines.append(f'  {dep.replace("-", "_")} -->|"unblocks"| {n.node_id.replace("-", "_")}')
                    edge_count += 1
        lines.extend([
            "```",
            "",
            "*Figure 1: Ready frontier advances only when upstream nodes reach done.*",
            "",
        ])
    return "\n".join(lines)


def _truncate_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + "..."


# ---------------------------------------------------------------------------
# Artifact Templates (`init` & `spec-new`)
# ---------------------------------------------------------------------------


def _glossary_template(project: str) -> str:
    return (
        f"# {project} glossary\n\n"
        f"Canonical domain vocabulary for {project}. Define domain meaning in 1 to 2 "
        "sentences with zero implementation details.\n\n"
        "## Domain terms\n\n"
        "Each entry defines one domain concept and lists synonyms to avoid:\n\n"
        "- **Capability:** A cohesive domain boundary owning a distinct set of invariants. "
        'Avoid: "feature ticket", "story".\n'
    )


def _decisions_template(project: str, date_str: str, *, with_madr: bool) -> str:
    """Return the decision log seeded with DEC-0001: Tier 2 with a MADR, or a Tier-1 stack note."""
    tier = 2 if with_madr else 1
    detail = f"- Detail: [{_BLUEPRINT_DEC_ID} MADR]({_BLUEPRINT_MADR_REL})\n" if with_madr else ""
    return (
        f"# {project} decision log\n\n"
        "Append-only chronological record of architectural trade-offs, requirement changes, "
        "and resolved contradictions. Living specifications under `specs/` hold only current "
        "present-tense truth, while historical change rationale lives here.\n\n"
        f"## {_BLUEPRINT_DEC_ID}: {_BLUEPRINT_TITLE}\n\n"
        f"Date: {date_str} | Status: {DEC_STATUS_PROPOSED} | Tier: {tier} | Trigger: architecture | "
        "Impacts: [SPEC-0000] | Supersedes: none\n\n"
        f"{detail}"
        f"- Problem: {_BLUEPRINT_PROBLEM}\n"
        f"- Decision: {_BLUEPRINT_DECISION}\n"
        f"- Rejected: {_BLUEPRINT_REJECTED}\n"
        f"- Accepted cost: {_BLUEPRINT_COST}\n"
    )


def _blueprint_madr_template(date_str: str) -> str:
    return _tier2_madr_template(
        dec_id=_BLUEPRINT_DEC_ID,
        title=_BLUEPRINT_TITLE,
        status=DEC_STATUS_PROPOSED,
        date_str=date_str,
        trigger="architecture",
        problem=_BLUEPRINT_PROBLEM,
        decision=_BLUEPRINT_DECISION,
        rejected=_BLUEPRINT_REJECTED,
        cost=_BLUEPRINT_COST,
        impacts=("SPEC-0000",),
        supersedes=(),
    )


def _product_spec_template(project: str, track: str) -> str:
    # Only the hardened rules (SP006) need the clauses; on lean a citing test is the default.
    contract = (
        " Enforced by the `m0` acceptance signal in Table 1, and verified by the end-to-end smoke test."
        if track.strip().lower() != TRACK_LEAN
        else ""
    )
    return (
        "---\n"
        "id: SPEC-0000\n"
        "capability: 00-product\n"
        "status: draft\n"
        "tier: standard\n"
        f"track: {track}\n"
        "consumes: [user-requests]\n"
        "produces: [verified-increments]\n"
        "depends-on: []\n"
        "composes-with: []\n"
        "governed-by: [DEC-0001]\n"
        "---\n\n"
        f"# SPEC-0000: {project} product spine\n\n"
        f"{project} delivers verified user journeys governed by capability-scoped living "
        "specifications. This root spine defines critical user journeys, Milestone 0 walking-skeleton "
        "scope, and deferred work.\n\n"
        "## Problem and goals\n\n"
        "Unstructured development lets edge cases and cross-module invariants fail in "
        "production (assumed).\n\n"
        "- **Goal:** Ship the Milestone 0 walking skeleton first, then deepen capabilities.\n\n"
        "## Critical user journeys and milestones\n\n"
        "Table 1 anchors delivery order to observable user journeys rather than horizontal layers.\n\n"
        "| Milestone | Critical user journey | Acceptance signal | Track |\n"
        "| --- | --- | --- | --- |\n"
        "| `m0` | Primary end-to-end walking skeleton | End-to-end seam test passes on clean build. | `lean` |\n"
        "| `m1` | Hardened production capabilities | Full gate suite and domain checks exit 0. | `hardened` |\n\n"
        "*Table 1: Complete `m0` end to end before deepening secondary capabilities.*\n\n"
        "The `m0` journey carries the product's one spine requirement:\n\n"
        "- **Primary journey outcome (REQ-prod-0001):** When the user completes the `m0` journey, "
        f"the product must deliver its observable result end to end.{contract}\n\n"
        "Table 2 records explicitly deferred scope alongside the Day-0 seam kept open for reversal.\n\n"
        "| Deferred item | Target milestone | Day-0 reversible seam |\n"
        "| --- | --- | --- |\n"
        "| Secondary locales and store pack | `m1` | Tier-0 UTF-8 and UTC spine from Day 1. |\n\n"
        "*Table 2: Defer polish deliberately without closing one-way architectural doors.*\n"
    )


def _capability_spec_template(
    *,
    spec_id: str,
    capability: str,
    title: str,
    tier: str,
    track: str,
    consumes: Sequence[str],
    produces: Sequence[str],
    depends_on: Sequence[str],
    governed_by: Sequence[str],
) -> str:
    short_cap = capability  # full slug: truncation made distinct capabilities share IDs
    dep_str = f"[{', '.join(depends_on)}]" if depends_on else "[]"
    gov_str = f"[{', '.join(governed_by)}]" if governed_by else "[DEC-0001]"
    con_str = f"[{', '.join(consumes)}]" if consumes else "[]"
    prd_str = f"[{', '.join(produces)}]" if produces else "[]"
    req_statement = (
        f"When a caller invokes `{capability}`, the `{capability}` module must enforce its "
        "contract within bounded latency and reject malformed inputs."
    )
    if track.strip().lower() == TRACK_LEAN:
        # Lean items are plain one-line bullets: a seam test citing the ID is the default contract,
        # so no Enforcement or Verification clause, and no failure table to fill in.
        body = (
            "## Requirements\n\n"
            f"- Primary capability behavior (REQ-{short_cap}-0001): {req_statement}\n\n"
            "## Invariants and assumptions\n\n"
            f"- State consistency (INV-{short_cap}-0001): Failed operations leave committed "
            f"`{capability}` state unchanged.\n"
            f"- Boundary input bound (ASM-{short_cap}-0001): Caller payloads fit within configured "
            "memory limits (assumed). If exceeded, entry validation rejects the request before allocation.\n\n"
        )
    else:
        body = (
            "## Requirements\n\n"
            f"### REQ-{short_cap}-0001: Primary capability behavior\n\n"
            f"{req_statement}\n\n"
            f"- **Enforcement:** Public seam validation in `{capability}`.\n"
            f"- **Verification:** Seam test citing `REQ-{short_cap}-0001`.\n\n"
            "## Invariants and assumptions\n\n"
            f"- **State consistency (INV-{short_cap}-0001):** Failed operations leave committed "
            f"`{capability}` state unchanged. Enforced by atomic transition guards, and verified "
            "by fault-injection seam tests.\n"
            f"- **Boundary input bound (ASM-{short_cap}-0001):** Caller payloads fit within configured "
            "memory limits (assumed). If exceeded, entry validation rejects the request before allocation.\n\n"
            "## Lifecycle and failure coverage\n\n"
            "Table 1 states required behavior across fault and deployment transitions.\n\n"
            "| Case | Trigger | Required result |\n"
            "| --- | --- | --- |\n"
            "| Restart | Process stops mid-operation | Uncommitted state rolls back cleanly. |\n"
            "| Invalid input | Payload violates schema or bounds | Entry gate returns typed validation error. |\n\n"
            "*Table 1: List only the transitions a slice could plausibly get wrong.*\n\n"
        )
    return (
        "---\n"
        f"id: {spec_id}\n"
        f"capability: {capability}\n"
        "status: draft\n"
        f"tier: {tier}\n"
        f"track: {track}\n"
        f"consumes: {con_str}\n"
        f"produces: {prd_str}\n"
        f"depends-on: {dep_str}\n"
        "composes-with: []\n"
        f"governed-by: {gov_str}\n"
        "---\n\n"
        f"# {spec_id}: {title}\n\n"
        f"The `{capability}` capability owns {title.lower()} in present-tense normative state. "
        "Replace draft placeholders and pass `specs` Grill Mode before promoting status to `approved`.\n\n"
        "## Problem and goals\n\n"
        "State the observable failure, latency, or correctness constraint governing this "
        "capability with explicit claim status (measured, estimated, or assumed).\n\n"
        "- **Goal:** Define measurable capability target with units.\n"
        "- **Non-goal:** State adjacent responsibilities owned by other capabilities.\n\n"
        f"{body}"
        "## Open questions\n\n"
        "Track unresolved blocking forks here during drafting and remove this section once `specs` Grill Mode clears them:\n\n"
        "- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n"
    )


def _capability_design_template(*, design_id: str, spec_id: str, capability: str, title: str) -> str:
    return (
        "---\n"
        f"id: {design_id}\n"
        f"governing: {spec_id}\n"
        f"capability: {capability}\n"
        "status: draft\n"
        f"depends-on: [{spec_id}]\n"
        "composes-with: []\n"
        "---\n\n"
        f"# {design_id}: {title} design\n\n"
        f"Structural boundaries, public seam interfaces, and error transitions satisfying {spec_id}.\n\n"
        "## Interfaces and data layout\n\n"
        f"Proposed public contract for `{capability}` ({spec_id}):\n\n"
        "```text\n"
        "# Define public module signatures, preconditions, and error returns here.\n"
        "```\n\n"
        "## State transitions and error paths\n\n"
        "Table 1 maps each failure condition to component action and post-failure state.\n\n"
        "| Condition | Component action | State after failure |\n"
        "| --- | --- | --- |\n"
        "| Malformed input | Reject at boundary | Zero state mutation. |\n\n"
        "*Table 1: Error paths preserve capability invariants.*\n"
    )


def _default_gates_json() -> str:
    payload = {
        "schema_version": 1,
        "enforce_on_done": False,
        "verify_specs": False,
        "slice_gate_profile": "auto",
        "slice_line_budget": _SLICE_LINE_BUDGET_DEFAULT,
        "test_line_weight": _TEST_LINE_WEIGHT_DEFAULT,
        "timeout_seconds": 120,
        "coverage_min_percent": 85,
        "worktree_setup": [],
        "commands": {
            "fast": [],
            "lint": [],
            "typecheck": [],
            "test": [],
            "coverage": [],
            "proof_gate": [],
        },
    }
    return json.dumps(payload, indent=2) + "\n"


def _tier2_madr_template(
    *,
    dec_id: str,
    title: str,
    status: str,
    date_str: str,
    trigger: str,
    problem: str,
    decision: str,
    rejected: str,
    cost: str,
    impacts: Sequence[str],
    supersedes: Sequence[str],
    revisit_by: str = "",
) -> str:
    imp_str = ", ".join(impacts) if impacts else "none"
    sup_str = ", ".join(supersedes) if supersedes else "none"
    needs_quotes = ": " in title or " #" in title or title[:1] in "'\"[]{}&*!|>%@`#,?:-"
    title_yaml = json.dumps(title, ensure_ascii=False) if needs_quotes else title
    revisit_fm = f"revisit_by: {revisit_by}\n" if revisit_by else ""
    return (
        "---\n"
        f"id: {dec_id}\n"
        f"title: {title_yaml}\n"
        f"status: {status}\n"
        f"date: {date_str}\n"
        f"trigger: {trigger}\n"
        f"impacts: [{imp_str}]\n"
        f"supersedes: [{sup_str}]\n"
        f"{revisit_fm}"
        "---\n\n"
        f"# {dec_id}: {title}\n\n"
        f"{problem} This record selects the following approach: {decision} Primary accepted cost: "
        f"{cost or 'bounded migration and re-alignment effort.'}\n\n"
        "## Context and drivers\n\n"
        f"{problem} Changing course later carries migration and cross-capability coordination cost "
        "(assumed). Two drivers govern this selection:\n\n"
        "- **Primary constraint:** Satisfy capability invariants without cross-spec contradiction.\n"
        "- **Reversal cost:** Three-gate architectural choice requiring durable rationale.\n\n"
        "## Options and confirmation\n\n"
        "Table 1 compares the evaluated options against the primary constraint.\n\n"
        "| Option | Primary constraint | Main cost | Trade-off |\n"
        "| --- | --- | --- | --- |\n"
        f"| Chosen option | Satisfies invariant ({_truncate_words(decision, 6)}) | {_truncate_words(cost or 'Bounded', 6)} | Requires re-aligning impacted specs. |\n"
        f"| Rejected option | Fails constraint ({_truncate_words(rejected, 6)}) | Low initial effort | Violates capability invariant. |\n\n"
        "*Table 1: Chosen option satisfies system invariants while disqualifying rejected alternatives.*\n\n"
        "Compliance with this decision holds when these checks pass:\n\n"
        f"- **Enforcement:** Updated contracts in {imp_str} verified by `specctl.py verify`.\n"
        "- **Verification:** Passing capability seam tests and `0` suspect nodes.\n"
    )


# ---------------------------------------------------------------------------
# Source Traceability & Reverse Dependency Blast-Radius Engine
# ---------------------------------------------------------------------------


def _is_test_path(rel_posix: str) -> bool:
    parts = pathlib.PurePosixPath(rel_posix).parts
    if any(p in ("tests", "test", "__tests__", "testdata") for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return (
        name.startswith("test_")
        or "_test." in name
        or ".test." in name
        or ".spec." in name
    )


def _is_generated_path(rel_posix: str) -> bool:
    parts = pathlib.PurePosixPath(rel_posix).parts
    if any(p in ("generated", "golden", "testdata") for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return (
        "_gen." in name
        or ".gen." in name
        or "_generated." in name
        or ".generated." in name
        or name.endswith((".pb.go", ".pb.ts", "_pb2.py", "_pb2.pyi"))
    )


def scan_governing_comments(root: pathlib.Path, docs_dir: pathlib.Path) -> list[GoverningSite]:
    """Scan repository source and test files for `Governing:` traceability comments."""
    base = root.resolve()
    docs_resolved = docs_dir.resolve()
    sites: list[GoverningSite] = []
    for dirpath, dirnames, filenames in os.walk(base):
        cur_dir = pathlib.Path(dirpath).resolve()
        if cur_dir == docs_resolved or cur_dir.is_relative_to(docs_resolved):
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _SKIP_SCAN_DIRS and not (cur_dir / d).is_symlink()
        )
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            if fpath.is_symlink() or fpath.suffix.lower() not in _CODE_SUFFIXES:
                continue
            try:
                if fpath.stat().st_size > MAX_FILE_BYTES:
                    continue
                content = fpath.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            rel = fpath.relative_to(base).as_posix()
            is_test = _is_test_path(rel)
            for line_no, raw_line in enumerate(content.splitlines(), start=1):
                if "Governing:" not in raw_line:
                    continue
                m = _GOVERNING_COMMENT_RE.search(raw_line)
                if not m:
                    continue
                tokens = tuple(dict.fromkeys(_ID_TOKEN_RE.findall(m.group(1))))
                if tokens:
                    sites.append(
                        GoverningSite(
                            rel_path=rel,
                            line=line_no,
                            ids=tokens,
                            is_test=is_test,
                        )
                    )
    return sites


@dataclass(slots=True, frozen=True)
class ImpactReport:
    """Transitive reverse dependency blast radius from a set of seed IDs."""

    seed_ids: tuple[str, ...]
    changed_items: tuple[str, ...]
    impacted_specs: tuple[str, ...]
    impacted_dag_nodes: tuple[str, ...]
    formal_models: tuple[str, ...]
    governing_sites: tuple[GoverningSite, ...]
    active_ids: frozenset[str] = frozenset()  # every spec and item ID the change reaches

    def to_dict(self) -> dict[str, object]:
        return {
            "seed_ids": list(self.seed_ids),
            "changed_items": list(self.changed_items),
            "impacted_specs": list(self.impacted_specs),
            "impacted_dag_nodes": list(self.impacted_dag_nodes),
            "formal_models": list(self.formal_models),
            "governing_code_sites": [s.to_dict() for s in self.governing_sites],
        }


def detect_git_changed_ids(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    specs: Sequence[SpecDoc],
    *,
    base_ref: str = "",
) -> tuple[str, ...]:
    """Detect SPEC/DESIGN/DEC IDs modified in Git (working tree or since `base_ref`)."""
    rc_git, inside = _git_probe(root, ["rev-parse", "--is-inside-work-tree"])
    if rc_git != 0 or inside != "true":
        return ()
    docs_rel = docs_dir.relative_to(root.resolve()).as_posix()
    specs_rel = f"{docs_rel}/specs"
    dec_rel = f"{docs_rel}/DECISIONS.md"

    changed_paths: set[str] = set()
    diff_target = base_ref or "HEAD"
    rc_diff, diff_names = _git_probe(
        root, ["diff", "--name-only", diff_target, "--", specs_rel, dec_rel]
    )
    if rc_diff == 0 and diff_names:
        for ln in diff_names.splitlines():
            if ln.strip():
                changed_paths.add(ln.strip())
    rc_unt, unt_names = _git_probe(
        root, ["ls-files", "--others", "--exclude-standard", "--", specs_rel, dec_rel]
    )
    if rc_unt == 0 and unt_names:
        for ln in unt_names.splitlines():
            if ln.strip():
                changed_paths.add(ln.strip())

    spec_by_rel = {d.rel_path: d.doc_id for d in specs}
    changed_ids: set[str] = set()
    for rel_p in changed_paths:
        doc_id = spec_by_rel.get(rel_p)
        if doc_id:
            changed_ids.add(doc_id)

    if dec_rel in changed_paths:
        diff_args = (
            ["diff", "-U0", base_ref, "--", dec_rel]
            if base_ref
            else ["diff", "-U0", "HEAD", "--", dec_rel]
        )
        rc_dec, dec_diff = _git_probe(root, diff_args)
        if rc_dec == 0 and dec_diff:
            for ln in dec_diff.splitlines():
                if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---")):
                    m_dec = _DEC_HEADING_RE.match(ln[1:].strip())
                    if m_dec:
                        changed_ids.add(m_dec.group(1))
    return tuple(sorted(changed_ids))


def compute_impact(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    *,
    specs: Sequence[SpecDoc],
    decisions: Sequence[DecisionRecord],
    nodes: Sequence[DagNode],
    explicit_seeds: Sequence[str],
    base_ref: str = "",
) -> ImpactReport:
    """Compute transitive reverse blast radius across specs, DAG nodes, models, and code."""
    changed = (
        ()
        if explicit_seeds
        else detect_git_changed_ids(root, docs_dir, specs, base_ref=base_ref)
    )
    seeds = tuple(dict.fromkeys([*explicit_seeds, *changed]))
    if not seeds:
        return ImpactReport(
            seed_ids=(),
            changed_items=changed,
            impacted_specs=(),
            impacted_dag_nodes=(),
            formal_models=(),
            governing_sites=(),
        )

    item_to_spec: dict[str, str] = {}
    spec_items: dict[str, tuple[str, ...]] = {}
    for doc in specs:
        spec_items[doc.doc_id] = tuple(it.item_id for it in doc.items)
        for it in doc.items:
            item_to_spec[it.item_id] = doc.doc_id

    dec_by_id = {d.dec_id: d for d in decisions}

    # Build reverse adjacency: upstream_id -> set of downstream doc_ids.
    # `composes-with` is peer documentation only (not an invalidation edge), and item-level
    # `depends-on` stays item-scoped instead of coarsening to the whole owning SPEC.
    rev_spec_edges: dict[str, set[str]] = {}
    for doc in specs:
        for up in (*doc.depends_on, *doc.governed_by):
            rev_spec_edges.setdefault(up, set()).add(doc.doc_id)
        if doc.governing:
            rev_spec_edges.setdefault(doc.governing, set()).add(doc.doc_id)

    active_ids: set[str] = set()
    impacted_specs: set[str] = set()
    queue: list[str] = []

    def activate_id(ident: str, *, expand_children: bool = True) -> None:
        if ident not in active_ids:
            active_ids.add(ident)
            queue.append(ident)
        if ident in spec_items:
            impacted_specs.add(ident)
            if expand_children:
                for child_item in spec_items[ident]:
                    if child_item not in active_ids:
                        active_ids.add(child_item)
                        queue.append(child_item)

    for s_id in seeds:
        activate_id(s_id, expand_children=True)
        dec_rec = dec_by_id.get(s_id)
        if dec_rec is not None:
            for imp_target in dec_rec.impacts:
                activate_id(imp_target, expand_children=imp_target in spec_items)
                imp_owner = item_to_spec.get(imp_target)
                if imp_owner:
                    activate_id(imp_owner, expand_children=False)
        owner = item_to_spec.get(s_id)
        if owner:
            # Mark owning spec impacted and traverse specs depending on that whole spec,
            # without fanning back down into unrelated sibling REQ/INV items.
            activate_id(owner, expand_children=False)

    while queue:
        cur = queue.pop(0)
        for down_spec in sorted(rev_spec_edges.get(cur, ())):
            activate_id(down_spec, expand_children=True)

    # Expand to DAG nodes governed by active_ids and their transitive downstream dependents.
    rev_dag_edges: dict[str, set[str]] = {}
    for n in nodes:
        for b in n.blocked_by:
            rev_dag_edges.setdefault(b, set()).add(n.node_id)

    impacted_dag: set[str] = set()
    dag_queue: list[str] = []
    for n in nodes:
        if any(g in active_ids for g in n.governing):
            impacted_dag.add(n.node_id)
            dag_queue.append(n.node_id)
    while dag_queue:
        cur_n = dag_queue.pop(0)
        for child_n in sorted(rev_dag_edges.get(cur_n, ())):
            if child_n not in impacted_dag:
                impacted_dag.add(child_n)
                dag_queue.append(child_n)

    # Locate formal model files under impacted capability directories.
    spec_by_id = {d.doc_id: d for d in specs}
    formal_models: set[str] = set()
    for sp_id in impacted_specs:
        target_doc = spec_by_id.get(sp_id)
        if target_doc is None:
            continue
        models_dir = (root / target_doc.rel_path).parent / "models"
        if not models_dir.is_symlink() and models_dir.is_dir():
            for mfile in sorted(models_dir.rglob("*")):
                if mfile.is_file() and not mfile.is_symlink():
                    formal_models.add(mfile.relative_to(root).as_posix())

    # Locate Governing: code and test sites matching seeds or impacted specs/items.
    all_sites = scan_governing_comments(root, docs_dir)
    matching_sites = tuple(
        s for s in all_sites if any(tok in active_ids for tok in s.ids)
    )

    return ImpactReport(
        seed_ids=seeds,
        changed_items=changed,
        impacted_specs=tuple(sorted(impacted_specs)),
        impacted_dag_nodes=tuple(sorted(impacted_dag)),
        formal_models=tuple(sorted(formal_models)),
        governing_sites=matching_sites,
        active_ids=frozenset(active_ids),
    )


def update_frontmatter_status(
    root: pathlib.Path,
    path: pathlib.Path,
    new_status: str,
    *,
    dry_run: bool,
) -> bool:
    """Replace `status: <old>` in YAML frontmatter, returning True if modified."""
    text = safe_read_text(root, path)
    updated, count = re.subn(
        r"^(status:\s*)(\S+)(.*)$",
        rf"\g<1>{new_status}\g<3>",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count == 0 or updated == text:
        return False
    atomic_write_text(root, path, updated, dry_run=dry_run)
    return True


def _placeholder_lines(text: str) -> list[int]:
    """Return the 1-based line numbers that still hold template fill-in text."""
    return [
        line_no
        for line_no, line in enumerate(text.splitlines(), start=1)
        if any(frag in line for frag in _TEMPLATE_PLACEHOLDERS)
    ]


def _open_marker_lines(doc: SpecDoc) -> list[int]:
    """Return the prose line numbers holding `TBD` or `[Open:` outside inline code."""
    return [
        line_no
        for line_no, line in doc.prose_lines
        if _OPEN_MARKER_RE.search(re.sub(r"`[^`]*`", "", line))
    ]


def _decision_in_force(dec: DecisionRecord) -> bool:
    """True once the user accepted `dec`; a later supersession keeps that true."""
    status = dec.status.strip().lower()
    return status == DEC_STATUS_ACCEPTED or status.startswith("superseded by")


# Per-track spec budgets: (non-blank lines, REQ + INV items). `ack` refuses an approval
# over budget unless the user accepts the size, which `size-waiver:` then records.
_SPEC_BUDGETS: Final[Mapping[str, tuple[int, int]]] = {TRACK_LEAN: (120, 12), TRACK_HARDENED: (400, 40)}
_SIZE_WAIVER_KEY: Final = "size-waiver"
_SIZE_WAIVER_RE: Final = re.compile(r"(\d+) lines, (\d+) items")


def _spec_size(root: pathlib.Path, doc: SpecDoc) -> tuple[int, int]:
    """Return `doc`'s non-blank line count and its number of REQ and INV items."""
    return _non_blank_line_count(root / doc.rel_path), sum(1 for it in doc.items if it.kind in ("REQ", "INV"))


def _size_overrun(root: pathlib.Path, doc: SpecDoc) -> str:
    """Say how `doc` exceeds its track's size budget; "" when it fits or a waiver covers its size."""
    if doc.kind != "SPEC":
        return ""
    max_lines, max_items = _SPEC_BUDGETS[doc.effective_track]
    lines, items = _spec_size(root, doc)
    if lines <= max_lines and items <= max_items:
        return ""
    fm, _ = parse_frontmatter(safe_read_text(root, root / doc.rel_path))
    waived = _SIZE_WAIVER_RE.search(fm.get(_SIZE_WAIVER_KEY, ""))
    if waived and lines <= int(waived.group(1)) and items <= int(waived.group(2)):
        return ""
    return (
        f"{lines} non-blank lines and {items} REQ/INV items exceed the {doc.effective_track} "
        f"budget ({max_lines} lines, {max_items} items)"
    )


def _record_size_waiver(root: pathlib.Path, doc: SpecDoc, reason: str, *, dry_run: bool) -> None:
    """Write the size the user accepted into `doc`'s frontmatter; it covers that size and smaller."""
    lines, items = _spec_size(root, doc)
    path = root / doc.rel_path
    rows = safe_read_text(root, path).split("\n")
    close = next((i for i in range(1, len(rows)) if rows[i].strip() == "---"), 0)
    if rows[0].strip() != "---" or not close:
        return
    old = next((i for i in range(1, close) if rows[i].startswith(f"{_SIZE_WAIVER_KEY}:")), 0)
    lines += 0 if old else 1  # a new waiver line counts toward the size it covers
    value = json.dumps(f"{lines} lines, {items} items: {' '.join(reason.split())}", ensure_ascii=False)
    entry = f"{_SIZE_WAIVER_KEY}: {value}"
    if old:
        rows[old] = entry
    else:
        rows.insert(close, entry)
    atomic_write_text(root, path, "\n".join(rows), dry_run=dry_run)


def _approval_blockers(
    root: pathlib.Path,
    doc: SpecDoc,
    new_status: str,
    dec_by_id: Mapping[str, DecisionRecord],
) -> list[str]:
    """List why `doc` cannot be promoted to `new_status`; empty when it can.

    Every promotion refuses unedited template text. `approved` and `implemented` also
    refuse open markers and governing decisions the user has not accepted.
    """
    problems = [
        f"{doc.rel_path}:{line_no}: unedited template text"
        for line_no in _placeholder_lines(safe_read_text(root, root / doc.rel_path))
    ]
    if new_status not in ("approved", "implemented"):
        return problems
    problems.extend(
        f"{doc.rel_path}:{line_no}: unresolved TBD or [Open:] marker"
        for line_no in _open_marker_lines(doc)
    )
    for dec_id in doc.governed_by:
        if not _DEC_ID_RE.match(dec_id):
            continue  # legacy ADR-NNNN references: verify's SP002 checks them
        dec = dec_by_id.get(dec_id)
        if dec is None:
            problems.append(f"{doc.doc_id} is governed by unknown {dec_id}")
        elif not _decision_in_force(dec):
            problems.append(f"{doc.doc_id} is governed by {dec_id}, which is '{dec.status}', not accepted")
    return problems


def _write_generated_views(
    root: pathlib.Path, docs_dir: pathlib.Path, nodes: Sequence[DagNode]
) -> None:
    """Re-render `docs/specs/index.md` and `docs/BACKLOG.md` from the current workspace."""
    docs_rel = docs_dir.relative_to(root).as_posix()
    atomic_write_text(
        root,
        docs_dir / _INDEX_REL,
        render_specs_index(load_all_specs(root, docs_dir), docs_rel),
        dry_run=False,
    )
    _write_backlog(root, docs_dir, nodes, dry_run=False)


def _write_backlog(
    root: pathlib.Path, docs_dir: pathlib.Path, nodes: Sequence[DagNode], *, dry_run: bool
) -> None:
    """Re-render `docs/BACKLOG.md` after a DAG-only change."""
    atomic_write_text(root, docs_dir / _BACKLOG_REL, render_backlog_markdown(nodes), dry_run=dry_run)


def _cascade_suspect(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    *,
    dec_id: str,
    impacts: Sequence[str],
    decisions: Sequence[DecisionRecord],
    apply: bool,
    dry_run: bool,
) -> tuple[list[str], list[str], ImpactReport]:
    """Mark specs and DAG nodes downstream of `impacts` suspect, or only list them.

    Only an accepted decision cascades (`apply=True`); a proposed one lists what its
    acceptance would mark, so no work stalls while the user decides.
    """
    specs = load_all_specs(root, docs_dir)
    nodes = load_dag_nodes(root, docs_dir)
    report = compute_impact(
        root, docs_dir, specs=specs, decisions=decisions, nodes=nodes, explicit_seeds=impacts
    )
    if not impacts:
        return [], [], report
    spec_by_id = {d.doc_id: d for d in specs}
    suspect_specs = [
        sp_id
        for sp_id in report.impacted_specs
        if sp_id in spec_by_id and spec_by_id[sp_id].status in ("approved", "implemented")
    ]
    impacted_nodes = set(report.impacted_dag_nodes)
    reopenable = (NodeStatus.DONE, NodeStatus.PENDING, NodeStatus.IN_PROGRESS)
    suspect_nodes = [
        n.node_id for n in nodes if n.node_id in impacted_nodes and n.status in reopenable
    ]
    if not apply:
        return suspect_specs, suspect_nodes, report

    for sp_id in suspect_specs:
        update_frontmatter_status(root, root / spec_by_id[sp_id].rel_path, "suspect", dry_run=dry_run)
    # A node already suspect records this decision too, so its handoff names every change.
    still_suspect = {n.node_id for n in nodes if n.node_id in impacted_nodes and n.status == NodeStatus.SUSPECT}
    if suspect_nodes or still_suspect:
        date_str = today_utc()
        now = now_utc_minute()
        marked = set(suspect_nodes)
        updated: list[DagNode] = []
        for n in nodes:
            if n.node_id not in marked and n.node_id not in still_suspect:
                updated.append(n)
                continue
            items = _requeue_items(n, report, specs, impacts)
            requeue = (
                n.requeue.merged(dec_id, items, now)
                if n.requeue is not None
                else Requeue((dec_id,), items, str(n.status), now)
            )
            if n.status == NodeStatus.IN_PROGRESS:
                # A re-queued node hit again mid-attempt: the open slice is what predates the change.
                requeue = dataclasses.replace(requeue, was=NodeStatus.IN_PROGRESS.value)
            if n.node_id in marked:
                n = _moved_node(
                    n, NodeStatus.SUSPECT, notes=(*n.notes, f"{date_str}: marked suspect by {dec_id}"), date_str=date_str
                )
            updated.append(dataclasses.replace(n, requeue=requeue))
        nodes = updated
        save_dag_nodes(root, docs_dir, nodes, dry_run=dry_run)
    return suspect_specs, suspect_nodes, report


def _requeue_items(
    node: DagNode, report: ImpactReport, specs: Sequence[SpecDoc], impacts: Sequence[str]
) -> tuple[str, ...]:
    """Return the node's governing IDs a decision reaches, naming items instead of whole specs.

    A whole-spec reference resolves to the decision's own impacted items in that spec, or
    stays the spec ID when the change reached the spec through a dependency.
    """
    item_owner = {it.item_id: d.doc_id for d in specs for it in d.items}
    spec_ids = {d.doc_id for d in specs}
    reached: list[str] = []
    for ref in node.governing:
        if ref in spec_ids:
            if ref in report.impacted_specs:
                reached.extend([i for i in impacts if item_owner.get(i) == ref] or [ref])
        elif ref in report.active_ids:
            reached.append(ref)
    return tuple(dict.fromkeys(reached))


def _suspect_followup(suspect_specs: Sequence[str], suspect_nodes: Sequence[str]) -> str:
    """Return the one command that clears a cascade once the specs are re-aligned."""
    ids = " ".join([*suspect_specs, *suspect_nodes])
    return (
        f"Re-align the suspect specs, then run: {_SCRIPT_PATH} ack {ids} --promote-status approved "
        "--root . (approves the specs and re-queues the DAG nodes as pending; each then goes "
        "'transition <ID> in_progress' and 'transition <ID> done --run-gates').\n"
    )


# ---------------------------------------------------------------------------
# Subcommand Implementations (Slice 1 + Core Dispatch)
# ---------------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class _GitignorePlan:
    """The current `.gitignore` text and the patterns it still lacks."""

    text: str
    missing: tuple[str, ...]


def _gitignore_patterns(text: str) -> set[str]:
    """Normalize `.gitignore` lines so `/.worktrees/` and `.worktrees` compare equal."""
    return {ln.strip().strip("/") for ln in text.splitlines() if ln.strip()}


def _read_gitignore(root: pathlib.Path) -> str:
    path = root / ".gitignore"
    return safe_read_text(root, path) if path.exists() or path.is_symlink() else ""


def _plan_gitignore(root: pathlib.Path, entries: Sequence[str]) -> _GitignorePlan:
    """Read `.gitignore` and list the `entries` it lacks, before anything is written."""
    text = _read_gitignore(root)
    present = _gitignore_patterns(text)
    return _GitignorePlan(text, tuple(e for e in entries if e.strip("/") not in present))


def _apply_gitignore(root: pathlib.Path, plan: _GitignorePlan, *, dry_run: bool) -> None:
    if not plan.missing:
        return
    prefix = plan.text if not plan.text or plan.text.endswith("\n") else plan.text + "\n"
    atomic_write_text(
        root, root / ".gitignore", prefix + "".join(f"{e}\n" for e in plan.missing), dry_run=dry_run
    )


def _generated_ignore_patterns(docs_rel: str) -> tuple[str, ...]:
    """Root-anchored `.gitignore` patterns for the generated views (`/BACKLOG.md` when docs is `.`)."""
    return tuple("/" + pathlib.PurePosixPath(docs_rel, gen).as_posix() for gen in _GITIGNORE_GENERATED)


def cmd_init(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Scaffold the docs spine, render the generated views, and gitignore them and `.worktrees/`.

    Existing files are kept unless `--force`. `.gitignore` is read before any write, so an
    unreadable one stops `init` with nothing changed.
    """
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    docs_rel = docs_dir.relative_to(root).as_posix()
    project = str(args.project).strip() or root.name or "Project"
    dry_run = bool(args.dry_run)
    force = bool(args.force)
    track = str(args.track)
    # A lean project records its stack in a few lines; only hardened work gets a full MADR.
    with_madr = track == TRACK_HARDENED

    with workspace_lock(root, dry_run=dry_run):
        gitignore = _plan_gitignore(root, (".worktrees/", *_generated_ignore_patterns(docs_rel)))
        date_str = today_utc()
        decisions_path = docs_dir / "DECISIONS.md"
        blueprint_path = docs_dir / _BLUEPRINT_MADR_REL
        targets: list[tuple[pathlib.Path, str]] = [
            (docs_dir / "GLOSSARY.md", _glossary_template(project)),
            (decisions_path, _decisions_template(project, date_str, with_madr=with_madr)),
            (blueprint_path, _blueprint_madr_template(date_str)),
            (docs_dir / "specs" / "00-product" / "spec.md", _product_spec_template(project, track)),
            (docs_dir / "gates.json", _default_gates_json()),
            (docs_dir / "dag.jsonl", ""),
        ]

        created: list[str] = []
        skipped: list[str] = []
        wrote_decisions = False
        for path, content in targets:
            rel = path.relative_to(root).as_posix()
            # The DEC-0001 MADR belongs to the DECISIONS.md this run writes; never add
            # it beside a pre-existing log whose DEC-0001 says something else.
            if path == blueprint_path and not (wrote_decisions and with_madr):
                if path.exists():
                    skipped.append(rel)
                continue
            if path.exists() and not force:
                skipped.append(rel)
                continue
            atomic_write_text(root, path, content, dry_run=dry_run)
            created.append(rel)
            if path == decisions_path:
                wrote_decisions = True

        generated = [docs_dir / gen for gen in (_INDEX_REL, _BACKLOG_REL)]
        if dry_run:
            created.extend(
                p.relative_to(root).as_posix() for p in generated if force or not p.exists()
            )
            err.write(f"[DRY-RUN] Would create {len(created)} file(s) under {docs_rel}/.\n")
        else:
            _write_generated_views(root, docs_dir, load_dag_nodes(root, docs_dir))
            created.extend(
                rel for rel in (p.relative_to(root).as_posix() for p in generated) if rel not in created
            )
        _apply_gitignore(root, gitignore, dry_run=dry_run)
        ignored = list(gitignore.missing)

    if args.json:
        json.dump(
            {
                "dry_run": dry_run,
                "project": project,
                "track": track,
                "created": created,
                "skipped": skipped,
                "gitignore_added": ignored,
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        for item in created:
            out.write(f"created\t{item}\n")
        for item in skipped:
            out.write(f"skipped\t{item}\n")
        for item in ignored:
            out.write(f"ignored\t{item}\n")
    else:
        ign_note = f"; added {', '.join(ignored)} to .gitignore" if ignored else ""
        out.write(
            f"Initialized SPECS workspace in {docs_rel}/ ({len(created)} created, "
            f"{len(skipped)} kept{ign_note}).\n"
        )
    return 0


def _refuse_item_prefix_collision(capability: str, docs: Sequence[SpecDoc]) -> None:
    """Refuse a capability whose `REQ/INV/ASM-<capability>-NNNN` IDs another spec already uses."""
    pat = re.compile(rf"^(?:REQ|INV|ASM)-{re.escape(capability)}-\d{{4}}$")
    for doc in docs:
        if doc.kind != "SPEC" or doc.capability == capability:
            continue
        clash = next((it.item_id for it in doc.items if pat.match(it.item_id)), None)
        if clash is not None:
            raise SpecctlError(
                f"capability '{capability}' collides with {clash} in {doc.doc_id} ({doc.rel_path})",
                why="REQ/INV/ASM IDs embed the capability slug and must stay unique repo-wide (SP001).",
                next_cmd="Pick a capability slug no other spec uses as its item-ID prefix.",
            )


def cmd_spec_new(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Create a new capability specification (`docs/specs/<capability>/spec.md`)."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    docs_rel = docs_dir.relative_to(root).as_posix()
    capability = validate_capability_slug(args.capability)
    dry_run = bool(args.dry_run)

    with workspace_lock(root, dry_run=dry_run):
        cap_dir = resolve_contained_path(root, docs_dir / "specs" / capability)
        spec_path = cap_dir / "spec.md"
        if spec_path.exists() and not args.force:
            raise SpecctlError(
                f"capability specification '{spec_path.relative_to(root)}' already exists",
                why="Each bounded capability has one canonical living spec.md.",
                next_cmd=f"Edit {spec_path.relative_to(root)} directly (and log rationale via '{_SCRIPT_PATH} decide').",
            )

        design_path = cap_dir / "design.md"
        if args.with_design and design_path.exists() and not args.force:
            raise SpecctlError(
                f"companion design '{design_path.relative_to(root)}' already exists",
                why="--with-design never overwrites an existing design.md without --force.",
                next_cmd="Drop --with-design to keep it, or re-run with --force to overwrite it.",
            )

        existing_docs = load_all_specs(root, docs_dir)
        _refuse_item_prefix_collision(capability, existing_docs)
        spec_rel = spec_path.relative_to(root).as_posix()
        design_rel = design_path.relative_to(root).as_posix()
        # --force rewrites the content of an existing capability but keeps its IDs, so
        # every cross-reference to SPEC-NNNN / DESIGN-NNNN stays valid.
        prior_spec = next(
            (d for d in existing_docs if d.kind == "SPEC" and d.rel_path == spec_rel), None
        )
        prior_design = next(
            (d for d in existing_docs if d.kind == "DESIGN" and d.rel_path == design_rel), None
        )
        spec_id = (
            prior_spec.doc_id
            if prior_spec is not None
            else _next_sequential_id((d.doc_id for d in existing_docs if d.kind == "SPEC"), "SPEC")
        )
        design_id = ""

        depends_on = _parse_yaml_list_or_scalar(args.depends_on)
        governed_by = _parse_yaml_list_or_scalar(args.governed_by) or ("DEC-0001",)
        consumes = _parse_yaml_list_or_scalar(args.consumes)
        produces = _parse_yaml_list_or_scalar(args.produces)
        tier = str(args.tier)
        track = str(args.track or "").strip() or (
            "hardened" if tier == VerificationTier.FORMAL.value else "lean"
        )

        spec_content = _capability_spec_template(
            spec_id=spec_id,
            capability=capability,
            title=str(args.title).strip(),
            tier=tier,
            track=track,
            consumes=consumes,
            produces=produces,
            depends_on=depends_on,
            governed_by=governed_by,
        )
        created_files = [spec_path.relative_to(root).as_posix()]
        atomic_write_text(root, spec_path, spec_content, dry_run=dry_run)

        if args.with_design:
            design_id = (
                prior_design.doc_id
                if prior_design is not None
                else _next_sequential_id(
                    (d.doc_id for d in existing_docs if d.kind == "DESIGN"), "DESIGN"
                )
            )
            design_content = _capability_design_template(
                design_id=design_id,
                spec_id=spec_id,
                capability=capability,
                title=str(args.title).strip(),
            )
            atomic_write_text(root, design_path, design_content, dry_run=dry_run)
            created_files.append(design_path.relative_to(root).as_posix())

        if dry_run:
            err.write(f"[DRY-RUN] Would scaffold {spec_id} at {spec_path.relative_to(root)}.\n")
        else:
            all_specs = load_all_specs(root, docs_dir)
            atomic_write_text(
                root,
                docs_dir / _INDEX_REL,
                render_specs_index(all_specs, docs_rel),
                dry_run=False,
            )
            if prior_spec is not None or (design_id and prior_design is not None):
                rewritten_ids = " ".join(
                    i
                    for i in (
                        spec_id if prior_spec is not None else "",
                        design_id if design_id and prior_design is not None else "",
                    )
                    if i
                )
                err.write(
                    f"Overwrote {rewritten_ids} in place; check downstream impact with: "
                    f"{_SCRIPT_PATH} impact {rewritten_ids} --root .\n"
                )

    if args.json:
        json.dump(
            {
                "dry_run": dry_run,
                "spec_id": spec_id,
                "design_id": design_id or None,
                "capability": capability,
                "files": created_files,
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(f"{spec_id}\t{capability}\t{spec_path.relative_to(root).as_posix()}\n")
    else:
        out.write(f"Created {spec_id} ({capability}) -> {spec_path.relative_to(root).as_posix()}\n")
    return 0


_SENTENCE_SPLIT_RE: Final = re.compile(r"(?<=[.!?])\s+")
_FROZEN_SPEC_STATUSES: Final = ("approved", "implemented")


def _normative_sentences(doc: SpecDoc) -> dict[str, tuple[str, ...]]:
    """Map each REQ/INV of `doc` to the `must` sentences of its statement."""
    return {
        it.item_id: tuple(s for s in _SENTENCE_SPLIT_RE.split(_item_statement(it)) if _MUST_MODAL_RE.search(s))
        for it in doc.items
        if it.kind in ("REQ", "INV")
    }


def _uncommitted_contract_changes(root: pathlib.Path, specs: Sequence[SpecDoc]) -> list[str]:
    """List REQ/INV items of frozen specs whose `must` sentences differ from HEAD's.

    An added or removed item counts. Outside git, or for a spec that HEAD does not hold
    as approved, there is nothing to compare.
    """
    changed: list[str] = []
    for doc in specs:
        if doc.kind != "SPEC" or doc.status not in _FROZEN_SPEC_STATUSES:
            continue
        rc, old_text = _git_probe(root, ["show", f"HEAD:./{doc.rel_path}"])
        old = parse_spec_text(old_text, doc.rel_path) if rc == 0 else None
        if old is None or old.status not in _FROZEN_SPEC_STATUSES:
            continue
        before, after = _normative_sentences(old), _normative_sentences(doc)
        changed.extend(i for i in sorted(before.keys() | after.keys()) if before.get(i) != after.get(i))
    return changed


def cmd_decide(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Append a Tier-1 or Tier-2 decision (`DEC-NNNN`); cascade `suspect` only if accepted."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)

    dec_status = str(args.status)
    if args.no_cascade and dec_status != DEC_STATUS_ACCEPTED:
        raise SpecctlError(
            "--no-cascade needs --status accepted",
            why="A proposed DEC marks nothing suspect until the user accepts it; "
            "skip the cascade at that point instead.",
            next_cmd=f"{_SCRIPT_PATH} resolve DEC-NNNN --status accepted --no-cascade --root .",
        )
    if int(args.tier) == 2 and dec_status == DEC_STATUS_ACCEPTED:
        raise SpecctlError(
            "--tier 2 cannot be recorded as accepted in one step",
            why="`decide` writes the MADR from a template; the user accepts it only after the "
            "MADR is written, which is when `resolve` checks it.",
            next_cmd=f"{_SCRIPT_PATH} resolve DEC-NNNN --status accepted --root .",
        )
    if str(args.trigger).strip() == "clarification" and dec_status == DEC_STATUS_ACCEPTED:
        # Only the agent accepts a clarification itself, so it must not move a contract.
        moved = _uncommitted_contract_changes(root, load_all_specs(root, docs_dir))
        if moved:
            raise SpecctlError(
                f"this clarification changes normative text: {', '.join(moved[:8])}"
                + (", ..." if len(moved) > 8 else ""),
                why="A clarification accepted without the user must leave every `must` sentence "
                "of an approved spec as HEAD has it.",
                next_cmd="Record it proposed (drop --status accepted and --no-cascade) and let the user resolve it.",
            )

    with workspace_lock(root, dry_run=dry_run):
        dec_path = docs_dir / "DECISIONS.md"
        if dec_path.is_file():
            current_log = safe_read_text(root, dec_path)
        else:
            current_log = (
                f"# {root.name} decision log\n\n"
                "Append-only chronological record of decisions and requirement changes.\n"
            )
        existing_decs = parse_decisions_text(current_log)
        archived_ids = [d.dec_id for d in _archived_decisions(root, docs_dir)]
        dec_id = _next_sequential_id((*(d.dec_id for d in existing_decs), *archived_ids), "DEC")
        date_str = today_utc()
        title = str(args.title).strip()
        tier = int(args.tier)
        trigger = str(args.trigger).strip()
        problem = str(args.problem).strip()
        decision = str(args.decision).strip()
        rejected = str(args.rejected).strip()
        cost = str(args.cost).strip() or "Bounded re-alignment of impacted specs and tests."
        impacts = _parse_yaml_list_or_scalar(args.impacts)
        supersedes = _parse_yaml_list_or_scalar(args.supersedes)
        revisit_by = str(getattr(args, "revisit_by", "") or "").strip()
        if revisit_by:
            if not _ISO_DATE_RE.match(revisit_by):
                raise SpecctlError(
                    f"invalid --revisit-by date '{revisit_by}'",
                    why="Expected ISO date YYYY-MM-DD (e.g., 2027-03-01).",
                )
            try:
                dt.date.fromisoformat(revisit_by)
            except ValueError as exc:
                raise SpecctlError(
                    f"invalid calendar date in --revisit-by '{revisit_by}'",
                    why=str(exc),
                ) from exc

        known_decs = {d.dec_id for d in existing_decs}
        unknown_sup = [s for s in supersedes if s not in known_decs]
        if unknown_sup:
            raise SpecctlError(
                f"--supersedes cites unknown decision(s): {', '.join(unknown_sup)}",
                why="Only existing DEC-NNNN entries in DECISIONS.md can be superseded.",
                next_cmd=f"{_SCRIPT_PATH} status --root . --json",
            )

        # A proposed DEC only records `Supersedes:`; the superseded entries flip when the
        # user approves it (`resolve --status accepted`) or right now with --status accepted.
        superseded: list[str] = []
        if dec_status == DEC_STATUS_ACCEPTED and supersedes:
            current_log, superseded = rewrite_decision_statuses(
                current_log, {s: f"superseded by {dec_id}" for s in supersedes}
            )

        detail_rel_from_root = ""
        detail_line = ""
        if tier == 2:
            slug = slugify(title)
            detail_file = docs_dir / "decisions" / f"{dec_id}-{slug}.md"
            detail_rel_from_root = detail_file.relative_to(root).as_posix()
            detail_rel_from_docs = f"decisions/{dec_id}-{slug}.md"
            detail_line = f"- Detail: [{dec_id} MADR]({detail_rel_from_docs})\n"
            madr_body = _tier2_madr_template(
                dec_id=dec_id,
                title=title,
                status=dec_status,
                date_str=date_str,
                trigger=trigger,
                problem=problem,
                decision=decision,
                rejected=rejected,
                cost=cost,
                impacts=impacts,
                supersedes=supersedes,
                revisit_by=revisit_by,
            )
            atomic_write_text(root, detail_file, madr_body, dry_run=dry_run)

        imp_str = f"[{', '.join(impacts)}]" if impacts else "[]"
        sup_str = f"[{', '.join(supersedes)}]" if supersedes else "none"
        revisit_line = f"- Revisit-by: {revisit_by}\n" if revisit_by else ""
        entry = (
            f"\n## {dec_id}: {title}\n\n"
            f"Date: {date_str} | Status: {dec_status} | Tier: {tier} | Trigger: {trigger} | "
            f"Impacts: {imp_str} | Supersedes: {sup_str}\n\n"
            f"{detail_line}"
            f"{revisit_line}"
            f"- Problem: {problem}\n"
            f"- Decision: {decision}\n"
            f"- Rejected: {rejected}\n"
            f"- Accepted cost: {cost}\n"
        )

        updated_log = current_log.rstrip() + "\n" + entry
        atomic_write_text(root, dec_path, updated_log, dry_run=dry_run)
        decs_after = parse_decisions_text(updated_log)
        for sup_rec in (d for d in decs_after if d.dec_id in superseded):
            sync_madr_status(root, docs_dir, sup_rec, sup_rec.status, dry_run=dry_run)

        # Only an accepted DEC cascades; a proposed one lists what acceptance will mark.
        cascade = dec_status == DEC_STATUS_ACCEPTED and not args.no_cascade
        listed_specs, listed_nodes, report = _cascade_suspect(
            root,
            docs_dir,
            dec_id=dec_id,
            impacts=impacts,
            decisions=existing_decs,
            apply=cascade,
            dry_run=dry_run,
        )
        suspect_specs = listed_specs if cascade else []
        suspect_nodes = listed_nodes if cascade else []
        on_accept_specs = listed_specs if dec_status == DEC_STATUS_PROPOSED else []
        on_accept_nodes = listed_nodes if dec_status == DEC_STATUS_PROPOSED else []

        if dry_run:
            err.write(
                f"[DRY-RUN] Would append {dec_id} and mark {len(suspect_specs)} spec(s) / "
                f"{len(suspect_nodes)} DAG node(s) suspect.\n"
            )
        else:
            _write_generated_views(root, docs_dir, load_dag_nodes(root, docs_dir))
            if suspect_specs or suspect_nodes:
                err.write(_suspect_followup(suspect_specs, suspect_nodes))
        if dec_status == DEC_STATUS_PROPOSED:
            on_accept = " ".join([*on_accept_specs, *on_accept_nodes])
            err.write(
                f"{dec_id} is proposed. After the user approves it, run: {_SCRIPT_PATH} resolve "
                f"{dec_id} --status accepted --root . (or --status rejected / blocked)."
                + (f" Acceptance marks suspect: {on_accept}." if on_accept else "")
                + "\n"
            )

    if args.json:
        json.dump(
            {
                "dry_run": dry_run,
                "dec_id": dec_id,
                "status": dec_status,
                "superseded": superseded,
                "tier": tier,
                "detail_file": detail_rel_from_root or None,
                "suspect_specs": suspect_specs,
                "suspect_dag_nodes": suspect_nodes,
                "suspect_on_accept": {"specs": on_accept_specs, "dag_nodes": on_accept_nodes},
                "governing_code_sites": [s.to_dict() for s in report.governing_sites],
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(
            f"{dec_id}\ttier={tier}\tsuspect_specs={','.join(suspect_specs)}\t"
            f"suspect_nodes={','.join(suspect_nodes)}\n"
        )
    elif dec_status == DEC_STATUS_PROPOSED:
        out.write(
            f"Recorded {dec_id} (Tier {tier}, proposed); acceptance marks suspect: specs "
            f"{on_accept_specs or 'none'}, DAG nodes {on_accept_nodes or 'none'}; "
            f"code/test sites: {len(report.governing_sites)}.\n"
        )
    else:
        out.write(
            f"Recorded {dec_id} (Tier {tier}); suspect specs: {suspect_specs or 'none'}, "
            f"suspect DAG nodes: {suspect_nodes or 'none'}, "
            f"code/test sites: {len(report.governing_sites)}.\n"
        )
    return 0


def cmd_resolve(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Record the user's verdict on a proposed DEC: accepted, rejected, or blocked."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)
    dec_id = str(args.dec_id).strip()
    if not _DEC_ID_RE.match(dec_id):
        raise SpecctlError(
            f"invalid decision ID '{dec_id}'",
            why="resolve takes one DEC-NNNN ID.",
            next_cmd=f"{_SCRIPT_PATH} resolve DEC-0002 --status accepted --root .",
        )
    new_status = _RESOLVE_TARGET_STATUS[str(args.status)]
    if args.no_cascade and new_status != DEC_STATUS_ACCEPTED:
        raise SpecctlError(
            "--no-cascade needs --status accepted",
            why="Only accepting a decision marks its impacts suspect.",
        )
    desk_item = str(getattr(args, "desk_item", "") or "").strip()

    with workspace_lock(root, dry_run=dry_run):
        dec_path = docs_dir / "DECISIONS.md"
        if not dec_path.is_file():
            raise SpecctlError(
                f"decision log '{dec_path.relative_to(root)}' does not exist",
                next_cmd=f"{_SCRIPT_PATH} init --root .",
            )
        log_text = safe_read_text(root, dec_path)
        records = parse_decisions_text(log_text)
        target = next((r for r in records if r.dec_id == dec_id), None)
        if target is None:
            raise SpecctlError(
                f"decision '{dec_id}' not found in {dec_path.relative_to(root).as_posix()}",
                next_cmd=f"{_SCRIPT_PATH} status --root . --json",
            )
        if target.status.strip().lower() not in _RESOLVABLE_DEC_STATUSES:
            raise SpecctlError(
                f"{dec_id} has status '{target.status}'; only proposed decisions can be resolved",
                why="Accepted, rejected, and superseded entries are append-only history.",
                next_cmd=f"Record a new decision: {_SCRIPT_PATH} decide --supersedes {dec_id} ... --root .",
            )
        if new_status == DEC_STATUS_ACCEPTED:
            stubs = _decision_placeholder_sites(root, docs_dir, dec_path, log_text, records, target)
            if stubs:
                raise SpecctlError(
                    f"{dec_id} still holds template text ({', '.join(stubs[:5])})",
                    why="Write the real decision (for DEC-0001: stack, language, build, and repo "
                    "conventions) before the user accepts it.",
                    next_cmd=f"Edit those lines, then rerun: {_SCRIPT_PATH} resolve {dec_id} "
                    "--status accepted --root .",
                )
        if (
            not desk_item
            and _desk_agent()
            and new_status == DEC_STATUS_ACCEPTED
            and target.tier >= 2
        ):
            raise SpecctlError(
                f"{dec_id} is Tier 2 and this agent runs under helmdesk, so acceptance needs the desk answer",
                why="On a bound desk, only the operator's answer to the dec: question accepts a Tier 2 decision.",
                next_cmd=_DESK_ASK_HINT.format(dec_id=dec_id)
                + f"; then {_SCRIPT_PATH} resolve {dec_id} --status accepted --desk-item Q<n> --root .",
            )
        if desk_item:
            log_text = _append_to_decision(
                log_text, dec_id, _desk_answer(root, target, new_status, desk_item)
            )

        updates: dict[str, str] = {dec_id: new_status}
        superseded: list[str] = []
        if new_status == DEC_STATUS_ACCEPTED:
            for sup in target.supersedes:
                if sup == dec_id:
                    raise SpecctlError(f"{dec_id} lists itself in Supersedes")
                updates[sup] = f"superseded by {dec_id}"
                superseded.append(sup)
        new_text, rewritten = rewrite_decision_statuses(log_text, updates)
        atomic_write_text(root, dec_path, new_text, dry_run=dry_run)

        decs_after = parse_decisions_text(new_text)
        for rec in decs_after:
            if rec.dec_id in rewritten:
                sync_madr_status(root, docs_dir, rec, rec.status, dry_run=dry_run)

        # Acceptance is the one point where a decision invalidates downstream work.
        suspect_specs: list[str] = []
        suspect_nodes: list[str] = []
        if new_status == DEC_STATUS_ACCEPTED and not args.no_cascade:
            suspect_specs, suspect_nodes, _ = _cascade_suspect(
                root,
                docs_dir,
                dec_id=dec_id,
                impacts=target.impacts,
                decisions=decs_after,
                apply=True,
                dry_run=dry_run,
            )

        if dry_run:
            err.write(
                f"[DRY-RUN] Would mark {dec_id} '{new_status}'"
                + (f" and supersede {', '.join(superseded)}" if superseded else "")
                + (
                    f" and mark {len(suspect_specs)} spec(s) / {len(suspect_nodes)} DAG node(s) suspect"
                    if suspect_specs or suspect_nodes
                    else ""
                )
                + ".\n"
            )
        else:
            if suspect_specs or suspect_nodes:
                _write_generated_views(root, docs_dir, load_dag_nodes(root, docs_dir))
                err.write(_suspect_followup(suspect_specs, suspect_nodes))

    if args.json:
        json.dump(
            {
                "dry_run": dry_run,
                "dec_id": dec_id,
                "status": new_status,
                "superseded": superseded,
                "rewritten": rewritten,
                "suspect_specs": suspect_specs,
                "suspect_dag_nodes": suspect_nodes,
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(
            f"{dec_id}\t{new_status}\tsuperseded={','.join(superseded)}\t"
            f"suspect_specs={','.join(suspect_specs)}\tsuspect_nodes={','.join(suspect_nodes)}\n"
        )
    else:
        sup_note = f"; superseded {', '.join(superseded)}" if superseded else ""
        cascade_note = (
            f"; suspect specs: {suspect_specs or 'none'}, suspect DAG nodes: {suspect_nodes or 'none'}"
            if suspect_specs or suspect_nodes
            else ""
        )
        out.write(f"Resolved {dec_id} -> {new_status}{sup_note}{cascade_note}.\n")
    return 0


def _decision_placeholder_sites(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    dec_path: pathlib.Path,
    log_text: str,
    records: Sequence[DecisionRecord],
    target: DecisionRecord,
) -> list[str]:
    """Return `path:line` sites where `target`'s log entry or MADR still holds template text."""
    log_lines = log_text.splitlines()
    later_heads = [r.line for r in records if r.line > target.line]
    entry_end = min(later_heads) - 1 if later_heads else len(log_lines)
    entry = "\n".join(log_lines[target.line - 1 : entry_end])
    dec_rel = dec_path.relative_to(root).as_posix()
    sites = [f"{dec_rel}:{target.line - 1 + n}" for n in _placeholder_lines(entry)]
    if target.detail_path:
        try:
            madr = resolve_contained_path(docs_dir, target.detail_path)
        except SpecctlError:
            return sites  # verify reports invalid detail paths (SP002)
        if madr.is_file():
            madr_rel = madr.relative_to(root).as_posix()
            sites.extend(f"{madr_rel}:{n}" for n in _placeholder_lines(safe_read_text(root, madr)))
    return sites


def cmd_impact(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Compute reverse dependency blast radius from explicit IDs or Git-changed spec/DEC files."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    specs = load_all_specs(root, docs_dir)
    decisions = parse_decisions_log(root, docs_dir)
    nodes = load_dag_nodes(root, docs_dir)
    seeds = tuple(s.strip() for s in args.ids if s.strip())
    base_ref = str(getattr(args, "base", "") or "").strip()
    report = compute_impact(
        root,
        docs_dir,
        specs=specs,
        decisions=decisions,
        nodes=nodes,
        explicit_seeds=seeds,
        base_ref=base_ref,
    )
    if args.json:
        json.dump(report.to_dict(), out, indent=2)
        out.write("\n")
    elif args.plain:
        for sp in report.impacted_specs:
            out.write(f"spec\t{sp}\n")
        for dn in report.impacted_dag_nodes:
            out.write(f"dag\t{dn}\n")
        for fm in report.formal_models:
            out.write(f"model\t{fm}\n")
        for site in report.governing_sites:
            out.write(f"code\t{site.rel_path}:{site.line}\t{','.join(site.ids)}\n")
    else:
        if not report.seed_ids:
            out.write("No Git-modified specs/decisions or seed IDs detected (blast radius empty).\n")
        else:
            out.write(
                f"Impact from {', '.join(report.seed_ids)}:\n"
                f"  Changed items:      {', '.join(report.changed_items) or 'none'}\n"
                f"  Impacted specs:     {', '.join(report.impacted_specs) or 'none'}\n"
                f"  Impacted DAG nodes: {', '.join(report.impacted_dag_nodes) or 'none'}\n"
                f"  Formal models:      {', '.join(report.formal_models) or 'none'}\n"
                f"  Code/test sites:    {len(report.governing_sites)}\n"
            )
    return 0


def cmd_ack(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Promote specs or clear `suspect` status on re-aligned specs and DAG nodes."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)
    target_ids = set(s.strip() for s in args.ids if s.strip())
    if not args.all and not target_ids:
        raise SpecctlError(
            "no target IDs supplied to 'ack'",
            why="Name each SPEC or DAG node you re-aligned and reviewed (--all acknowledges "
            "every suspect item at once).",
            next_cmd=f"{_SCRIPT_PATH} ack SPEC-NNNN T-NNN --promote-status approved --root .",
        )
    ack_filter = {"*"} if args.all else target_ids
    target_dag_status = NodeStatus(str(args.dag_status).strip() or NodeStatus.PENDING.value)
    if target_dag_status not in ACK_DAG_TARGETS:
        raise SpecctlError(
            f"'ack' cannot move suspect DAG nodes to '{target_dag_status}'",
            why="A suspect node reaches done only after its gates re-run.",
            next_cmd=f"{_SCRIPT_PATH} transition <ID> in_progress --root .",
        )
    if args.delta and target_dag_status != NodeStatus.PENDING:
        raise SpecctlError(
            "--delta re-queues work as pending delta nodes, so it cannot go with --dag-status",
            next_cmd=f"{_SCRIPT_PATH} ack <IDs> --promote-status approved --delta --root .",
        )

    with workspace_lock(root, dry_run=dry_run):
        specs = load_all_specs(root, docs_dir)
        nodes = load_dag_nodes(root, docs_dir)
        promoted_specs: list[str] = []
        cleared_nodes: list[str] = []

        target_spec_status = str(args.promote_status).strip() if args.promote_status else ""
        promotions: list[tuple[SpecDoc, str]] = []
        for doc in specs:
            if "*" not in ack_filter and doc.doc_id not in ack_filter:
                continue
            if doc.status == "suspect":
                promotions.append((doc, target_spec_status or "approved"))
            elif target_spec_status and "*" not in ack_filter and doc.status != target_spec_status:
                promotions.append((doc, target_spec_status))

        # Check every promotion before writing any, so a refusal leaves no spec half-promoted.
        dec_by_id = {d.dec_id: d for d in parse_decisions_log(root, docs_dir)}
        blockers = [
            f"{doc.doc_id} -> {new_st}: {problem}"
            for doc, new_st in promotions
            for problem in _approval_blockers(root, doc, new_st, dec_by_id)
        ]
        if blockers:
            raise SpecctlError(
                f"cannot promote: {len(blockers)} problem(s): " + "; ".join(blockers[:8])
                + ("; ..." if len(blockers) > 8 else ""),
                why="A spec is promoted only after its template text and open markers are "
                "replaced, and approved only under decisions the user has accepted.",
                next_cmd=f"Fix the listed lines, or ask the user to accept the decision: "
                f"{_SCRIPT_PATH} resolve DEC-NNNN --status accepted --root .",
            )
        oversize = [
            (doc, overrun)
            for doc, new_st in promotions
            if new_st == "approved" and (overrun := _size_overrun(root, doc))
        ]
        size_reason = str(getattr(args, "allow_oversize", "") or "").strip()
        if oversize and not size_reason:
            raise SpecctlError(
                "cannot approve: " + "; ".join(f"{doc.doc_id}: {overrun}" for doc, overrun in oversize),
                why="An oversized spec slows every review, re-alignment, and handoff.",
                next_cmd="Cut items that fail the admission test or split the capability; if the user "
                'accepts the size, rerun with --allow-oversize "<reason>".',
            )
        for doc, _ in oversize:
            _record_size_waiver(root, doc, size_reason, dry_run=dry_run)
        for doc, new_st in promotions:
            if update_frontmatter_status(root, root / doc.rel_path, new_st, dry_run=dry_run):
                promoted_specs.append(doc.doc_id)

        updated_nodes: list[DagNode] = []
        dag_changed = False
        date_str = today_utc()
        acked = [
            n for n in nodes if ("*" in ack_filter or n.node_id in ack_filter) and n.status == NodeStatus.SUSPECT
        ]
        acked_ids = {n.node_id for n in acked}
        delta_ids = _delta_ids(acked, nodes) if args.delta else {}
        kept_done: list[str] = []
        for n in nodes:
            if n.node_id in acked_ids:
                cleared_nodes.append(n.node_id)
                dag_changed = True
                rq = n.requeue
                if args.delta and rq is not None and rq.was == NodeStatus.DONE.value:
                    # Finished work stays finished; a delta node carries only what changed.
                    why = (
                        f"{delta_ids[n.node_id]} applies {', '.join(rq.decisions)}"
                        if n.node_id in delta_ids
                        else "only work it builds on changed, and the next gate runs re-test it"
                    )
                    kept_done.append(n.node_id)
                    updated_nodes.append(dataclasses.replace(
                        n,
                        status=NodeStatus.DONE,
                        requeue=None,
                        updated=date_str,
                        notes=(*n.notes, f"{date_str}: acknowledged; stays done: {why}"),
                    ))
                    continue
                updated_nodes.append(
                    _moved_node(
                        n,
                        target_dag_status,
                        notes=(*n.notes, f"{date_str}: acknowledged -> {target_dag_status}"),
                        date_str=date_str,
                    )
                )
            else:
                updated_nodes.append(n)
        if delta_ids:
            updated_nodes = _with_delta_nodes(updated_nodes, {n.node_id: n for n in acked}, delta_ids, date_str)

        if dag_changed:
            save_dag_nodes(root, docs_dir, updated_nodes, dry_run=dry_run)
            nodes = updated_nodes
        # Re-aligned specs can gain items: list those no DAG node delivers yet, with a command each.
        approved_ids = [d.doc_id for d, st in promotions if st in ("approved", "implemented")]
        plan_cmds = _plan_commands(_unplanned_items(specs, nodes, approved_ids), nodes)

        implemented: list[str] = []
        if dry_run:
            err.write(
                f"[DRY-RUN] Would update {len(promoted_specs)} spec(s) and clear "
                f"{len(cleared_nodes)} suspect DAG node(s).\n"
            )
        else:
            # A re-approved spec whose work is still finished and covered (for example after
            # a decision that touched only an assumption) goes straight back to implemented.
            reapproved = [d.doc_id for d, st in promotions if st == "approved" and d.doc_id in promoted_specs]
            if reapproved:
                implemented = _promote_finished_specs(
                    root, _load_audit_context(root, docs_dir), nodes, reapproved
                )
            _write_generated_views(root, docs_dir, nodes)

    if args.json:
        payload: dict[str, object] = {
            "dry_run": dry_run,
            "promoted_specs": promoted_specs,
            "cleared_dag_nodes": cleared_nodes,
        }
        if implemented:
            payload["implemented_specs"] = implemented
        if kept_done:
            payload["kept_done"] = kept_done
            payload["deltas"] = delta_ids
        if plan_cmds:
            payload["unplanned"] = plan_cmds
        json.dump(payload, out, indent=2)
        out.write("\n")
    elif args.plain:
        for sp in promoted_specs:
            out.write(f"spec\t{sp}\n")
        for dn in cleared_nodes:
            out.write(f"dag\t{dn}\n")
        for sp in implemented:
            out.write(f"implemented\t{sp}\n")
        for orig, delta in delta_ids.items():
            out.write(f"delta\t{orig}\t{delta}\n")
        for cmd in plan_cmds:
            out.write(f"unplanned\t{cmd['spec']}\t{','.join(cmd['items'])}\t{cmd['command']}\n")
    else:
        impl_part = f"; {', '.join(implemented)} now implemented" if implemented else ""
        out.write(
            f"Acknowledged ({len(promoted_specs)} spec(s) updated, "
            f"{len(cleared_nodes)} DAG node(s) cleared){impl_part}.\n"
        )
        for orig in kept_done:
            out.write(
                f"{orig} stays done; {delta_ids[orig]} carries the change.\n" if orig in delta_ids
                else f"{orig} stays done; only work it builds on changed.\n"
            )
        for cmd in plan_cmds:
            out.write(
                f"{cmd['spec']}: no DAG node delivers {', '.join(cmd['items'])}. Plan them; for example, "
                "with --targets added so the node can run beside other slices:\n"
            )
            out.write(f"  {cmd['command']}\n")
    return 0


def _delta_ids(acked: Sequence[DagNode], nodes: Sequence[DagNode]) -> dict[str, str]:
    """Pick a new node ID for each finished node whose own items an accepted decision changed."""
    taken = [n.node_id for n in nodes]
    out: dict[str, str] = {}
    for n in acked:
        rq = n.requeue
        if rq is not None and rq.was == NodeStatus.DONE.value and rq.items:
            out[n.node_id] = _next_dag_id(taken, n.kind, n.title)
            taken.append(out[n.node_id])
    return out


def _with_delta_nodes(
    nodes: Sequence[DagNode], originals: Mapping[str, DagNode], delta_ids: Mapping[str, str], date_str: str
) -> list[DagNode]:
    """Add one delta node per kept-done node, and make later work wait for it.

    A delta inherits its original's targets, kind, and tier, and governs only the changed
    items. It waits for the deltas of its original's blockers and for blockers not done;
    any unfinished node that waited for an original now waits for its delta too.
    """
    status = {n.node_id: n.status for n in nodes}
    finished = (NodeStatus.DONE, NodeStatus.SKIPPED)
    out: list[DagNode] = []
    for n in nodes:
        waits = [delta_ids[b] for b in n.blocked_by if b in delta_ids and delta_ids[b] not in n.blocked_by]
        out.append(
            dataclasses.replace(n, blocked_by=(*n.blocked_by, *waits)) if waits and n.status not in finished else n
        )
    for orig_id, delta_id in delta_ids.items():
        orig = originals[orig_id]
        rq = orig.requeue
        assert rq is not None  # _delta_ids picked only re-queued nodes
        blocked = [delta_ids.get(b, b) for b in orig.blocked_by if b in delta_ids or status.get(b) not in finished]
        out.append(DagNode(
            node_id=delta_id,
            kind=orig.kind,
            title=_clip(f"Apply {', '.join(rq.decisions)} to {orig_id}: {orig.title}", 120),
            status=NodeStatus.PENDING,
            tier=orig.tier,
            governing=rq.items,
            blocked_by=tuple(dict.fromkeys(blocked)),
            targets=orig.targets,
            verify_cmd=orig.verify_cmd,
            notes=(f"{date_str}: delta of {orig_id} for {', '.join(rq.decisions)}",),
            updated=date_str,
            milestone=orig.milestone,
            priority=orig.priority,
            requeue=Requeue(rq.decisions, rq.items, f"delta of {orig_id}", rq.at),
        ))
    return out


def _unplanned_items(
    specs: Sequence[SpecDoc], nodes: Sequence[DagNode], spec_ids: Iterable[str]
) -> list[tuple[SpecDoc, list[NormativeItem]]]:
    """Return REQ and INV items no live DAG node governs, for named specs that already have DAG work.

    A spec with no DAG work at all is still waiting for its first plan, which `status`
    routes separately.
    """
    live = [n for n in nodes if n.status != NodeStatus.SKIPPED]
    lookup = _SpecLookup.of(specs)
    work = lookup.work_by_spec(live)
    governed = {item for n in live for item in lookup.items_for(n)}
    found: list[tuple[SpecDoc, list[NormativeItem]]] = []
    for spec_id in dict.fromkeys(spec_ids):
        doc = lookup.by_id.get(spec_id)
        if doc is None or spec_id not in work:
            continue
        missing = [it for it in doc.items if it.kind in ("REQ", "INV") and it.item_id not in governed]
        if missing:
            found.append((doc, missing))
    return found


def _plan_commands(
    unplanned: Sequence[tuple[SpecDoc, Sequence[NormativeItem]]], nodes: Sequence[DagNode]
) -> list[dict[str, str | list[str]]]:
    """Suggest one runnable `dag-add` per spec for its unplanned items, with IDs that do not collide."""
    taken = [n.node_id for n in nodes]
    out: list[dict[str, str | list[str]]] = []
    for doc, items in unplanned:
        more = f" and {len(items) - 1} more" if len(items) > 1 else ""
        title = f"{doc.capability}: {items[0].title}{more}"
        node_id = _next_dag_id(taken, NodeKind.CODE, title)
        taken.append(node_id)
        ids = [it.item_id for it in items]
        out.append({
            "spec": doc.doc_id,
            "items": ids,
            "command": f"{_SCRIPT_PATH} dag-add --id {node_id} --kind code --title {shlex.quote(title)} "
            f"--gov {','.join(ids)} --root .",
        })
    return out


# ---------------------------------------------------------------------------
# Work Breakdown DAG Engine (`dag-add`, `next`, `transition`, `render`)
# ---------------------------------------------------------------------------

_KIND_PREFIX: Final[Mapping[NodeKind, str]] = {
    NodeKind.SPIKE: "K",
    NodeKind.SPEC: "S",
    NodeKind.FORMAL: "M",
    NodeKind.BRAKE: "B",
    NodeKind.CODE: "T",
    NodeKind.REVIEW: "R",
}


def find_graph_cycles(edges: Mapping[str, Sequence[str]]) -> list[tuple[str, ...]]:
    """Return any directed cycles in `node -> prerequisites` adjacency map."""
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[tuple[str, ...]] = []

    for start in sorted(edges.keys()):
        if state.get(start, 0) != 0:
            continue
        # Iterative DFS to avoid Python recursion limit on large graphs.
        frames: list[tuple[str, int]] = [(start, 0)]
        state[start] = 1
        stack.append(start)
        while frames:
            node, idx = frames[-1]
            neighbors = edges.get(node, ())
            if idx < len(neighbors):
                frames[-1] = (node, idx + 1)
                nxt = neighbors[idx]
                nxt_state = state.get(nxt, 0)
                if nxt_state == 1:
                    cyc_start = stack.index(nxt)
                    cycles.append((*stack[cyc_start:], nxt))
                elif nxt_state == 0 and nxt in edges:
                    state[nxt] = 1
                    stack.append(nxt)
                    frames.append((nxt, 0))
            else:
                state[node] = 2
                stack.pop()
                frames.pop()
    return cycles


def _target_glob(target: str) -> tuple[str, ...]:
    """Return the glob segments a target claims: every path it matches, and their subtrees.

    This is the helmdesk path-claim rule (its REQ-iss-0003). Each target behaves as if it
    ended in `/**`, so `src/auth` holds `src/auth/token.go` and `services/*/handlers`
    holds `services/api/handlers/user.go`. `*` matches within one segment and `**`
    matches zero or more segments.
    """
    text = target.strip().removeprefix("./").strip("/")
    segments = tuple(s for s in text.split("/") if s not in ("", "."))
    if not segments:
        return ("**",)
    return segments if segments[-1] == "**" else (*segments, "**")


def _wildcard_match_table(a: Sequence[str], b: Sequence[str], star: str, same: Callable[[str, str], bool]) -> bool:
    """Return True if two token patterns share a match, where `star` matches any token run."""
    rows, cols = len(a), len(b)
    # ok[i][j]: a[i:] and b[j:] can produce a common sequence.
    ok = [[False] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows, -1, -1):
        for j in range(cols, -1, -1):
            if i == rows and j == cols:
                ok[i][j] = True
            elif i < rows and a[i] == star:
                ok[i][j] = ok[i + 1][j] or (j < cols and ok[i][j + 1])
            elif j < cols and b[j] == star:
                ok[i][j] = ok[i][j + 1] or (i < rows and ok[i + 1][j])
            elif i < rows and j < cols:
                ok[i][j] = same(a[i], b[j]) and ok[i + 1][j + 1]
    return ok[0][0]


def _segment_overlap(a: str, b: str) -> bool:
    """Return True if two path segments, each with `*` wildcards, match a common name."""
    return _wildcard_match_table(list(a), list(b), "*", str.__eq__)


def _globs_overlap(a: Sequence[str], b: Sequence[str]) -> bool:
    """Return True if two segment globs (`*` within a segment, `**` across segments) share a path."""
    return _wildcard_match_table(a, b, "**", _segment_overlap)


def _paths_overlap(globs_a: Sequence[str], globs_b: Sequence[str]) -> bool:
    """Return True if a glob or path in one list can name a path that one in the other names.

    An empty list names no path; `_claim_globs` turns an untargeted node into its claim.
    """
    parsed_b = [_target_glob(g) for g in globs_b if g.strip()]
    return any(_globs_overlap(_target_glob(a), gb) for a in globs_a if a.strip() for gb in parsed_b)


def _canonical_target(raw: str) -> str:
    """Return `raw` as a canonical target, or "" when no project path can match it.

    A leading `./` and a trailing `/` are dropped. An absolute path, an empty segment,
    and a `.` or `..` segment make it invalid. helmdesk applies the same rule.
    """
    text = raw.strip()
    canonical = text.removeprefix("./").rstrip("/")
    if text.startswith("/") or any(s in ("", ".", "..") for s in canonical.split("/")):
        return ""
    return canonical


def _parse_targets(raw: str) -> tuple[str, ...]:
    """Parse `--targets` into canonical globs that helmdesk can claim as written."""
    canonical: list[str] = []
    for target in _parse_yaml_list_or_scalar(raw):
        text = _canonical_target(target)
        if not text:
            raise SpecctlError(
                f"invalid target '{target}'",
                why="A target is a path or glob relative to the project root, such as src/auth "
                "or src/**/*.go, with no empty, '.', or '..' segment.",
                next_cmd=f"{_SCRIPT_PATH} dag-add ... --targets src/auth --root .",
            )
        canonical.append(text)
    return tuple(canonical)


@dataclass(slots=True, frozen=True)
class _SpecLookup:
    """SPEC documents indexed by ID and by item ID, built once per command."""

    by_id: Mapping[str, SpecDoc]
    by_item: Mapping[str, SpecDoc]

    @classmethod
    def of(cls, specs: Sequence[SpecDoc]) -> "_SpecLookup":
        caps = [d for d in specs if d.kind == "SPEC"]
        return cls(
            by_id={d.doc_id: d for d in caps},
            by_item={it.item_id: d for d in caps for it in d.items},
        )

    def specs_for(self, node: DagNode) -> list[SpecDoc]:
        """Return the specs `node` governs, through a whole-spec or an item reference."""
        matched: dict[str, SpecDoc] = {}
        for ref in node.governing:
            sp = self.by_id.get(ref) or self.by_item.get(ref)
            if sp is not None:
                matched[sp.doc_id] = sp
        return list(matched.values())

    def named_items(self, node: DagNode, kinds: tuple[str, ...] = ("REQ", "INV")) -> list[NormativeItem]:
        """Return the items `node`'s `--gov` names, in that order, for its handoff and brief.

        A whole-spec ref expands to the spec's `kinds` items only when the node names none of
        that spec's items. Next to named items it only says which spec governs: expanding it
        would bury the node's own contract under every other item of the spec.
        """
        named_specs = {self.by_item[ref].doc_id for ref in node.governing if ref in self.by_item}
        picked: dict[str, NormativeItem] = {}
        for ref in node.governing:
            if (sp := self.by_id.get(ref)) is not None:
                if sp.doc_id not in named_specs:
                    for it in sp.items:
                        if it.kind in kinds:
                            picked.setdefault(it.item_id, it)
            elif (owner := self.by_item.get(ref)) is not None:
                picked.setdefault(ref, next(it for it in owner.items if it.item_id == ref))
        return list(picked.values())

    def items_for(self, node: DagNode) -> set[str]:
        """Return the REQ/INV IDs `node` delivers; `--gov SPEC-NNNN` covers every one of them."""
        delivered = set(node.governing)
        for ref in node.governing:
            sp = self.by_id.get(ref)
            if sp is not None:
                delivered.update(it.item_id for it in sp.items if it.kind in ("REQ", "INV"))
        return delivered

    def work_by_spec(self, nodes: Sequence[DagNode]) -> dict[str, list[DagNode]]:
        """Map each SPEC ID to the DAG nodes that govern it."""
        work: dict[str, list[DagNode]] = {}
        for n in nodes:
            for sp in self.specs_for(n):
                work.setdefault(sp.doc_id, []).append(n)
        return work


def _governing_specs_for_node(
    node: DagNode,
    specs: Sequence[SpecDoc],
) -> list[SpecDoc]:
    return _SpecLookup.of(specs).specs_for(node)


def _unsettled_governing_specs(node: DagNode, lookup: _SpecLookup) -> list[str]:
    """Return the IDs of specs `node` governs that are not yet approved or implemented."""
    return [s.doc_id for s in lookup.specs_for(node) if s.status not in ("approved", "implemented")]


def _finished_specs(ctx: "_AuditContext", nodes: Sequence[DagNode], candidates: Iterable[str]) -> list[SpecDoc]:
    """Return the `approved` candidates whose DAG work is all done or skipped and fully covered.

    A spec needs at least one governing node: a spec planned without nodes is promoted by
    hand with `ack --promote-status implemented`.
    """
    lookup = _SpecLookup.of(ctx.specs)
    work = lookup.work_by_spec(nodes)
    finished: list[SpecDoc] = []
    for spec_id in dict.fromkeys(candidates):
        doc = lookup.by_id.get(spec_id)
        if doc is None or doc.status != "approved" or not work.get(spec_id):
            continue
        if any(n.status not in (NodeStatus.DONE, NodeStatus.SKIPPED) for n in work[spec_id]):
            continue
        if not _coverage_gaps(ctx, doc):
            finished.append(doc)
    return finished


def _promote_finished_specs(
    root: pathlib.Path, ctx: "_AuditContext", nodes: Sequence[DagNode], candidates: Iterable[str]
) -> list[str]:
    """Mark `implemented` each candidate spec that `_finished_specs` accepts; return their IDs.

    `ctx` is loaded before the caller writes anything, so an unreadable workspace stops
    the command before the DAG changes.
    """
    return [
        doc.doc_id
        for doc in _finished_specs(ctx, nodes, candidates)
        if update_frontmatter_status(root, root / doc.rel_path, "implemented", dry_run=False)
    ]


def _has_completed_formal_model(
    node: DagNode,
    nodes: Sequence[DagNode],
    specs: Sequence[SpecDoc],
    lookup: _SpecLookup | None = None,
) -> bool:
    """Check whether a formal-tier code node has at least one `done` formal model node."""
    lk = lookup or _SpecLookup.of(specs)
    gov_specs = lk.specs_for(node)
    needs_formal = node.tier == VerificationTier.FORMAL or any(
        s.tier == VerificationTier.FORMAL.value for s in gov_specs
    )
    if not needs_formal:
        return True
    target_spec_ids = {s.doc_id for s in gov_specs}
    target_refs = set(node.governing) | target_spec_ids
    for candidate in nodes:
        if candidate.kind != NodeKind.FORMAL or candidate.status != NodeStatus.DONE:
            continue
        cand_specs = {s.doc_id for s in lk.specs_for(candidate)}
        if (set(candidate.governing) | cand_specs) & target_refs:
            return True
    return False


def _critical_path_info(
    nodes: Sequence[DagNode],
) -> tuple[dict[str, int], dict[str, int], list[str]]:
    """Compute remaining critical-path depth, blocked descendant counts, and longest unfinished chain."""
    unfinished = {n.node_id: n for n in nodes if n.status not in (NodeStatus.DONE, NodeStatus.SKIPPED)}
    children: dict[str, list[str]] = {nid: [] for nid in unfinished}
    for nid, node in unfinished.items():
        for dep in node.blocked_by:
            if dep in unfinished:
                children[dep].append(nid)

    depth_memo: dict[str, int] = {}
    next_hop: dict[str, str] = {}
    visiting: set[str] = set()

    def depth_of(nid: str) -> int:
        if nid in depth_memo:
            return depth_memo[nid]
        if nid in visiting:
            return 1
        visiting.add(nid)
        best_child = ""
        best_depth = 0
        for ch in children.get(nid, ()):
            d = depth_of(ch)
            if d > best_depth:
                best_depth = d
                best_child = ch
        visiting.discard(nid)
        depth_memo[nid] = 1 + best_depth
        if best_child:
            next_hop[nid] = best_child
        return depth_memo[nid]

    desc_memo: dict[str, frozenset[str]] = {}

    def desc_of(nid: str) -> frozenset[str]:
        if nid in desc_memo:
            return desc_memo[nid]
        if nid in visiting:
            return frozenset()
        visiting.add(nid)
        acc: set[str] = set()
        for ch in children.get(nid, ()):
            acc.add(ch)
            acc.update(desc_of(ch))
        visiting.discard(nid)
        res = frozenset(acc)
        desc_memo[nid] = res
        return res

    depths = {nid: depth_of(nid) for nid in unfinished}
    desc_counts = {nid: len(desc_of(nid)) for nid in unfinished}

    best_start = ""
    best_key = (-1, -1)
    for nid in unfinished:
        cand = (depths[nid], desc_counts[nid])
        if cand > best_key:
            best_key = cand
            best_start = nid
    chain: list[str] = []
    seen_chain: set[str] = set()
    cur = best_start
    while cur and cur not in seen_chain:
        seen_chain.add(cur)
        chain.append(cur)
        cur = next_hop.get(cur, "")
    return depths, desc_counts, chain


def compute_ready_nodes(
    nodes: Sequence[DagNode],
    specs: Sequence[SpecDoc],
    *,
    docs_rel: str,
    kind_filter: str = "",
    milestone_filter: str = "",
    wave_only: bool = False,
) -> list[DagNode]:
    """Return unblocked `pending` DAG nodes ordered by priority/milestone/critical-path (or a disjoint wave).

    `docs_rel` is the docs directory relative to the root; untargeted spec, formal, and
    brake nodes claim paths inside it.
    """
    by_id = {n.node_id: n for n in nodes}
    lookup = _SpecLookup.of(specs)
    depths, desc_counts, _ = _critical_path_info(nodes)

    def has_suspect_ancestor(nid: str) -> bool:
        seen: set[str] = set()
        stack = list(by_id[nid].blocked_by) if nid in by_id else []
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            anc = by_id.get(cur)
            if anc is None:
                continue
            if anc.status == NodeStatus.SUSPECT:
                return True
            stack.extend(anc.blocked_by)
        return False

    ready_indexed: list[tuple[int, DagNode]] = []
    for orig_idx, n in enumerate(nodes):
        if n.status != NodeStatus.PENDING:
            continue
        if kind_filter and n.kind.value != kind_filter:
            continue
        if milestone_filter and n.milestone != milestone_filter:
            continue
        if any(
            by_id.get(dep) is None or by_id[dep].status != NodeStatus.DONE
            for dep in n.blocked_by
        ):
            continue
        if has_suspect_ancestor(n.node_id):
            continue
        if n.kind not in (NodeKind.SPEC, NodeKind.SPIKE) and _unsettled_governing_specs(n, lookup):
            continue
        if n.kind == NodeKind.CODE and not _has_completed_formal_model(n, nodes, specs, lookup):
            continue
        ready_indexed.append((orig_idx, n))

    ready_indexed.sort(
        key=lambda pair: (
            pair[1].priority,
            0 if pair[1].milestone else 1,
            pair[1].milestone,
            -depths.get(pair[1].node_id, 1),
            -desc_counts.get(pair[1].node_id, 0),
            pair[0],
        )
    )
    ready = [n for _, n in ready_indexed]

    if not wave_only:
        return ready
    return _pick_disjoint(ready, _in_progress_claims(nodes, docs_rel), docs_rel=docs_rel).picked


# Untargeted work of these kinds changes source anywhere, so it holds the whole repo.
_REPO_WIDE_KINDS: Final = frozenset({NodeKind.CODE, NodeKind.REVIEW})
# Docs paths (relative to the docs directory) that an untargeted node of these kinds
# edits, so it holds them: spec work appends decisions, formal work writes models, and
# brake work edits the gates. An untargeted spike works in its own `spikes/` directory.
_KIND_DOCS_CLAIMS: Final[Mapping[NodeKind, tuple[str, ...]]] = {
    NodeKind.SPEC: ("specs", "DECISIONS.md", "decisions"),
    NodeKind.FORMAL: ("specs/*/models",),
    NodeKind.BRAKE: ("gates.json",),
}

# One in-progress claim: the holder (a DAG node ID, or a desk issue) and its globs.
_Claim = tuple[str, tuple[str, ...]]


def _docs_join(docs_rel: str, rel: str) -> str:
    """Return the root-relative path of `rel` inside the docs directory `docs_rel`."""
    return rel if docs_rel in ("", ".") else f"{docs_rel}/{rel}"


def _claim_globs(node: DagNode, docs_rel: str) -> tuple[str, ...]:
    """Return the path globs a node holds while in progress, as helmdesk claims them.

    A node holds its `--targets`. An untargeted `code` or `review` node holds the whole
    repo (`**`); an untargeted spec, formal, or brake node holds the docs it edits
    (`_KIND_DOCS_CLAIMS`); an untargeted spike holds nothing.
    """
    if node.targets:
        return node.targets
    if node.kind in _REPO_WIDE_KINDS:
        return ("**",)
    return tuple(_docs_join(docs_rel, rel) for rel in _KIND_DOCS_CLAIMS.get(node.kind, ()))


def _in_progress_claims(nodes: Sequence[DagNode], docs_rel: str, *, except_id: str = "") -> list[_Claim]:
    """Return the claims of in-progress DAG work, so no new slice is cut on top of it."""
    return [
        (n.node_id, globs)
        for n in nodes
        if n.status == NodeStatus.IN_PROGRESS and n.node_id != except_id and (globs := _claim_globs(n, docs_rel))
    ]


@dataclass(slots=True)
class _ClaimRound:
    """What one disjoint pick took, what the desk refused, and why it stopped early."""

    picked: list[DagNode] = dataclasses.field(default_factory=list)
    refused: dict[str, str] = dataclasses.field(default_factory=dict)
    waiting: list[str] = dataclasses.field(default_factory=list)  # skipped: overlaps held work
    stopped: str = ""


def _maximize_wave_order(
    ready: Sequence[DagNode], held: Sequence[_Claim], docs_rel: str
) -> list[DagNode]:
    """Within each equal-(priority, milestone) group, prefer min-overlap order iff it widens the wave."""
    def _sim(cands: Sequence[DagNode], taken: Sequence[_Claim]) -> list[DagNode]:
        picked: list[DagNode] = []
        for c in cands:
            globs = _claim_globs(c, docs_rel)
            others = [paths for holder, paths in taken if holder != c.node_id]
            if any(_paths_overlap(globs, paths) for paths in others) or any(
                _paths_overlap(globs, _claim_globs(p, docs_rel)) for p in picked
            ):
                continue
            picked.append(c)
        return picked

    ordered: list[DagNode] = []
    sim_held: list[_Claim] = list(held)
    idx = 0
    while idx < len(ready):
        key = (ready[idx].priority, 0 if ready[idx].milestone else 1, ready[idx].milestone)
        end = idx + 1
        while end < len(ready) and (
            ready[end].priority, 0 if ready[end].milestone else 1, ready[end].milestone
        ) == key:
            end += 1
        group = list(ready[idx:end])
        default_pick = _sim(group, sim_held)
        if len(group) >= 3:
            globs_list = [_claim_globs(n, docs_rel) for n in group]
            degrees = [
                sum(1 for j, gj in enumerate(globs_list) if j != i and _paths_overlap(gi, gj))
                for i, gi in enumerate(globs_list)
            ]
            min_deg_group = [group[i] for i in sorted(range(len(group)), key=lambda i: (degrees[i], i))]
            min_deg_pick = _sim(min_deg_group, sim_held)
            if len(min_deg_pick) > len(default_pick):
                ordered.extend(min_deg_group)
                sim_held.extend((p.node_id, _claim_globs(p, docs_rel)) for p in min_deg_pick)
                idx = end
                continue
        ordered.extend(group)
        sim_held.extend((p.node_id, _claim_globs(p, docs_rel)) for p in default_pick)
        idx = end
    return ordered


def _pick_disjoint(
    ready: Sequence[DagNode],
    held: Sequence[_Claim],
    *,
    docs_rel: str,
    limit: int | None = None,
    take: Callable[[DagNode], "_DeskReply"] | None = None,
) -> _ClaimRound:
    """Take ready nodes in order, skipping any whose claim overlaps `held` or an earlier pick.

    A claim held under a candidate's own ID does not block it: on a bound desk, `take`
    asks the desk for the node, and the desk refuses it if another agent holds it.
    `take` returns the desk's reply: a refusal skips the node, and any other failure
    stops the round with what was already taken.
    """
    candidates = _maximize_wave_order(ready, held, docs_rel) if limit is None else ready
    rnd = _ClaimRound()
    for cand in candidates:
        globs = _claim_globs(cand, docs_rel)
        others = [paths for holder, paths in held if holder != cand.node_id]
        if any(_paths_overlap(globs, paths) for paths in others) or any(
            _paths_overlap(globs, _claim_globs(p, docs_rel)) for p in rnd.picked
        ):
            rnd.waiting.append(cand.node_id)
            continue
        if limit is not None and len(rnd.picked) >= limit:
            continue
        if take is not None and not rnd.stopped:
            reply = take(cand)
            if reply.code in _DESK_REFUSALS:
                rnd.refused[cand.node_id] = reply.message
                continue
            if reply.code != 0:
                rnd.stopped = f"helmdesk could not claim dag:{cand.node_id}: {reply.message}"
        if not rnd.stopped:
            rnd.picked.append(cand)
    return rnd


def _updated_dag_node(
    prior: DagNode,
    args: argparse.Namespace,
    *,
    date_str: str,
    user_notes: tuple[str, ...],
) -> tuple[DagNode, list[str]]:
    """Apply only the `dag-add --update` flags actually given; keep status, append notes."""
    title = str(args.title).strip() if args.title is not None else prior.title
    if not title:
        raise SpecctlError("--title cannot be empty", next_cmd=f"{_SCRIPT_PATH} dag-add --help")
    raw_milestone = getattr(args, "milestone", None)
    raw_priority = getattr(args, "priority", None)
    updated = dataclasses.replace(
        prior,
        kind=NodeKind(str(args.kind)) if args.kind is not None else prior.kind,
        title=title,
        tier=VerificationTier(str(args.tier)) if args.tier is not None else prior.tier,
        governing=_parse_yaml_list_or_scalar(args.gov) if args.gov is not None else prior.governing,
        blocked_by=(
            _parse_yaml_list_or_scalar(args.blocked_by)
            if args.blocked_by is not None
            else prior.blocked_by
        ),
        targets=_parse_targets(args.targets) if args.targets is not None else prior.targets,
        verify_cmd=str(args.verify_cmd).strip() if args.verify_cmd is not None else prior.verify_cmd,
        milestone=str(raw_milestone).strip() if raw_milestone is not None else prior.milestone,
        priority=int(raw_priority) if raw_priority is not None else prior.priority,
        updated=date_str,
    )
    old_d, new_d = prior.to_dict(), updated.to_dict()
    changed = [
        k
        for k in (
            "kind",
            "title",
            "tier",
            "governing",
            "blocked_by",
            "targets",
            "verify_cmd",
            "milestone",
            "priority",
        )
        if old_d.get(k) != new_d.get(k)
    ]
    change_note = (f"{date_str}: dag-add --update changed {', '.join(changed)}",) if changed else ()
    return dataclasses.replace(updated, notes=(*prior.notes, *change_note, *user_notes)), changed


_BARE_DAG_ID_RE: Final = re.compile(r"^[A-Za-z]+-\d+$")
_SPLIT_NOTE_RE: Final = re.compile(r"\b(split|moved to|slice \d+ of|follow-up)\b", re.IGNORECASE)


def cmd_dag_add(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Add a node to `docs/dag.jsonl` (or `--update` one) after verifying DAG acyclicity."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)
    update = bool(args.update)
    explicit_id = str(args.id or "").strip()
    date_str = today_utc()
    user_notes = tuple(f"{date_str}: {n.strip()}" for n in (args.note or ()) if n.strip())

    with workspace_lock(root, dry_run=dry_run):
        nodes = load_dag_nodes(root, docs_dir)
        prior = next((n for n in nodes if n.node_id == explicit_id), None) if explicit_id else None
        if update and prior is None:
            raise SpecctlError(
                f"--update needs the ID of an existing node (got '{explicit_id or '<none>'}')",
                why="--update edits a scheduled node in place; it never creates one.",
                next_cmd=f"{_SCRIPT_PATH} next --root . --json",
            )
        if prior is not None and not update:
            raise SpecctlError(
                f"DAG node '{explicit_id}' already exists",
                why="dag-add never resets a node's status or drops its append-only notes.",
                next_cmd=(
                    f"{_SCRIPT_PATH} dag-add --id {explicit_id} --update --title '...' --root . "
                    f"(or: transition {explicit_id} <status>)"
                ),
            )
        blocks = _parse_yaml_list_or_scalar(args.blocks)
        changed_fields: list[str] = []
        if prior is None:
            if args.kind is None or args.title is None or not str(args.title).strip():
                raise SpecctlError(
                    "dag-add needs --kind and --title to create a node",
                    next_cmd=f"{_SCRIPT_PATH} dag-add --kind code --title 'Implement X' --root .",
                )
            kind = NodeKind(str(args.kind))
            title_text = str(args.title).strip()
            if explicit_id and not _LEDGER_ID_RE.fullmatch(explicit_id):
                raise SpecctlError(
                    f"invalid DAG node ID '{explicit_id}'",
                    why="IDs must match [A-Za-z][A-Za-z0-9_-]{0,31} (e.g., T-001-auth-tokens or T-001).",
                    next_cmd=f"{_SCRIPT_PATH} dag-add --kind {kind} --title {shlex.quote(title_text)} --root .",
                )
            node_id = explicit_id or _next_dag_id((n.node_id for n in nodes), kind, title_text)
            raw_priority = getattr(args, "priority", None)
            new_node = DagNode(
                node_id=node_id,
                kind=kind,
                title=title_text,
                status=NodeStatus.PENDING,
                tier=VerificationTier(str(args.tier or VerificationTier.STANDARD.value)),
                governing=_parse_yaml_list_or_scalar(args.gov or ""),
                blocked_by=_parse_yaml_list_or_scalar(args.blocked_by or ""),
                targets=_parse_targets(args.targets or ""),
                verify_cmd=str(args.verify_cmd or "").strip(),
                notes=user_notes,
                updated=date_str,
                milestone=str(getattr(args, "milestone", None) or "").strip(),
                priority=int(raw_priority) if raw_priority is not None else 1,
            )
        else:
            new_node, changed_fields = _updated_dag_node(
                prior, args, date_str=date_str, user_notes=user_notes
            )
            node_id = new_node.node_id
            kind = new_node.kind
        blocked_by = new_node.blocked_by

        replaced = False
        updated_nodes: list[DagNode] = []
        for existing in nodes:
            if existing.node_id == node_id:
                updated_nodes.append(new_node)
                replaced = True
            elif existing.node_id in blocks and node_id not in existing.blocked_by:
                updated_nodes.append(
                    dataclasses.replace(
                        existing,
                        blocked_by=(*existing.blocked_by, node_id),
                        updated=date_str,
                    )
                )
            else:
                updated_nodes.append(existing)
        if not replaced:
            updated_nodes.append(new_node)

        # Check cycles including any forward `--blocks` edges to not-yet-created nodes.
        adj: dict[str, list[str]] = {n.node_id: list(n.blocked_by) for n in updated_nodes}
        for b_target in blocks:
            deps = adj.setdefault(b_target, [])
            if node_id not in deps:
                deps.append(node_id)
        for dep in blocked_by:
            adj.setdefault(dep, [])

        cycles = find_graph_cycles(adj)
        if cycles:
            cyc_str = " -> ".join(cycles[0])
            raise SpecctlError(
                f"adding '{node_id}' creates a dependency cycle ({cyc_str})",
                why="Work Breakdown DAGs must remain strictly acyclic.",
                next_cmd="Remove the circular --blocked-by or --blocks reference.",
            )

        save_dag_nodes(root, docs_dir, updated_nodes, dry_run=dry_run)
        _write_backlog(root, docs_dir, updated_nodes, dry_run=dry_run)
        if dry_run:
            verb = "update" if prior is not None else "write"
            err.write(f"[DRY-RUN] Would {verb} DAG node {node_id} ({kind}).\n")
        if (
            prior is not None
            and user_notes
            and "governing" not in changed_fields
            and prior.governing
            and any(_SPLIT_NOTE_RE.search(n) for n in user_notes)
        ):
            err.write(
                f"warning: '{node_id}' note mentions a split, but --gov was not narrowed "
                f"(still: {', '.join(prior.governing)}); narrow --gov if items moved to follow-up nodes.\n"
            )
        if prior is None and explicit_id and _BARE_DAG_ID_RE.fullmatch(explicit_id) and not args.json and not args.plain:
            suggested = _next_dag_id((n.node_id for n in nodes), kind, new_node.title)
            err.write(f"hint: omit --id on new nodes to auto-generate a descriptive ID (e.g., {suggested}).\n")

    if args.json:
        json.dump(
            {
                "dry_run": dry_run,
                "updated": prior is not None,
                "changed_fields": changed_fields,
                "node": new_node.to_dict(),
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(f"{node_id}\t{kind}\t{new_node.status}\t{new_node.title}\n")
    elif prior is not None:
        what = ", ".join(changed_fields) or "notes only"
        out.write(f"Updated {node_id} ({kind}, {new_node.status}): {what}\n")
    else:
        out.write(f"Scheduled {node_id} ({kind}): {new_node.title}\n")
    return 0


def _plan_gaps(
    specs: Sequence[SpecDoc], nodes: Sequence[DagNode], spec_ids: Sequence[str]
) -> tuple[list[str], list[str]]:
    """Return `(checked_spec_ids, gaps)` for the Work Breakdown plan of the given specs.

    With no `spec_ids`, checks every approved or implemented spec that already has
    DAG nodes, so a spec whose planning has not started yet is not reported.
    """
    live = [n for n in nodes if n.status != NodeStatus.SKIPPED]
    lookup = _SpecLookup.of(specs)
    work_by_spec = lookup.work_by_spec(live)
    if spec_ids:
        unknown = [s for s in spec_ids if s not in lookup.by_id]
        if unknown:
            raise SpecctlError(
                f"unknown SPEC ID(s): {', '.join(unknown)}",
                next_cmd=f"{_SCRIPT_PATH} status --root .",
            )
        scope = [lookup.by_id[s] for s in spec_ids]
    else:
        scope = [
            d
            for d in lookup.by_id.values()
            if d.status in ("approved", "implemented") and d.doc_id in work_by_spec
        ]
    governed_items = {item for n in live for item in lookup.items_for(n)}
    gaps: list[str] = []
    for doc in scope:
        work = work_by_spec.get(doc.doc_id, [])
        gaps.extend(
            f"{item.item_id} ({doc.doc_id}): no DAG node governs it; name it in a node's --gov."
            for item in doc.items
            if item.kind in ("REQ", "INV") and item.item_id not in governed_items
        )
        if doc.tier == VerificationTier.FORMAL.value and not any(n.kind == NodeKind.FORMAL for n in work):
            gaps.append(f"{doc.doc_id} is tier: formal but no 'formal' node models it (SP009 blocks its code).")
        gaps.extend(
            f"{n.node_id} (code, {doc.doc_id}): no --targets, so waves cannot keep it apart from other slices."
            for n in work
            if n.kind == NodeKind.CODE and n.status != NodeStatus.DONE and not n.targets
        )
    return [d.doc_id for d in scope], list(dict.fromkeys(gaps))


def _is_whole_dir_target(target: str) -> bool:
    """Return True when a target looks like a directory prefix rather than a specific file."""
    cleaned = _canonical_target(target)
    if not cleaned or "*" in cleaned or "?" in cleaned or "[" in cleaned:
        return False
    name = pathlib.PurePosixPath(cleaned).name
    return "." not in name


def _plan_parallelism_warnings(nodes: Sequence[DagNode], specs: Sequence[SpecDoc], docs_rel: str) -> list[str]:
    """Warn on coarse multi-package targets and near-linear pending code chains that choke parallel waves."""
    warnings: list[str] = []
    unfinished_code = [
        n for n in nodes if n.kind == NodeKind.CODE and n.status not in (NodeStatus.DONE, NodeStatus.SKIPPED)
    ]
    for n in unfinished_code:
        dir_targets = [t for t in n.targets if _is_whole_dir_target(t)]
        if len(dir_targets) >= 4:
            shown = ", ".join(dir_targets[:4])
            more = f", +{len(dir_targets) - 4}" if len(dir_targets) > 4 else ""
            warnings.append(
                f"{n.node_id} (code): {len(dir_targets)} whole-directory targets ({shown}{more}) block parallel claims; "
                "split interface seams from leaf wiring or use file-level --targets."
            )
    if len(unfinished_code) >= 5:
        code_ids = {n.node_id for n in unfinished_code}
        deps = {n.node_id: [b for b in n.blocked_by if b in code_ids] for n in unfinished_code}
        memo: dict[str, int] = {}

        def _depth(nid: str, visiting: set[str]) -> int:
            if nid in memo:
                return memo[nid]
            if nid in visiting:
                return 1
            visiting.add(nid)
            parents = deps.get(nid, [])
            best = 1 + max((_depth(p, visiting) for p in parents), default=0)
            visiting.remove(nid)
            memo[nid] = best
            return best

        max_depth = max((_depth(n.node_id, set()) for n in unfinished_code), default=0)
        ready_code = compute_ready_nodes(nodes, specs, docs_rel=docs_rel, kind_filter=NodeKind.CODE.value)
        in_prog = sum(1 for n in unfinished_code if n.status == NodeStatus.IN_PROGRESS)
        if len(ready_code) <= 1 and max_depth >= 5:
            state_note = f"{len(ready_code)} ready, {in_prog} in progress" if in_prog else f"{len(ready_code)} ready now"
            warnings.append(
                f"Parallelism: {len(unfinished_code)} unfinished code nodes form a depth-{max_depth} chain with "
                f"{state_note}; split small seam/interface slices from leaf wiring to unlock parallel waves."
            )
    return warnings


def cmd_plan_check(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Report REQ/INV items no DAG node delivers, untargeted code nodes, and unmodeled formal specs."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    specs = load_all_specs(root, docs_dir)
    nodes = load_dag_nodes(root, docs_dir)
    checked, gaps = _plan_gaps(specs, nodes, [str(s) for s in args.spec_ids])
    warnings = _plan_parallelism_warnings(nodes, specs, docs_dir.relative_to(root).as_posix()) if checked else []
    if args.json:
        payload: dict[str, object] = {"ok": not gaps, "checked_specs": checked, "gaps": gaps}
        if warnings:
            payload["warnings"] = warnings
        json.dump(payload, out, indent=2)
        out.write("\n")
    elif args.plain:
        for gap in gaps:
            out.write(f"{gap}\n")
        for warn in warnings:
            out.write(f"WARN\t{warn}\n")
    elif not checked:
        out.write("No approved spec has DAG nodes yet; nothing to check.\n")
    elif gaps:
        out.write(f"Plan check: {len(gaps)} gap(s) in {', '.join(checked)}:\n")
        out.writelines(f"  {gap}\n" for gap in gaps)
        if warnings:
            out.write(f"Warnings ({len(warnings)}):\n")
            out.writelines(f"  {warn}\n" for warn in warnings)
    else:
        out.write(f"Plan check passed for {', '.join(checked)}.\n")
        if warnings:
            out.write(f"Warnings ({len(warnings)}):\n")
            out.writelines(f"  {warn}\n" for warn in warnings)
    return 1 if gaps else 0


def cmd_next(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """List ready-to-execute DAG nodes (or a disjoint-target parallel wave)."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    specs = load_all_specs(root, docs_dir)
    nodes = load_dag_nodes(root, docs_dir)
    ready = compute_ready_nodes(
        nodes,
        specs,
        docs_rel=docs_dir.relative_to(root).as_posix(),
        kind_filter=str(args.kind or ""),
        milestone_filter=str(getattr(args, "milestone", "") or ""),
        wave_only=bool(args.wave),
    )
    if args.json:
        json.dump(
            {
                "wave": bool(args.wave),
                "count": len(ready),
                "nodes": [n.to_dict() for n in ready],
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        for n in ready:
            out.write(f"{n.node_id}\t{n.kind}\t{n.tier}\t{','.join(n.targets)}\t{n.title}\n")
    else:
        if not ready:
            out.write("No unblocked ready nodes in DAG.\n")
        else:
            mode = "Disjoint parallel wave" if args.wave else "Ready frontier"
            out.write(f"{mode} ({len(ready)} node(s)):\n")
            for n in ready:
                tgt = f" [{', '.join(n.targets)}]" if n.targets else ""
                out.write(f"  {n.node_id} ({n.kind}, {n.tier}): {n.title}{tgt}\n")
    return 0


def _node_relevant_sp004_ids(
    node: DagNode,
    nodes: Sequence[DagNode],
    specs: Sequence[SpecDoc],
) -> set[str]:
    """Compute governing specs/items/decisions and ancestor DAG nodes in scope for `node`."""
    spec_by_id = {d.doc_id: d for d in specs}
    item_to_spec = {it.item_id: d.doc_id for d in specs for it in d.items}
    node_by_id = {n.node_id: n for n in nodes}

    relevant: set[str] = {node.node_id}
    spec_queue: list[str] = []
    for ref in node.governing:
        relevant.add(ref)
        owner = item_to_spec.get(ref)
        if owner:
            relevant.add(owner)
            spec_queue.append(owner)
        elif ref in spec_by_id:
            spec_queue.append(ref)

    seen_specs: set[str] = set()
    while spec_queue:
        sp_id = spec_queue.pop()
        if sp_id in seen_specs:
            continue
        seen_specs.add(sp_id)
        doc = spec_by_id.get(sp_id)
        if doc is None:
            continue
        for up in (*doc.depends_on, *doc.governed_by):
            relevant.add(up)
            up_owner = item_to_spec.get(up)
            if up_owner:
                relevant.add(up_owner)
                spec_queue.append(up_owner)
            elif up in spec_by_id:
                spec_queue.append(up)
        if doc.governing:
            relevant.add(doc.governing)
            spec_queue.append(doc.governing)

    anc_stack = list(node.blocked_by)
    seen_anc: set[str] = set()
    while anc_stack:
        anc_id = anc_stack.pop()
        if anc_id in seen_anc:
            continue
        seen_anc.add(anc_id)
        relevant.add(anc_id)
        anc = node_by_id.get(anc_id)
        if anc is not None:
            anc_stack.extend(anc.blocked_by)

    return relevant


def _sp004_finding_in_scope(finding: Finding, relevant_ids: frozenset[str]) -> bool:
    """Return True if an SP004 suspect finding should block a node from transitioning to `done`."""
    dag_m = re.search(r"DAG node '([^']+)'", finding.message)
    if dag_m:
        return dag_m.group(1) in relevant_ids
    tokens = set(_ID_TOKEN_RE.findall(finding.message))
    if not tokens:
        return True
    return bool(tokens & relevant_ids)


# Node kinds whose `done` claims built, checked work: a gate run with no `docs/gates.json`
# commands proves nothing for them. Spikes run only their own verify_cmd, and spec nodes
# finish when their spec is approved.
_GATED_KINDS: Final = frozenset({NodeKind.CODE, NodeKind.REVIEW, NodeKind.FORMAL, NodeKind.BRAKE})
_GATE_STAGES: Final = ("fast", "lint", "typecheck", "test", "coverage", "proof_gate")


def _load_gates_config(root: pathlib.Path, docs_dir: pathlib.Path) -> dict[str, object]:
    """Return `gates.json` as a dict, or `{}` when it is absent or not a JSON object.

    Raises SpecctlError on malformed JSON or an unreadable file, so a command that runs
    or enforces gates never silently skips them.
    """
    gates_file = docs_dir / "gates.json"
    if not (gates_file.exists() or gates_file.is_symlink()):
        return {}
    try:
        cfg = json.loads(safe_read_text(root, gates_file))
    except json.JSONDecodeError as exc:
        rel = gates_file.relative_to(root).as_posix()
        raise SpecctlError(f"malformed JSON in {rel}", why=str(exc)) from exc
    return cfg if isinstance(cfg, dict) else {}


def _gates_config_or_empty(root: pathlib.Path, docs_dir: pathlib.Path) -> dict[str, object]:
    """Read `gates.json` for a read-only summary, treating an unreadable file as empty."""
    try:
        return _load_gates_config(root, docs_dir)
    except SpecctlError:
        return {}


def _gate_commands(cfg: Mapping[str, object]) -> dict[str, list[str]]:
    """Return each gate stage's non-blank commands; stages with none are left out."""
    raw = cfg.get("commands", {})
    if not isinstance(raw, dict):
        return {}
    found: dict[str, list[str]] = {}
    for stage in _GATE_STAGES:
        listed = raw.get(stage, [])
        cmds = [c.strip() for c in listed if isinstance(c, str) and c.strip()] if isinstance(listed, list) else []
        if cmds:
            found[stage] = cmds
    return found


_PROFILE_STAGES: Final[Mapping[str, tuple[str, ...]]] = {
    "fast": ("fast", "lint", "typecheck"),
    "full": ("fast", "lint", "typecheck", "test", "coverage", "proof_gate"),
    "none": (),
}

_SKILLS_DIR: Final = pathlib.Path(_SCRIPT_PATH).parents[2]
# Gate commands may start with one of these aliases, so gates.json names no install path.
_GATE_ALIASES: Final[Mapping[str, pathlib.Path]] = {
    "@specctl": pathlib.Path(_SCRIPT_PATH),
    "@doc_lint": _SKILLS_DIR / "tech-docs" / "scripts" / "doc_lint.py",
    "@diagram_lint": _SKILLS_DIR / "tech-docs" / "scripts" / "diagram_lint.py",
    "@proof_gate": _SKILLS_DIR / "formal-verification" / "scripts" / "proof_gate.py",
}


def _gate_argv(raw_argv: Sequence[str], root: pathlib.Path) -> list[str]:
    """Resolve a gate command's alias and, for an aliased lint, expand its file globs.

    Gates run without a shell, so `@doc_lint docs/specs/*/spec.md` would otherwise pass
    the pattern itself. A pattern that matches nothing stays as written, so the linter
    reports it as an unreadable file.
    """
    alias = _GATE_ALIASES.get(raw_argv[0])
    if alias is None:
        return [os.path.expanduser(tok) for tok in raw_argv]
    if not alias.is_file():
        raise SpecctlError(
            f"gate alias {raw_argv[0]} needs {alias}, which is not installed",
            why="Gate aliases resolve sibling skill scripts (tech-docs, formal-verification) installed beside specs.",
            next_cmd="Install that skill beside specs, or name the script's full path in gates.json.",
        )
    argv = [str(alias)]
    for tok in raw_argv[1:]:
        magic = alias != _GATE_ALIASES["@specctl"] and not tok.startswith("-") and any(c in tok for c in "*?[")
        matches = sorted(p.relative_to(root).as_posix() for p in root.glob(tok)) if magic else []
        argv.extend(matches or [os.path.expanduser(tok)])
    return argv


def _closes_unreviewed_spec(node: DagNode, nodes: Sequence[DagNode], specs: Sequence[SpecDoc]) -> bool:
    """True when `code` node `node` is the last open work of a spec that no `review` node closes.

    Such a spec has no closeout to run the full suite, so its last slice runs it.
    """
    if node.kind != NodeKind.CODE:
        return False
    lookup = _SpecLookup.of(specs)
    work = lookup.work_by_spec(nodes)
    for sp in lookup.specs_for(node):
        peers = work.get(sp.doc_id, [])
        if any(n.kind == NodeKind.REVIEW for n in peers):
            continue
        if all(n.node_id == node.node_id or n.status in (NodeStatus.DONE, NodeStatus.SKIPPED) for n in peers):
            return True
    return False


def _gate_profile(
    node: DagNode, cfg: Mapping[str, object], requested: str = "auto", *, closing: bool = False
) -> str:
    """Resolve the gate profile `transition --run-gates` runs for `node`.

    Spikes are throwaway probes and run only their `verify_cmd` ("none"). Under "auto",
    a `code` node gets "fast" when `slice_gate_profile` is "fast", unless it is `closing`
    (see `_closes_unreviewed_spec`); everything else gets "full".
    """
    if node.kind == NodeKind.SPIKE:
        return "none"
    if requested in ("fast", "full"):
        return requested
    fast = node.kind == NodeKind.CODE and cfg.get("slice_gate_profile") == "fast" and not closing
    return "fast" if fast else "full"


_DOC_LINT_ALIASES: Final = frozenset({"@doc_lint", "@diagram_lint"})


def _is_doc_lint_command(cmd_str: str) -> bool:
    """Return True when `cmd_str` invokes a Markdown doc linter alias."""
    try:
        argv = shlex.split(cmd_str)
    except ValueError:
        return False
    return bool(argv) and argv[0] in _DOC_LINT_ALIASES


def _gate_stage_commands(node: DagNode, cfg: Mapping[str, object], profile: str) -> list[tuple[str, str]]:
    """Return `(stage, command)` pairs in run order: the node's `verify_cmd`, then the profile's stages.

    `code` slices running the `fast` profile skip `@doc_lint` and `@diagram_lint`
    commands because `code` nodes cannot edit `docs/`; `full` runs still lint docs.
    """
    gate_cmds = _gate_commands(cfg)
    stages = [("node.verify_cmd", node.verify_cmd)] if node.verify_cmd else []
    skip_doc_lint = node.kind == NodeKind.CODE and profile == "fast"
    for stage_name in _PROFILE_STAGES[profile]:
        stages.extend(
            (stage_name, cmd)
            for cmd in gate_cmds.get(stage_name, [])
            if not (skip_doc_lint and _is_doc_lint_command(cmd))
        )
    return stages


_PARALLEL_GATE_STAGES: Final = frozenset({"lint", "typecheck", "proof_gate"})


def _is_specctl_verify_command(raw_argv: Sequence[str]) -> bool:
    """Return True when `raw_argv` invokes `@specctl verify` or `@specctl check`."""
    return len(raw_argv) >= 2 and raw_argv[0] == "@specctl" and raw_argv[1] in ("verify", "check")


def _compact_failure_output(stdout: str, stderr: str, *, max_chars: int = 800) -> str:
    """Return a bounded head+tail failure digest preserving both the start and final error lines."""
    parts = [p.strip() for p in (stderr, stdout) if p and p.strip()]
    combined = "\n".join(parts)
    if len(combined) <= max_chars:
        return combined
    head = max_chars // 2 - 50
    tail = max_chars - head
    omitted = len(combined) - head - tail
    return f"{combined[:head]}\n... ({omitted} chars omitted) ...\n{combined[-tail:]}"


def _exec_one_gate(
    stage_name: str, cmd_str: str, argv_cmd: Sequence[str], root: pathlib.Path, timeout_sec: float
) -> tuple[str | None, bool]:
    """Execute one gate command (`shell=False`) and return `(error_message, is_env_error)`."""
    try:
        proc = subprocess.run(
            argv_cmd,
            shell=False,
            cwd=str(root),
            timeout=timeout_sec,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return (
            f"error: gate '{stage_name}' binary '{argv_cmd[0]}' not found on PATH "
            "(environment/sandbox error; not counted as a code gate failure).\n",
            True,
        )
    except subprocess.TimeoutExpired:
        return f"error: gate '{stage_name}' timed out after {timeout_sec:.0f}s: {cmd_str}\n", False
    if proc.returncode != 0:
        snippet = _compact_failure_output(proc.stdout or "", proc.stderr or "")
        return f"error: gate '{stage_name}' exited {proc.returncode} ({cmd_str}).\n{snippet}\n", False
    return None, False


def _run_gate_commands(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    node: DagNode,
    specs: Sequence[SpecDoc],
    nodes: Sequence[DagNode],
    *,
    gate_profile: str = "auto",
    allow_empty: bool = False,
    commands: bool = True,
    err: TextIO,
) -> tuple[bool, tuple[str, ...], bool]:
    """Execute node `verify_cmd` and configured `docs/gates.json` checks (`shell=False`).

    With `commands` false, only the in-process checks run: the empty-gates and frozen-proof
    guards and `verify_specs`. Returns `(ok, ran_stages, is_env_error)`.
    """
    timeout_sec = 120.0
    cfg = _load_gates_config(root, docs_dir)
    raw_timeout = cfg.get("timeout_seconds", 120)
    if isinstance(raw_timeout, (int, float)) and raw_timeout > 0:
        timeout_sec = float(raw_timeout)
    verify_specs_flag = bool(cfg.get("verify_specs", False))
    effective_profile = _gate_profile(
        node, cfg, gate_profile, closing=_closes_unreviewed_spec(node, nodes, specs)
    )
    stages = _gate_stage_commands(node, cfg, effective_profile)

    has_gate_cmds = any(name != "node.verify_cmd" for name, _ in stages)
    if node.kind in _GATED_KINDS and not has_gate_cmds and not allow_empty:
        err.write(
            f"error: docs/gates.json has no '{effective_profile}' profile commands, so gates for "
            f"'{node.node_id}' would prove nothing. Wire them in a brake node, or rerun with "
            "--allow-empty-gates to record the exemption on the node.\n"
        )
        return False, (), False

    if node.kind == NodeKind.FORMAL:
        for gov_sp in _governing_specs_for_node(node, specs):
            if gov_sp.tier == VerificationTier.FORMAL.value:
                proof_file = (root / gov_sp.rel_path).parent / "models" / ".fv-frozen.json"
                if proof_file.is_symlink() or not proof_file.is_file():
                    rel_proof = proof_file.relative_to(root).as_posix()
                    rel_models = proof_file.parent.relative_to(root).as_posix()
                    err.write(
                        f"error: formal node '{node.node_id}' requires frozen proof contract '{rel_proof}' before done.\n"
                        f"Freeze with: proof_gate.py --freeze --frozen-file {rel_proof} {rel_models}\n"
                    )
                    return False, (), False

    ran_stages: list[str] = []
    if verify_specs_flag and node.kind != NodeKind.SPIKE:
        all_findings = audit_workspace(root, docs_dir)
        relevant_ids = frozenset(_node_relevant_sp004_ids(node, nodes, specs))
        scoped_findings = [
            f
            for f in all_findings
            if f.code != "SP004" or _sp004_finding_in_scope(f, relevant_ids)
        ]
        if scoped_findings:
            top = scoped_findings[0]
            err.write(
                f"error: gate 'verify_specs' reported {len(scoped_findings)} finding(s) "
                f"(first: [{top.code}] {top.path}:{top.line}: {top.message}).\n"
            )
            return False, (), False
        ran_stages.append("verify_specs")

    resolved_cmds: list[tuple[str, str, list[str]]] = []
    for stage_name, cmd_str in stages if commands else ():
        try:
            raw_argv = shlex.split(cmd_str)
        except ValueError as exc:
            raise SpecctlError(
                f"invalid shell quoting in gate '{stage_name}': {cmd_str}",
                why=str(exc),
            ) from exc
        if not raw_argv:
            continue
        if effective_profile == "fast" and "verify_specs" in ran_stages and _is_specctl_verify_command(raw_argv):
            if stage_name not in ran_stages:
                ran_stages.append(stage_name)
            continue
        resolved_cmds.append((stage_name, cmd_str, _gate_argv(raw_argv, root)))

    idx = 0
    while idx < len(resolved_cmds):
        stage_name, cmd_str, argv_cmd = resolved_cmds[idx]
        if stage_name in _PARALLEL_GATE_STAGES:
            end = idx + 1
            while end < len(resolved_cmds) and resolved_cmds[end][0] in _PARALLEL_GATE_STAGES:
                end += 1
            batch = resolved_cmds[idx:end]
            if len(batch) > 1:
                workers = min(4, len(batch))
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    futs = [
                        (sn, pool.submit(_exec_one_gate, sn, cs, av, root, timeout_sec))
                        for sn, cs, av in batch
                    ]
                    for sn, fut in futs:
                        err_msg, is_env_err = fut.result()
                        if err_msg is not None:
                            err.write(err_msg)
                            return False, (), is_env_err
                        if sn not in ran_stages:
                            ran_stages.append(sn)
                idx = end
                continue
        err_msg, is_env_err = _exec_one_gate(stage_name, cmd_str, argv_cmd, root, timeout_sec)
        if err_msg is not None:
            err.write(err_msg)
            return False, (), is_env_err
        if stage_name not in ran_stages:
            ran_stages.append(stage_name)
        idx += 1
    return True, tuple(ran_stages), False


def _find_node(nodes: Sequence[DagNode], node_id: str) -> DagNode:
    """Return the DAG node `node_id`, or raise a usage error naming the next command."""
    node = next((n for n in nodes if n.node_id == node_id), None)
    if node is None:
        raise SpecctlError(
            f"DAG node '{node_id}' not found in dag.jsonl",
            next_cmd=f"{_SCRIPT_PATH} next --root .",
        )
    return node


def _formal_guard_refusal(
    node: DagNode, new_status: NodeStatus, nodes: Sequence[DagNode], specs: Sequence[SpecDoc]
) -> str:
    """Return the SP009 error line for a formal-tier code node finishing before its model, or ""."""
    if new_status != NodeStatus.DONE or node.kind != NodeKind.CODE:
        return ""
    if _has_completed_formal_model(node, nodes, specs):
        return ""
    return (
        f"error: cannot mark formal-tier code node '{node.node_id}' done before a "
        "governing 'formal' DAG node reaches done (SP009).\n"
    )


def _moved_node(
    node: DagNode,
    new_status: NodeStatus,
    *,
    notes: tuple[str, ...],
    date_str: str,
    claimed_by: str = "",
    disputed: tuple[str, ...] = (),
) -> DagNode:
    """Return `node` in `new_status`: entering in_progress stamps the claim, leaving clears it.

    Only a `blocked` node keeps `disputed` IDs, so the desk can route the dispute. The
    first claim sets `started_at`, and each move to done sets `finished_at`.
    """
    claiming = new_status == NodeStatus.IN_PROGRESS
    now = now_utc_minute()
    return dataclasses.replace(
        node,
        status=new_status,
        notes=notes,
        updated=date_str,
        claimed_by=claimed_by if claiming else "",
        claimed_at=now if claiming else "",
        disputed=disputed if new_status == NodeStatus.BLOCKED else (),
        started_at=node.started_at or (now if claiming else ""),
        finished_at=now if new_status == NodeStatus.DONE else node.finished_at,
        requeue=None if new_status in (NodeStatus.DONE, NodeStatus.SKIPPED) else node.requeue,
    )


def _reusable_gate_run(
    root: pathlib.Path, docs_dir: pathlib.Path, node: DagNode, requested_profile: str, *, closing: bool = False
) -> tuple[str, ...]:
    """Return the stages `slice-check --run-gates` passed on this exact commit, or () to rerun them.

    Reuse needs HEAD at the tested commit, the same profile, and no change in the checkout
    beyond the DAG and the views specctl writes, which no gate command reads.
    """
    tested = _SliceLedger.open(root, node.node_id).tested
    stages = tested.get("stages")
    if not isinstance(stages, list) or not stages:
        return ()
    _, head = _git_probe(root, ["rev-parse", "HEAD"])
    profile = _gate_profile(node, _load_gates_config(root, docs_dir), requested_profile, closing=closing)
    if not head or tested.get("commit") != head or tested.get("profile") != profile:
        return ()
    docs_rel = docs_dir.relative_to(root).as_posix()
    owned = {_docs_join(docs_rel, rel) for rel in ("dag.jsonl", _BACKLOG_REL, _INDEX_REL)}
    dirty = _dirty_paths(root)
    if dirty is None or any(p not in owned for p in dirty):
        return ()
    return tuple(str(s) for s in stages)


def _count_gate_failure(root: pathlib.Path, docs_dir: pathlib.Path, node_id: str) -> None:
    """Record a failed gate run on the node, so first-pass yield counts it."""
    with workspace_lock(root):
        nodes = load_dag_nodes(root, docs_dir)
        bumped = [dataclasses.replace(n, gate_failures=n.gate_failures + 1) if n.node_id == node_id else n for n in nodes]
        save_dag_nodes(root, docs_dir, bumped, dry_run=False)


def _require_legal_transition(node: DagNode, new_status: NodeStatus) -> None:
    """Raise unless `node.status -> new_status` is in `ALLOWED_TRANSITIONS`."""
    allowed = ALLOWED_TRANSITIONS[node.status]
    if new_status in allowed:
        return
    nid = node.node_id
    if node.status == NodeStatus.DONE:
        why = (
            "Done nodes have no transition exits; only an accepted decision's cascade reopens "
            "them as suspect, so finished work is never re-acknowledged without re-verification."
        )
        next_cmd = f"{_SCRIPT_PATH} decide --impacts <SPEC/REQ ID> ... --root ."
    elif node.status == NodeStatus.SUSPECT:
        why = (
            "A suspect node resumes only through 'ack', after the user approves its re-aligned "
            "spec; 'transition' can only block or skip it."
        )
        next_cmd = f"{_SCRIPT_PATH} ack <SPEC-ID> {nid} --promote-status approved --root ."
    else:
        why = f"Allowed from '{node.status}': {', '.join(sorted(s.value for s in allowed))}."
        next_cmd = (
            f"{_SCRIPT_PATH} transition {nid} in_progress --root ."
            if NodeStatus.IN_PROGRESS in allowed
            else f"{_SCRIPT_PATH} transition {nid} {sorted(s.value for s in allowed)[0]} --root ."
        )
    raise SpecctlError(
        f"illegal transition for DAG node '{nid}': {node.status} -> {new_status}",
        why=why,
        next_cmd=next_cmd,
    )


def cmd_transition(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Transition a DAG node's status, enforcing formal guards and optional gate runs."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)
    target_id = str(args.node_id).strip()
    new_status = NodeStatus(str(args.status))
    disputed_ids = _parse_yaml_list_or_scalar(getattr(args, "disputed", ""))
    if disputed_ids and new_status != NodeStatus.BLOCKED:
        raise SpecctlError(
            "--disputed needs status blocked",
            why="Disputed IDs say why a node is blocked; other moves have nothing to dispute.",
            next_cmd=f"{_SCRIPT_PATH} transition {target_id} blocked --disputed <IDs> --note '...' --root .",
        )

    docs_rel = docs_dir.relative_to(root).as_posix()
    nodes_pre = load_dag_nodes(root, docs_dir)
    specs_pre = load_all_specs(root, docs_dir)
    target_pre = _find_node(nodes_pre, target_id)
    _require_legal_transition(target_pre, new_status)

    if disputed_ids:
        decs_pre = parse_decisions_log(root, docs_dir)
        known_ids = (
            {d.doc_id for d in specs_pre}
            | {it.item_id for d in specs_pre for it in d.items}
            | {dec.dec_id for dec in decs_pre}
        )
        for disp in disputed_ids:
            if disp not in known_ids:
                raise SpecctlError(
                    f"unknown disputed ID '{disp}'",
                    why="--disputed must cite existing SPEC, DESIGN, DEC, REQ, INV, or ASM IDs.",
                )

    gates_ran: tuple[str, ...] = ()
    gates_were_empty = False
    if new_status == NodeStatus.DONE:
        refusal = _formal_guard_refusal(target_pre, new_status, nodes_pre, specs_pre)
        if refusal:
            err.write(refusal)
            return 1

        enforce_cfg = bool(_load_gates_config(root, docs_dir).get("enforce_on_done", False))

        gate_profile = str(getattr(args, "gate_profile", "auto") or "auto")
        allow_empty = bool(getattr(args, "allow_empty_gates", False))
        if (args.run_gates or enforce_cfg) and not dry_run:
            reused = _reusable_gate_run(
                root, docs_dir, target_pre, gate_profile,
                closing=_closes_unreviewed_spec(target_pre, nodes_pre, specs_pre),
            )
            gates_ok, gates_ran, gates_env_err = _run_gate_commands(
                root,
                docs_dir,
                target_pre,
                specs_pre,
                nodes_pre,
                gate_profile=gate_profile,
                allow_empty=allow_empty,
                commands=not reused,
                err=err,
            )
            if not gates_ok:
                if not gates_env_err:
                    _count_gate_failure(root, docs_dir, target_id)
                return 1
            if reused:
                err.write(f"Gates passed on this commit in slice-check ({', '.join(reused)}); not running them again.\n")
                gates_ran = (*gates_ran, *(s for s in reused if s not in gates_ran))
            gates_were_empty = target_pre.kind in _GATED_KINDS and not any(
                s not in ("node.verify_cmd", "verify_specs") for s in gates_ran
            )
        elif not dry_run and target_pre.kind in _GATED_KINDS:
            err.write(
                f"warning: '{target_id}' marked done without running gates; pass --run-gates "
                f"(or set enforce_on_done in {docs_rel}/gates.json).\n"
            )

    # Re-load under workspace_lock so sibling mutations during gate execution are never clobbered.
    with workspace_lock(root, dry_run=dry_run):
        nodes = load_dag_nodes(root, docs_dir)
        specs = load_all_specs(root, docs_dir)
        target_node = _find_node(nodes, target_id)
        # The node's status can change while gates run, so check the move again under the lock.
        _require_legal_transition(target_node, new_status)
        refusal = _formal_guard_refusal(target_node, new_status, nodes, specs)
        if refusal:
            err.write(refusal)
            return 1

        date_str = today_utc()
        note_raw = str(args.note).strip()
        disp_tag = f"[disputed: {', '.join(disputed_ids)}]" if disputed_ids else ""
        combined_note = " ".join(p for p in (disp_tag, note_raw) if p)
        new_notes = [f"{date_str}: {combined_note}"] if combined_note else []
        if gates_were_empty:
            new_notes.append(f"{date_str}: done with no {docs_rel}/gates.json commands (--allow-empty-gates)")
        # Leaving in_progress ends the slice: its ledger's counts and approvals move onto the node.
        ledger = (
            _SliceLedger.open(root, target_id)
            if target_node.status == NodeStatus.IN_PROGRESS and new_status != NodeStatus.IN_PROGRESS and not dry_run
            else None
        )
        if ledger is not None and ledger.approved:
            approvals = "; ".join(f"{a['finding']} by {a.get('by', 'unknown')}" for a in ledger.approved)
            new_notes.append(f"{date_str}: escalations approved: {_clip(approvals, 400)}")
        next_notes = (*target_node.notes, *new_notes)

        moved = _moved_node(target_node, new_status, notes=next_notes, date_str=date_str, disputed=disputed_ids)
        if ledger is not None:
            # One approval covers every finding listed at that moment, so count approvals, not findings.
            approvals_given = len({(a.get("by", ""), a.get("at", "")) for a in ledger.approved})
            moved = dataclasses.replace(
                moved,
                gate_failures=moved.gate_failures + ledger.gate_failures,
                escalations=moved.escalations + approvals_given,
            )
        updated_nodes = [moved if n.node_id == target_id else n for n in nodes]

        # Finishing or skipping a node can complete its specs. Read everything promotion
        # needs before saving, so an unreadable workspace stops here with nothing written.
        promote_ctx = (
            _load_audit_context(root, docs_dir)
            if new_status in (NodeStatus.DONE, NodeStatus.SKIPPED) and not dry_run
            else None
        )
        save_dag_nodes(root, docs_dir, updated_nodes, dry_run=dry_run)
        if ledger is not None:
            ledger.clear()
        implemented: list[str] = []
        review_gaps: dict[str, list[str]] = {}
        if promote_ctx is not None:
            gov_specs = _governing_specs_for_node(target_node, promote_ctx.specs)
            implemented = _promote_finished_specs(
                root,
                promote_ctx,
                updated_nodes,
                (s.doc_id for s in gov_specs),
            )
            if target_node.kind == NodeKind.REVIEW and new_status == NodeStatus.DONE:
                for sp in gov_specs:
                    if sp.doc_id in implemented or sp.status != "approved":
                        continue
                    gaps = [item.item_id for item, _ in _coverage_gaps(promote_ctx, sp)]
                    if gaps:
                        review_gaps[sp.doc_id] = gaps
                        sample = ", ".join(gaps[:5]) + (f" (+{len(gaps) - 5} more)" if len(gaps) > 5 else "")
                        err.write(
                            f"warning: {target_id} closed while {sp.doc_id} still has {len(gaps)} uncovered "
                            f"item(s) ({sample}); add citing tests or declarative Verification before promoting {sp.doc_id}.\n"
                        )
        if implemented:
            _write_generated_views(root, docs_dir, updated_nodes)
        else:
            _write_backlog(root, docs_dir, updated_nodes, dry_run=dry_run)
        if dry_run:
            err.write(f"[DRY-RUN] Would transition {target_id} -> {new_status}.\n")

    if args.json:
        payload_out: dict[str, object] = {
            "dry_run": dry_run,
            "id": target_id,
            "status": str(new_status),
        }
        if disputed_ids:
            payload_out["disputed"] = list(disputed_ids)
        if gates_ran:
            payload_out["gates_run"] = list(gates_ran)
        if gates_were_empty:
            payload_out["empty_gates_allowed"] = True
        if implemented:
            payload_out["implemented_specs"] = implemented
        if review_gaps:
            payload_out["coverage_gaps"] = review_gaps
        json.dump(payload_out, out, indent=2)
        out.write("\n")
    elif args.plain:
        out.write(f"{target_id}\t{new_status}\n")
    else:
        gates_part = f" (gates: {', '.join(gates_ran)})" if gates_ran else ""
        impl_part = f"; {', '.join(implemented)} now implemented" if implemented else ""
        out.write(f"Transitioned {target_id} -> {new_status}{gates_part}{impl_part}.\n")
    return 0


def cmd_archive_decisions(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Move rejected and superseded decisions out of `DECISIONS.md` into the archive beside it.

    An entry a spec's `governed-by` still cites stays, so SP011 keeps pointing at the
    spec that needs a current decision.
    """
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    docs_rel = docs_dir.relative_to(root).as_posix()
    dry_run = bool(args.dry_run)
    arch_rel = _docs_join(docs_rel, _DEC_ARCHIVE_REL)
    with workspace_lock(root, dry_run=dry_run):
        dec_path = docs_dir / "DECISIONS.md"
        if not dec_path.is_file():
            raise SpecctlError(
                f"no {docs_rel}/DECISIONS.md to archive from",
                next_cmd=f"{_SCRIPT_PATH} status --root . --json",
            )
        text = safe_read_text(root, dec_path)
        retired = {
            d.dec_id
            for d in parse_decisions_text(text)
            if d.status.strip().lower() == DEC_STATUS_REJECTED or d.status.strip().lower().startswith("superseded by")
        }
        cited = {gov for sp in load_all_specs(root, docs_dir) for gov in sp.governed_by}
        preamble, blocks = _split_decision_blocks(text)
        moved = [(dec_id, block) for dec_id, block in blocks if dec_id in retired and dec_id not in cited]
        moved_ids = [dec_id for dec_id, _ in moved]
        kept_cited = sorted(retired & cited)
        if moved:
            arch_path = docs_dir / _DEC_ARCHIVE_REL
            arch_text = (
                safe_read_text(root, arch_path)
                if arch_path.is_file()
                else f"# {root.name} decision archive\n\n"
                "Rejected and superseded decisions that `specctl.py archive-decisions` moved out of "
                "`DECISIONS.md`. The records are immutable, and `specctl.py` still reads them.\n"
            )
            archived = "".join(block for _, block in moved).rstrip()
            live = preamble + "".join(block for dec_id, block in blocks if dec_id not in moved_ids)
            # Archive first: an interruption then duplicates an entry instead of losing it.
            atomic_write_text(root, arch_path, f"{arch_text.rstrip()}\n\n{archived}\n", dry_run=dry_run)
            atomic_write_text(root, dec_path, live.rstrip() + "\n", dry_run=dry_run)

    if args.json:
        json.dump(
            {"dry_run": dry_run, "archived": moved_ids, "kept_cited": kept_cited, "archive": arch_rel},
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        for dec_id in moved_ids:
            out.write(f"archived\t{dec_id}\n")
        for dec_id in kept_cited:
            out.write(f"kept\t{dec_id}\n")
    else:
        verb = "Would archive" if dry_run else "Archived"
        out.write(f"{verb} {len(moved_ids)} decision(s) to {arch_rel}{': ' + ', '.join(moved_ids) if moved_ids else ''}.\n")
        if kept_cited:
            out.write(f"Kept {', '.join(kept_cited)}: a spec's governed-by still cites each one.\n")
    return 0


def cmd_render(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Regenerate `docs/specs/index.md` and `docs/BACKLOG.md` deterministically."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    docs_rel = docs_dir.relative_to(root).as_posix()
    dry_run = bool(args.dry_run)

    with workspace_lock(root, dry_run=dry_run):
        specs = load_all_specs(root, docs_dir)
        nodes = load_dag_nodes(root, docs_dir)
        atomic_write_text(
            root,
            docs_dir / _INDEX_REL,
            render_specs_index(specs, docs_rel),
            dry_run=dry_run,
        )
        _write_backlog(root, docs_dir, nodes, dry_run=dry_run)
    if dry_run:
        err.write(f"[DRY-RUN] Would render {docs_rel}/{_INDEX_REL} and {docs_rel}/{_BACKLOG_REL}.\n")
    if args.json:
        json.dump(
            {"dry_run": dry_run, "specs": len(specs), "dag_nodes": len(nodes)},
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(f"specs\t{len(specs)}\ndag_nodes\t{len(nodes)}\n")
    else:
        out.write(f"Rendered index ({len(specs)} doc(s)) and backlog ({len(nodes)} node(s)).\n")
    return 0


def _git_probe(root: pathlib.Path, args_list: Sequence[str]) -> tuple[int, str]:
    """Run git inside `root`, returning `(returncode, stdout_stripped)` or stderr on error."""
    try:
        proc = subprocess.run(
            ["git", *args_list],
            shell=False,
            cwd=str(root),
            timeout=10.0,
            capture_output=True,
            text=True,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return 1, ""
    if proc.returncode != 0:
        return proc.returncode, (proc.stderr.strip() or proc.stdout.strip())
    return proc.returncode, proc.stdout.strip()


class ReadinessStage(enum.StrEnum):
    """Repository preparation levels, each adding to the one before it."""

    OUTER = "outer"  # git and the docs spine
    FORMAL = "formal"  # + a baseline commit
    BRAKE = "brake"  # + `.worktrees/` ignored and gate commands configured
    WORKTREE = "worktree"  # + a clean integration branch


_READINESS_STAGES: Final = tuple(s.value for s in ReadinessStage)


@dataclass(slots=True, frozen=True)
class _ReadinessIssue:
    """One missing precondition, how to fix it, and the exact command when the fix is one."""

    problem: str
    fix: str
    command: str = ""


@dataclass(slots=True, frozen=True)
class _StageReadiness:
    """What `stage` still needs from the repository."""

    stage: ReadinessStage
    issues: tuple[_ReadinessIssue, ...]
    worktree_setup: tuple[str, ...]
    active_worktrees: int
    warnings: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "stage": str(self.stage),
            "ready": self.ready,
            "active_worktrees": self.active_worktrees,
            "worktree_setup": list(self.worktree_setup),
            "issues": [i.problem for i in self.issues],
            "remediations": [i.fix for i in self.issues],
        }
        if self.warnings:
            payload["warnings"] = list(self.warnings)
        return payload


def _porcelain_path(line: str) -> str:
    """Return the (new) path of one `git status --porcelain` line, whatever its leading spaces."""
    fields = line.strip().split(maxsplit=1)
    return fields[1].split(" -> ")[-1] if len(fields) == 2 else ""


def _unreadable(exc: SpecctlError, fix: str) -> _ReadinessIssue:
    return _ReadinessIssue(f"{exc.message} ({exc.why})" if exc.why else exc.message, fix)


def _git_dir_for_worktree(wt: pathlib.Path) -> pathlib.Path | None:
    """Resolve the git metadata directory for a checkout or linked worktree."""
    rc, raw = _git_probe(wt, ["rev-parse", "--git-dir"])
    if rc != 0 or not raw:
        return None
    gd = pathlib.Path(raw)
    return gd.resolve() if gd.is_absolute() else (wt / gd).resolve()


def _interrupted_git_op(wt: pathlib.Path) -> str:
    """Return 'rebase' or 'merge' when `wt` has an unfinished git operation, else ''."""
    gd = _git_dir_for_worktree(wt)
    if gd is None:
        return ""
    if (gd / "rebase-merge").exists() or (gd / "rebase-apply").exists():
        return "rebase"
    if (gd / "MERGE_HEAD").exists():
        return "merge"
    return ""


_IMPL_RULES_MAX_LINES: Final = 60
_IMPL_RULES_POLYGLOT_MAX_LINES: Final = 35
_IMPL_STACK_MAX_LINES: Final = 50
_DECISIONS_MAX_LINES: Final = 450


def _non_blank_line_count(path: pathlib.Path) -> int:
    try:
        return sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())
    except (OSError, UnicodeDecodeError):
        return 0


def _doc_proliferation_warnings(
    root: pathlib.Path,
    docs_dir: pathlib.Path,
    loaded_specs: Sequence[SpecDoc],
) -> list[str]:
    """Flag rulebook, spec, or decision-log bloat before prose proliferation degrades agent performance."""
    out: list[str] = []
    docs_rel = docs_dir.relative_to(root).as_posix()
    stack_dir = docs_dir / _IMPLEMENTER_RULES_DIR
    stack_files = (
        sorted(p for p in stack_dir.iterdir() if p.is_file() and p.suffix == ".md")
        if stack_dir.is_dir()
        else []
    )
    impl_file = docs_dir / _IMPLEMENTER_RULES
    if impl_file.is_file():
        cap = _IMPL_RULES_POLYGLOT_MAX_LINES if stack_files else _IMPL_RULES_MAX_LINES
        n = _non_blank_line_count(impl_file)
        if n > cap:
            rel = impl_file.relative_to(root).as_posix()
            out.append(
                f"{rel} has {n} non-blank lines (budget {cap}); prune obsolete rules or "
                f"promote mechanical checks to {docs_rel}/gates.json (one-in, one-out)"
            )
    for sf in stack_files:
        n = _non_blank_line_count(sf)
        if n > _IMPL_STACK_MAX_LINES:
            rel = sf.relative_to(root).as_posix()
            out.append(
                f"{rel} has {n} non-blank lines (budget {_IMPL_STACK_MAX_LINES}); "
                f"prune obsolete rules or promote mechanical checks to {docs_rel}/gates.json"
            )
    for sp in loaded_specs:
        if sp.kind != "SPEC":
            continue
        if (root / sp.rel_path).is_file() and (overrun := _size_overrun(root, sp)):
            out.append(
                f"{sp.rel_path}: {overrun}; cut items that fail the admission test or split by "
                "capability boundary before the next approval"
            )
    dec_file = docs_dir / "DECISIONS.md"
    if dec_file.is_file():
        n = _non_blank_line_count(dec_file)
        if n > _DECISIONS_MAX_LINES:
            rel = dec_file.relative_to(root).as_posix()
            out.append(
                f"{rel} has {n} non-blank lines (target <= {_DECISIONS_MAX_LINES}); "
                "run `archive-decisions` to move rejected and superseded entries out, and keep Tier-1 entries terse"
            )
    return out


def _dirty_integration_files(root: pathlib.Path, docs_dir: pathlib.Path) -> tuple[bool, list[str]]:
    """Return `(ok, dirty_paths)` for tracked integration changes outside DAG bookkeeping files."""
    docs_rel = docs_dir.relative_to(root).as_posix()
    prefix = "" if docs_rel in ("", ".") else f"{docs_rel}/"
    allowed_dirty = {f"{prefix}dag.jsonl", f"{prefix}{_BACKLOG_REL}", f"{prefix}{_INDEX_REL}"}
    rc_t, tracked_dirty = _git_probe(root, ["diff", "--name-only", "-z", "HEAD"])
    if rc_t != 0:
        return False, []
    return True, [p for p in tracked_dirty.split("\0") if p and p not in allowed_dirty]


def _stage_readiness(root: pathlib.Path, docs_dir: pathlib.Path, stage: ReadinessStage) -> _StageReadiness:
    """Check git, docs spine, HEAD, `.gitignore`, and gate wiring needed by `stage`.

    An unreadable `.gitignore` or `gates.json` is reported as an issue, not raised, so
    `status` and `repo-check` still describe the rest of the repository.
    """
    issues: list[_ReadinessIssue] = []
    worktree_setup: tuple[str, ...] = ()
    active_worktrees = 0
    docs_rel = docs_dir.relative_to(root).as_posix()

    rc_git, inside_wt = _git_probe(root, ["rev-parse", "--is-inside-work-tree"])
    has_git = rc_git == 0 and inside_wt == "true"
    if not has_git:
        issues.append(_ReadinessIssue("Git repository is not initialized.", "git init -b main", "git init -b main"))

    dec_ok = (docs_dir / "DECISIONS.md").is_file()
    prod_ok = (docs_dir / "specs" / "00-product" / "spec.md").is_file()
    if not (dec_ok and prod_ok):
        init_cmd = f"{_SCRIPT_PATH} init --root ."
        issues.append(
            _ReadinessIssue("SPECS docs spine (DECISIONS.md and SPEC-0000) is not initialized.", init_cmd, init_cmd)
        )

    has_head = False
    if stage != ReadinessStage.OUTER and has_git:
        rc_head, _ = _git_probe(root, ["rev-parse", "--verify", "HEAD"])
        has_head = rc_head == 0
        if not has_head:
            issues.append(_ReadinessIssue(
                "Git HEAD has no commits yet (required before branching or worktrees).",
                "Run 'git add -A', then run 'git commit -m \"chore: initial baseline\"' in a separate call.",
            ))

    if stage in (ReadinessStage.BRAKE, ReadinessStage.WORKTREE):
        ignored_wt = False
        if has_git:
            rc_ign, _ = _git_probe(root, ["check-ignore", "-q", ".worktrees/probe"])
            ignored_wt = rc_ign == 0
        if not ignored_wt:
            try:
                ignored_wt = ".worktrees" in _gitignore_patterns(_read_gitignore(root))
            except SpecctlError as exc:
                issues.append(_unreadable(exc, "Replace .gitignore with a regular UTF-8 file inside the repo."))
        if not ignored_wt:
            issues.append(_ReadinessIssue(
                "'.worktrees/' is not ignored in .gitignore.",
                "Add '.worktrees/' to .gitignore before creating slice worktrees.",
            ))

        try:
            cfg = _load_gates_config(root, docs_dir)
        except SpecctlError as exc:
            issues.append(_unreadable(exc, f"Fix {docs_rel}/gates.json so it parses as a JSON object."))
            cfg = {}
        else:
            if not _gate_commands(cfg):
                issues.append(_ReadinessIssue(
                    f"{docs_rel}/gates.json has zero configured verification commands.",
                    f"Configure fast/lint/typecheck/test/coverage commands in {docs_rel}/gates.json.",
                ))
        wt_raw = cfg.get("worktree_setup", [])
        if isinstance(wt_raw, list):
            worktree_setup = tuple(str(x).strip() for x in wt_raw if str(x).strip())

    dirty_tracked: list[str] = []
    if stage in (ReadinessStage.BRAKE, ReadinessStage.WORKTREE) and has_git and has_head:
        # Claims and transitions rewrite dag.jsonl/BACKLOG/INDEX on the integration branch.
        # Worktrees are cut from a commit, so uncommitted bookkeeping never reaches a slice.
        ok_dirty, dirty_tracked = _dirty_integration_files(root, docs_dir)
        if not ok_dirty:
            dirty_tracked = []

    if stage == ReadinessStage.WORKTREE and has_git:
        if dirty_tracked:
            sample = ", ".join(dirty_tracked[:5])
            issues.append(_ReadinessIssue(
                f"Tracked files have uncommitted changes on the integration branch ({sample}).",
                "Commit or stash integration-branch edits before cutting worktrees.",
            ))
        rc_wt, wt_out = _git_probe(root, ["worktree", "list", "--porcelain"])
        if rc_wt == 0 and wt_out:
            active_worktrees = sum(1 for ln in wt_out.splitlines() if ln.startswith("worktree "))

    warnings: list[str] = []
    if stage == ReadinessStage.BRAKE and dirty_tracked:
        sample = ", ".join(dirty_tracked[:5])
        warnings.append(
            f"uncommitted tracked changes on the integration branch ({sample}); "
            "commit or stash before cutting worktrees or landing slices"
        )
    loaded_specs: list[SpecDoc] = []
    if dec_ok and prod_ok:
        try:
            loaded_specs = load_all_specs(root, docs_dir)
        except SpecctlError:
            loaded_specs = []
        warnings.extend(_doc_proliferation_warnings(root, docs_dir, loaded_specs))
    if stage in (ReadinessStage.BRAKE, ReadinessStage.WORKTREE) and cfg:
        has_hardened = any(sp.kind == "SPEC" and sp.track == TRACK_HARDENED for sp in loaded_specs)
        raw_cmds = cfg.get("commands")
        cov_cmds = raw_cmds.get("coverage", []) if isinstance(raw_cmds, dict) else []
        if has_hardened and not (isinstance(cov_cmds, list) and any(str(c).strip() for c in cov_cmds)):
            warnings.append(
                f"hardened track has empty commands.coverage in {docs_rel}/gates.json; "
                "wire a coverage floor or record the rationale in DEC-0001"
            )
        if (root / "scripts").is_dir():
            raw_esc = cfg.get("escalate")
            esc_paths = raw_esc.get("paths", []) if isinstance(raw_esc, dict) else []
            norm_esc = tuple(c for p in esc_paths if isinstance(p, str) and (c := _canonical_target(p)))
            if not _paths_overlap(("scripts",), norm_esc):
                warnings.append(
                    f"scripts/ exists without an entry in {docs_rel}/gates.json escalate.paths; "
                    "protect privileged build/deploy/flash wrappers"
                )
    if stage == ReadinessStage.WORKTREE and has_git:
        try:
            dag_nodes = load_dag_nodes(root, docs_dir)
        except SpecctlError:
            dag_nodes = []
        status_by_id = {n.node_id: n.status for n in dag_nodes}
        wt_root = root / ".worktrees"
        if wt_root.is_dir():
            for entry in sorted(p for p in wt_root.iterdir() if p.is_dir()):
                st = status_by_id.get(entry.name)
                if st != NodeStatus.IN_PROGRESS:
                    label = str(st) if st is not None else "unknown"
                    warnings.append(
                        f"orphaned worktree .worktrees/{entry.name} (node is {label}); "
                        f"remove with 'git worktree remove .worktrees/{entry.name}'"
                    )
        rc_br, br_out = _git_probe(root, ["for-each-ref", "--format=%(refname:short)", "refs/heads/slice/"])
        if rc_br == 0 and br_out:
            for br in sorted(ln.strip() for ln in br_out.splitlines() if ln.strip()):
                nid = br.removeprefix("slice/")
                st = status_by_id.get(nid)
                if st in (NodeStatus.DONE, NodeStatus.SKIPPED):
                    warnings.append(f"leftover branch '{br}' for {st} node {nid}; delete with 'git branch -d {br}'")
        has_done_brake = any(n.kind == NodeKind.BRAKE and n.status == NodeStatus.DONE for n in dag_nodes)
        has_impl_rules = (docs_dir / _IMPLEMENTER_RULES).is_file() or (
            (docs_dir / _IMPLEMENTER_RULES_DIR).is_dir()
            and any(p.suffix == ".md" for p in (docs_dir / _IMPLEMENTER_RULES_DIR).iterdir() if p.is_file())
        )
        if has_done_brake and not has_impl_rules:
            warnings.append(
                f"no {docs_rel}/{_IMPLEMENTER_RULES} found after brake; distill stack rules to keep slice contexts lean"
            )
        for st_claim in _stale_claims(dag_nodes):
            warnings.append(
                f"stale claim on {st_claim['id']} (in_progress for {_minutes_text(int(str(st_claim['age_minutes'])))}, "
                f"claimed_at {st_claim['claimed_at']}); verify its worker or transition back to pending"
            )
        root_op = _interrupted_git_op(root)
        if root_op:
            warnings.append(
                f"interrupted git {root_op} in integration checkout; resolve or run 'git {root_op} --abort'"
            )
        if wt_root.is_dir():
            for entry in sorted(p for p in wt_root.iterdir() if p.is_dir()):
                wt_op = _interrupted_git_op(entry)
                if wt_op:
                    warnings.append(
                        f"interrupted git {wt_op} in .worktrees/{entry.name}; "
                        f"resolve or run 'git -C .worktrees/{entry.name} {wt_op} --abort'"
                    )
        for n in dag_nodes:
            if n.status != NodeStatus.IN_PROGRESS:
                continue
            br = f"slice/{n.node_id}"
            if _git_probe(root, ["rev-parse", "--verify", "--quiet", f"refs/heads/{br}"])[0] != 0:
                continue
            rc_anc, _ = _git_probe(root, ["merge-base", "--is-ancestor", br, "HEAD"])
            rc_subj, subj = _git_probe(root, ["log", "-n", "1", "--format=%s", br])
            if rc_anc == 0 and rc_subj == 0 and subj.startswith(f"{n.node_id}:"):
                warnings.append(
                    f"{br} appears already merged into HEAD (interrupted mid-land); "
                    f"run transition {n.node_id} done --run-gates and remove .worktrees/{n.node_id} and {br}"
                )

    return _StageReadiness(
        stage=stage,
        issues=tuple(issues),
        worktree_setup=worktree_setup,
        active_worktrees=active_worktrees,
        warnings=tuple(warnings),
    )


def cmd_repo_check(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Audit repository and git-worktree readiness for a target SDD stage."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    stage = ReadinessStage(str(args.stage))
    res = _stage_readiness(root, docs_dir, stage)

    if args.json:
        json.dump(res.to_dict(), out, indent=2)
        out.write("\n")
    elif args.plain:
        status_tok = "ready" if res.ready else "not_ready"
        out.write(f"{stage}\t{status_tok}\tissues={len(res.issues)}\tworktrees={res.active_worktrees}\n")
        for iss in res.issues:
            out.write(f"issue\t{iss.problem}\n")
        for warn in res.warnings:
            out.write(f"warning\t{warn}\n")
    else:
        if res.ready:
            out.write(f"✓ Repo ready for stage '{stage}' (active worktrees: {res.active_worktrees}).\n")
        else:
            out.write(f"✗ Repo not ready for stage '{stage}':\n")
            for iss in res.issues:
                out.write(f"  - {iss.problem} -> {iss.fix}\n")
        if res.warnings:
            out.write(f"Warnings ({len(res.warnings)}):\n")
            for warn in res.warnings:
                out.write(f"  - {warn}\n")
    return 0 if res.ready else 1


# ---------------------------------------------------------------------------
# Optional helmdesk Adapter (claim arbitration, other agents' claims, desk answers)
# ---------------------------------------------------------------------------

# helmdesk sets this for every agent it runs. While it is set, the desk owns runtime
# path claims and answers decision questions (helmdesk DEC-0006); unset, specctl works alone.
_DESK_AGENT_ENV: Final = "HELMDESK_AGENT"
_DESK_TIMEOUT_SECONDS: Final = 10.0
# helmdesk exit codes that refuse one request but leave the desk usable.
_DESK_REFUSALS: Final = frozenset({4, 5})  # not found, item state or ownership
_DESK_BAD_INPUT: Final = 2  # helmdesk's exit code for bad input, an unknown subcommand included
_DESK_NO_REPLY: Final = -1  # helmdesk did not run, did not finish, or printed no JSON reply
# Answer producers that carry the operator's own answer. A rule, advisor, or council
# answer may accept a Tier 1 decision and may reject any decision.
_DESK_OPERATOR_PRODUCERS: Final = frozenset({"operator", "relayed"})
_DESK_ANSWER_OPTIONS: Final[Mapping[str, str]] = {DEC_STATUS_ACCEPTED: "accept", DEC_STATUS_REJECTED: "reject"}
_DESK_ANSWERED_STATES: Final = frozenset({"answered", "in_work", "resolved"})
_DESK_ITEM_ID_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")
_DESK_TOKEN_RE: Final = re.compile(r"[A-Za-z0-9_.:@-]{1,40}")
_DESK_ASK_HINT: Final = (
    "helmdesk ask --wait --file <question.json>, where the file sets key 'dec:{dec_id}', "
    "a title, and options 'accept' and 'reject' (see references/decision-desk.md)"
)
_DESK_ESC_HINT: Final = (
    "helmdesk ask --wait --file <question.json>, where the file sets key 'esc:{node_id}', "
    "the escalations in 'about', and options 'approve' and 'reject' (see references/decision-desk.md)"
)


@dataclass(slots=True, frozen=True)
class _DeskReply:
    """One `helmdesk ... --json` call: exit code, `result` object, and error text."""

    code: int
    result: Mapping[str, object]
    message: str


def _desk_agent() -> str:
    """Return the agent name helmdesk runs this process under, or "" when no desk is bound."""
    return os.environ.get(_DESK_AGENT_ENV, "").strip()


def _desk_call(root: pathlib.Path, *argv: str) -> _DeskReply:
    """Run one `helmdesk` command with `--json` in `root` and parse its single JSON reply.

    It never raises: a missing binary, a timeout, or a reply that is not a JSON object
    comes back as code `_DESK_NO_REPLY`, so a caller that has already claimed work can
    still record it.
    """
    exe = shutil.which("helmdesk")
    if exe is None:
        return _DeskReply(_DESK_NO_REPLY, {}, "no 'helmdesk' command is on PATH")
    try:
        proc = subprocess.run(
            [exe, *argv, "--json"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=_DESK_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _DeskReply(_DESK_NO_REPLY, {}, f"'helmdesk {' '.join(argv)}' did not finish: {exc}")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        detail = (proc.stderr or proc.stdout).strip()[:200] or f"exit code {proc.returncode}"
        return _DeskReply(_DESK_NO_REPLY, {}, f"'helmdesk {' '.join(argv)}' printed no JSON reply ({detail})")
    result = payload.get("result")
    error = payload.get("error")
    message = ""
    if isinstance(error, dict):
        message = " ".join(str(error.get(k, "")).strip() for k in ("message", "hint")).strip()
    if proc.returncode != 0 and not message:
        message = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
    return _DeskReply(proc.returncode, result if isinstance(result, dict) else {}, message)


@dataclass(slots=True, frozen=True)
class _DeskClaim:
    """One active desk path claim: the DAG node ID (or issue ID), its agent, and its globs."""

    name: str
    agent: str
    globs: tuple[str, ...]


@dataclass(slots=True, frozen=True)
class _DeskClaims:
    """The desk's active path claims, or why they could not be read."""

    claims: tuple[_DeskClaim, ...] = ()
    error: str = ""  # the desk did not answer; callers decide whether to fail
    unsupported: str = ""  # this helmdesk build has no path claims; specctl claims locally


def _desk_claims(root: pathlib.Path) -> _DeskClaims:
    """Read every active path claim from `helmdesk progress`.

    Only an "unknown subcommand" refusal means this helmdesk build has no path claims;
    any other failure, or a reply without a `claims` array, is an error.
    """
    reply = _desk_call(root, "progress")
    if reply.code == _DESK_BAD_INPUT and reply.message.startswith("unknown subcommand"):
        return _DeskClaims(unsupported="this helmdesk build has no 'progress' command, so it holds no path claims")
    if reply.code != 0:
        return _DeskClaims(error=f"helmdesk progress failed: {reply.message}")
    raw = reply.result.get("claims")
    if not isinstance(raw, list):
        return _DeskClaims(error="helmdesk progress returned no 'claims' array")
    claims: list[_DeskClaim] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        key = str(entry.get("key", ""))
        name = key.removeprefix("dag:") if key.startswith("dag:") else str(entry.get("issue", "?"))
        globs = _as_str_tuple(entry.get("globs"))
        if globs:
            claims.append(_DeskClaim(name, str(entry.get("agent", "?")), globs))
    return _DeskClaims(claims=tuple(claims))


def _answered_desk_question(root: pathlib.Path, item_id: str, key: str, *, ask_hint: str) -> tuple[str, str]:
    """Return the chosen option and producer of desk question `item_id`, which must carry `key`.

    The producer is reduced to a plain token, so a crafted one cannot inject text where
    it is recorded.
    """
    if not _DESK_ITEM_ID_RE.fullmatch(item_id):
        raise SpecctlError(f"'{item_id}' is not a desk item ID", why="Desk item IDs look like Q7.")
    reply = _desk_call(root, "show", item_id)
    if reply.code != 0:
        raise SpecctlError(f"helmdesk cannot show {item_id}", why=reply.message)
    items = reply.result.get("items")
    first = items[0] if isinstance(items, list) and items else {}
    item = first.get("question") if isinstance(first, dict) else None
    if not isinstance(item, dict):
        raise SpecctlError(f"{item_id} is not a desk question", why="Answers that specctl records come from desk questions.")
    asked = item.get("question")
    got = str(asked.get("key", "")) if isinstance(asked, dict) else ""
    if got != key:
        raise SpecctlError(
            f"{item_id} is keyed '{got or 'none'}', not '{key}'",
            why="Each question settles one thing, so one answer cannot settle another.",
            next_cmd=ask_hint,
        )
    answer = item.get("answer")
    state = str(item.get("state", ""))
    if state not in _DESK_ANSWERED_STATES or not isinstance(answer, dict):
        raise SpecctlError(
            f"{item_id} has no answer yet (state '{state}')",
            next_cmd=f"helmdesk wait --timeout 3600; rerun this command once {item_id} is answered.",
        )
    provenance = answer.get("provenance")
    raw_producer = str(provenance.get("producer", "")) if isinstance(provenance, dict) else ""
    producer = raw_producer if _DESK_TOKEN_RE.fullmatch(raw_producer) else "unknown"
    return str(answer.get("option", "")), producer


def _desk_answer(root: pathlib.Path, dec: DecisionRecord, new_status: str, item_id: str) -> str:
    """Check the desk question that decided `dec` and return the answer line to record.

    The question must be keyed `dec:<DEC-ID>`, be answered with the option matching
    `new_status`, and, to accept a Tier 2 decision, carry the operator's own answer.
    """
    want_option = _DESK_ANSWER_OPTIONS.get(new_status, "")
    if not want_option:
        raise SpecctlError(f"--desk-item records an accept or reject answer, not '{new_status}'")
    option, producer = _answered_desk_question(
        root, item_id, f"dec:{dec.dec_id}", ask_hint=_DESK_ASK_HINT.format(dec_id=dec.dec_id)
    )
    if option != want_option:
        raise SpecctlError(
            f"{item_id} was answered '{option or 'with free text'}', not '{want_option}'",
            why=f"--status {new_status} records the answer '{want_option}'.",
        )
    if new_status == DEC_STATUS_ACCEPTED and dec.tier >= 2 and producer not in _DESK_OPERATOR_PRODUCERS:
        raise SpecctlError(
            f"{dec.dec_id} is Tier 2, and {item_id} was answered by '{producer}', not the operator",
            why="Only the operator accepts a Tier 2 decision; a council, rule, or advisor may brief it "
            "or reject it (helmdesk DEC-0006).",
            next_cmd=f"Ask the operator to answer {item_id} on the desk.",
        )
    return f"- Desk answer: {option}, helmdesk {item_id} (producer: {producer}, {today_utc()})."


# A line that ends a decision entry: any heading, or a Markdown link reference definition.
_ENTRY_END_RE: Final = re.compile(r"^(#{1,6}\s|\[[^\]]+\]:\s)")


def _append_to_decision(text: str, dec_id: str, line: str) -> str:
    """Return `text` with `line` added after the last non-blank line of `dec_id`'s entry.

    The entry runs from its heading to the next heading or link reference definition.
    """
    records = parse_decisions_text(text)
    rec = next(r for r in records if r.dec_id == dec_id)
    lines = text.splitlines(keepends=True)
    # `rec.line` is the 1-based heading line, so it is also the 0-based index of the line after it.
    end = next((i for i in range(rec.line, len(lines)) if _ENTRY_END_RE.match(lines[i])), len(lines))
    while end > rec.line and not lines[end - 1].strip():
        end -= 1
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    lines.insert(end, line + "\n")
    return "".join(lines)


# ---------------------------------------------------------------------------
# Parallel Slice Dispatch (`claim`, `brief --handoff`, `slice-check`)
# ---------------------------------------------------------------------------

_SLICE_LINE_BUDGET_DEFAULT: Final = 400
_TEST_LINE_WEIGHT_DEFAULT: Final[float] = 0.25
# Spine files only `specs` changes; a slice that edits them bypasses Decide Mode.
_SPINE_ENTRIES: Final = ("DECISIONS.md", "decisions", "specs", "dag.jsonl", "gates.json")
_HANDOFF_DONE: Final[Mapping[NodeKind, str]] = {
    NodeKind.CODE: (
        "tests cite each ID and assert behavior; code comments explain why in plain text (no SPEC/REQ/DEC IDs)"
    ),
    NodeKind.REVIEW: (
        "a multi-axis code review reports no BLOCKING finding on the work this node closes out, "
        "and its spec table shows a test exercising each REQ and INV"
    ),
    NodeKind.FORMAL: "the model passes its checker and is frozen with `proof_gate.py --freeze`",
    NodeKind.BRAKE: "each custom check fails on a synthetic violation, then passes on the clean tree",
    NodeKind.SPIKE: "your reply states the measured finding and how you measured it",
    NodeKind.SPEC: "the spec is ready for the user's approval; never approve it yourself",
}
_IMPLEMENTER_RULES: Final = "agents/implementer.md"  # under docs/; a brake node writes it
_IMPLEMENTER_RULES_DIR: Final = "agents/implementer"  # under docs/; optional path-scoped stack rules
_SPECIALIST_GATES_DIR: Final = "agents/gates"  # under docs/; path-scoped code/spec review gates
_STAGE_ALIASES: Final[Mapping[str, frozenset[str]]] = {
    "code": frozenset({"code", "review", "code-review"}),
    "spec": frozenset({"spec", "spec-review", "grill"}),
}


def _parse_frontmatter_lists(text: str) -> dict[str, tuple[str, ...]]:
    """Parse leading YAML frontmatter keys (inline lists, block `- item` lists, or scalars)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx < 0:
        return {}
    result: dict[str, list[str]] = {}
    current_key = ""
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_key:
            item = _strip_yaml_comment(stripped[2:]).strip().strip("\"'")
            if item:
                result.setdefault(current_key, []).append(item)
            continue
        if ":" in line and not line[0].isspace():
            key, _, raw_val = line.partition(":")
            current_key = key.strip()
            val = _strip_yaml_comment(raw_val).strip()
            if val:
                items = [s.strip().strip("\"'") for s in _parse_yaml_list_or_scalar(val)]
                result[current_key] = [s for s in items if s]
            else:
                result.setdefault(current_key, [])
    return {k: tuple(v) for k, v in result.items()}


def _match_agent_docs(
    ctx: "_DispatchContext",
    subdir: str,
    target_paths: Sequence[str],
    *,
    stage: str = "",
) -> tuple[bool, list[str]]:
    """Return `(any_files_exist, matched_rel_paths)` for `docs/<subdir>/*.md` matching `target_paths`.

    Matches frontmatter `triggers` (or `targets` alias) globs against `target_paths` via
    `_paths_overlap`. When a file declares `stages`, it matches only if `stage` (or an alias) is
    listed; omitting `stages` matches any stage whose paths overlap `triggers`.
    """
    folder = ctx.docs_dir / subdir
    if not folder.is_dir():
        return False, []
    md_files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix == ".md")
    if not md_files:
        return False, []
    canonical_targets = tuple(c for t in target_paths if (c := _canonical_target(t)))
    if not canonical_targets:
        return True, []
    accepted_stages = _STAGE_ALIASES.get(stage.lower(), frozenset({stage.lower()})) if stage else frozenset()
    matched: list[str] = []
    for path in md_files:
        try:
            text = safe_read_text(ctx.root, path)
        except SpecctlError:
            continue
        fm = _parse_frontmatter_lists(text)
        file_stages = {s.lower() for s in fm.get("stages", ())}
        if accepted_stages and file_stages and not (file_stages & accepted_stages):
            continue
        raw_globs = fm.get("triggers", ()) + fm.get("targets", ())
        globs = tuple(c for g in raw_globs if (c := _canonical_target(g)))
        if globs and _paths_overlap(canonical_targets, globs):
            matched.append(ctx.docs_path(f"{subdir}/{path.name}"))
    return True, matched
_HANDOFF_SKILLS: Final[Mapping[NodeKind, str]] = {
    NodeKind.CODE: "`tdd`, plus the project's coding standards for this stack",
    NodeKind.REVIEW: "multi-axis code review guidance (correctness, security, spec conformance, design)",
    NodeKind.FORMAL: "formal-verification guidance (model checking and proofs: TLA+, Alloy, Lean, Dafny, Kani)",
    NodeKind.SPEC: "`specs` (references/grill.md)",
}


@dataclass(slots=True, frozen=True)
class _DispatchContext:
    """Workspace state a handoff or slice check reads, loaded once per command."""

    root: pathlib.Path
    docs_dir: pathlib.Path
    docs_rel: str
    specs: Sequence[SpecDoc]
    lookup: _SpecLookup
    decisions: Sequence[DecisionRecord]
    nodes: Sequence[DagNode]
    cfg: Mapping[str, object]
    base_sha: str  # integration HEAD the slice is cut from; "" outside git
    desk_claims: Sequence[_DeskClaim] = ()  # claims of agents in other checkouts, when a desk is bound
    desk_error: str = ""  # why the desk claims could not be read

    @classmethod
    def load(
        cls,
        root: pathlib.Path,
        docs_dir: pathlib.Path,
        nodes: Sequence[DagNode] | None = None,
        *,
        specs: Sequence[SpecDoc] | None = None,
        desk: _DeskClaims | None = None,
    ) -> "_DispatchContext":
        """Load the workspace; `nodes`, `specs`, and `desk` reuse what a caller already read."""
        specs = load_all_specs(root, docs_dir) if specs is None else specs
        rc, head = _git_probe(root, ["rev-parse", "HEAD"])
        if desk is None:
            desk = _desk_claims(root) if _desk_agent() else _DeskClaims()
        return cls(
            root=root,
            docs_dir=docs_dir,
            docs_rel=docs_dir.relative_to(root).as_posix(),
            specs=specs,
            lookup=_SpecLookup.of(specs),
            decisions=parse_decisions_log(root, docs_dir),
            nodes=load_dag_nodes(root, docs_dir) if nodes is None else nodes,
            cfg=_gates_config_or_empty(root, docs_dir),
            base_sha=head if rc == 0 else "",
            desk_claims=desk.claims,
            desk_error=desk.error,
        )

    def docs_path(self, rel: str) -> str:
        return _docs_join(self.docs_rel, rel)

    def held_by_others(self, node_id: str) -> list[_Claim]:
        """Return the claims of in-progress DAG work and of the desk, except `node_id`'s own."""
        held = _in_progress_claims(self.nodes, self.docs_rel, except_id=node_id)
        seen = {nid for nid, _ in held} | {node_id}
        held.extend((f"{c.name} by {c.agent}", c.globs) for c in self.desk_claims if c.name not in seen)
        return held


def _clip(text: str, limit: int) -> str:
    """Return `text` cut at a word boundary to at most `limit` characters, marked with an ellipsis."""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _item_statement(item: NormativeItem) -> str:
    """Return the normative sentence of `item`, without its Enforcement and Verification clauses."""
    cuts = [m.start() for rx in (_ENFORCEMENT_CLAUSE_RE, _VERIFICATION_CLAUSE_RE) if (m := rx.search(item.body))]
    text = item.body[: min(cuts)] if cuts else item.body
    return " ".join(text.split()).rstrip(" -*")


def _slice_line_budget(cfg: Mapping[str, object]) -> int:
    raw = cfg.get("slice_line_budget", _SLICE_LINE_BUDGET_DEFAULT)
    valid = isinstance(raw, int) and not isinstance(raw, bool) and raw > 0
    return raw if valid and isinstance(raw, int) else _SLICE_LINE_BUDGET_DEFAULT


def _test_line_weight(cfg: Mapping[str, object]) -> float:
    """Return weight applied to non-comment test code lines in slice sizing (`0.0`..`1.0`)."""
    if "test_line_weight" not in cfg:
        return _TEST_LINE_WEIGHT_DEFAULT
    raw = cfg["test_line_weight"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not (0.0 <= float(raw) <= 1.0):
        raise SpecctlError(
            "gates.json test_line_weight must be a number between 0.0 and 1.0",
            next_cmd="Fix test_line_weight in docs/gates.json (default 0.25).",
        )
    return float(raw)


def _max_parallel_slices(cfg: Mapping[str, object]) -> int:
    """Return optional WIP cap (`max_parallel_slices` in gates.json); 0 means uncapped."""
    raw = cfg.get("max_parallel_slices", 0)
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0 else 0


def _spine_allowances(node: DagNode, ctx: _DispatchContext) -> tuple[str, ...]:
    """Spine paths `node`'s kind exists to change: spec nodes the specs, formal nodes models, brake gates."""
    match node.kind:
        case NodeKind.SPEC:
            return tuple(ctx.docs_path(e) for e in ("specs", "DECISIONS.md", "decisions"))
        case NodeKind.FORMAL:
            return tuple(
                pathlib.PurePosixPath(sp.rel_path).parent.joinpath("models").as_posix()
                for sp in ctx.lookup.specs_for(node)
            )
        case NodeKind.BRAKE:
            return (ctx.docs_path("gates.json"),)
        case _:
            return ()


def _under_any(path: str, prefixes: Iterable[str]) -> bool:
    p = pathlib.PurePosixPath(path)
    return any(p == pathlib.PurePosixPath(pre) or p.is_relative_to(pre) for pre in prefixes)


def _handoff_items(node: DagNode, ctx: _DispatchContext) -> list[NormativeItem]:
    """Items `node` must deliver, in `--gov` order (see `_SpecLookup.named_items`)."""
    return ctx.lookup.named_items(node)


def _handoff_scope(node: DagNode, ctx: _DispatchContext) -> str:
    """Say what the slice may change, what other slices hold, and which spine files are off limits."""
    globs = _claim_globs(node, ctx.docs_rel)
    if node.targets:
        tests = ", plus the tests that cover them" if node.kind == NodeKind.CODE else ""
        scope = f"Scope: change {', '.join(node.targets)}{tests}."
    elif globs == ("**",):
        scope = "Scope: no targets are set, so this node holds the whole repository; change only what it needs."
    elif globs:
        scope = f"Scope: no targets are set, so this node holds {', '.join(globs)}; change only what it needs."
    else:
        scope = "Scope: work in your own directory under spikes/; never change production code."
    held = [f"{', '.join(paths)} ({holder})" for holder, paths in ctx.held_by_others(node.node_id) if paths]
    if held:
        scope += f" Other slices hold {'; '.join(held)}: do not edit them."
    if ctx.desk_error:
        scope += f" The desk's claims could not be read ({ctx.desk_error}), so slices in other checkouts are not listed."
    allowed = _spine_allowances(node, ctx)
    spine = [ctx.docs_path(e) for e in _SPINE_ENTRIES if not _under_any(ctx.docs_path(e), allowed)]
    may = f"; you may edit {', '.join(allowed)}" if allowed else ""
    return f"{scope} Never edit {', '.join(spine)}{may}."


def _requeue_line(
    node: DagNode, rq: Requeue, gov_specs: Sequence[SpecDoc], decisions: Sequence[DecisionRecord]
) -> str:
    """Tell a re-queued node's implementer what changed, so it changes only that.

    The log starts on the day the earliest decision was logged: its spec edits are drafted
    while it is still proposed, and may be committed before the user accepts it.
    """
    what = f"which changed {', '.join(rq.items)}" if rq.items else "which changed work this node builds on"
    earlier = {
        NodeStatus.DONE.value: " The node was finished before: keep that work and change only what the new "
        "contract requires.",
        NodeStatus.IN_PROGRESS.value: f" An earlier attempt on slice/{node.node_id} predates the change.",
    }.get(rq.was, "")
    if rq.was.startswith("delta of "):
        earlier = f" {rq.was.removeprefix('delta of ')} already delivers the rest; change only what these items now require."
    paths = " ".join(sp.rel_path for sp in gov_specs)
    logged = sorted(d.date for d in decisions if d.dec_id in rq.decisions and _ISO_DATE_RE.match(d.date))
    since = f"{logged[0]}T00:00Z" if logged else rq.at
    show = f" `git log -p --since={since} -- {paths}` shows the spec edits." if paths and since else ""
    return f"Re-queued by {', '.join(rq.decisions)}, {what}.{earlier}{show}"


_NOTE_DATE_PREFIX_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}:\s*")
_HANDOFF_HOUSEKEEPING_PREFIXES: Final[tuple[str, ...]] = (
    "claimed by ",
    "dag-add --update changed ",
    "marked suspect by ",
    "acknowledged",
    "delta of ",
    "done with no ",
    "escalations approved:",
    "recovered interrupted claim",
    "released claim",
)


# A review-fix node's latest note is its task, so the handoff keeps it whole up to this length.
_HANDOFF_LATEST_NOTE_LIMIT: Final = 1500
_DEC_MENTION_RE: Final = re.compile(r"\bDEC-\d{4}\b")
# The coordinator re-reads every reply on each later turn, so a reply stays near this many
# lines, plus one per must-hold item past the tenth.
_HANDOFF_REPLY_LINES: Final = 30


def _substantive_notes(notes: Sequence[str]) -> list[str]:
    """Return `notes` without housekeeping entries, oldest first; a repeated note keeps its latest place."""
    kept_rev: list[str] = []
    seen: set[str] = set()
    for raw in reversed(notes):
        flat = " ".join(raw.split())
        cleaned = _NOTE_DATE_PREFIX_RE.sub("", flat).strip()
        if not cleaned or cleaned in seen:
            continue
        if any(cleaned.lower().startswith(prefix) for prefix in _HANDOFF_HOUSEKEEPING_PREFIXES):
            continue
        seen.add(cleaned)
        kept_rev.append(flat)
    return list(reversed(kept_rev))


def _handoff_scoping_notes(notes: Sequence[str], *, max_notes: int = 3) -> list[tuple[str, bool]]:
    """Return the latest `max_notes` substantive notes, oldest first, each as (text, clipped).

    The newest note keeps up to `_HANDOFF_LATEST_NOTE_LIMIT` characters; older ones are
    background and get 360, or 280 when there are three.
    """
    kept = [_NOTE_DATE_PREFIX_RE.sub("", n).strip() for n in _substantive_notes(notes)[-max_notes:]]
    older = 360 if len(kept) <= 2 else 280
    limits = [older] * (len(kept) - 1) + [_HANDOFF_LATEST_NOTE_LIMIT] if kept else []
    return [(_clip(note, limit), len(note) > limit) for note, limit in zip(kept, limits)]


def _handoff_decision_order(
    decs: Sequence[DecisionRecord],
    node: DagNode,
    must_ids: set[str],
    gov_specs: Sequence[SpecDoc],
) -> list[DecisionRecord]:
    """Order `decs` so the handoff's first few are the ones that bear on this node.

    Groups: those the node names in `--gov` or its notes, then those that change its items,
    then those its specs list in `governed-by`, then the rest. Within a group, a decision
    touching more of the node's items comes first, then a narrower one (fewer impacts, so
    an omnibus ruling does not crowd out a specific one), then the newer one.
    """
    named = set(node.governing) | set(_DEC_MENTION_RE.findall(" ".join(_substantive_notes(node.notes))))
    governing = {dec for sp in gov_specs for dec in sp.governed_by}

    def rank(d: DecisionRecord) -> tuple[int, int, int, int]:
        overlap = len(must_ids.intersection(d.impacts))
        group = 0 if d.dec_id in named else 1 if overlap else 2 if d.dec_id in governing else 3
        m = _DEC_ID_RE.match(d.dec_id)
        return group, -overlap, len(d.impacts), -(int(m.group(1)) if m else 0)

    return sorted(decs, key=rank)


def _render_handoff(node: DagNode, ctx: _DispatchContext) -> str:
    """Write the implementer's whole prompt for `node`: contract, scope, done criteria, pointers.

    It states what must hold and where the boundaries are, and points at commands and
    files for anything more. It prescribes no workflow: the implementer decides how.
    """
    gov_specs = ctx.lookup.specs_for(node)
    must = _handoff_items(node, ctx)
    must_ids = {it.item_id for it in must}
    lines = [
        f"You own DAG node {node.node_id} ({node.kind}): {node.title}.",
        f"Work in the git worktree or checkout you were started in, cut from {ctx.base_sha[:12]}, and commit there."
        if ctx.base_sha
        else "Work in the checkout you were started in.",
    ]
    if node.requeue is not None:
        lines.append(_requeue_line(node, node.requeue, gov_specs, ctx.decisions))
    if gov_specs:
        lines.append(
            "Governed by "
            + "; ".join(f"{sp.doc_id} ({sp.capability}, {sp.effective_track} track): {sp.rel_path}" for sp in gov_specs)
            + "."
        )
    if must:
        lines.append("Must hold:")
        stmt_limit = 900 if len(must) <= 4 else 360
        ver_limit = 360 if len(must) <= 4 else 160
        for it in must:
            stmt = _item_statement(it)
            ver = _extract_clause_segment(it.body, "verification")
            ver_part = f" Verified by: {_clip(ver, ver_limit)}" if ver else ""
            # A clipped contract is half a contract: say where the whole item is.
            cut = len(" ".join(stmt.split())) > stmt_limit or len(" ".join(ver.split())) > ver_limit
            where = f" (clipped: read {it.rel_path}:{it.line})" if cut else ""
            lines.append(f"- {it.item_id}: {_clip(stmt, stmt_limit)}{ver_part}{where}")
    also = [it for sp in gov_specs for it in sp.items if it.kind in ("INV", "ASM") and it.item_id not in must_ids]
    if also:
        shown = ", ".join(f"{it.item_id} ({it.rel_path}:{it.line})" for it in also[:6])
        more = f", and {len(also) - 6} more" if len(also) > 6 else ""
        lines.append(f"Also in force, read when relevant: {shown}{more}.")
    decs = _handoff_decision_order(
        _collect_active_decisions(
            ctx.decisions,
            ctx.specs,
            {sp.doc_id for sp in gov_specs},
            extra_dec_ids={r for r in node.governing if _DEC_ID_RE.match(r)},
        ),
        node,
        must_ids,
        gov_specs,
    )
    if decs:
        shown = "; ".join(
            f"{d.dec_id}{'' if d.status.strip().lower() == DEC_STATUS_ACCEPTED else f' ({d.status})'}: "
            f"{_clip(d.summary or d.title, 120).rstrip('.')}"
            for d in decs[:5]
        )
        more = f"; {len(decs) - 5} more in `brief`" if len(decs) > 5 else ""
        lines.append(f"Decisions: {shown}{more}.")
    lines.append(_handoff_scope(node, ctx))
    scoping_notes = [
        f"{text} (clipped: the `brief` command below prints it whole)" if cut else text
        for text, cut in _handoff_scoping_notes(node.notes)
    ]
    if len(scoping_notes) == 1:
        lines.append(f"Scope note: {scoping_notes[0]}")
    elif len(scoping_notes) > 1:
        lines.append("Scope notes:")
        for note in scoping_notes:
            lines.append(f"- {note}")

    closing = _closes_unreviewed_spec(node, ctx.nodes, ctx.specs)
    cmds = [cmd for _, cmd in _gate_stage_commands(node, ctx.cfg, _gate_profile(node, ctx.cfg, closing=closing))]
    criterion = _HANDOFF_DONE[node.kind]
    if cmds:
        gate_part = f"; and these exit 0: {', '.join(f'`{c}`' for c in cmds)}"
    elif node.kind == NodeKind.SPIKE:
        gate_part = ""
    else:
        gate_part = f"; {ctx.docs_path('gates.json')} has no commands for this node yet, so run the project's own tests"
    lines.append(f"Done when {criterion}{gate_part}.")
    id_part = f" ({must[0].item_id})" if must else ""
    budget = _slice_line_budget(ctx.cfg)
    weight = _test_line_weight(ctx.cfg)
    weight_desc = (
        f"prod code + {weight:g}× test code, comments excluded"
        if weight > 0
        else "prod code, excluding comments/tests"
    )
    lines.append(
        f'Commit in small steps that each pass those checks, subject "{node.node_id}: <change>{id_part}". '
        f"Past ~{budget} effective SLOC ({weight_desc}), stop early and propose a split; never compress code to fit."
    )
    rules = ctx.docs_dir / _IMPLEMENTER_RULES
    if node.kind == NodeKind.CODE:
        has_stack_rules, matched_stacks = _match_agent_docs(ctx, _IMPLEMENTER_RULES_DIR, node.targets, stage="code")
        rule_files = ([ctx.docs_path(_IMPLEMENTER_RULES)] if rules.is_file() else []) + matched_stacks
        if rule_files:
            joined = (
                f"{rule_files[0]}"
                if len(rule_files) == 1
                else f"{', '.join(rule_files[:-1])}, and {rule_files[-1]}"
            )
            if has_stack_rules and not matched_stacks:
                lines.append(
                    f"Rules: `tdd` and {joined} (no file under {ctx.docs_path(_IMPLEMENTER_RULES_DIR)}/ "
                    "matched these targets; also load the matching `coding` language guide for this stack)."
                )
            else:
                pronoun = "them" if len(rule_files) > 1 else "it"
                lines.append(
                    f"Rules: `tdd` and {joined}. "
                    f"Use {pronoun} as your baseline; load specialist skills only when a trigger there fires."
                )
        else:
            lines.append(f"Skills: {_HANDOFF_SKILLS[NodeKind.CODE]}.")
    elif node.kind in _HANDOFF_SKILLS:
        lines.append(f"Skills: {_HANDOFF_SKILLS[node.kind]}.")
    if node.kind in (NodeKind.REVIEW, NodeKind.SPEC):
        gate_stage = "spec" if node.kind == NodeKind.SPEC else "code"
        gate_paths = (*node.targets, *(sp.rel_path for sp in gov_specs))
        _, matched_gates = _match_agent_docs(ctx, _SPECIALIST_GATES_DIR, gate_paths, stage=gate_stage)
        if matched_gates:
            lines.append(f"Specialist gates (run on a heavy-tier model): {', '.join(matched_gates)}.")
    refs = [f"`{_SCRIPT_PATH} brief {node.node_id} --root .`"]
    if (ctx.docs_dir / "GLOSSARY.md").is_file():
        refs.append(ctx.docs_path("GLOSSARY.md"))
    for sp in gov_specs:
        spec_dir = (ctx.root / sp.rel_path).parent
        refs.extend(p.relative_to(ctx.root).as_posix() for p in (spec_dir / "design.md", spec_dir / "models") if p.exists())
    lines.append(f"More context on demand: {', '.join(refs)}.")
    if node.kind == NodeKind.SPEC:
        lines.append("If a choice is the user's to make, or another spec blocks you, stop and report it.")
    else:
        lines.append(
            "If the spec is wrong, ambiguous, or blocks you, stop and report it; do not edit it or work around it."
        )
    lines.append(_handoff_reply(node, must, cmds))
    return "\n".join(lines) + "\n"


def _handoff_reply(node: DagNode, must: Sequence[NormativeItem], cmds: Sequence[str]) -> str:
    """Ask for a bounded report the coordinator can check item by item without reading the diff."""
    parts: list[str] = []
    if must:
        parts.append('the test proving each must-hold item (or "none")')
    if node.kind == NodeKind.REVIEW:
        parts.append("each BLOCKING finding with its file:line")
    elif node.kind == NodeKind.SPIKE:
        parts.append("the measured finding and how you measured it")
    if cmds:
        parts.append("gate exit codes")
    parts.extend(("commits", "deviations"))
    cap = _HANDOFF_REPLY_LINES + max(0, len(must) - 10)
    # A review's findings are its payload, so they never count against the cap.
    extra = " plus one per finding" if node.kind == NodeKind.REVIEW else ""
    return (
        f"Start your reply with the line \"Node: {node.node_id}\" and line 2 "
        "\"Outcome: READY | SPLIT | ESCALATE_SPEC | ESCALATE_SCOPE | ESCALATE_STUCK\". "
        f"Then ≤{cap} lines{extra}: {', '.join(parts)}. Cite file:line, not diffs or logs. "
        "Make any ESCALATE_* plain-English and self-contained (expand IDs; options, pros/cons, recommendation)."
    )


def _setup_claim_worktree(
    root: pathlib.Path,
    cfg: Mapping[str, object],
    node_id: str,
    base_sha: str,
    *,
    branch_exists: bool,
) -> tuple[bool, str]:
    """Create `.worktrees/<ID>` on `slice/<ID>` and run configured `worktree_setup` commands."""
    wt = (root / ".worktrees" / node_id).resolve()
    branch = f"slice/{node_id}"
    created_new = False
    if wt.exists():
        existing = _worktree_for_branch(root, branch)
        if existing != wt:
            raise SpecctlError(
                f"cannot create worktree '{wt.relative_to(root).as_posix()}': path already exists",
                next_cmd=f"git worktree remove .worktrees/{node_id}",
            )
        action = "reused"
    else:
        wt.parent.mkdir(parents=True, exist_ok=True)
        git_args = (
            ["worktree", "add", str(wt), branch]
            if branch_exists
            else ["worktree", "add", str(wt), "-b", branch, base_sha or "HEAD"]
        )
        rc, output = _git_probe(root, git_args)
        if rc != 0:
            raise SpecctlError(
                f"failed to create worktree for {node_id}: {output.strip()}",
                next_cmd=f"git worktree prune && git worktree add .worktrees/{node_id} -b {branch} {base_sha[:12] or 'HEAD'}",
            )
        created_new = True
        action = "attached" if branch_exists else "created"

    def _rollback_new_worktree() -> None:
        if created_new:
            _git_probe(root, ["worktree", "remove", "--force", str(wt)])
            if not branch_exists:
                _git_probe(root, ["branch", "-D", branch])

    raw_setup = cfg.get("worktree_setup", [])
    setup_cmds = [str(c).strip() for c in raw_setup if str(c).strip()] if isinstance(raw_setup, list) else []
    raw_timeout = cfg.get("timeout_seconds", 120)
    timeout_sec = float(raw_timeout) if isinstance(raw_timeout, (int, float)) and raw_timeout > 0 else 120.0
    for cmd_str in setup_cmds:
        try:
            argv_cmd = shlex.split(cmd_str)
        except ValueError as exc:
            _rollback_new_worktree()
            raise SpecctlError(f"invalid shell quoting in worktree_setup: {cmd_str}", why=str(exc)) from exc
        if not argv_cmd:
            continue
        try:
            proc = subprocess.run(
                argv_cmd, shell=False, cwd=str(wt), timeout=timeout_sec, capture_output=True, text=True, check=False
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            _rollback_new_worktree()
            raise SpecctlError(f"worktree_setup failed in .worktrees/{node_id} ({cmd_str}): {exc}") from exc
        if proc.returncode != 0:
            _rollback_new_worktree()
            snippet = (proc.stderr or proc.stdout or "").strip()[:400]
            raise SpecctlError(
                f"worktree_setup exited {proc.returncode} in .worktrees/{node_id} ({cmd_str}): {snippet}"
            )
    return True, action


def cmd_claim(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Claim ready nodes that no in-progress work overlaps, and print one handoff per node."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(args.dry_run)
    label = str(args.as_label).strip()
    count = int(args.count)
    if count < 1:
        raise SpecctlError("--count must be at least 1", next_cmd=f"{_SCRIPT_PATH} claim --count 1 --root .")
    desk_agent = _desk_agent()
    if desk_agent and label and label != desk_agent:
        raise SpecctlError(
            f"--as '{label}' differs from {_DESK_AGENT_ENV}='{desk_agent}'",
            why="On the desk, a claim belongs to the agent name helmdesk runs you under.",
            next_cmd=f"{_SCRIPT_PATH} claim --root .",
        )
    label = desk_agent or label

    create_wt = bool(getattr(args, "create_worktrees", False))
    if create_wt:
        ok_dirty, dirty_integration = _dirty_integration_files(root, docs_dir)
        if not ok_dirty:
            raise SpecctlError("cannot inspect integration checkout cleanliness", next_cmd="git status")
        if dirty_integration:
            raise SpecctlError(
                f"integration checkout has uncommitted tracked changes ({', '.join(dirty_integration[:5])})",
                why=(
                    "Worktrees are cut from HEAD and 'land' refuses dirty integration checkouts, "
                    "so uncommitted edits would be missing from the slice and block landing."
                ),
                next_cmd="Commit or stash integration-branch edits, then re-run claim --create-worktrees.",
            )

    docs_rel = docs_dir.relative_to(root).as_posix()
    with workspace_lock(root, dry_run=dry_run):
        nodes = load_dag_nodes(root, docs_dir)
        specs = load_all_specs(root, docs_dir)
        kind_filter, milestone_filter = str(args.kind or ""), str(args.milestone or "")
        ready = compute_ready_nodes(
            nodes, specs, docs_rel=docs_rel, kind_filter=kind_filter, milestone_filter=milestone_filter
        )
        requested_ids = list(dict.fromkeys(str(nid) for nid in (getattr(args, "node_ids", None) or [])))
        if requested_ids:
            by_id = {n.node_id: n for n in nodes}
            ready_by_id = {n.node_id: n for n in ready}
            for nid in requested_ids:
                node = by_id.get(nid)
                if node is None:
                    raise SpecctlError(
                        f"unknown DAG node: {nid}",
                        next_cmd=f"{_SCRIPT_PATH} status --root .",
                    )
                if node.status != NodeStatus.PENDING:
                    raise SpecctlError(
                        f"cannot claim {nid}: status is '{node.status}', expected 'pending'",
                        next_cmd=f"{_SCRIPT_PATH} status --root .",
                    )
                if nid not in ready_by_id:
                    raise SpecctlError(
                        f"cannot claim {nid}: node is not ready (check blockers, governing specs, or filters)",
                        next_cmd=f"{_SCRIPT_PATH} brief {nid} --root .",
                    )
            ready = [ready_by_id[nid] for nid in requested_ids]
        desk = _desk_claims(root) if desk_agent else _DeskClaims()
        if desk.error:
            raise SpecctlError(
                "cannot read the desk's claims, so nothing was claimed",
                why=desk.error,
                next_cmd=f"Start 'helmdesk serve', or unset {_DESK_AGENT_ENV} to claim without the desk.",
            )
        if desk.unsupported:
            err.write(f"warning: {desk.unsupported}; claiming in dag.jsonl only.\n")
        held = _in_progress_claims(nodes, docs_rel) + [(c.name, c.globs) for c in desk.claims]
        on_desk = bool(desk_agent) and not desk.unsupported and not dry_run
        wip_cap = _max_parallel_slices(_gates_config_or_empty(root, docs_dir))
        active_count = sum(1 for n in nodes if n.status == NodeStatus.IN_PROGRESS)
        pick_limit: int | None
        wip_exhausted = False
        if requested_ids:
            pick_limit = None
        elif args.wave:
            if wip_cap > 0:
                slots = max(0, wip_cap - active_count)
                if slots == 0:
                    wip_exhausted = True
                pick_limit = slots
            else:
                pick_limit = None
        else:
            pick_limit = count
        if wip_exhausted:
            rnd = _ClaimRound(waiting=[n.node_id for n in ready])
            err.write(
                f"WIP cap reached ({active_count}/{wip_cap} slices in progress via max_parallel_slices); "
                "finish or land an active slice before claiming more.\n"
            )
        else:
            rnd = _pick_disjoint(
                ready,
                held,
                docs_rel=docs_rel,
                limit=pick_limit,
                take=(lambda cand: _desk_call(root, "issue", "claim", f"dag:{cand.node_id}")) if on_desk else None,
            )
        if rnd.stopped and not rnd.picked:
            raise SpecctlError(
                "the desk could not claim any node, so nothing was claimed",
                why=rnd.stopped,
                next_cmd=f"Start 'helmdesk serve', or unset {_DESK_AGENT_ENV} to claim without the desk.",
            )
        picked_ids = {n.node_id for n in rnd.picked}
        date_str = today_utc()
        note = f"{date_str}: claimed by {label or 'the main agent'}"
        updated = [
            _moved_node(n, NodeStatus.IN_PROGRESS, notes=(*n.notes, note), date_str=date_str, claimed_by=label)
            if n.node_id in picked_ids
            else n
            for n in nodes
        ]
        if picked_ids:
            save_dag_nodes(root, docs_dir, updated, dry_run=dry_run)
            _write_backlog(root, docs_dir, updated, dry_run=dry_run)
        ctx = _DispatchContext.load(root, docs_dir, updated, specs=specs, desk=desk)
    # Ready nodes that wait only because their files overlap held work, this claim included.
    waiting = rnd.waiting
    updated_by_id = {n.node_id: n for n in updated}
    claimed = [updated_by_id[n.node_id] for n in rnd.picked]
    in_place_review = {n.node_id for n in claimed if n.kind == NodeKind.REVIEW and not create_wt}
    # The coordinator forwards a one-line prompt; the implementer fetches its own handoff,
    # so the handoff text never passes through the coordinator's context twice.
    handoffs = {n.node_id: _render_handoff(n, ctx) for n in claimed} if args.handoff else {}
    prompts = {n.node_id: _implementer_prompt(n.node_id, root) for n in claimed if n.node_id not in in_place_review}
    if dry_run:
        err.write(f"[DRY-RUN] Would claim {len(claimed)} node(s).\n")
    for nid, why in rnd.refused.items():
        err.write(f"helmdesk refused {nid}: {why}\n")
    # A branch left by an earlier attempt (often one a decision made suspect) needs a choice.
    leftover = {
        n.node_id
        for n in claimed
        if n.node_id not in in_place_review
        and _git_probe(root, ["rev-parse", "--verify", "--quiet", f"refs/heads/slice/{n.node_id}"])[0] == 0
    }
    for nid in sorted(leftover):
        err.write(
            f"note: slice/{nid} exists from an earlier attempt. Resume it (rebase it onto {ctx.base_sha[:12] or 'HEAD'} "
            f"in its worktree) or drop it (git branch -D slice/{nid}) before cutting a new worktree.\n"
        )
    if rnd.stopped:
        err.write(f"warning: {rnd.stopped}; kept the {len(claimed)} claim(s) made before it.\n")

    wt_status: dict[str, str] = {}
    if create_wt and not dry_run:
        created_in_wave: list[tuple[str, str]] = []
        try:
            for n in claimed:
                _, action = _setup_claim_worktree(
                    root, ctx.cfg, n.node_id, ctx.base_sha, branch_exists=n.node_id in leftover
                )
                wt_status[n.node_id] = action
                created_in_wave.append((n.node_id, action))
        except Exception:
            for nid, act in reversed(created_in_wave):
                if act in ("created", "attached"):
                    _git_probe(root, ["worktree", "remove", "--force", str((root / ".worktrees" / nid).resolve())])
                if act == "created":
                    _git_probe(root, ["branch", "-D", f"slice/{nid}"])
            if picked_ids:
                with workspace_lock(root, dry_run=False):
                    save_dag_nodes(root, docs_dir, nodes, dry_run=False)
                    _write_backlog(root, docs_dir, nodes, dry_run=False)
            raise

    if args.json:
        claimed_rows: list[dict[str, object]] = []
        for n in claimed:
            row: dict[str, object] = {
                "id": n.node_id,
                "kind": str(n.kind),
                "title": n.title,
                "targets": list(n.targets),
                "claimed_by": n.claimed_by,
                "claimed_at": n.claimed_at,
            }
            if n.node_id in in_place_review:
                row["mode"] = "in_place"
                row["brief_cmd"] = f"{_SCRIPT_PATH} brief {n.node_id} --root {root}"
            else:
                row["branch"] = f"slice/{n.node_id}"
                row["branch_exists"] = n.node_id in leftover
                row["worktree"] = f".worktrees/{n.node_id}"
                if n.node_id in wt_status:
                    row["worktree_status"] = wt_status[n.node_id]
                row["prompt"] = prompts[n.node_id]
            if args.handoff:
                row["handoff"] = handoffs[n.node_id]
            claimed_rows.append(row)
        json.dump(
            {
                "dry_run": dry_run,
                "base": ctx.base_sha,
                "claimed": claimed_rows,
                "waiting": waiting,
                "refused": rnd.refused,
                "stopped": rnd.stopped,
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        for n in claimed:
            loc = "in_place" if n.node_id in in_place_review else f"slice/{n.node_id}"
            out.write(f"{n.node_id}\t{n.kind}\t{','.join(n.targets)}\t{loc}\n")
    elif not claimed and (waiting or rnd.refused):
        parts = [f"{', '.join(waiting)} overlap files that in-progress work holds"] if waiting else []
        if rnd.refused:
            parts.append(f"helmdesk refused {', '.join(rnd.refused)} (reasons above)")
        out.write(f"Nothing to claim: {'; '.join(parts)}. Finish or release that work first.\n")
    elif not claimed:
        out.write("Nothing to claim: no DAG node is ready. Run 'status' to see what holds work back.\n")
    else:
        for n in claimed:
            if n.node_id in in_place_review:
                body = handoffs[n.node_id] if args.handoff else f"Brief: {_SCRIPT_PATH} brief {n.node_id} --root {root}\n"
                out.write(f"Claimed {n.node_id} ({n.kind}): {n.title} [in place]\n\n{body}\n")
                continue
            wt_note = f" [worktree {wt_status[n.node_id]}: .worktrees/{n.node_id}]" if n.node_id in wt_status else ""
            body = handoffs[n.node_id] if args.handoff else f"Implementer prompt: {prompts[n.node_id]}\n"
            out.write(f"Claimed {n.node_id} ({n.kind}): {n.title}{wt_note}\n\n{body}\n")
    return 0


def _implementer_prompt(node_id: str, root: pathlib.Path) -> str:
    """Return the whole prompt for a slice implementer: where to work, and how to fetch its task.

    The handoff comes from the integration checkout, which holds the live claims; the slice
    worktree holds `dag.jsonl` as of the base commit.
    """
    worktree = root / ".worktrees" / node_id
    return (
        f"Work and commit only in {worktree} (branch slice/{node_id}). First run "
        f"`{_SCRIPT_PATH} brief {node_id} --handoff --root {root}`: its output is your task."
    )


def _claim_label(node: DagNode) -> str:
    """Render an in-progress node as `T-001 (worker-1, since 2026-12-07T19:20Z)`."""
    details = [p for p in (node.claimed_by, f"since {node.claimed_at}" if node.claimed_at else "") if p]
    return f"{node.node_id} ({', '.join(details)})" if details else node.node_id


_LEDGER_ID_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")


@dataclass(slots=True)
class _SliceLedger:
    """One node's slice record between claim and `transition`: gate results and approvals.

    It lives in git's common directory, so every worktree of the repository shares it and
    no working tree changes. Leaving in_progress folds it into the node and deletes it.
    Outside git, or for an ID that is not a safe file name, nothing is kept.
    """

    common_dir: pathlib.Path | None
    node_id: str
    gate_failures: int = 0
    stop_cord_strikes: int = 0
    approved: list[dict[str, str]] = dataclasses.field(default_factory=list)  # finding, by, at
    tested: dict[str, object] = dataclasses.field(default_factory=dict)  # commit, profile, stages, at

    @property
    def path(self) -> pathlib.Path | None:
        return None if self.common_dir is None else self.common_dir / "specctl" / "slices" / f"{self.node_id}.json"

    @classmethod
    def open(cls, root: pathlib.Path, node_id: str) -> "_SliceLedger":
        rc, common = _git_probe(root, ["rev-parse", "--git-common-dir"])
        if rc != 0 or not common or not _LEDGER_ID_RE.fullmatch(node_id):
            return cls(None, node_id)
        ledger = cls((root / common).resolve(), node_id)
        path = ledger.path
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path is not None and path.is_file() else {}
        except (OSError, ValueError):
            raw = {}  # A damaged record only loses counts: approvals and tested runs must be redone.
        if isinstance(raw, dict):
            for key in ("gate_failures", "stop_cord_strikes"):
                val = raw.get(key, 0)
                if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
                    setattr(ledger, key, val)
            approved = raw.get("approved", [])
            if isinstance(approved, list):
                ledger.approved = [
                    {k: str(v) for k, v in a.items()} for a in approved if isinstance(a, dict) and a.get("finding")
                ]
            tested = raw.get("tested", {})
            ledger.tested = tested if isinstance(tested, dict) else {}
        return ledger

    def save(self) -> None:
        if self.common_dir is None or self.path is None:
            return
        body = {
            "node": self.node_id,
            "gate_failures": self.gate_failures,
            "stop_cord_strikes": self.stop_cord_strikes,
            "approved": self.approved,
            "tested": self.tested,
        }
        try:
            atomic_write_text(self.common_dir, self.path, json.dumps(body, indent=2) + "\n", dry_run=False)
        except OSError as exc:
            if exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
                return
            raise

    def clear(self) -> None:
        if self.path is not None and self.path.exists():
            try:
                self.path.unlink(missing_ok=True)
            except OSError as exc:
                if exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
                    return
                raise

    def approved_findings(self) -> set[str]:
        return {a["finding"] for a in self.approved}


# ---------------------------------------------------------------------------
# Escalation rules (`gates.json` "escalate"): diffs a person must approve
# ---------------------------------------------------------------------------

_ESCALATE_KEYS: Final = frozenset({"paths", "add_only", "deletions", "max_changed_lines"})


@dataclass(slots=True, frozen=True)
class _EscalateRules:
    paths: tuple[str, ...] = ()  # any change under these globs needs approval
    add_only: tuple[str, ...] = ()  # files here may be added, never changed or deleted
    deletions: bool = False  # deleting any file needs approval
    max_changed_lines: int = 0  # a larger slice needs approval; 0 means no cap

    @classmethod
    def of(cls, cfg: Mapping[str, object]) -> "_EscalateRules":
        """Read the `escalate` block, raising on a malformed one so no rule is silently dropped."""
        raw = cfg.get("escalate", {})
        fix = "Fix the escalate block in docs/gates.json (see the spec-driven development inner loop's gate templates)."
        if not isinstance(raw, dict):
            raise SpecctlError("gates.json 'escalate' must be an object", next_cmd=fix)
        unknown = sorted(set(raw) - _ESCALATE_KEYS)
        if unknown:
            raise SpecctlError(f"gates.json 'escalate' has unknown key(s): {', '.join(unknown)}", next_cmd=fix)
        globs: dict[str, tuple[str, ...]] = {}
        for key in ("paths", "add_only"):
            listed = raw.get(key, [])
            if not isinstance(listed, list) or not all(isinstance(g, str) and _canonical_target(g) for g in listed):
                raise SpecctlError(f"gates.json escalate.{key} must be a list of relative path globs", next_cmd=fix)
            globs[key] = tuple(_canonical_target(g) for g in listed)
        deletions = raw.get("deletions", False)
        cap = raw.get("max_changed_lines", 0)
        if not isinstance(deletions, bool):
            raise SpecctlError("gates.json escalate.deletions must be true or false", next_cmd=fix)
        if isinstance(cap, bool) or not isinstance(cap, int) or cap < 0:
            raise SpecctlError("gates.json escalate.max_changed_lines must be a non-negative integer", next_cmd=fix)
        return cls(globs["paths"], globs["add_only"], deletions, cap)


@dataclass(slots=True, frozen=True)
class _SliceChange:
    path: str
    status: str  # git's one-letter status: A, M, D, T
    lines: int  # added plus deleted lines from numstat; 0 for binary files
    code_lines: int = -1  # non-blank, non-comment changed lines (-1 falls back to lines)


@dataclass(slots=True, frozen=True)
class _SliceLineMetrics:
    raw_lines: int
    prod_code_lines: int
    test_code_lines: int
    effective_lines: int
    test_line_weight: float


def _escalation_findings(
    rules: _EscalateRules,
    changes: Sequence[_SliceChange],
    *,
    test_weight: float = _TEST_LINE_WEIGHT_DEFAULT,
) -> list[tuple[str, str, str]]:
    """Return `(finding key, path, message)` for each change a person must approve.

    The size finding's key carries the effective line count, so an approval covers that size only.
    """
    found: list[tuple[str, str, str]] = []
    for ch in changes:
        if rules.paths and _paths_overlap((ch.path,), rules.paths):
            found.append((f"path:{ch.path}", ch.path, "protected path (escalate.paths)"))
        elif rules.add_only and ch.status != "A" and _paths_overlap((ch.path,), rules.add_only):
            verb = "deletes" if ch.status == "D" else "changes"
            found.append((f"add-only:{ch.path}", ch.path, f"{verb} a file that may only be added (escalate.add_only)"))
        elif rules.deletions and ch.status == "D":
            found.append((f"delete:{ch.path}", ch.path, "deletes a file (escalate.deletions)"))
    total = _slice_line_metrics(changes, test_weight).effective_lines
    if rules.max_changed_lines and total > rules.max_changed_lines:
        found.append((f"size:{total}", "", f"{total} changed lines exceed escalate.max_changed_lines ({rules.max_changed_lines})"))
    return found


_NON_CODE_SUFFIXES: Final = frozenset({
    ".md", ".markdown", ".txt", ".rst", ".json", ".jsonl", ".yaml", ".yml", ".toml", ".lock", ".svg", ".csv",
})
_ANTICHEAT_SUPPRESS_RE: Final = re.compile(
    r"//\s*nolint\b|#\s*noqa\b|#\s*type:\s*ignore\b|@ts-ignore\b|@ts-expect-error\b|"
    r"eslint-disable\b|#\[allow\(|pragma:\s*no\s*cover\b|rubocop:disable\b|"
    r"(?://|#)\s*arch:allow\b|\bnosemgrep\b|\bnosec\b|\bgosec:disable\b|\bbandit:skip\b"
)
_ANTICHEAT_TEST_MODE_RE: Final = re.compile(
    r"\btesting\.Testing\s*\(|NODE_ENV\s*===?\s*['\"]test['\"]|"
    r"\b(?:JEST_WORKER_ID|VITEST|PYTEST_CURRENT_TEST)\b|"
    r"['\"]unittest['\"]\s+in\s+sys\.modules\b|"
    r"os\.Getenv\(\s*[\"'](?:GO_TEST|TESTING|UNIT_TEST)[\"']\s*\)"
)
_ANTICHEAT_SKIP_TEST_RE: Final = re.compile(
    r"\.(?:Skip|Skipf|SkipNow)\s*\(|@(?:unittest\.skip|pytest\.mark\.skip)\b|"
    r"\b(?:it|test|describe)\.skip\s*\(|\bx(?:it|test|describe)\s*\(|#\[ignore\b"
)
_TEST_DECL_RE: Final = re.compile(
    r"^\s*(?:func\s+((?:Test|Fuzz|Benchmark)[A-Za-z0-9_]+)\s*\(|"
    r"(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\(|"
    r"(?:pub\s+)?(?:async\s+)?fn\s+(test_[A-Za-z0-9_]+)\s*\(|"
    r"(?:it|test)\(\s*['\"`]([^'\"`]+)['\"`])"
)


def _anticheat_findings(
    root: pathlib.Path, base: str, head: str, changes: Sequence[_SliceChange]
) -> list[tuple[str, str, str]]:
    """Scan added/removed diff lines for suppressions, test-mode prod hooks, or skipped/deleted tests."""
    code_paths = {
        ch.path
        for ch in changes
        if ch.status != "D"
        and pathlib.PurePosixPath(ch.path).suffix.lower() not in _NON_CODE_SUFFIXES
        and not _is_generated_path(ch.path)
    }
    if not code_paths:
        return []
    rc, diff_out = _git_probe(root, ["diff", "-U0", "--no-color", "--no-ext-diff", f"{base}..{head}"])
    if rc != 0 or not diff_out:
        return []
    current = ""
    suppressions: dict[str, list[str]] = {}
    test_modes: dict[str, list[str]] = {}
    skips: dict[str, list[str]] = {}
    removed_tests: dict[str, set[str]] = {}
    added_tests: dict[str, set[str]] = {}
    for line in diff_out.splitlines():
        if line.startswith("+++ b/"):
            cand = line[6:]
            current = cand if cand in code_paths else ""
            continue
        if line.startswith("+++ ") or line.startswith("--- ") or not current:
            continue
        if line.startswith("+"):
            body = line[1:]
            m_sup = _ANTICHEAT_SUPPRESS_RE.search(body)
            if m_sup:
                suppressions.setdefault(current, []).append(m_sup.group(0).strip())
            if _is_test_path(current):
                m_skip = _ANTICHEAT_SKIP_TEST_RE.search(body)
                if m_skip:
                    skips.setdefault(current, []).append(m_skip.group(0).strip())
                m_decl = _TEST_DECL_RE.match(body)
                if m_decl:
                    name = next((g for g in m_decl.groups() if g), "")
                    if name:
                        added_tests.setdefault(current, set()).add(name)
            else:
                m_tm = _ANTICHEAT_TEST_MODE_RE.search(body)
                if m_tm:
                    test_modes.setdefault(current, []).append(m_tm.group(0).strip())
        elif line.startswith("-") and _is_test_path(current):
            m_decl = _TEST_DECL_RE.match(line[1:])
            if m_decl:
                name = next((g for g in m_decl.groups() if g), "")
                if name:
                    removed_tests.setdefault(current, set()).add(name)
    found: list[tuple[str, str, str]] = []
    for path in sorted(code_paths):
        reasons: list[str] = []
        if path in suppressions:
            uniq = ", ".join(dict.fromkeys(suppressions[path]))
            reasons.append(f"lint/type suppression ({uniq})")
        if path in test_modes:
            uniq = ", ".join(dict.fromkeys(test_modes[path]))
            reasons.append(f"test-mode hook in production code ({uniq})")
        if path in skips:
            uniq = ", ".join(dict.fromkeys(skips[path]))
            reasons.append(f"skipped test ({uniq})")
        deleted = sorted(removed_tests.get(path, set()) - added_tests.get(path, set()))
        if deleted:
            reasons.append(f"deleted test(s): {', '.join(deleted[:4])}")
        if reasons:
            found.append((f"anticheat:{path}", path, f"anti-cheat check: {'; '.join(reasons)}"))
    return found


def _escalation_approved(key: str, approved: set[str]) -> bool:
    """Whether `approved` covers `key`; an approved size covers any smaller slice."""
    if not key.startswith("size:"):
        return key in approved
    lines = int(key.removeprefix("size:"))
    sizes = (a.removeprefix("size:") for a in approved if a.startswith("size:"))
    return any(s.isdigit() and int(s) >= lines for s in sizes)


@dataclass(slots=True, frozen=True)
class _SliceIssue:
    severity: Severity
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"severity": str(self.severity), "path": self.path, "message": self.message}


def _git_read_or_fail(root: pathlib.Path, git_args: Sequence[str]) -> str:
    """Return a git read's output, or raise when git fails, so a failed diff never reads as an empty one."""
    rc, output = _git_probe(root, git_args)
    if rc != 0:
        raise SpecctlError(
            f"'git {' '.join(git_args)}' failed (exit {rc})",
            why="slice-check cannot judge a slice whose files or commits it cannot list; "
            "a shallow clone without the merge base is a common cause.",
            next_cmd="git fetch --unshallow",
        )
    return output


def _git_commit_or_fail(root: pathlib.Path, ref: str) -> None:
    rc, _ = _git_probe(root, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    if rc != 0:
        raise SpecctlError(
            f"'{ref}' is not a commit in this repository",
            why="slice-check compares the slice's commits against the base it was cut from.",
            next_cmd="git log --oneline -5",
        )


_C_COMMENT_EXTS: Final = frozenset({
    ".go", ".rs", ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".java", ".kt", ".kts",
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".cs", ".swift", ".dart", ".scala", ".zig",
    ".proto", ".css", ".scss", ".less", ".jsonc", ".groovy", ".gradle", ".php", ".v", ".sv",
})
_PY_COMMENT_EXTS: Final = frozenset({".py", ".pyi"})
_HASH_COMMENT_EXTS: Final = frozenset({
    ".sh", ".bash", ".zsh", ".rb", ".pl", ".pm", ".r", ".yaml", ".yml", ".toml", ".mk",
    ".tf", ".hcl", ".nim", ".cr", ".ex", ".exs", ".nix", ".cmake", ".fish", ".awk", ".ps1",
})
_HASH_COMMENT_NAMES: Final = frozenset({
    "makefile", "dockerfile", "justfile", "vagrantfile", "gemfile", "rakefile",
})
_DASH_COMMENT_EXTS: Final = frozenset({".sql", ".lua", ".hs", ".lean", ".elm", ".ada", ".vhdl"})
_XML_COMMENT_EXTS: Final = frozenset({".html", ".htm", ".xml", ".svg", ".vue", ".svelte", ".xhtml"})
_SEMI_COMMENT_EXTS: Final = frozenset({".lisp", ".lsp", ".clj", ".cljs", ".cljc", ".edn", ".el", ".scm", ".rkt", ".s", ".asm", ".ini"})
_PERCENT_COMMENT_EXTS: Final = frozenset({".tex", ".erl", ".hrl", ".pro"})


def _comment_style_for_path(path: str) -> str:
    p = pathlib.PurePosixPath(path)
    ext = p.suffix.lower()
    if ext in _C_COMMENT_EXTS:
        return "c"
    if ext in _PY_COMMENT_EXTS:
        return "py"
    if ext in _HASH_COMMENT_EXTS or p.name.lower() in _HASH_COMMENT_NAMES:
        return "hash"
    if ext in _DASH_COMMENT_EXTS:
        return "dash"
    if ext in _XML_COMMENT_EXTS:
        return "xml"
    if ext in _SEMI_COMMENT_EXTS:
        return "semi"
    if ext in _PERCENT_COMMENT_EXTS:
        return "percent"
    return ""


def _is_comment_or_blank(line: str, style: str, in_block: str) -> tuple[bool, str]:
    """Return `(skip, next_in_block)` for one diff line, excluding blank and comment-only lines."""
    s = line.strip()
    if not s:
        return True, in_block
    if in_block:
        if in_block not in s:
            return True, in_block
        after = s.split(in_block, 1)[1].strip()
        if not after:
            return True, ""
        return _is_comment_or_blank(after, style, "")
    if style == "c":
        if s.startswith("//"):
            return True, ""
        if s.startswith("/*"):
            rest = s[2:]
            if "*/" in rest:
                after = rest.split("*/", 1)[1].strip()
                return (True, "") if not after else _is_comment_or_blank(after, style, "")
            return True, "*/"
        if s.startswith("*/"):
            after = s[2:].strip()
            return (True, "") if not after else _is_comment_or_blank(after, style, "")
        if s == "*" or s.startswith("* "):
            return True, ""
    elif style == "py":
        if s.startswith("#"):
            return True, ""
        for q in ('"""', "'''"):
            for prefix in (q, "r" + q, "R" + q, "u" + q, "U" + q):
                if s.startswith(prefix):
                    rest = s[len(prefix):]
                    return (True, "") if q in rest else (True, q)
    elif style == "hash":
        if s.startswith("#"):
            return True, ""
    elif style == "dash":
        if s.startswith("--[["):
            return (True, "") if "]]" in s[4:] else (True, "]]")
        if s.startswith("--"):
            return True, ""
        for open_d, close_d in (("/-", "-/"), ("{-", "-}"), ("/*", "*/")):
            if s.startswith(open_d):
                rest = s[len(open_d):]
                if close_d in rest:
                    after = rest.split(close_d, 1)[1].strip()
                    return (True, "") if not after else _is_comment_or_blank(after, style, "")
                return True, close_d
    elif style == "xml":
        if s.startswith("<!--"):
            rest = s[4:]
            if "-->" in rest:
                after = rest.split("-->", 1)[1].strip()
                return (True, "") if not after else _is_comment_or_blank(after, style, "")
            return True, "-->"
    elif style == "semi":
        if s.startswith(";"):
            return True, ""
    elif style == "percent":
        if s.startswith("%"):
            return True, ""
    return False, ""


def _count_diff_code_lines(root: pathlib.Path, span: str) -> dict[str, int]:
    """Count non-blank, non-comment added/deleted lines per file from a unified-0 git diff."""
    patch = _git_read_or_fail(
        root, ["-c", "core.quotepath=false", "diff", "-U0", "--no-renames", "--no-color", "--no-ext-diff", span]
    )
    counts: dict[str, int] = {}
    cur_path = ""
    style = ""
    in_hunk = False
    in_block_add = ""
    in_block_del = ""
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            cur_path = ""
            style = ""
            in_hunk = False
            in_block_add = ""
            in_block_del = ""
        elif not in_hunk and line.startswith("--- a/"):
            cur_path = line[6:]
            style = _comment_style_for_path(cur_path)
            counts.setdefault(cur_path, 0)
        elif not in_hunk and line.startswith("+++ b/"):
            cur_path = line[6:]
            style = _comment_style_for_path(cur_path)
            counts.setdefault(cur_path, 0)
        elif line.startswith("@@ "):
            in_hunk = True
            in_block_add = ""
            in_block_del = ""
        elif in_hunk and cur_path:
            if line.startswith("+"):
                skip, in_block_add = _is_comment_or_blank(line[1:], style, in_block_add)
                if not skip:
                    counts[cur_path] = counts.get(cur_path, 0) + 1
            elif line.startswith("-"):
                skip, in_block_del = _is_comment_or_blank(line[1:], style, in_block_del)
                if not skip:
                    counts[cur_path] = counts.get(cur_path, 0) + 1
    return counts


def _slice_changes(root: pathlib.Path, base: str, head: str) -> list[_SliceChange]:
    """List the files a slice changes, with git's status letter, raw lines, and non-comment SLOC.

    -z keeps paths unquoted, so non-ASCII names match the claims they fall under, and
    --no-renames shows a move as a delete plus an add, so a rename cannot hide either path.
    """
    span = f"{base}...{head}"
    lines: dict[str, int] = {}
    for record in _git_read_or_fail(root, ["diff", "--numstat", "-z", "--no-renames", span]).split("\0"):
        parts = record.split("\t", 2)
        if len(parts) == 3:
            added, deleted, path = parts
            lines[path] = sum(int(x) for x in (added, deleted) if x.isdigit())
    code_counts = _count_diff_code_lines(root, span)
    fields = _git_read_or_fail(root, ["diff", "--name-status", "-z", "--no-renames", span]).split("\0")
    return [
        _SliceChange(path, status[:1], lines.get(path, 0), code_counts.get(path, 0))
        for status, path in zip(fields[0::2], fields[1::2], strict=False)
        if status and path
    ]


def _dirty_paths(root: pathlib.Path) -> list[str] | None:
    """Return the tracked and untracked paths that differ from HEAD, or None when git cannot tell."""
    rc_t, tracked = _git_probe(root, ["diff", "--name-only", "-z", "HEAD"])
    rc_u, untracked = _git_probe(root, ["ls-files", "--others", "--exclude-standard", "-z"])
    if rc_t != 0 or rc_u != 0:
        return None
    return sorted({p for p in (*tracked.split("\0"), *untracked.split("\0")) if p})


def _worktree_for_branch(root: pathlib.Path, branch: str) -> pathlib.Path | None:
    """Return the registered worktree that has `branch` checked out, or None."""
    rc, listing = _git_probe(root, ["worktree", "list", "--porcelain"])
    if rc != 0:
        return None
    for block in listing.split("\n\n"):
        fields = dict(ln.split(" ", 1) for ln in block.splitlines() if " " in ln)
        if fields.get("branch") == f"refs/heads/{branch}" and fields.get("worktree"):
            return pathlib.Path(fields["worktree"]).resolve()
    return None


def _slice_line_metrics(
    changes: Sequence[_SliceChange], test_weight: float = _TEST_LINE_WEIGHT_DEFAULT
) -> _SliceLineMetrics:
    """Compute raw, production SLOC, test SLOC, and effective weighted SLOC (excluding comments/blanks/generated)."""
    raw = sum(ch.lines for ch in changes)
    prod = 0
    test = 0
    for ch in changes:
        if _is_generated_path(ch.path):
            continue
        n = ch.lines if ch.code_lines < 0 else ch.code_lines
        if _is_test_path(ch.path):
            test += n
        else:
            prod += n
    effective = prod + round(test * test_weight)
    return _SliceLineMetrics(raw, prod, test, effective, test_weight)


def _slice_prod_lines(changes: Sequence[_SliceChange]) -> int:
    """Count non-blank, non-comment changed lines in hand-written production files."""
    return _slice_line_metrics(changes, 0.0).prod_code_lines


def _format_slice_size(metrics: _SliceLineMetrics, *, budget: int = 0) -> str:
    """Render concise SLOC breakdown for slice-check and land output."""
    if metrics.test_code_lines > 0 and metrics.test_line_weight > 0:
        body = (
            f"{metrics.prod_code_lines} prod + {metrics.test_code_lines} test SLOC "
            f"× {metrics.test_line_weight:g} = {metrics.effective_lines} effective"
        )
    else:
        body = f"{metrics.prod_code_lines} prod SLOC"
    return f"{body}, budget {budget}" if budget > 0 else body


def _slice_issues(
    node: DagNode,
    ctx: _DispatchContext,
    changes: Sequence[_SliceChange],
    subjects: Sequence[tuple[str, str]],
) -> list[_SliceIssue]:
    """Check one slice's files and commits against its claim, the other claims, and the spine."""
    issues: list[_SliceIssue] = []
    held = ctx.held_by_others(node.node_id)
    if ctx.desk_error:
        issues.append(_SliceIssue(Severity.CHECK, "", f"claims of other agents were not checked: {ctx.desk_error}"))
    allowed = _spine_allowances(node, ctx)
    spine = [ctx.docs_path(e) for e in _SPINE_ENTRIES]
    for path in (ch.path for ch in changes):
        holder = next((nid for nid, paths in held if _paths_overlap((path,), paths)), "")
        if holder:
            issues.append(_SliceIssue(Severity.BLOCKING, path, f"held by in-progress work {holder}; merging both slices conflicts"))
        elif _under_any(path, spine) and not _under_any(path, allowed):
            issues.append(_SliceIssue(Severity.BLOCKING, path, "spec spine file; only `specs` changes it"))
        elif node.targets and not _paths_overlap((path,), node.targets) and not _is_test_path(path):
            issues.append(_SliceIssue(Severity.CHECK, path, f"outside {node.node_id}'s targets"))
    for sha, subject in subjects:
        if node.node_id not in subject:
            issues.append(_SliceIssue(Severity.CHECK, sha, f"commit subject does not name {node.node_id}: {subject}"))
    if not subjects:
        issues.append(_SliceIssue(Severity.CHECK, "", "no commits between base and head"))
    metrics = _slice_line_metrics(changes, _test_line_weight(ctx.cfg))
    budget = _slice_line_budget(ctx.cfg)
    if metrics.effective_lines > budget:
        issues.append(_SliceIssue(
            Severity.CHECK,
            "",
            f"{metrics.effective_lines} effective SLOC ({_format_slice_size(metrics)}) exceed the {budget}-line slice budget; "
            "land a coherent commit and split remaining work into follow-up nodes, or confirm with the user",
        ))
    return issues


_SLICE_NOT_IN_PLAY: Final[Mapping[NodeStatus, str]] = {
    NodeStatus.SUSPECT: "an accepted decision changed its contract; re-align and ack it, then claim it again",
    NodeStatus.BLOCKED: "resolve the block, then claim it again",
    NodeStatus.DONE: "it is already done, so this branch is stale",
    NodeStatus.SKIPPED: "it was skipped, so this branch is stale",
}


def _stale_slice_issues(node: DagNode, author_times: Sequence[int]) -> list[_SliceIssue]:
    """Block a slice whose node is not open for work, or whose commits all predate a re-queue.

    A pending node passes, since an independent worker's claim lives on the desk. Author
    times survive a rebase, so rebasing an old slice does not make it look new.
    """
    why = _SLICE_NOT_IN_PLAY.get(node.status)
    if why:
        return [_SliceIssue(Severity.BLOCKING, "", f"{node.node_id} is {node.status}: {why}")]
    rq = node.requeue
    if rq is None or not author_times:
        return []
    try:
        since = dt.datetime.strptime(rq.at, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.UTC).timestamp()
    except ValueError:
        return []
    if any(t >= since for t in author_times):
        return []
    return [_SliceIssue(
        Severity.BLOCKING,
        "",
        f"every commit predates {', '.join(rq.decisions)} ({rq.at}), which changed this node's contract; "
        "rework the slice for it, or drop the branch and start again",
    )]


def _escalation_approver(root: pathlib.Path, node_id: str, note: str, item_id: str) -> str:
    """Return who approved a slice's escalations, checking the desk answer when one is named.

    While helmdesk binds this agent, only the operator's desk answer approves; without a
    desk, `note` records the user's own words from chat.
    """
    if item_id:
        option, producer = _answered_desk_question(
            root, item_id, f"esc:{node_id}", ask_hint=_DESK_ESC_HINT.format(node_id=node_id)
        )
        if option != "approve":
            raise SpecctlError(f"{item_id} was answered '{option or 'with free text'}', not 'approve'")
        if producer not in _DESK_OPERATOR_PRODUCERS:
            raise SpecctlError(
                f"{item_id} was answered by '{producer}', not the operator",
                why="Only the operator approves an escalated slice; a council or advisor may brief it.",
                next_cmd=f"Ask the operator to answer {item_id} on the desk.",
            )
        return f"helmdesk {item_id} (producer: {producer})"
    if _desk_agent():
        raise SpecctlError(
            "--approve-escalations needs --desk-item while this agent runs under helmdesk",
            why="On the desk, the operator approves an escalated slice by answering its question.",
            next_cmd=_DESK_ESC_HINT.format(node_id=node_id),
        )
    return f"chat: {_clip(note, 200)}"


def _slice_gate_run(
    root: pathlib.Path,
    ctx: _DispatchContext,
    node: DagNode,
    head: str,
    *,
    worktree: str,
    profile: str,
    ledger: _SliceLedger,
    err: TextIO,
) -> dict[str, object]:
    """Run `node`'s gates in its slice worktree, on exactly the commit a fast-forward lands.

    The worktree must be clean, sit at `head`, and contain the integration tip, so the
    tested tree is the merged tree. A failure counts on the ledger; a pass is recorded
    there, so `transition --run-gates` reuses it when HEAD reaches that commit.
    """
    wt = (root / (worktree or f".worktrees/{node.node_id}")).resolve()
    report: dict[str, object] = {"ran": False, "ok": False, "worktree": str(wt)}
    rc, listing = _git_probe(root, ["worktree", "list", "--porcelain"])
    registered = {
        pathlib.Path(ln.removeprefix("worktree ")).resolve() for ln in listing.splitlines() if ln.startswith("worktree ")
    }
    head_sha = _git_read_or_fail(root, ["rev-parse", f"{head}^{{commit}}"])
    _, wt_sha = _git_probe(wt, ["rev-parse", "HEAD"])
    dirty = _dirty_paths(wt) if wt in registered else None
    tip = ctx.base_sha
    contains_tip = bool(tip) and _git_probe(root, ["merge-base", "--is-ancestor", tip, head_sha])[0] == 0
    if rc != 0 or wt not in registered:
        why = f"{wt} is not a worktree of this repository"
    elif wt_sha != head_sha:
        why = f"the worktree is at {wt_sha[:12] or 'no commit'}, not at {head} ({head_sha[:12]})"
    elif dirty is None or dirty:
        why = "the worktree has uncommitted changes, so the tested tree would not be the merged one"
    elif not contains_tip:
        why = f"{head} does not contain the integration tip {tip[:12]}; rebase it first (git -C {wt} rebase {tip[:12]})"
    else:
        why = ""
    if why:
        report["why"] = why
        return report
    wt_docs = wt / ctx.docs_rel
    # The integration checkout's DAG says whether this is the spec's last open slice.
    effective = _gate_profile(
        node, ctx.cfg, profile, closing=_closes_unreviewed_spec(node, ctx.nodes, ctx.specs)
    )
    ok, stages, env_err = _run_gate_commands(
        wt, wt_docs, node, load_all_specs(wt, wt_docs), load_dag_nodes(wt, wt_docs),
        gate_profile=effective, allow_empty=True, err=err,
    )
    report.update({"ran": True, "ok": ok, "commit": head_sha, "profile": effective, "stages": list(stages)})
    if env_err:
        report["env_error"] = True
    if ok:
        ledger.tested = {"commit": head_sha, "profile": effective, "stages": list(stages), "at": now_utc_minute()}
    else:
        if not env_err:
            ledger.gate_failures += 1
        ledger.tested = {}
    ledger.save()
    return report


def cmd_slice_check(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Check a finished slice before merging: files, commit subjects, size, escalations, and gates."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    ctx = _DispatchContext.load(root, docs_dir)
    node = _find_node(ctx.nodes, str(args.node_id).strip())
    base = str(args.base).strip()
    head = str(args.head).strip() or "HEAD"
    for ref in (base, head):
        _git_commit_or_fail(root, ref)
    rules = _EscalateRules.of(ctx.cfg)
    changes = _slice_changes(root, base, head)
    log = _git_read_or_fail(root, ["log", "--format=%h%x09%at%x09%s", f"{base}..{head}"])
    commits = [ln.split("\t", 2) for ln in log.splitlines() if ln.count("\t") >= 2]
    subjects = [(sha, subject) for sha, _, subject in commits]

    test_weight = _test_line_weight(ctx.cfg)
    ledger = _SliceLedger.open(root, node.node_id)
    findings = [
        *_escalation_findings(rules, changes, test_weight=test_weight),
        *_anticheat_findings(root, base, head, changes),
    ]
    note = " ".join(str(args.approve_escalations or "").split())
    if note or args.desk_item:
        unapproved = [k for k, _, _ in findings if not _escalation_approved(k, ledger.approved_findings())]
        if not note:
            raise SpecctlError("--desk-item needs --approve-escalations", next_cmd="Add --approve-escalations '<why>'.")
        if not unapproved:
            raise SpecctlError(f"{node.node_id} has no escalation waiting for approval")
        if ledger.common_dir is None:
            raise SpecctlError("approvals are kept in git, and this is not a git repository")
        by = _escalation_approver(root, node.node_id, note, str(args.desk_item or "").strip())
        ledger.approved.extend({"finding": k, "by": by, "at": now_utc_minute()} for k in unapproved)
        ledger.save()
    approved = ledger.approved_findings()
    issues = [*_stale_slice_issues(node, [int(at) for _, at, _ in commits if at.isdigit()]),
              *_slice_issues(node, ctx, changes, subjects)]
    for key, path, message in findings:
        if _escalation_approved(key, approved):
            issues.append(_SliceIssue(Severity.CHECK, path, f"{message}; approved"))
        else:
            issues.append(_SliceIssue(Severity.BLOCKING, path, f"{message}; needs the user's approval"))
    blocking = [i for i in issues if i.severity == Severity.BLOCKING]

    gates: dict[str, object] = {}
    if args.run_gates and blocking:
        gates = {"ran": False, "ok": False, "why": "fix the BLOCKING items first"}
    elif args.run_gates:
        gates = _slice_gate_run(
            root, ctx, node, head, worktree=str(args.worktree or ""), profile=str(args.gate_profile), ledger=ledger, err=err
        )
    failed = bool(blocking) or (bool(args.strict) and bool(issues)) or (bool(gates) and not gates["ok"])
    metrics = _slice_line_metrics(changes, test_weight)
    budget = _slice_line_budget(ctx.cfg)

    if args.json:
        payload: dict[str, object] = {
            "id": node.node_id,
            "base": base,
            "head": head,
            "ok": not failed,
            "commits": len(subjects),
            "files": [ch.path for ch in changes],
            "changed_lines": metrics.raw_lines,
            "prod_changed_lines": metrics.prod_code_lines,
            "prod_code_lines": metrics.prod_code_lines,
            "test_code_lines": metrics.test_code_lines,
            "effective_lines": metrics.effective_lines,
            "test_line_weight": metrics.test_line_weight,
            "budget": budget,
            "issues": [i.to_dict() for i in issues],
            "escalations": [
                {"finding": k, "path": p, "message": m, "approved": _escalation_approved(k, approved)}
                for k, p, m in findings
            ],
        }
        if gates:
            payload["gates"] = gates
        json.dump(payload, out, indent=2)
        out.write("\n")
    elif args.plain:
        for i in issues:
            out.write(f"{i.severity}\t{i.path}\t{i.message}\n")
        if gates:
            out.write(f"GATES\t{gates.get('commit', '')}\t{'ok' if gates['ok'] else gates.get('why', 'failed')}\n")
    else:
        size_note = _format_slice_size(metrics, budget=budget)
        out.write(
            f"slice-check {node.node_id}: {len(subjects)} commit(s), {len(changes)} file(s), "
            f"{metrics.raw_lines} changed line(s) ({size_note}).\n"
        )
        for i in issues:
            where = f"{i.path}: " if i.path else ""
            out.write(f"  {i.severity} {where}{i.message}\n")
        stage_list = gates.get("stages")
        stages = ", ".join(str(s) for s in stage_list) if isinstance(stage_list, list) else ""
        if gates.get("ok"):
            out.write(f"  Gates passed on {str(gates['commit'])[:12]} ({gates['profile']}: {stages or 'no commands'}).\n")
        elif gates.get("ran"):
            out.write(f"  Gates failed in {gates['worktree']} (output above).\n")
        elif gates:
            out.write(f"  Gates not run: {gates['why']}.\n")
        if any(not _escalation_approved(k, approved) for k, _, _ in findings):
            out.write(
                "  Show the user these escalations; with their approval, rerun with --approve-escalations "
                "'<their words>'.\n"
            )
        out.write(
            "✗ Do not merge: fix the BLOCKING items first.\n" if blocking
            else "✗ Do not merge: the gates did not pass.\n" if gates and not gates["ok"]
            else f"✓ Ready to merge: fast-forward to {str(gates['commit'])[:12]}.\n" if gates
            else "✓ Ready to merge.\n" if not failed
            else "✗ Warnings fail under --strict.\n"
        )
    return 1 if failed else 0


def cmd_land(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Rebase, slice-check with gates, fast-forward merge, transition done, and clean up one slice worktree."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    dry_run = bool(getattr(args, "dry_run", False))
    node_id = str(args.node_id).strip()
    nodes = load_dag_nodes(root, docs_dir)
    specs = load_all_specs(root, docs_dir)
    node = _find_node(nodes, node_id)

    # Validate transition legality and SP009 BEFORE rebasing or merging anything.
    _require_legal_transition(node, NodeStatus.DONE)
    refusal = _formal_guard_refusal(node, NodeStatus.DONE, nodes, specs)
    if refusal:
        err.write(refusal)
        return 1

    base = str(args.base or "").strip()
    if not base:
        rc_b, branch_name = _git_probe(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        base = branch_name.strip() if rc_b == 0 and branch_name.strip() and branch_name.strip() != "HEAD" else "HEAD"
    head = str(args.head or "").strip() or f"slice/{node_id}"
    for ref in (base, head):
        _git_commit_or_fail(root, ref)

    head_tip = _git_read_or_fail(root, ["rev-parse", "HEAD"]).strip()
    base_tip = _git_read_or_fail(root, ["rev-parse", f"{base}^{{commit}}"]).strip()
    if base_tip != head_tip:
        raise SpecctlError(
            f"--base '{base}' ({base_tip[:12]}) does not match checked-out HEAD ({head_tip[:12]})",
            why="'land' merges into the checked-out integration branch.",
            next_cmd=f"git checkout {base}",
        )

    ok_dirty, dirty_integration = _dirty_integration_files(root, docs_dir)
    if not ok_dirty:
        raise SpecctlError("cannot inspect integration checkout cleanliness", next_cmd="git status")
    if dirty_integration:
        err.write(
            f"error: integration checkout has uncommitted tracked changes ({', '.join(dirty_integration[:5])}); "
            "commit or stash them before landing.\n"
        )
        return 1

    wt_arg = str(args.worktree or "").strip()
    wt = (root / wt_arg).resolve() if wt_arg else (root / ".worktrees" / node_id).resolve()
    if not wt.exists():
        found_wt = _worktree_for_branch(root, head)
        if found_wt is not None:
            wt = found_wt
    rc_list, listing = _git_probe(root, ["worktree", "list", "--porcelain"])
    registered = {
        pathlib.Path(ln.removeprefix("worktree ")).resolve() for ln in listing.splitlines() if ln.startswith("worktree ")
    }
    if rc_list != 0 or wt not in registered:
        raise SpecctlError(
            f"slice worktree '{wt}' is not registered for {node_id}",
            why="'land' rebases and runs gates inside the slice worktree before merging.",
            next_cmd="Check 'git worktree list' or pass --worktree <path>.",
        )
    wt_dirty = _dirty_paths(wt)
    if wt_dirty is None or wt_dirty:
        err.write(f"error: slice worktree '{wt}' has uncommitted changes; commit or clean before landing.\n")
        return 1

    if dry_run:
        check_buf = io.StringIO()
        check_ns = argparse.Namespace(
            root=str(root),
            docs_dir=args.docs_dir,
            node_id=node_id,
            base=base,
            head=head,
            strict=bool(args.strict),
            run_gates=False,
            worktree=str(wt),
            gate_profile=str(args.gate_profile),
            approve_escalations="",
            desk_item="",
            json=True,
            plain=False,
        )
        check_rc = cmd_slice_check(check_ns, out=check_buf, err=err)
        check_report = json.loads(check_buf.getvalue()) if check_buf.getvalue().strip() else {}
        if args.json:
            json.dump(
                {
                    "id": node_id,
                    "dry_run": True,
                    "ok": check_rc == 0,
                    "base": base,
                    "head": head,
                    "merged": False,
                    "slice_check": check_report,
                },
                out,
                indent=2,
            )
            out.write("\n")
        elif args.plain:
            out.write(f"{node_id}\tdry_run\t{'ok' if check_rc == 0 else 'blocked'}\n")
        else:
            status_word = "would land" if check_rc == 0 else "would block"
            changed = int(check_report.get("changed_lines", 0) or 0)
            size_note = _format_slice_size(
                _SliceLineMetrics(
                    changed,
                    int(check_report.get("prod_code_lines", check_report.get("prod_changed_lines", changed)) or 0),
                    int(check_report.get("test_code_lines", 0) or 0),
                    int(check_report.get("effective_lines", check_report.get("prod_changed_lines", changed)) or 0),
                    float(check_report.get("test_line_weight", _TEST_LINE_WEIGHT_DEFAULT)),
                )
            )
            out.write(
                f"[DRY-RUN] {node_id} — {_clip(node.title, 56)}: {status_word} {head} onto {base} "
                f"({check_report.get('commits', 0)} commit(s), {changed} changed line(s), {size_note}).\n"
            )
            for issue in check_report.get("issues", []):
                if isinstance(issue, dict):
                    where = f"{issue.get('path')}: " if issue.get("path") else ""
                    out.write(f"  {issue.get('severity')} {where}{issue.get('message')}\n")
        return check_rc

    rebased = False
    if not args.no_rebase:
        rc_reb, reb_out = _git_probe(wt, ["rebase", base])
        if rc_reb != 0:
            _git_probe(wt, ["rebase", "--abort"])
            err.write(f"error: rebase of {head} onto {base} failed (aborted): {reb_out.strip()[:400]}\n")
            return 1
        rebased = True

    check_buf = io.StringIO()
    check_ns = argparse.Namespace(
        root=str(root),
        docs_dir=args.docs_dir,
        node_id=node_id,
        base=base,
        head=head,
        strict=bool(args.strict),
        run_gates=True,
        worktree=str(wt),
        gate_profile=str(args.gate_profile),
        approve_escalations=str(args.approve_escalations or ""),
        desk_item=str(args.desk_item or ""),
        json=True,
        plain=False,
    )
    check_rc = cmd_slice_check(check_ns, out=check_buf, err=err)
    check_report = json.loads(check_buf.getvalue()) if check_buf.getvalue().strip() else {}
    if check_rc != 0:
        if args.json:
            json.dump({"id": node_id, "ok": False, "stage": "slice-check", "slice_check": check_report}, out, indent=2)
            out.write("\n")
        else:
            err.write(f"error: slice-check failed for {node_id}; slice was not merged.\n")
            for issue in check_report.get("issues", []):
                if isinstance(issue, dict):
                    where = f"{issue.get('path')}: " if issue.get("path") else ""
                    err.write(f"  {issue.get('severity')} {where}{issue.get('message')}\n")
            gates_info = check_report.get("gates")
            if isinstance(gates_info, dict) and not gates_info.get("ok"):
                why = str(gates_info.get("why") or "gates failed (see output above)")
                err.write(f"  GATES: {why}\n")
        return check_rc

    rc_ff, ff_out = _git_probe(root, ["merge", "--ff-only", head])
    if rc_ff != 0:
        err.write(f"error: fast-forward merge of {head} into {base} failed: {ff_out.strip()[:400]}\n")
        return 1
    commit_sha = _git_read_or_fail(root, ["rev-parse", "HEAD"]).strip()

    tr_buf = io.StringIO()
    tr_ns = argparse.Namespace(
        root=str(root),
        docs_dir=args.docs_dir,
        dry_run=False,
        node_id=node_id,
        status=NodeStatus.DONE.value,
        note=str(args.note or ""),
        disputed="",
        run_gates=True,
        allow_empty_gates=bool(args.allow_empty_gates),
        gate_profile=str(args.gate_profile),
        json=True,
        plain=False,
    )
    tr_rc = cmd_transition(tr_ns, out=tr_buf, err=err)
    if tr_rc != 0:
        return tr_rc

    wt_removed = False
    branch_deleted = False
    if not args.keep_worktree:
        rc_rm, rm_out = _git_probe(root, ["worktree", "remove", str(wt)])
        if rc_rm == 0:
            wt_removed = True
            rc_br, br_out = _git_probe(root, ["branch", "-d", head])
            if rc_br == 0:
                branch_deleted = True
            else:
                err.write(f"warning: merged {node_id}, but could not delete branch '{head}': {br_out.strip()}\n")
        else:
            err.write(f"warning: merged {node_id}, but could not remove worktree '{wt}': {rm_out.strip()}\n")

    if args.json:
        json.dump(
            {
                "id": node_id,
                "ok": True,
                "base": base,
                "head": head,
                "commit": commit_sha,
                "rebased": rebased,
                "merged": True,
                "worktree_removed": wt_removed,
                "branch_deleted": branch_deleted,
                "slice_check": check_report,
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        out.write(f"{node_id}\t{commit_sha[:12]}\tmerged\tdone\n")
    else:
        changed = int(check_report.get("changed_lines", 0) or 0)
        size_note = _format_slice_size(
            _SliceLineMetrics(
                changed,
                int(check_report.get("prod_code_lines", check_report.get("prod_changed_lines", changed)) or 0),
                int(check_report.get("test_code_lines", 0) or 0),
                int(check_report.get("effective_lines", check_report.get("prod_changed_lines", changed)) or 0),
                float(check_report.get("test_line_weight", _TEST_LINE_WEIGHT_DEFAULT)),
            )
        )
        cleanup = (
            f"removed {wt.relative_to(root).as_posix() if wt.is_relative_to(root) else wt} and {head}"
            if wt_removed and branch_deleted
            else "kept worktree"
            if args.keep_worktree
            else "cleanup incomplete (see warnings)"
        )
        out.write(
            f"Landed {node_id} — {_clip(node.title, 56)} ({commit_sha[:12]}): "
            f"{check_report.get('commits', 0)} commit(s), "
            f"{changed} changed line(s) ({size_note}); transitioned done; {cleanup}.\n"
        )
    return 0


def cmd_gates(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Run a node's gate commands in this checkout without changing dag.jsonl."""
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    nodes = load_dag_nodes(root, docs_dir)
    node = _find_node(nodes, str(args.node_id).strip())
    specs = load_all_specs(root, docs_dir)
    profile = _gate_profile(
        node,
        _load_gates_config(root, docs_dir),
        str(args.gate_profile),
        closing=_closes_unreviewed_spec(node, nodes, specs),
    )
    ok, stages, _ = _run_gate_commands(
        root, docs_dir, node, specs, nodes, gate_profile=profile, allow_empty=True, err=err
    )
    if args.json:
        json.dump({"id": node.node_id, "profile": profile, "ok": ok, "stages": list(stages)}, out, indent=2)
        out.write("\n")
    elif args.plain:
        out.write(f"{node.node_id}\t{profile}\t{'ok' if ok else 'failed'}\n")
    else:
        mark = "✓ Gates passed" if ok else "✗ Gates failed"
        out.write(f"{mark} for {node.node_id} ({profile}: {', '.join(stages) or 'no commands ran'}).\n")
    return 0 if ok else 1


_STOP_CORD_NODE_RE: Final = re.compile(r"^\W*Node:\W*([A-Za-z][A-Za-z0-9_-]{0,31})\b", re.MULTILINE)
_STOP_CORD_EXEMPT_OUTCOME_RE: Final = re.compile(
    r"^\W*Outcome:\W*(SPLIT|ESCALATE_SPEC|ESCALATE_SCOPE|ESCALATE_STUCK)\b", re.MULTILINE
)
_STOP_CORD_STRIKES: Final = 3


def _stop_cord_target(payload: Mapping[str, object]) -> tuple[pathlib.Path, pathlib.Path, str] | None:
    """Find the slice a stopping agent worked on: `(checkout, worktree, node ID)`, or None.

    The hook's working directory names the slice when it is a `slice/<ID>` worktree. A
    subagent usually starts in the coordinator's checkout instead, so its reply's
    `Node: <ID>` line names the node, and only a registered worktree on `slice/<ID>` is used.
    """
    cwd = pathlib.Path(str(payload.get("cwd") or os.getcwd()))
    rc, top = _git_probe(cwd, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not top:
        return None
    checkout = pathlib.Path(top).resolve()
    _, branch = _git_probe(checkout, ["symbolic-ref", "--short", "-q", "HEAD"])
    if branch.startswith("slice/") and _LEDGER_ID_RE.fullmatch(branch.removeprefix("slice/")):
        return checkout, checkout, branch.removeprefix("slice/")
    match = _STOP_CORD_NODE_RE.search(str(payload.get("last_assistant_message", "")))
    worktree = _worktree_for_branch(checkout, f"slice/{match.group(1)}") if match else None
    return (checkout, worktree, match.group(1)) if match and worktree is not None else None


def cmd_stop_cord(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Claude Code SubagentStop hook: send a slice implementer back while its slice fails.

    It reads the hook's JSON on stdin and, at most `--strikes` times per slice, blocks the
    stop when the worktree has uncommitted work or fails the gates. Any problem of its
    own lets the agent stop, since `slice-check --run-gates` checks the slice again.
    """
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if isinstance(payload, dict) and _STOP_CORD_EXEMPT_OUTCOME_RE.search(
            str(payload.get("last_assistant_message", ""))
        ):
            return 0
        target = _stop_cord_target(payload) if isinstance(payload, dict) else None
        if target is None:
            return 0
        checkout, worktree, node_id = target
        ledger = _SliceLedger.open(worktree, node_id)
        strikes = max(1, int(args.strikes))
        if ledger.common_dir is None or ledger.stop_cord_strikes >= strikes:
            return 0
        node = None
        for place in (checkout, worktree):
            docs = resolve_contained_path(place, args.docs_dir)
            node = next((n for n in load_dag_nodes(place, docs) if n.node_id == node_id), None)
            if node is not None:
                break
        if node is None:
            return 0
        dirty = _dirty_paths(worktree)
        if dirty is None:
            return 0
        if dirty:
            problem = f"{len(dirty)} path(s) are not committed, starting with {dirty[0]}."
        else:
            wt_docs = resolve_contained_path(worktree, args.docs_dir)
            buf = io.StringIO()
            ok, _, env_err = _run_gate_commands(
                worktree, wt_docs, node, load_all_specs(worktree, wt_docs), load_dag_nodes(worktree, wt_docs),
                gate_profile=str(args.gate_profile), allow_empty=True, err=buf,
            )
            if ok:
                return 0
            if env_err:
                err.write(f"stop-cord: {buf.getvalue().strip()}; letting the agent stop.\n")
                return 0
            problem = "The gates fail: " + _clip(buf.getvalue(), 1200)
        ledger.stop_cord_strikes += 1
        ledger.gate_failures += 1
        ledger.save()
    except (SpecctlError, OSError, ValueError) as exc:
        err.write(f"stop-cord: {exc}; letting the agent stop.\n")
        return 0
    last = (
        " This was the last strike: if you cannot fix it, reply with what fails."
        if ledger.stop_cord_strikes >= strikes else ""
    )
    reason = (
        f"Stop cord, strike {ledger.stop_cord_strikes} of {strikes}: {node_id} is not done. {problem} "
        f"Fix it in {worktree} and commit, then reply again.{last}"
    )
    json.dump({"decision": "block", "reason": reason}, out)
    out.write("\n")
    return 0


# ---------------------------------------------------------------------------
# Repository Verification Gate (`verify` / `check` — Rules SP001..SP014)
# ---------------------------------------------------------------------------

_UNDERSCORE_ITEM_RE: Final = re.compile(
    r"(?:^|(?<=[^a-zA-Z0-9]))(req|inv|asm)_([a-z0-9]+(?:_[a-z0-9]+)*?)_(\d{4})(?=$|[^a-zA-Z0-9])",
    re.IGNORECASE,
)


def _scan_test_referenced_ids(root: pathlib.Path, docs_dir: pathlib.Path) -> set[str]:
    """Collect normative IDs cited in test comments, strings, or test function names."""
    base = root.resolve()
    docs_resolved = docs_dir.resolve()
    referenced: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(base):
        cur_dir = pathlib.Path(dirpath).resolve()
        if cur_dir == docs_resolved or cur_dir.is_relative_to(docs_resolved):
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _SKIP_SCAN_DIRS and not (cur_dir / d).is_symlink()
        )
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            if fpath.is_symlink() or fpath.suffix.lower() not in _CODE_SUFFIXES:
                continue
            rel = fpath.relative_to(base).as_posix()
            if not _is_test_path(rel):
                continue
            try:
                if fpath.stat().st_size > MAX_FILE_BYTES:
                    continue
                content = fpath.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            referenced.update(_ID_TOKEN_RE.findall(content))
            for m_u in _UNDERSCORE_ITEM_RE.finditer(content):
                prefix = m_u.group(1).upper()
                cap_slug = m_u.group(2).lower().replace("_", "-")
                num = m_u.group(3)
                referenced.add(f"{prefix}-{cap_slug}-{num}")
    return referenced


def _legacy_adr_ids(docs_dir: pathlib.Path) -> set[str]:
    adrs_dir = docs_dir / "adrs"
    if not adrs_dir.is_dir():
        return set()
    found: set[str] = set()
    for f in adrs_dir.iterdir():
        m = re.match(r"^(ADR-\d{4})\b", f.name)
        if m:
            found.add(m.group(1))
    return found


_RULE_SEVERITY: Final[Mapping[str, Severity]] = {r.code: r.severity for r in RULES}


def _finding(code: str, path: str, line: int, message: str) -> Finding:
    """Build a finding whose severity always comes from the `RULES` table."""
    return Finding(code, _RULE_SEVERITY[code], path, line, message)


@dataclass(slots=True, frozen=True)
class _AuditContext:
    """Workspace state read by every SP001..SP014 check, loaded once per audit."""

    root: pathlib.Path
    docs_dir: pathlib.Path
    docs_rel: str
    dec_rel: str
    dag_rel: str
    specs: tuple[SpecDoc, ...]
    decisions: tuple[DecisionRecord, ...]
    nodes: tuple[DagNode, ...]
    gov_sites: tuple[GoverningSite, ...]
    test_covered_ids: frozenset[str]
    known_non_dag_ids: frozenset[str]
    known_dag_ids: frozenset[str]
    id_locations: Mapping[str, tuple[str, int]]
    dec_by_id: Mapping[str, DecisionRecord]


def _id_definitions(
    specs: Sequence[SpecDoc],
    decisions: Sequence[DecisionRecord],
    nodes: Sequence[DagNode],
    *,
    dec_rel: str,
    dag_rel: str,
) -> Iterator[tuple[str, str, int]]:
    """Yield `(id, path, line)` for every tracked identifier definition."""
    for doc in specs:
        yield doc.doc_id, doc.rel_path, 1
        for item in doc.items:
            yield item.item_id, item.rel_path, item.line
    for dec in decisions:
        yield dec.dec_id, dec_rel, dec.line
    for node in nodes:
        yield node.node_id, dag_rel, 1


def _load_audit_context(root: pathlib.Path, docs_dir: pathlib.Path) -> _AuditContext:
    docs_rel = docs_dir.relative_to(root).as_posix()
    dec_rel = f"{docs_rel}/DECISIONS.md"
    dag_rel = f"{docs_rel}/dag.jsonl"
    specs = tuple(load_all_specs(root, docs_dir))
    decisions = tuple(parse_decisions_log(root, docs_dir))
    nodes = tuple(load_dag_nodes(root, docs_dir))
    gov_sites = tuple(scan_governing_comments(root, docs_dir))
    test_ids = _scan_test_referenced_ids(root, docs_dir)
    for site in gov_sites:
        if site.is_test:
            test_ids.update(site.ids)
    id_locations: dict[str, tuple[str, int]] = {}
    for ident, path, line in _id_definitions(
        specs, decisions, nodes, dec_rel=dec_rel, dag_rel=dag_rel
    ):
        id_locations.setdefault(ident, (path, line))
    known_non_dag_ids = frozenset(
        {d.doc_id for d in specs}
        | {it.item_id for d in specs for it in d.items}
        | {dec.dec_id for dec in decisions}
        | _legacy_adr_ids(docs_dir)
    )
    return _AuditContext(
        root=root,
        docs_dir=docs_dir,
        docs_rel=docs_rel,
        dec_rel=dec_rel,
        dag_rel=dag_rel,
        specs=specs,
        decisions=decisions,
        nodes=nodes,
        gov_sites=gov_sites,
        test_covered_ids=frozenset(test_ids),
        known_non_dag_ids=known_non_dag_ids,
        known_dag_ids=frozenset(n.node_id for n in nodes),
        id_locations=id_locations,
        dec_by_id={d.dec_id: d for d in decisions},
    )


def _audit_sp001_duplicate_ids(ctx: _AuditContext) -> list[Finding]:
    found: list[Finding] = []
    seen: dict[str, tuple[str, int]] = {}
    for ident, path, line in _id_definitions(
        ctx.specs, ctx.decisions, ctx.nodes, dec_rel=ctx.dec_rel, dag_rel=ctx.dag_rel
    ):
        prev = seen.get(ident)
        if prev is None:
            seen[ident] = (path, line)
            continue
        found.append(
            _finding(
                "SP001",
                path,
                line,
                f"Duplicate identifier '{ident}' (already defined at {prev[0]}:{prev[1]}).",
            )
        )
    return found


def _audit_sp002_broken_refs(ctx: _AuditContext) -> list[Finding]:
    found: list[Finding] = []
    for doc in ctx.specs:
        for ref in (*doc.depends_on, *doc.composes_with, *doc.governed_by):
            if ref not in ctx.known_non_dag_ids:
                found.append(
                    _finding(
                        "SP002",
                        doc.rel_path,
                        1,
                        f"{doc.doc_id} references unknown target '{ref}' in frontmatter.",
                    )
                )
        if doc.governing and doc.governing not in ctx.known_non_dag_ids:
            found.append(
                _finding(
                    "SP002",
                    doc.rel_path,
                    1,
                    f"{doc.doc_id} references unknown governing spec '{doc.governing}'.",
                )
            )
    for dec in ctx.decisions:
        for imp in dec.impacts:
            if imp not in ctx.known_non_dag_ids:
                found.append(
                    _finding("SP002", ctx.dec_rel, dec.line, f"{dec.dec_id} impacts unknown target '{imp}'.")
                )
        for sup in dec.supersedes:
            if sup not in ctx.dec_by_id:
                found.append(
                    _finding(
                        "SP002", ctx.dec_rel, dec.line, f"{dec.dec_id} supersedes unknown decision '{sup}'."
                    )
                )
        m_status = _VALID_DEC_STATUS_RE.match(dec.status.strip())
        successor = m_status.group(1).upper() if m_status and m_status.group(1) else ""
        if successor and successor not in ctx.dec_by_id:
            found.append(
                _finding(
                    "SP002",
                    ctx.dec_rel,
                    dec.status_line or dec.line,
                    f"{dec.dec_id} is superseded by unknown decision '{successor}'.",
                )
            )
    for node in ctx.nodes:
        for gov in node.governing:
            if gov not in ctx.known_non_dag_ids:
                found.append(
                    _finding(
                        "SP002", ctx.dag_rel, 1, f"DAG node '{node.node_id}' governs unknown target '{gov}'."
                    )
                )
        for dep in node.blocked_by:
            if dep not in ctx.known_dag_ids:
                found.append(
                    _finding(
                        "SP002", ctx.dag_rel, 1, f"DAG node '{node.node_id}' blocked_by unknown node '{dep}'."
                    )
                )
    return found


def _audit_sp003_cycles(ctx: _AuditContext) -> list[Finding]:
    """Cycles in the SPEC depends-on graph (item refs map to their SPEC) or DAG blocked_by."""
    item_owner = {it.item_id: d.doc_id for d in ctx.specs for it in d.items}
    spec_adj = {d.doc_id: [item_owner.get(dep, dep) for dep in d.depends_on] for d in ctx.specs}
    found = [
        _finding(
            "SP003",
            f"{ctx.docs_rel}/{_INDEX_REL}",
            1,
            f"Specification dependency cycle detected: {' -> '.join(cyc)}.",
        )
        for cyc in find_graph_cycles(spec_adj)
    ]
    dag_adj = {n.node_id: list(n.blocked_by) for n in ctx.nodes}
    found.extend(
        _finding("SP003", ctx.dag_rel, 1, f"Work Breakdown DAG cycle detected: {' -> '.join(cyc)}.")
        for cyc in find_graph_cycles(dag_adj)
    )
    return found


def _audit_sp004_suspect_and_drift(ctx: _AuditContext) -> list[Finding]:
    found: list[Finding] = [
        _finding(
            "SP004",
            doc.rel_path,
            1,
            f"{doc.doc_id} has status 'suspect'; re-align it, then run "
            f"'{_SCRIPT_PATH} ack {doc.doc_id} --promote-status approved --root .'.",
        )
        for doc in ctx.specs
        if doc.status == "suspect"
    ]
    found.extend(
        _finding(
            "SP004",
            ctx.dag_rel,
            1,
            f"DAG node '{node.node_id}' is 'suspect'; once its spec is re-approved, run "
            f"'{_SCRIPT_PATH} ack {node.node_id} --root .' to re-queue it.",
        )
        for node in ctx.nodes
        if node.status == NodeStatus.SUSPECT
    )
    return found


def _audit_sp005_ambiguous_prose(ctx: _AuditContext) -> list[Finding]:
    """Flag open markers, unedited template text, and ambiguous modals inside REQ/INV items."""
    found: list[Finding] = []
    for doc in ctx.specs:
        if doc.status not in ("approved", "implemented"):
            continue
        found.extend(
            _finding(
                "SP005",
                doc.rel_path,
                line_no,
                f"Unresolved TBD or [Open:] marker in {doc.status} {doc.doc_id}.",
            )
            for line_no in _open_marker_lines(doc)
        )
        found.extend(
            _finding(
                "SP005",
                doc.rel_path,
                line_no,
                f"Unedited template text in {doc.status} {doc.doc_id}; replace it with the real contract.",
            )
            for line_no in _placeholder_lines(safe_read_text(ctx.root, ctx.root / doc.rel_path))
        )
        if doc.kind != "SPEC":
            continue
        for item in doc.items:
            if item.kind not in ("REQ", "INV"):
                continue
            item_prose = re.sub(r"`[^`]*`", "", item.body)
            m_mod = _AMBIGUOUS_MODAL_RE.search(item_prose)
            if m_mod:
                found.append(
                    _finding(
                        "SP005",
                        item.rel_path,
                        item.line,
                        f"Ambiguous modal '{m_mod.group(1)}' in {item.item_id} ({doc.status} {doc.doc_id}); "
                        "use must/must not/can/will.",
                    )
                )
    return found


def _approved_spec_items(ctx: _AuditContext) -> Iterator[tuple[SpecDoc, NormativeItem]]:
    for doc in ctx.specs:
        if doc.kind == "SPEC" and doc.status in ("approved", "implemented"):
            for item in doc.items:
                yield doc, item


def _audit_sp006_missing_contract(ctx: _AuditContext) -> list[Finding]:
    """Require Enforcement and Verification clauses on hardened items.

    A lean item needs neither: its default contract is a seam test citing its ID, which
    SP008 checks before the spec counts as implemented.
    """
    return [
        _finding(
            "SP006",
            item.rel_path,
            item.line,
            f"{item.item_id} in {doc.status} {doc.doc_id} must state both Enforcement and Verification.",
        )
        for doc, item in _approved_spec_items(ctx)
        if doc.effective_track != TRACK_LEAN
        and item.kind in ("REQ", "INV")
        and not (item.has_enforcement and item.has_verification)
    ]


def _audit_sp007_dangling_governing(ctx: _AuditContext) -> list[Finding]:
    return [
        _finding("SP007", site.rel_path, site.line, f"Governing comment cites unknown or deleted ID '{tok}'.")
        for site in ctx.gov_sites
        for tok in site.ids
        if tok not in ctx.known_non_dag_ids
    ]


COVERAGE_GAP_TEST: Final = "test reference"


def _coverage_gaps(ctx: _AuditContext, doc: SpecDoc) -> list[tuple[NormativeItem, list[str]]]:
    """List each REQ/INV of `doc` with the coverage it lacks to count as implemented.

    Every item on both `lean` and `hardened` tracks needs a citing test or a
    declarative `Verification`. Production source comments must explain *why* in
    plain English rather than carrying opaque `Governing:` ID tags.
    """
    gaps: list[tuple[NormativeItem, list[str]]] = []
    for item in doc.items:
        if item.kind not in ("REQ", "INV"):
            continue
        has_tst = item.item_id in ctx.test_covered_ids or item.declarative_verification
        if not has_tst:
            gaps.append((item, [COVERAGE_GAP_TEST]))
    return gaps


def _audit_sp008_uncovered_items(ctx: _AuditContext) -> list[Finding]:
    return [
        _finding(
            "SP008",
            item.rel_path,
            item.line,
            f"{item.item_id} in implemented {doc.doc_id} lacks {' and '.join(missing)}.",
        )
        for doc in ctx.specs
        if doc.kind == "SPEC" and doc.status == "implemented"
        for item, missing in _coverage_gaps(ctx, doc)
    ]


def _audit_sp009_formal_guard(ctx: _AuditContext) -> list[Finding]:
    return [
        _finding(
            "SP009",
            ctx.dag_rel,
            1,
            f"Formal-tier code node '{node.node_id}' is done without a completed 'formal' model node.",
        )
        for node in ctx.nodes
        if node.kind == NodeKind.CODE
        and node.status == NodeStatus.DONE
        and not _has_completed_formal_model(node, ctx.nodes, ctx.specs)
    ]


def _audit_sp010_stale_generated(ctx: _AuditContext) -> list[Finding]:
    """Flag a stale generated view, but only one committed to git.

    `init` keeps both views out of git, and agents read `status` and `brief` instead,
    so a stale untracked copy misleads nobody. Repos that still commit them get the check.
    """
    views: tuple[tuple[str, Callable[[], str]], ...] = (
        (f"{ctx.docs_rel}/{_INDEX_REL}", lambda: render_specs_index(ctx.specs, ctx.docs_rel)),
        (f"{ctx.docs_rel}/{_BACKLOG_REL}", lambda: render_backlog_markdown(ctx.nodes)),
    )
    rc, listed = _git_probe(ctx.root, ["ls-files", "--", *(rel for rel, _ in views)])
    tracked = set(listed.splitlines()) if rc == 0 else set()
    found: list[Finding] = []
    for rel, render in views:
        if rel not in tracked:
            continue
        path = ctx.root / rel
        if not path.is_file() or safe_read_text(ctx.root, path) != render():
            found.append(
                _finding("SP010", rel, 1, f"Committed {rel} is out of sync; run '{_SCRIPT_PATH} render --root .'.")
            )
    return found


def _audit_sp011_decision_hygiene(ctx: _AuditContext) -> list[Finding]:
    found: list[Finding] = []
    for dec in ctx.decisions:
        if not _VALID_DEC_STATUS_RE.match(dec.status.strip()):
            found.append(
                _finding(
                    "SP011",
                    ctx.dec_rel,
                    dec.status_line or dec.line,
                    f"{dec.dec_id} has unknown Status '{dec.status}'; use proposed, proposed (blocked), "
                    "accepted, rejected, or superseded by DEC-NNNN.",
                )
            )
        if dec.tier != 2:
            continue
        if not dec.detail_path:
            found.append(
                _finding(
                    "SP011", ctx.dec_rel, dec.line, f"Tier-2 decision {dec.dec_id} is missing its Detail MADR path."
                )
            )
            continue
        try:
            detail_resolved = resolve_contained_path(ctx.docs_dir, dec.detail_path)
        except SpecctlError as exc:
            found.append(
                _finding(
                    "SP002",
                    ctx.dec_rel,
                    dec.line,
                    f"Tier-2 decision {dec.dec_id} has invalid detail path '{dec.detail_path}': {exc.message}",
                )
            )
            continue
        if not detail_resolved.is_file():
            found.append(
                _finding(
                    "SP011",
                    ctx.dec_rel,
                    dec.line,
                    f"Tier-2 decision {dec.dec_id} is missing its MADR file '{dec.detail_path}'.",
                )
            )
    for doc in ctx.specs:
        if doc.status not in ("approved", "implemented"):
            continue
        for gov_dec in doc.governed_by:
            d_rec = ctx.dec_by_id.get(gov_dec)
            dec_status = d_rec.status.strip().lower() if d_rec is not None else ""
            if d_rec is not None and (
                dec_status.startswith(("superseded", "deprecated")) or dec_status == DEC_STATUS_REJECTED
            ):
                found.append(
                    _finding(
                        "SP011",
                        doc.rel_path,
                        1,
                        f"{doc.doc_id} cites {gov_dec} ({d_rec.status}); update governed-by to active DEC.",
                    )
                )
    return found


def _audit_sp012_weak_modal(ctx: _AuditContext) -> list[Finding]:
    found: list[Finding] = []
    for _doc, item in _approved_spec_items(ctx):
        if item.kind != "REQ":
            continue
        stmt_lines = [
            ln
            for ln in item.body.splitlines()
            if not ln.lstrip().startswith(("- **Enforcement:**", "- **Verification:**"))
        ]
        if not _MUST_MODAL_RE.search(re.sub(r"`[^`]*`", "", " ".join(stmt_lines))):
            found.append(
                _finding(
                    "SP012",
                    item.rel_path,
                    item.line,
                    f"{item.item_id} statement lacks unambiguous lowercase 'must' or 'must not'.",
                )
            )
    return found


def _audit_sp013_expired_decisions(ctx: _AuditContext) -> list[Finding]:
    """Fail closed when an accepted decision's `revisit_by` waiver date is invalid or past UTC today."""
    found: list[Finding] = []
    today = dt.datetime.now(dt.UTC).date()
    for dec in ctx.decisions:
        if dec.status.strip().lower() != DEC_STATUS_ACCEPTED or not dec.revisit_by:
            continue
        if not _ISO_DATE_RE.match(dec.revisit_by):
            found.append(
                _finding(
                    "SP013",
                    ctx.dec_rel,
                    dec.line,
                    f"{dec.dec_id} has invalid revisit_by date '{dec.revisit_by}'; expected YYYY-MM-DD.",
                )
            )
            continue
        try:
            rev_date = dt.date.fromisoformat(dec.revisit_by)
        except ValueError:
            found.append(
                _finding(
                    "SP013",
                    ctx.dec_rel,
                    dec.line,
                    f"{dec.dec_id} has invalid calendar revisit_by date '{dec.revisit_by}'.",
                )
            )
            continue
        if rev_date < today:
            found.append(
                _finding(
                    "SP013",
                    ctx.dec_rel,
                    dec.line,
                    f"{dec.dec_id} waiver expired on {dec.revisit_by}; remediate or supersede with a new DEC.",
                )
            )
    return found


def _audit_sp014_unknown_track(ctx: _AuditContext) -> list[Finding]:
    """Flag a declared track that is neither lean nor hardened; it gets the hardened rules."""
    return [
        _finding(
            "SP014",
            doc.rel_path,
            1,
            f"{doc.doc_id} declares track '{doc.track}'; use 'lean' or 'hardened' "
            "(until then it gets the hardened rules).",
        )
        for doc in ctx.specs
        if doc.kind == "SPEC" and doc.track and doc.track not in _TRACKS
    ]


_AUDIT_CHECKS: Final[tuple[Callable[[_AuditContext], list[Finding]], ...]] = (
    _audit_sp001_duplicate_ids,
    _audit_sp002_broken_refs,
    _audit_sp003_cycles,
    _audit_sp004_suspect_and_drift,
    _audit_sp005_ambiguous_prose,
    _audit_sp006_missing_contract,
    _audit_sp007_dangling_governing,
    _audit_sp008_uncovered_items,
    _audit_sp009_formal_guard,
    _audit_sp010_stale_generated,
    _audit_sp011_decision_hygiene,
    _audit_sp012_weak_modal,
    _audit_sp013_expired_decisions,
    _audit_sp014_unknown_track,
)


def audit_workspace(root: pathlib.Path, docs_dir: pathlib.Path) -> list[Finding]:
    """Run all `SP001`--`SP014` checks across specs, decisions, DAG, and source files."""
    return _audit_findings(_load_audit_context(root, docs_dir))


def _audit_findings(ctx: _AuditContext) -> list[Finding]:
    """Run every SP check on an already-loaded context, BLOCKING findings first."""
    findings = [f for check in _AUDIT_CHECKS for f in check(ctx)]
    findings.sort(key=lambda f: (0 if f.severity == Severity.BLOCKING else 1, f.code, f.path, f.line))
    return findings


def cmd_verify(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Audit repository specifications, decisions, DAG, and Governing links."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    strict = bool(args.strict)

    findings = audit_workspace(root, docs_dir)
    blocking_count = sum(1 for f in findings if f.severity == Severity.BLOCKING)
    check_count = sum(1 for f in findings if f.severity == Severity.CHECK)
    failed = blocking_count > 0 or (strict and check_count > 0)

    if args.json:
        json.dump(
            {
                "ok": not failed,
                "strict": strict,
                "blocking_count": blocking_count,
                "check_count": check_count,
                "findings": [f.to_dict() for f in findings],
            },
            out,
            indent=2,
        )
        out.write("\n")
    elif args.plain:
        for f in findings:
            out.write(f"{f.code}\t{f.severity}\t{f.path}:{f.line}\t{f.message}\n")
    else:
        if not findings:
            out.write("✓ OK: fixpoint reached — zero specification or traceability findings.\n")
        else:
            for f in findings:
                tag = "✗" if f.severity == Severity.BLOCKING else "!"
                out.write(f"{tag} [{f.code}] {f.path}:{f.line}: {f.message}\n")
            out.write(
                f"\nSummary: {blocking_count} BLOCKING, {check_count} CHECK "
                f"({'FAILED' if failed else 'PASSED'}).\n"
            )
    return 1 if failed else 0


class LifecycleStage(enum.StrEnum):
    """Where a workspace stands in the spec-driven loop, in the order work reaches each stage."""

    UNINITIALIZED = "uninitialized"  # no SPEC-0000
    SUSPECT = "suspect"  # an accepted decision left specs or nodes to re-align
    OUTER = "outer"  # no spec approved yet
    PLANNING = "planning"  # an approved capability spec has no DAG node
    FORMAL_OR_BRAKE = "formal_or_brake"  # formal models or guardrails come before code
    EXECUTING = "executing"  # code, review, or spike nodes remain
    IMPLEMENTED = "implemented"  # every DAG node is done or skipped


_GATING_KINDS: Final = (NodeKind.FORMAL, NodeKind.BRAKE)


@dataclass(slots=True, frozen=True)
class _Lifecycle:
    """The lifecycle stage plus the evidence that decided it, reused to route the next step."""

    stage: LifecycleStage
    unsettled: tuple[str, ...]  # draft or grilled SPEC IDs
    unplanned: tuple[str, ...]  # approved capability SPEC IDs that no DAG node governs
    gating: tuple[DagNode, ...]  # ready or in-progress formal and brake nodes
    wave: tuple[DagNode, ...]


def assess_lifecycle(specs: Sequence[SpecDoc], nodes: Sequence[DagNode], docs_rel: str) -> _Lifecycle:
    """Derive the lifecycle stage from spec statuses and DAG progress (`docs_rel` as in `compute_ready_nodes`)."""
    caps = [s for s in specs if s.kind == "SPEC"]
    planned = _SpecLookup.of(specs).work_by_spec(nodes)
    unsettled = tuple(s.doc_id for s in caps if s.status in ("draft", "grilled"))
    unplanned = tuple(
        s.doc_id for s in caps if s.status == "approved" and s.doc_id != "SPEC-0000" and s.doc_id not in planned
    )
    ready_all = compute_ready_nodes(nodes, specs, docs_rel=docs_rel)
    gating = tuple(n for n in ready_all if n.kind in _GATING_KINDS) or tuple(
        n for n in nodes if n.kind in _GATING_KINDS and n.status == NodeStatus.IN_PROGRESS
    )
    wave = tuple(_pick_disjoint(ready_all, _in_progress_claims(nodes, docs_rel), docs_rel=docs_rel).picked)

    if not any(s.doc_id == "SPEC-0000" for s in caps):
        stage = LifecycleStage.UNINITIALIZED
    elif any(s.status == "suspect" for s in specs) or any(n.status == NodeStatus.SUSPECT for n in nodes):
        stage = LifecycleStage.SUSPECT
    elif not any(s.status in ("approved", "implemented") for s in caps):
        stage = LifecycleStage.OUTER
    elif not nodes or unplanned:
        stage = LifecycleStage.PLANNING
    elif gating:
        stage = LifecycleStage.FORMAL_OR_BRAKE
    elif any(n.status not in (NodeStatus.DONE, NodeStatus.SKIPPED) for n in nodes):
        stage = LifecycleStage.EXECUTING
    else:
        stage = LifecycleStage.IMPLEMENTED
    return _Lifecycle(stage, unsettled, unplanned, gating, wave)


@dataclass(slots=True, frozen=True)
class _NextStep:
    """The one action a fresh session takes next: owning skill, plain instruction, command."""

    skill: str
    action: str
    command: str = ""  # empty when the step is prose or needs the user

    def to_dict(self) -> dict[str, str]:
        return {"skill": self.skill, "action": self.action, "command": self.command}


@dataclass(slots=True, frozen=True)
class _StatusSnapshot:
    """Everything `status` read, so routing needs no second pass over the workspace."""

    specs: Sequence[SpecDoc]
    nodes: Sequence[DagNode]
    lookup: _SpecLookup
    life: _Lifecycle
    readiness: _StageReadiness
    blocking: Sequence[Finding]


_STATUS_BLOCKING_SHOWN: Final = 10


def _readiness_stage_for(life: _Lifecycle, lookup: _SpecLookup) -> ReadinessStage:
    """Pick the `repo-check` stage that the next lifecycle step depends on."""
    if life.stage == LifecycleStage.FORMAL_OR_BRAKE:
        return ReadinessStage.BRAKE if any(n.kind == NodeKind.BRAKE for n in life.gating) else ReadinessStage.FORMAL
    if life.stage == LifecycleStage.EXECUTING:
        caps = {sp.capability for n in life.wave for sp in lookup.specs_for(n)}
        return (
            ReadinessStage.WORKTREE
            if len(life.wave) >= 3 or (len(life.wave) >= 2 and len(caps) > 1)
            else ReadinessStage.BRAKE
        )
    return ReadinessStage.OUTER


def _brief_cmd(target: str) -> str:
    return f"{_SCRIPT_PATH} brief {target} --root ."


def _next_step(snap: _StatusSnapshot) -> _NextStep:
    """Route a fresh session to its next action, so it need not read the skills' routing tables."""
    return _repair_step(snap) or _stage_step(snap)


def _repair_step(snap: _StatusSnapshot) -> _NextStep | None:
    """Readiness gaps, suspect work, and BLOCKING findings come before any planned work."""
    owner = "specs" if snap.life.stage in (
        LifecycleStage.UNINITIALIZED, LifecycleStage.OUTER, LifecycleStage.SUSPECT
    ) else "dev-loop"
    if not snap.readiness.ready:
        issue = snap.readiness.issues[0]
        return _NextStep(
            owner,
            f"Repo is not ready for the '{snap.readiness.stage}' stage: {issue.problem}"
            + ("" if issue.command else f" Fix: {issue.fix}"),
            issue.command,
        )
    suspect_specs = [s.doc_id for s in snap.specs if s.status == "suspect"]
    suspect_nodes = [n.node_id for n in snap.nodes if n.status == NodeStatus.SUSPECT]
    if suspect_specs or suspect_nodes:
        return _NextStep(
            "specs",
            f"Re-align suspect {', '.join([*suspect_specs, *suspect_nodes])} (Decide, or Grill Mode C), "
            "then ack them in one call.",
            f"{_SCRIPT_PATH} impact {' '.join(suspect_specs or suspect_nodes)} --root . --json",
        )
    if snap.blocking:
        first = snap.blocking[0]
        return _NextStep(
            owner,
            f"Fix {len(snap.blocking)} BLOCKING verify finding(s) first; the first is {first.code} at "
            f"{first.path}:{first.line}: {first.message}",
            f"{_SCRIPT_PATH} verify --root . --json",
        )
    # Items added to an already planned spec (often by a re-alignment) need nodes before more work.
    settled = [s.doc_id for s in snap.specs if s.kind == "SPEC" and s.status in ("approved", "implemented")]
    unplanned = _unplanned_items(snap.specs, snap.nodes, settled)
    if unplanned:
        ids = [it.item_id for _, items in unplanned for it in items]
        more = f" and {len(ids) - 5} more" if len(ids) > 5 else ""
        return _NextStep(
            "dev-loop",
            f"Plan {', '.join(ids[:5])}{more}: approved items no DAG node delivers. Add nodes with --targets "
            "(Step 1), then run plan-check.",
            str(_plan_commands(unplanned, snap.nodes)[0]["command"]),
        )
    return None


def _stage_step(snap: _StatusSnapshot) -> _NextStep:
    """Route by lifecycle stage once nothing needs repair."""
    life = snap.life
    grill = (
        _NextStep(
            "specs",
            f"Grill {', '.join(life.unsettled)} to one approval checkpoint (references/grill.md).",
            _brief_cmd(life.unsettled[0]),
        )
        if life.unsettled
        else None
    )
    match life.stage:
        case LifecycleStage.UNINITIALIZED:
            return _NextStep("specs", "Initialize the docs spine.", f"{_SCRIPT_PATH} init --root . --track lean")
        case LifecycleStage.OUTER:
            return grill or _NextStep("specs", "Explore or grill the first capability.")
        case LifecycleStage.PLANNING if life.unplanned:
            return _NextStep(
                "dev-loop",
                f"Decompose {', '.join(life.unplanned)} into DAG nodes (Step 1), then run plan-check.",
                _brief_cmd(life.unplanned[0]),
            )
        case LifecycleStage.PLANNING:
            return grill or _NextStep("specs", "SPEC-0000 is approved; explore or grill the first capability.")
        case LifecycleStage.FORMAL_OR_BRAKE:
            ids = [n.node_id for n in life.gating]
            return _NextStep(
                "dev-loop",
                f"Run formal/brake node(s) {', '.join(ids)} before code slices (Step 2A/2B).",
                _brief_cmd(ids[0]),
            )
        case LifecycleStage.EXECUTING:
            return _executing_step(snap)
        case _:
            drafts = f" Draft specs waiting: {', '.join(life.unsettled)}." if life.unsettled else ""
            return _NextStep(
                "dev-loop", f"All DAG work is done. Ask the user which capability to schedule next.{drafts}"
            )


def _executing_step(snap: _StatusSnapshot) -> _NextStep:
    """Route an executing workspace: the ready wave first, then whatever holds the rest back."""
    if snap.life.wave:
        ids = [n.node_id for n in snap.life.wave]
        mode = "in parallel worktrees" if snap.readiness.stage == ReadinessStage.WORKTREE else "serially in place"
        return _NextStep("dev-loop", f"Run wave {', '.join(ids)} {mode} (Step 2C).", _brief_cmd(ids[0]))
    active = [n.node_id for n in snap.nodes if n.status == NodeStatus.IN_PROGRESS]
    if active:
        return _NextStep("dev-loop", f"Finish in-progress node(s) {', '.join(active)}.", _brief_cmd(active[0]))
    stuck = [n.node_id for n in snap.nodes if n.status == NodeStatus.BLOCKED]
    if stuck:
        return _NextStep(
            "specs", f"Escalate blocked node(s) {', '.join(stuck)} through Decide Mode.", _brief_cmd(stuck[0])
        )
    pending = [n for n in snap.nodes if n.status == NodeStatus.PENDING]
    for n in pending:
        waiting_on = [] if n.kind in (NodeKind.SPEC, NodeKind.SPIKE) else _unsettled_governing_specs(n, snap.lookup)
        if waiting_on:
            return _NextStep(
                "specs",
                f"{n.node_id} waits on {', '.join(waiting_on)}, which is not approved yet; grill it to approval.",
                _brief_cmd(waiting_on[0]),
            )
    for n in pending:
        if n.kind == NodeKind.CODE and not _has_completed_formal_model(n, snap.nodes, snap.specs, snap.lookup):
            return _NextStep(
                "dev-loop",
                f"{n.node_id} governs a formal-tier spec and waits for a finished 'formal' node (SP009); "
                "add one with dag-add --kind formal, or unblock the existing one.",
                _brief_cmd(n.node_id),
            )
    return _NextStep(
        "dev-loop", "No node is ready; inspect blocked_by chains.", f"{_SCRIPT_PATH} next --root . --json"
    )


def _delivery_yield(nodes: Sequence[DagNode]) -> dict[str, int]:
    """Summarize finished nodes that carry a delivery record (claimed with specctl 1.8 or later).

    A node passes first time when no gate run failed and no escalation was needed.
    Cycle time runs from the first claim to the last move to done.
    """
    def minute(stamp: str) -> dt.datetime | None:
        try:
            return dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%MZ")
        except ValueError:
            return None

    measured = [n for n in nodes if n.status == NodeStatus.DONE and n.started_at and n.finished_at]
    cycles = sorted(
        int((end - start).total_seconds() // 60)
        for n in measured
        if (start := minute(n.started_at)) is not None and (end := minute(n.finished_at)) is not None and end >= start
    )
    return {
        "measured": len(measured),
        "first_pass": sum(1 for n in measured if not n.gate_failures and not n.escalations),
        "gate_failures": sum(n.gate_failures for n in measured),
        "escalations": sum(n.escalations for n in measured),
        "median_cycle_minutes": cycles[len(cycles) // 2] if cycles else 0,
    }


def _minutes_text(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours}h{mins:02d}m" if hours else f"{mins}m"


_STALE_CLAIM_MINUTES: Final = 120
_WAIVER_WARN_DAYS: Final = 14


def _stale_claims(
    nodes: Sequence[DagNode],
    *,
    now: dt.datetime | None = None,
    max_minutes: int = _STALE_CLAIM_MINUTES,
) -> list[dict[str, object]]:
    """Return in-progress claims whose `claimed_at` timestamp exceeds `max_minutes`."""
    cur = now or dt.datetime.now(dt.UTC).replace(tzinfo=None)
    stale: list[dict[str, object]] = []
    for n in nodes:
        if n.status != NodeStatus.IN_PROGRESS or not n.claimed_at:
            continue
        try:
            claimed = dt.datetime.strptime(n.claimed_at, "%Y-%m-%dT%H:%MZ")
        except ValueError:
            continue
        age_min = int((cur - claimed).total_seconds() // 60)
        if age_min >= max_minutes:
            stale.append({
                "id": n.node_id,
                "title": n.title,
                "claimed_by": n.claimed_by,
                "claimed_at": n.claimed_at,
                "age_minutes": age_min,
            })
    return stale


def _milestone_progress(nodes: Sequence[DagNode]) -> dict[str, dict[str, int]]:
    """Roll up done/in_progress/blocked/total counts per milestone when milestones are used."""
    by_ms: dict[str, dict[str, int]] = {}
    for n in nodes:
        if not n.milestone:
            continue
        bucket = by_ms.setdefault(n.milestone, {"done": 0, "in_progress": 0, "blocked": 0, "total": 0})
        bucket["total"] += 1
        if n.status in (NodeStatus.DONE, NodeStatus.SKIPPED):
            bucket["done"] += 1
        elif n.status == NodeStatus.IN_PROGRESS:
            bucket["in_progress"] += 1
        elif n.status in (NodeStatus.BLOCKED, NodeStatus.SUSPECT):
            bucket["blocked"] += 1
    return dict(sorted(by_ms.items()))


def _expiring_waivers(
    decisions: Sequence[DecisionRecord],
    *,
    today: dt.date | None = None,
    within_days: int = _WAIVER_WARN_DAYS,
) -> list[dict[str, object]]:
    """Return accepted decisions whose `revisit_by` date is expired or due within `within_days`."""
    ref_day = today or dt.datetime.now(dt.UTC).date()
    due: list[dict[str, object]] = []
    for dec in decisions:
        if dec.status.strip().lower() != DEC_STATUS_ACCEPTED or not dec.revisit_by:
            continue
        if not _ISO_DATE_RE.match(dec.revisit_by):
            continue
        try:
            rev = dt.date.fromisoformat(dec.revisit_by)
        except ValueError:
            continue
        days_left = (rev - ref_day).days
        if days_left <= within_days:
            due.append({
                "id": dec.dec_id,
                "title": dec.title,
                "revisit_by": dec.revisit_by,
                "days_left": days_left,
            })
    due.sort(key=lambda item: (int(str(item["days_left"])), str(item["id"])))
    return due


def cmd_status(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Summarize lifecycle stage, catalog, coverage, wave, readiness, and the next step."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)

    ctx = _load_audit_context(root, docs_dir)
    specs = ctx.specs
    decisions = ctx.decisions
    nodes = ctx.nodes
    lookup = _SpecLookup.of(specs)
    docs_rel = docs_dir.relative_to(root).as_posix()
    life = assess_lifecycle(specs, nodes, docs_rel)
    stage = str(life.stage)
    designs_by_spec = {d.governing: d.doc_id for d in specs if d.kind == "DESIGN" and d.governing}
    gates_enforced = bool(_gates_config_or_empty(root, docs_dir).get("enforce_on_done", False))

    spec_summaries: list[dict[str, object]] = []
    for sp in specs:
        if sp.kind != "SPEC":
            continue
        reqs = [it for it in sp.items if it.kind == "REQ"]
        invs = [it for it in sp.items if it.kind == "INV"]
        asms = [it for it in sp.items if it.kind == "ASM"]
        uncovered = {item.item_id for item, _ in _coverage_gaps(ctx, sp)}
        design_id = designs_by_spec.get(sp.doc_id)
        proof_path = (root / sp.rel_path).parent / "models" / ".fv-frozen.json"
        spec_summaries.append({
            "id": sp.doc_id,
            "capability": sp.capability,
            "status": sp.status,
            "tier": sp.tier,
            "track": sp.effective_track,
            "design_id": design_id,
            "proof_frozen": not proof_path.is_symlink() and proof_path.is_file(),
            "req_count": len(reqs),
            "covered_reqs": sum(1 for r in reqs if r.item_id not in uncovered),
            "inv_count": len(invs),
            "asm_count": len(asms),
        })

    dag_counts: dict[str, int] = {"total": len(nodes)}
    for st in NodeStatus:
        dag_counts[st.value] = sum(1 for n in nodes if n.status == st)
    wave_nodes = life.wave
    suspect_count = sum(1 for s in specs if s.status == "suspect") + dag_counts.get("suspect", 0)

    findings = _audit_findings(ctx)
    blocking = [f for f in findings if f.severity == Severity.BLOCKING]
    check_count = len(findings) - len(blocking)
    open_decisions = [d for d in decisions if d.status.strip().lower() in _RESOLVABLE_DEC_STATUSES]

    readiness = _stage_readiness(root, docs_dir, _readiness_stage_for(life, lookup))
    readiness_stage = str(readiness.stage)
    step = _next_step(_StatusSnapshot(specs, nodes, lookup, life, readiness, blocking))
    claims = [n for n in nodes if n.status == NodeStatus.IN_PROGRESS]
    yld = _delivery_yield(nodes)
    _, _, crit_path = _critical_path_info(nodes)
    milestones = _milestone_progress(nodes)
    stale = _stale_claims(nodes)
    waivers_due = _expiring_waivers(decisions)

    if args.json:
        status_payload: dict[str, object] = {
            "lifecycle_stage": stage,
            "next": step.to_dict(),
            "readiness": readiness.to_dict(),
            "verify": {
                "blocking_count": len(blocking),
                "check_count": check_count,
                "blocking": [f.to_dict() for f in blocking[:_STATUS_BLOCKING_SHOWN]],
            },
            "open_decisions": [
                {"id": d.dec_id, "title": d.title, "status": d.status} for d in open_decisions
            ],
            "decisions_count": len(decisions),
            "gates_enforced": gates_enforced,
            "suspect_count": suspect_count,
            "specs": spec_summaries,
            "dag_counts": dag_counts,
            "active_wave": [n.to_dict() for n in wave_nodes],
            "claims": [
                {
                    "id": n.node_id,
                    "claimed_by": n.claimed_by,
                    "claimed_at": n.claimed_at,
                    "targets": list(n.targets),
                    "globs": list(_claim_globs(n, docs_rel)),
                }
                for n in claims
            ],
            "yield": yld,
        }
        if milestones:
            status_payload["milestones"] = milestones
        if crit_path:
            status_payload["critical_path"] = {"length": len(crit_path), "nodes": crit_path}
        if stale:
            status_payload["stale_claims"] = stale
        if waivers_due:
            status_payload["expiring_waivers"] = waivers_due
        json.dump(status_payload, out, indent=2)
        out.write("\n")
    elif args.plain:
        out.write(
            f"stage\t{stage}\tspecs={len(spec_summaries)}\t"
            f"dag_done={dag_counts.get('done', 0)}/{len(nodes)}\t"
            f"wave={len(wave_nodes)}\tblocking={len(blocking)}\t"
            f"{readiness_stage}={'ready' if readiness.ready else 'not_ready'}\n"
        )
        out.write(f"next\t{step.skill}\t{step.action}\t{step.command}\n")
        for d in open_decisions:
            out.write(f"open\t{d.dec_id}\t{d.status}\t{d.title}\n")
        for n in claims:
            out.write(f"claim\t{n.node_id}\t{n.claimed_by}\t{n.claimed_at}\n")
        if yld["measured"]:
            out.write(
                f"yield\t{yld['first_pass']}/{yld['measured']}\tgate_failures={yld['gate_failures']}\t"
                f"escalations={yld['escalations']}\tmedian_cycle_minutes={yld['median_cycle_minutes']}\n"
            )
    else:
        wave_desc = ", ".join(f"{n.node_id} ({_clip(n.title, 44)})" for n in wave_nodes) or "none"
        out.write(
            f"Stage: {stage} | Specs: {len(spec_summaries)} | Decisions: {len(decisions)} | "
            f"DAG: {dag_counts.get('done', 0)}/{len(nodes)} done | "
            f"Active wave: {wave_desc}\n"
        )
        if claims:
            claim_desc = ", ".join(f"{_claim_label(n)} — {_clip(n.title, 44)}" for n in claims)
            out.write(f"In progress: {claim_desc}.\n")
        if milestones:
            ms_parts: list[str] = []
            for ms, counts in milestones.items():
                extra: list[str] = []
                if counts["in_progress"]:
                    extra.append(f"{counts['in_progress']} in progress")
                if counts["blocked"]:
                    extra.append(f"{counts['blocked']} blocked")
                suffix = f" ({', '.join(extra)})" if extra else ""
                ms_parts.append(f"{ms} {counts['done']}/{counts['total']} done{suffix}")
            out.write(f"Milestones: {' | '.join(ms_parts)}\n")
        if len(crit_path) >= 2:
            shown_cp = " -> ".join(crit_path[:6]) + (f" -> (+{len(crit_path) - 6} more)" if len(crit_path) > 6 else "")
            out.write(f"Critical path ({len(crit_path)}): {shown_cp}\n")
        if stale:
            stale_desc = ", ".join(
                f"{s['id']} ({_minutes_text(int(str(s['age_minutes'])))})" for s in stale
            )
            out.write(f"Stale claims: {stale_desc}.\n")
        if waivers_due:
            w_parts: list[str] = []
            for w in waivers_due[:5]:
                days_left = int(str(w["days_left"]))
                rem = "expired" if days_left < 0 else f"{days_left}d"
                w_parts.append(f"{w['id']} ({w['revisit_by']}, {rem})")
            out.write(f"Waivers due: {', '.join(w_parts)}.\n")
        if yld["measured"]:
            out.write(
                f"Yield: {yld['first_pass']} of {yld['measured']} finished node(s) passed first time "
                f"({100 * yld['first_pass'] // yld['measured']}%); {yld['gate_failures']} failed gate run(s), "
                f"{yld['escalations']} escalation(s); median {_minutes_text(yld['median_cycle_minutes'])} "
                "from first claim to done.\n"
            )
        out.write(f"Verify: {len(blocking)} blocking, {check_count} check finding(s).\n")
        if open_decisions:
            out.write(
                "Awaiting the user: "
                + ", ".join(f"{d.dec_id} ({d.status})" for d in open_decisions)
                + ".\n"
            )
            for d in open_decisions:
                out.write(f"  - {d.dec_id}: {_clip(d.title, 72)}\n")
        out.write(f"Next ({step.skill}): {step.action}\n")
        if step.command:
            out.write(f"  {step.command}\n")
    return 0


def _is_active_decision(dec: DecisionRecord) -> bool:
    """Return True for decisions that are not superseded, deprecated, or rejected."""
    st = dec.status.strip().lower()
    return not (st.startswith(("superseded", "deprecated")) or st == DEC_STATUS_REJECTED)


def cmd_brief(args: argparse.Namespace, *, out: TextIO, err: TextIO) -> int:
    """Synthesize a compact active execution brief for a DAG node or capability SPEC."""
    _ = err
    root = pathlib.Path(args.root).resolve()
    docs_dir = resolve_contained_path(root, args.docs_dir)
    target_id = str(args.target_id).strip()

    specs = load_all_specs(root, docs_dir)
    decisions = parse_decisions_log(root, docs_dir)
    nodes = load_dag_nodes(root, docs_dir)

    spec_by_id = {d.doc_id: d for d in specs}
    node_by_id = {n.node_id: n for n in nodes}

    gate_cmds = _gate_commands(_gates_config_or_empty(root, docs_dir))

    target_node = node_by_id.get(target_id)
    target_spec = spec_by_id.get(target_id)
    if target_node is None and target_spec is None:
        raise SpecctlError(
            f"unknown brief target '{target_id}'",
            why="brief accepts an existing DAG node ID (e.g., T-001) or SPEC ID (e.g., SPEC-0001).",
            next_cmd=f"{_SCRIPT_PATH} status --root . --json",
        )
    if getattr(args, "handoff", False):
        if target_node is None:
            raise SpecctlError(
                f"--handoff needs a DAG node ID, not '{target_id}'",
                why="A handoff is the prompt for the agent that implements one node.",
                next_cmd=f"{_SCRIPT_PATH} brief {target_id} --root .",
            )
        ctx = _DispatchContext.load(root, docs_dir, nodes)
        text = _render_handoff(target_node, ctx)
        if args.json:
            json.dump({"id": target_node.node_id, "base": ctx.base_sha, "handoff": text}, out, indent=2)
            out.write("\n")
        else:
            out.write(text)
        return 0

    related_spec_ids: set[str] = set()
    selected_items: list[NormativeItem] = []
    if target_node is not None:
        lookup = _SpecLookup.of(specs)
        for sp in lookup.specs_for(target_node):
            related_spec_ids.add(sp.doc_id)
        selected_items = lookup.named_items(target_node, kinds=("REQ", "INV", "ASM"))
        seen_item_ids = {it.item_id for it in selected_items}
        # Always include INV/ASM items from governing specs so constraints are visible.
        for sp_id in sorted(related_spec_ids):
            for it in spec_by_id[sp_id].items:
                if it.kind in ("INV", "ASM") and it.item_id not in seen_item_ids:
                    selected_items.append(it)
                    seen_item_ids.add(it.item_id)
        relevant_decs = _collect_active_decisions(
            decisions,
            specs,
            related_spec_ids,
            extra_dec_ids={r for r in target_node.governing if _DEC_ID_RE.match(r)},
        )
        suspect_warnings = sorted(
            sp_id for sp_id in related_spec_ids if spec_by_id[sp_id].status == "suspect"
        )
        if target_node.status == NodeStatus.SUSPECT:
            suspect_warnings.append(target_node.node_id)
        payload: dict[str, object] = {
            "target_kind": "dag_node",
            "node": target_node.to_dict(),
            "specs": [
                {
                    "id": spec_by_id[sp_id].doc_id,
                    "path": spec_by_id[sp_id].rel_path,
                    "status": spec_by_id[sp_id].status,
                    "tier": spec_by_id[sp_id].tier,
                    "track": spec_by_id[sp_id].effective_track,
                }
                for sp_id in sorted(related_spec_ids)
            ],
            "active_decisions": [
                {
                    "id": d.dec_id,
                    "title": d.title,
                    "status": d.status,
                    "decision": d.summary,
                    "revisit_by": d.revisit_by or None,
                }
                for d in relevant_decs
            ],
            "items": [
                {
                    "id": it.item_id,
                    "kind": it.kind,
                    "title": it.title,
                    "path": f"{it.rel_path}:{it.line}",
                    "body": it.body,
                }
                for it in selected_items
            ],
            "gates": gate_cmds,
            "suspect_warnings": suspect_warnings,
        }
    else:
        assert target_spec is not None
        related_spec_ids.add(target_spec.doc_id)
        selected_items = list(target_spec.items)
        relevant_decs = _collect_active_decisions(decisions, specs, related_spec_ids, extra_dec_ids=set())
        open_nodes = [
            n
            for n in nodes
            if n.status not in (NodeStatus.DONE, NodeStatus.SKIPPED)
            and any(sp.doc_id == target_spec.doc_id for sp in _governing_specs_for_node(n, specs))
        ]
        suspect_warnings = [
            *((target_spec.doc_id,) if target_spec.status == "suspect" else ()),
            *(n.node_id for n in open_nodes if n.status == NodeStatus.SUSPECT),
        ]
        payload = {
            "target_kind": "spec",
            "spec": {
                "id": target_spec.doc_id,
                "capability": target_spec.capability,
                "title": target_spec.title,
                "path": target_spec.rel_path,
                "status": target_spec.status,
                "tier": target_spec.tier,
                "track": target_spec.effective_track,
                "depends_on": list(target_spec.depends_on),
                "consumes": list(target_spec.consumes),
                "produces": list(target_spec.produces),
            },
            "active_decisions": [
                {
                    "id": d.dec_id,
                    "title": d.title,
                    "status": d.status,
                    "decision": d.summary,
                    "revisit_by": d.revisit_by or None,
                }
                for d in relevant_decs
            ],
            "items": [
                {
                    "id": it.item_id,
                    "kind": it.kind,
                    "title": it.title,
                    "path": f"{it.rel_path}:{it.line}",
                    "body": it.body,
                }
                for it in selected_items
            ],
            "open_dag_nodes": [n.to_dict() for n in open_nodes],
            "gates": gate_cmds,
            "suspect_warnings": suspect_warnings,
        }

    # A node's notes carry what its title cannot: review findings, split boundaries, rulings.
    node_notes = _substantive_notes(target_node.notes) if target_node is not None else []
    if args.json:
        json.dump(payload, out, indent=2)
        out.write("\n")
    elif args.plain:
        out.write(f"target\t{target_id}\t{payload['target_kind']}\n")
        for note in node_notes:
            out.write(f"note\t{note}\n")
        for d in relevant_decs:
            out.write(f"dec\t{d.dec_id}\t{d.status}\t{d.title}\n")
        for it in selected_items:
            out.write(f"item\t{it.item_id}\t{it.rel_path}:{it.line}\t{it.title}\n")
        for w in suspect_warnings:
            out.write(f"suspect\t{w}\n")
    else:
        if target_node is not None:
            ms_part = f" | milestone={target_node.milestone}" if target_node.milestone else ""
            out.write(
                f"# Brief: {target_node.node_id} ({target_node.kind}, {target_node.status}, "
                f"tier={target_node.tier}, P{target_node.priority}{ms_part})\n"
                f"Title: {target_node.title}\n"
                f"Targets: {', '.join(target_node.targets) or 'unspecified'}\n"
                f"Verify: {target_node.verify_cmd or 'docs/gates.json'}\n"
            )
        else:
            assert target_spec is not None
            out.write(
                f"# Brief: {target_spec.doc_id} ({target_spec.capability}, {target_spec.status}, "
                f"tier={target_spec.tier}, track={target_spec.effective_track})\n"
                f"Path: {target_spec.rel_path}\n"
            )
        if suspect_warnings:
            out.write(f"Suspect warnings: {', '.join(suspect_warnings)}\n")
        if node_notes:
            out.write("\nNotes:\n")
            for note in node_notes:
                out.write(f"- {note}\n")
        if relevant_decs:
            out.write("\nActive decisions:\n")
            for d in relevant_decs:
                rev_tag = f" [revisit_by: {d.revisit_by}]" if d.revisit_by else ""
                out.write(f"- {d.dec_id} ({d.status}){rev_tag}: {d.summary or d.title}\n")
        if selected_items:
            out.write("\nGoverning items:\n")
            for it in selected_items:
                out.write(f"- {it.item_id} ({it.rel_path}:{it.line}): {it.title} — {_clip(it.body, 220)}\n")
        if gate_cmds:
            out.write("\nGates:\n")
            for k, cmds in gate_cmds.items():
                out.write(f"- {k}: {' ; '.join(cmds)}\n")
    return 0


def _collect_active_decisions(
    decisions: Sequence[DecisionRecord],
    specs: Sequence[SpecDoc],
    spec_ids: set[str],
    *,
    extra_dec_ids: set[str],
) -> list[DecisionRecord]:
    """Return active (non-superseded, non-rejected) decisions governing or impacting `spec_ids`."""
    spec_by_id = {d.doc_id: d for d in specs}
    item_ids = {it.item_id for sp_id in spec_ids if sp_id in spec_by_id for it in spec_by_id[sp_id].items}
    gov_dec_ids: set[str] = set(extra_dec_ids)
    for sp_id in spec_ids:
        sp = spec_by_id.get(sp_id)
        if sp is not None:
            gov_dec_ids.update(sp.governed_by)
    matched: list[DecisionRecord] = []
    for dec in decisions:
        if not _is_active_decision(dec):
            continue
        if (
            dec.dec_id in gov_dec_ids
            or any(imp in spec_ids or imp in item_ids for imp in dec.impacts)
        ):
            matched.append(dec)
    return matched


# ---------------------------------------------------------------------------
# Argument Parser with Example-First Help & Fuzzy Typo Suggestions (command-line UX guidance)
# ---------------------------------------------------------------------------

_KNOWN_SUBCOMMANDS: Final[tuple[str, ...]] = (
    "init",
    "spec-new",
    "init-spec",
    "decide",
    "resolve",
    "impact",
    "ack",
    "dag-add",
    "next",
    "ready",
    "plan-check",
    "transition",
    "render",
    "archive-decisions",
    "repo-check",
    "status",
    "brief",
    "claim",
    "slice-check",
    "land",
    "gates",
    "stop-cord",
    "verify",
    "check",
)


class _FriendlyArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that emits concise 3-part errors to stderr and exits 2."""

    @override
    def error(self, message: str) -> Never:
        raise SpecctlError(
            message,
            next_cmd=f"{self.prog} --help",
        )


def _add_common_io_flags(p: argparse.ArgumentParser, *, mutating: bool = False) -> None:
    p.add_argument("--root", default=".", help="Project root directory (default: current dir).")
    p.add_argument("--docs-dir", default="docs", help="Docs directory relative to --root (default: docs).")
    p.add_argument("--json", action="store_true", help="Emit structured JSON on stdout.")
    p.add_argument("--plain", action="store_true", help="Emit headerless TSV lines on stdout.")
    if mutating:
        p.add_argument("-n", "--dry-run", action="store_true", help="Preview mutations without writing files.")


def build_parser() -> _FriendlyArgumentParser:
    """Build top-level CLI parser with example-first help."""
    examples = (
        "Examples:\n"
        "  <specs-skill-dir>/scripts/specctl.py init --root . --project 'Order Engine'\n"
        "  <specs-skill-dir>/scripts/specctl.py spec-new auth --title 'Session tokens' --root .\n"
        "  <specs-skill-dir>/scripts/specctl.py decide --title 'Use epoch cache' --trigger contradiction --impacts SPEC-0001 --root .\n"
        "  <specs-skill-dir>/scripts/specctl.py resolve DEC-0002 --status accepted --root .\n"
        "  <specs-skill-dir>/scripts/specctl.py claim --wave --as main --root . --json\n"
        "  <specs-skill-dir>/scripts/specctl.py slice-check T-001 --base <sha> --head slice/T-001 --root .\n"
        "  <specs-skill-dir>/scripts/specctl.py verify --strict --root .\n"
    )
    parser = _FriendlyArgumentParser(
        prog="specctl.py",
        description="Manage capability-scoped living specs, unified decisions, suspect cascades, and WBS DAGs.",
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"specctl {VERSION}")
    parser.add_argument("--list-rules", action="store_true", help="List verification rules SP001..SP014 and exit.")
    sub = parser.add_subparsers(dest="command", metavar="<subcommand>")

    p_init = sub.add_parser("init", help="Lazily scaffold docs/GLOSSARY.md, DECISIONS.md, SPEC-0000, and DAG.")
    _add_common_io_flags(p_init, mutating=True)
    p_init.add_argument("--project", default="", help="Human project name for headings.")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing bootstrap files.")
    p_init.add_argument(
        "--track",
        choices=("lean", "hardened"),
        default="lean",
        help="SPEC-0000 rigor track. lean records DEC-0001 as a Tier-1 stack note; "
        "hardened adds its Tier-2 MADR.",
    )

    for alias in ("spec-new", "init-spec"):
        p_spec = sub.add_parser(alias, help="Create a capability living specification (docs/specs/<cap>/spec.md).")
        _add_common_io_flags(p_spec, mutating=True)
        p_spec.add_argument("capability", help="Kebab-case capability slug (e.g., auth, billing-ledger).")
        p_spec.add_argument("--title", required=True, help="Short sentence-case capability title.")
        p_spec.add_argument(
            "--tier",
            choices=[t.value for t in VerificationTier],
            default=VerificationTier.STANDARD.value,
            help="Verification tier (standard, property, formal).",
        )
        p_spec.add_argument(
            "--track",
            choices=["lean", "hardened"],
            default="",
            help="Delivery rigor track (lean default; hardened auto-selected for --tier formal).",
        )
        p_spec.add_argument("--depends-on", default="", help="Comma-separated upstream SPEC/REQ/INV IDs.")
        p_spec.add_argument("--governed-by", default="DEC-0001", help="Comma-separated governing DEC IDs.")
        p_spec.add_argument("--consumes", default="", help="Comma-separated consumed inputs/events.")
        p_spec.add_argument("--produces", default="", help="Comma-separated produced outputs/events.")
        p_spec.add_argument("--with-design", action="store_true", help="Also scaffold companion design.md.")
        p_spec.add_argument("--force", action="store_true", help="Overwrite existing capability spec.")

    p_dec = sub.add_parser(
        "decide",
        help="Append a Tier-1 or Tier-2 decision (DEC-NNNN); an accepted one cascades suspect.",
    )
    _add_common_io_flags(p_dec, mutating=True)
    p_dec.add_argument("--title", required=True, help="Imperative decision title.")
    p_dec.add_argument(
        "--tier",
        type=int,
        choices=[1, 2],
        default=1,
        help="1 = compact inline entry in DECISIONS.md; 2 = also scaffold Full MADR file.",
    )
    p_dec.add_argument(
        "--trigger",
        choices=[
            "contradiction",
            "requirement-change",
            "assumption-refuted",
            "architecture",
            "scope-cut",
            "clarification",
        ],
        default="requirement-change",
        help="Why this decision is being recorded (use clarification for non-weakening inner-loop seam refinements).",
    )
    p_dec.add_argument("--problem", required=True, help="Observable contradiction, failure, or constraint.")
    p_dec.add_argument("--decision", required=True, help="Chosen direction and concrete bound.")
    p_dec.add_argument("--rejected", required=True, help="Rejected alternative(s) and concrete disqualifier.")
    p_dec.add_argument("--cost", default="", help="Accepted operational, latency, or migration cost.")
    p_dec.add_argument("--impacts", default="", help="Comma-separated SPEC/REQ/INV/ASM IDs affected.")
    p_dec.add_argument(
        "--revisit-by",
        default="",
        help="Optional ISO YYYY-MM-DD expiry date for security or risk-acceptance waivers (enforced by SP013).",
    )
    p_dec.add_argument(
        "--supersedes",
        default="",
        help="Comma-separated prior DEC-NNNN IDs superseded (applied once this DEC is accepted).",
    )
    p_dec.add_argument(
        "--status",
        choices=[DEC_STATUS_PROPOSED, DEC_STATUS_ACCEPTED],
        default=DEC_STATUS_PROPOSED,
        help="proposed (default) awaits the user's verdict via 'resolve', which then applies "
        "--supersedes and the suspect cascade; accepted = user already approved in chat, so both "
        "apply now.",
    )
    p_dec.add_argument(
        "--no-cascade",
        action="store_true",
        help="With --status accepted: skip marking downstream specs/nodes suspect.",
    )

    p_res = sub.add_parser(
        "resolve",
        help="Record the user's verdict on a proposed DEC (accepted, rejected, or blocked).",
    )
    _add_common_io_flags(p_res, mutating=True)
    p_res.add_argument("dec_id", help="Proposed decision ID (e.g., DEC-0002).")
    p_res.add_argument(
        "--status",
        required=True,
        choices=list(_RESOLVE_TARGET_STATUS),
        help="accepted (applies its Supersedes and marks its Impacts suspect), rejected, or "
        "blocked (written as 'proposed (blocked)').",
    )
    p_res.add_argument(
        "--no-cascade",
        action="store_true",
        help="With --status accepted: skip marking downstream specs/nodes suspect.",
    )
    p_res.add_argument(
        "--desk-item",
        default="",
        metavar="Q<n>",
        help="Record the verdict from this helmdesk question (keyed dec:<DEC-ID>). Required "
        "to accept a Tier 2 decision when HELMDESK_AGENT is set; only the operator's answer "
        "accepts one.",
    )

    p_imp = sub.add_parser("impact", help="Compute reverse dependency blast radius from explicit IDs or Git diff.")
    _add_common_io_flags(p_imp, mutating=False)
    p_imp.add_argument("ids", nargs="*", help="Seed IDs (omit to detect Git-modified specs/decisions).")
    p_imp.add_argument("--base", default="", help="Optional Git base ref (e.g., main) for branch-diff impact.")

    p_ack = sub.add_parser("ack", help="Promote specs or clear suspect status on re-aligned specs and DAG nodes.")
    _add_common_io_flags(p_ack, mutating=True)
    p_ack.add_argument("ids", nargs="*", help="SPEC or DAG node IDs to acknowledge.")
    p_ack.add_argument("--all", action="store_true", help="Acknowledge all current specs, decisions, and nodes.")
    p_ack.add_argument(
        "--promote-status",
        choices=["approved", "implemented", "grilled"],
        default="",
        help="Target status for suspect or named specs being acknowledged (default: approved for suspect).",
    )
    p_ack.add_argument(
        "--dag-status",
        choices=sorted(s.value for s in ACK_DAG_TARGETS),
        default=NodeStatus.PENDING.value,
        help=(
            "Target status for suspect DAG nodes being acknowledged (default: pending). "
            "Never done: a suspect node reaches done only via 'transition ... done --run-gates'."
        ),
    )
    p_ack.add_argument(
        "--delta",
        action="store_true",
        help="Keep each node that was done before the change done, and add a small delta node that "
        "governs only the items the decision changed, instead of reopening the whole node.",
    )
    p_ack.add_argument(
        "--allow-oversize",
        default="",
        metavar="REASON",
        help="Approve a spec over its track's size budget (lean: 120 lines, 12 items; hardened: 400, 40) "
        "once the user accepts the size; records the size and reason as size-waiver in the spec.",
    )

    p_dag = sub.add_parser(
        "dag-add",
        help="Add a node to docs/dag.jsonl (or --update an existing one) and render BACKLOG.md.",
    )
    _add_common_io_flags(p_dag, mutating=True)
    p_dag.add_argument(
        "--id",
        default="",
        help="Explicit node ID (auto-assigned by kind if omitted). An existing ID needs --update.",
    )
    p_dag.add_argument(
        "--update",
        action="store_true",
        help="Edit the existing node --id in place: change only the flags given, keep its status, "
        "and append to its notes.",
    )
    p_dag.add_argument(
        "--kind",
        default=None,
        choices=[k.value for k in NodeKind],
        help="Node kind: spike, spec, formal, brake, code, or review (required for a new node).",
    )
    p_dag.add_argument("--title", default=None, help="Short imperative task title (required for a new node).")
    p_dag.add_argument(
        "--tier",
        choices=[t.value for t in VerificationTier],
        default=None,
        help="Verification tier (standard, property, formal; new nodes default to standard).",
    )
    p_dag.add_argument("--gov", default=None, help="Comma-separated governing SPEC/REQ/INV/DEC IDs.")
    p_dag.add_argument("--blocked-by", default=None, help="Comma-separated prerequisite node IDs.")
    p_dag.add_argument("--blocks", default="", help="Comma-separated downstream node IDs blocked by this node.")
    p_dag.add_argument("--targets", default=None, help="Comma-separated target file/directory paths.")
    p_dag.add_argument("--verify-cmd", default=None, help="Fast task-specific verification command.")
    p_dag.add_argument(
        "--milestone",
        default=None,
        help="Optional delivery milestone tag (e.g., m0, m1) prioritized by 'next'.",
    )
    p_dag.add_argument(
        "--priority",
        type=int,
        choices=[0, 1, 2, 3],
        default=None,
        help="Execution priority 0 (P0 critical path) .. 3 (P3 low); defaults to 1.",
    )
    p_dag.add_argument(
        "--note",
        action="append",
        default=None,
        metavar="TEXT",
        help="Append a dated note to the node's append-only notes (repeatable), e.g. "
        "'One-way: drops column orders.legacy_ref'.",
    )

    for alias in ("next", "ready"):
        p_next = sub.add_parser(alias, help="Query unblocked pending DAG nodes (or disjoint wave).")
        _add_common_io_flags(p_next, mutating=False)
        p_next.add_argument("--kind", choices=[k.value for k in NodeKind], default="", help="Filter by node kind.")
        p_next.add_argument("--milestone", default="", help="Filter by delivery milestone (e.g., m0).")
        p_next.add_argument("--wave", action="store_true", help="Select maximal parallel wave with disjoint targets.")

    p_pc = sub.add_parser(
        "plan-check",
        help="Check a Work Breakdown plan: every REQ/INV governed by a node, code targets set, "
        "formal specs modeled first.",
    )
    _add_common_io_flags(p_pc, mutating=False)
    p_pc.add_argument(
        "spec_ids",
        nargs="*",
        help="SPEC IDs to check (default: every approved or implemented spec with DAG nodes).",
    )

    p_tr = sub.add_parser("transition", help="Update DAG node status (optionally running deterministic gates).")
    _add_common_io_flags(p_tr, mutating=True)
    p_tr.add_argument("node_id", help="Target DAG node ID (e.g., T-001, M-001).")
    p_tr.add_argument(
        "status",
        choices=[s.value for s in NodeStatus],
        help="New lifecycle status. Legal moves: pending->in_progress|blocked|skipped; "
        "in_progress->done|blocked|pending; blocked->pending|in_progress|skipped; "
        "suspect->blocked|skipped (ack re-queues suspect work); skipped->pending; done is final "
        "(only an accepted decision's cascade reopens it as suspect). Leaving in_progress releases the claim.",
    )
    p_tr.add_argument("--note", default="", help="Optional append-only execution or deviation note.")
    p_tr.add_argument(
        "--disputed",
        default="",
        help="With status blocked: comma-separated SPEC/DESIGN/DEC/REQ/INV/ASM IDs the node "
        "disputes. Stored on the node until it leaves blocked.",
    )
    p_tr.add_argument("--run-gates", action="store_true", help="Execute verify_cmd and docs/gates.json before done.")
    p_tr.add_argument(
        "--allow-empty-gates",
        action="store_true",
        help="Let a code, review, formal, or brake node reach done although docs/gates.json has no "
        "commands for its profile; the exemption is recorded in the node's notes.",
    )
    p_tr.add_argument(
        "--gate-profile",
        choices=["auto", "fast", "full"],
        default="auto",
        help="Gate speed profile: fast (fast+lint+typecheck), full (all stages), or auto (uses gates.json slice_gate_profile).",
    )

    p_ren = sub.add_parser("render", help="Regenerate docs/specs/index.md and docs/BACKLOG.md.")
    _add_common_io_flags(p_ren, mutating=True)

    p_arc = sub.add_parser(
        "archive-decisions",
        help="Move rejected and superseded decisions from DECISIONS.md to DECISIONS-ARCHIVE.md.",
    )
    _add_common_io_flags(p_arc, mutating=True)

    p_rc = sub.add_parser("repo-check", help="Check git, .gitignore, HEAD, and gates readiness for a stage.")
    _add_common_io_flags(p_rc, mutating=False)
    p_rc.add_argument(
        "--stage",
        choices=_READINESS_STAGES,
        default="worktree",
        help="Target lifecycle stage to check readiness for (default: worktree).",
    )

    p_st = sub.add_parser("status", help="Summarize SDD lifecycle stage, spec catalog, coverage, and active wave.")
    _add_common_io_flags(p_st, mutating=False)

    p_br = sub.add_parser("brief", help="Emit a compact active execution brief for a DAG node or SPEC ID.")
    _add_common_io_flags(p_br, mutating=False)
    p_br.add_argument("target_id", help="Target DAG node ID (e.g., T-001) or SPEC ID (e.g., SPEC-0001).")
    p_br.add_argument(
        "--handoff",
        action="store_true",
        help="Print the implementer prompt that 'claim' writes for this DAG node, without claiming it.",
    )

    p_cl = sub.add_parser(
        "claim",
        help="Claim ready DAG nodes that no in-progress work overlaps, and print an implementer prompt for each.",
        description="Claim ready DAG nodes whose targets overlap no in-progress work, and print one "
        "implementer prompt per node: its worktree and the 'brief --handoff' command that prints its "
        "task. When HELMDESK_AGENT is set, each node is also claimed on helmdesk as dag:<ID>, so "
        "agents in other checkouts never take overlapping work.",
    )
    _add_common_io_flags(p_cl, mutating=True)
    p_cl.add_argument(
        "node_ids",
        nargs="*",
        metavar="ID",
        help="Optional explicit ready DAG node IDs to claim (e.g., T-037). Still checks target overlaps and helmdesk claims.",
    )
    p_cl.add_argument(
        "--handoff",
        action="store_true",
        help="Also print each node's full handoff, for an implementer that cannot run commands, or "
        "when you implement the node yourself in place.",
    )
    p_cl.add_argument("--count", type=int, default=1, help="Claim up to this many disjoint nodes (default: 1).")
    p_cl.add_argument("--wave", action="store_true", help="Claim the whole disjoint wave.")
    p_cl.add_argument("--kind", choices=[k.value for k in NodeKind], default="", help="Only claim this node kind.")
    p_cl.add_argument("--milestone", default="", help="Only claim nodes of this milestone (e.g., m0).")
    p_cl.add_argument(
        "--as",
        dest="as_label",
        default="",
        help="Label recorded as the claim's owner (e.g., worker-2); shown by status. When HELMDESK_AGENT "
        "is set, the claim belongs to that agent, and --as may only repeat it.",
    )
    p_cl.add_argument(
        "--create-worktrees",
        action="store_true",
        help="Create `.worktrees/<ID>` on `slice/<ID>` from base and run `worktree_setup` for each claimed node.",
    )

    p_sc = sub.add_parser(
        "slice-check",
        help="Before merging a slice: flag files other slices hold or the spec spine, scope drift, size, "
        "and escalations; with --run-gates, run the gates on the exact commit that merges.",
    )
    _add_common_io_flags(p_sc, mutating=False)
    p_sc.add_argument("node_id", help="DAG node the slice implements (e.g., T-001).")
    p_sc.add_argument(
        "--base", required=True, help="Commit the slice was cut from, or the integration branch once rebased."
    )
    p_sc.add_argument("--head", default="HEAD", help="Slice branch or last commit (default: HEAD).")
    p_sc.add_argument("--strict", action="store_true", help="Fail (exit 1) on warnings as well as BLOCKING items.")
    p_sc.add_argument(
        "--run-gates",
        action="store_true",
        help="Also run the node's gates in its slice worktree, which must be clean, at --head, and contain "
        "this checkout's HEAD. A pass lets 'transition --run-gates' skip the rerun on that commit.",
    )
    p_sc.add_argument("--worktree", default="", help="Slice worktree for --run-gates (default: .worktrees/<ID>).")
    p_sc.add_argument(
        "--gate-profile", choices=["auto", "fast", "full"], default="auto", help="Gate profile (default: auto)."
    )
    p_sc.add_argument(
        "--approve-escalations",
        default="",
        metavar="WORDS",
        help="Record the user's approval of every escalation now listed, in their words. Under helmdesk, "
        "also pass --desk-item with the operator's answer.",
    )
    p_sc.add_argument("--desk-item", default="", help="Desk question (key esc:<ID>) the operator approved.")

    p_ld = sub.add_parser(
        "land",
        help="Rebase a finished slice worktree, run slice-check --run-gates, fast-forward merge, transition done, and clean up.",
    )
    _add_common_io_flags(p_ld, mutating=True)
    p_ld.add_argument("node_id", help="DAG node to land (e.g., T-001).")
    p_ld.add_argument("--base", default="", help="Integration branch or commit (default: current branch or HEAD).")
    p_ld.add_argument("--head", default="", help="Slice branch to land (default: slice/<ID>).")
    p_ld.add_argument("--worktree", default="", help="Slice worktree path (default: .worktrees/<ID>).")
    p_ld.add_argument("--strict", action="store_true", help="Fail (exit 1) on slice-check warnings as well as BLOCKING.")
    p_ld.add_argument("--no-rebase", action="store_true", help="Skip rebasing the slice onto --base before checking.")
    p_ld.add_argument("--keep-worktree", action="store_true", help="Keep the worktree and branch after landing.")
    p_ld.add_argument("--note", default="", help="Optional note recorded on the done transition.")
    p_ld.add_argument("--allow-empty-gates", action="store_true", help="Allow done transition when profile has no gate commands.")
    p_ld.add_argument(
        "--gate-profile", choices=["auto", "fast", "full"], default="auto", help="Gate profile (default: auto)."
    )
    p_ld.add_argument(
        "--approve-escalations",
        default="",
        metavar="WORDS",
        help="Record the user's approval of every escalation now listed, in their words.",
    )
    p_ld.add_argument("--desk-item", default="", help="Desk question (key esc:<ID>) the operator approved.")

    p_gt = sub.add_parser(
        "gates", help="Run a node's gate commands in this checkout, without changing dag.jsonl."
    )
    _add_common_io_flags(p_gt, mutating=False)
    p_gt.add_argument("node_id", help="DAG node whose gates to run (e.g., T-001).")
    p_gt.add_argument(
        "--gate-profile", choices=["auto", "fast", "full"], default="auto", help="Gate profile (default: auto)."
    )

    p_cord = sub.add_parser(
        "stop-cord",
        help="Claude Code SubagentStop hook: send a slice implementer back while its slice fails the gates.",
        description="Reads the SubagentStop hook's JSON on stdin. When the stopping agent's slice worktree "
        "has uncommitted work or fails the gates, it blocks the stop, at most --strikes times per slice.",
    )
    _add_common_io_flags(p_cord, mutating=False)
    p_cord.add_argument(
        "--gate-profile", choices=["auto", "fast", "full"], default="fast", help="Gate profile (default: fast)."
    )
    p_cord.add_argument(
        "--strikes", type=int, default=_STOP_CORD_STRIKES, help="Most times to send one slice back (default: 3)."
    )

    for alias in ("verify", "check"):
        p_ver = sub.add_parser(alias, help="Run SP001..SP014 integrity, suspect, and traceability gates.")
        _add_common_io_flags(p_ver, mutating=False)
        p_ver.add_argument("--strict", action="store_true", help="Fail (exit 1) on CHECK findings as well as BLOCKING.")

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point returning semantic exit code (0, 1, 2, or 130)."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    raw_args = list(argv) if argv is not None else sys.argv[1:]

    if "--list-rules" in raw_args:
        for r in RULES:
            out.write(f"{r.code}\t{r.severity}\t{r.summary}\n")
        return 0

    # Suggest close matches on unknown subcommands before full argparse error.
    first_pos = next((a for a in raw_args if not a.startswith("-")), None)
    if first_pos is not None and first_pos not in _KNOWN_SUBCOMMANDS:
        matches = difflib.get_close_matches(first_pos, _KNOWN_SUBCOMMANDS, n=1, cutoff=0.55)
        hint = f"Did you mean '{matches[0]}'? " if matches else ""
        err.write(
            f"error: unknown subcommand '{first_pos}'. {hint}Run 'specctl.py --help' for usage.\n"
        )
        return 2

    parser = build_parser()
    try:
        ns = parser.parse_args(raw_args)
        if not ns.command:
            parser.print_help(file=out)
            return 0
        if not pathlib.Path(ns.root).is_dir():
            raise SpecctlError(
                f"--root '{ns.root}' is not a directory",
                why="specctl works inside an existing project directory.",
                next_cmd=f"{_SCRIPT_PATH} {ns.command} --root <project-dir>",
            )
        if ns.command == "init":
            return cmd_init(ns, out=out, err=err)
        if ns.command in ("spec-new", "init-spec"):
            return cmd_spec_new(ns, out=out, err=err)
        if ns.command == "decide":
            return cmd_decide(ns, out=out, err=err)
        if ns.command == "resolve":
            return cmd_resolve(ns, out=out, err=err)
        if ns.command == "impact":
            return cmd_impact(ns, out=out, err=err)
        if ns.command == "ack":
            return cmd_ack(ns, out=out, err=err)
        if ns.command == "dag-add":
            return cmd_dag_add(ns, out=out, err=err)
        if ns.command in ("next", "ready"):
            return cmd_next(ns, out=out, err=err)
        if ns.command == "plan-check":
            return cmd_plan_check(ns, out=out, err=err)
        if ns.command == "transition":
            return cmd_transition(ns, out=out, err=err)
        if ns.command == "render":
            return cmd_render(ns, out=out, err=err)
        if ns.command == "archive-decisions":
            return cmd_archive_decisions(ns, out=out, err=err)
        if ns.command == "repo-check":
            return cmd_repo_check(ns, out=out, err=err)
        if ns.command == "status":
            return cmd_status(ns, out=out, err=err)
        if ns.command == "brief":
            return cmd_brief(ns, out=out, err=err)
        if ns.command == "claim":
            return cmd_claim(ns, out=out, err=err)
        if ns.command == "slice-check":
            return cmd_slice_check(ns, out=out, err=err)
        if ns.command == "land":
            return cmd_land(ns, out=out, err=err)
        if ns.command == "gates":
            return cmd_gates(ns, out=out, err=err)
        if ns.command == "stop-cord":
            return cmd_stop_cord(ns, out=out, err=err)
        if ns.command in ("verify", "check"):
            return cmd_verify(ns, out=out, err=err)
        raise SpecctlError(f"subcommand '{ns.command}' is not wired yet")
    except SpecctlError as exc:
        why_part = f" — {exc.why}" if exc.why else ""
        next_part = f" Next: {exc.next_cmd}" if exc.next_cmd else ""
        err.write(f"error: {exc.message}{why_part}{next_part}\n")
        # A hook that exits 2 blocks the agent; a stop-cord usage error must never trap one.
        return 1 if first_pos == "stop-cord" else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.stderr.write("\nInterrupted (SIGINT).\n")
        raise SystemExit(130) from None
