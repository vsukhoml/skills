#!/usr/bin/env -S python3 -P -B
"""Write or check desk-contract.json: the answers helmdesk must share with specctl.py.

helmdesk, the desk service in specs/references/decision-desk.md, reads the same
docs/ files that specctl.py writes. It must reach the same answers on these:

- whether two path globs overlap;
- the globs a DAG node claims while in progress;
- the lifecycle stage, the ready nodes, and the active wave, including the
  suspect-spec and formal-model gates;
- per-spec coverage on the lean and hardened tracks.

Every key under each workspace's `expect` is part of the contract.

This script runs specctl.py on fixed inputs and records its answers in
specs/assets/desk-contract.json. helmdesk vendors that file and runs every case in a
contract test, so neither tool can change a rule without the other noticing.

Usage:
  desk_contract.py           Print the contract to stdout.
  desk_contract.py --check   Exit 1 when the committed file differs from a fresh run.
  desk_contract.py --write   Rewrite the committed file.

Exit codes: 0 ok, 1 stale file (--check), 2 usage or workspace error.
"""

import argparse
import io
import json
import pathlib
import sys
import tempfile
from collections.abc import Mapping, Sequence
from typing import Final

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import specctl  # noqa: E402

CONTRACT_VERSION: Final = 2
CONTRACT_PATH: Final = pathlib.Path(__file__).resolve().parent.parent / "assets" / "desk-contract.json"
_DATE: Final = "2026-01-05"
_MINUTE: Final = "2026-01-05T09:30Z"


class ContractError(Exception):
    """specctl could not evaluate a contract workspace."""


# (a, b, why): helmdesk GlobsOverlap(a, b) must equal specctl's answer.
OVERLAP_CASES: Final[tuple[tuple[str, str, str], ...]] = (
    ("src/auth", "src/auth/token.go", "A target claims its whole subtree."),
    ("services/*/handlers", "services/api/handlers/user.go", "A starred target also claims the subtrees it matches."),
    ("./src/", "src/x.go", "A leading ./ and a trailing / are dropped."),
    ("src/./a", "src/a/x.go", "A . segment in a legacy target is dropped."),
    ("a/**/**/b", "a/b", "Repeated ** segments still match zero segments."),
    ("src/a**b", "src/axyb", "** inside a longer segment acts as *."),
    ("src/auth", "src/authz", "Segments compare whole, so a shared name prefix is no overlap."),
    ("src/auth", "src/auth", "Equal targets overlap."),
    ("src/a.go", "src/a.go.orig", "A file target does not claim a sibling with a longer name."),
    ("internal/**", "internal/wire/*.go", "** spans any number of segments."),
    ("cmd/*/main.go", "internal/*/main.go", "A literal segment that differs keeps globs apart."),
    ("internal/*_test.go", "internal/views_*.go", "Two stars in one segment can match one name."),
    ("src/a*c", "src/b*", "Star segments with different literal starts never match one name."),
    ("src/*.py", "src/sub/a.py", "* stays within one segment."),
    ("**/*.md", "README.md", "** matches zero segments."),
    ("src/**/x.go", "src/x.go", "** in the middle matches zero segments."),
    ("a/*/c", "a/b", "A starred glob reaches into the subtree a plain target claims."),
    ("a/*", "a", "A plain target claims the paths a child glob names."),
    ("**", "docs/specs/auth/spec.md", "** claims every path."),
)

# (kind, targets): the globs helmdesk claims for an in-progress `dag:<ID>` issue.
CLAIM_CASES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("code", ()),
    ("review", ()),
    ("spec", ()),
    ("spike", ()),
    ("formal", ()),
    ("brake", ()),
    ("code", ("src/auth", "src/**/*_test.go")),
    ("spec", ("docs/specs/auth",)),
)
_DOCS: Final = "docs"  # every contract workspace keeps its docs here

_FOUNDATION: Final = """---
id: SPEC-0000
capability: foundation
status: approved
tier: standard
track: lean
---

# Spec: Foundation

The repository conventions every capability builds on.
"""

_LEAN_SPEC: Final = """---
id: SPEC-0001
capability: auth
status: approved
tier: standard
track: lean
---

# Spec: Session tokens

Tokens that prove a login.

## Requirements

### REQ-auth-0001: Issue signed tokens

The service must sign every token it issues.

- **Verification:** `tests/test_auth.py` checks the signature.

### REQ-auth-0002: Expire tokens

Tokens must expire after 15 minutes.

- **Verification:** gate:token-expiry runs in CI.

### REQ-auth-0003: Revoke tokens

The service must reject a revoked token.

- **Enforcement:** `src/auth/revoke.py` checks the deny list.
"""

_HARDENED_SPEC: Final = """---
id: SPEC-0002
capability: billing
status: approved
tier: standard
---

# Spec: Invoices

Invoices for metered use.

## Requirements

### REQ-billing-0001: Total invoice lines

An invoice total must equal the sum of its lines.

### REQ-billing-0002: Round once

An invoice must round only its total.

### REQ-billing-0003: Typed amounts

Amounts must never mix currencies.

- **Enforcement:** type-system rejects mixed currencies.
- **Verification:** ci-gate runs the type checker.

## Invariants

### INV-billing-0001: Lines are immutable

An issued invoice never changes its lines.
"""

_COVERAGE_FILES: Final[Mapping[str, str]] = {
    "docs/specs/foundation/spec.md": _FOUNDATION,
    "docs/specs/auth/spec.md": _LEAN_SPEC,
    "docs/specs/billing/spec.md": _HARDENED_SPEC,
    "tests/test_auth.py": (
        '"""Cites REQ-auth-0001, REQ-billing-0001, and INV-billing-0001."""\n\n\n'
        "def test_tokens_are_signed() -> None:\n    assert True\n"
    ),
    "internal/billing/round_test.go": (
        "package billing\n\n// Covers REQ-billing-0002 by test only; hardened needs a source trace too.\n"
    ),
    "src/billing/ledger.py": (
        "# Governing: REQ-billing-0001, INV-billing-0001\n"
        'fixture = "// Governing: REQ-billing-0002"\n'
    ),
    "src/auth/revoke.py": '"""Cites REQ-auth-0003 outside any test, which covers nothing."""\n',
}


def _spec(spec_id: str, capability: str, status: str, tier: str) -> str:
    """Return a one-requirement capability spec with the given frontmatter."""
    return (
        f"---\nid: {spec_id}\ncapability: {capability}\nstatus: {status}\ntier: {tier}\ntrack: lean\n---\n\n"
        f"# Spec: {capability.title()}\n\nThe {capability} capability.\n\n## Requirements\n\n"
        f"### REQ-{capability}-0001: Keep records\n\nThe {capability} service must keep every record.\n\n"
        "- **Verification:** gate:records runs in CI.\n"
    )


def _node(
    node_id: str,
    kind: str,
    status: str,
    *,
    governing: Sequence[str] = (),
    blocked_by: Sequence[str] = (),
    targets: Sequence[str] = (),
    priority: int = 1,
    claimed_by: str = "",
    disputed: Sequence[str] = (),
) -> specctl.DagNode:
    return specctl.DagNode(
        node_id=node_id,
        kind=specctl.NodeKind(kind),
        title=f"{node_id} work",
        status=specctl.NodeStatus(status),
        governing=tuple(governing),
        blocked_by=tuple(blocked_by),
        targets=tuple(targets),
        updated=_DATE,
        priority=priority,
        claimed_by=claimed_by,
        claimed_at=_MINUTE if status == "in_progress" else "",
        disputed=tuple(disputed),
    )


# Ready order is priority, then milestone, then file order. T-004 leads the wave at
# priority 0; the others wait on held paths, on a blocker, or on a suspect ancestor.
_WAVE_NODES: Final = (
    _node("S-001", "spec", "done"),
    _node("T-001", "code", "done", blocked_by=["S-001"], targets=["src/auth"]),
    _node("T-002", "code", "in_progress", targets=["src/auth"], claimed_by="dev-1"),
    _node("K-001", "spike", "in_progress", claimed_by="dev-2"),
    _node("T-003", "code", "pending", blocked_by=["T-001"], targets=["src/auth/token.go"]),
    _node("T-004", "code", "pending", targets=["src/billing"], priority=0),
    _node("T-005", "code", "pending", targets=["src/billing/*.go"]),
    _node("T-006", "code", "pending"),
    _node("T-007", "code", "pending", targets=["src/authz"]),
    _node("S-002", "spec", "pending"),
    _node("T-008", "code", "suspect", targets=["src/legacy"]),
    _node("T-009", "code", "done", blocked_by=["T-008"], targets=["src/legacy"]),
    _node("T-010", "code", "pending", blocked_by=["T-009"], targets=["src/report"]),
    _node("T-011", "code", "blocked", targets=["src/export"], disputed=["REQ-auth-0002"]),
)

# T-001 waits on its suspect spec, T-002 on a formal model of SPEC-0002 that is not
# done yet, and M-001 on the docs that the in-progress untargeted spec node S-001 holds.
# T-003 is ready because SPEC-0003's formal model M-002 is done.
_GATE_NODES: Final = (
    _node("S-001", "spec", "in_progress", claimed_by="dev-1"),
    _node("T-001", "code", "pending", governing=["SPEC-0001"], targets=["src/auth"]),
    _node("M-001", "formal", "pending", governing=["SPEC-0002"], targets=["docs/specs/ledger/models"]),
    _node("T-002", "code", "pending", governing=["SPEC-0002"], targets=["src/ledger"]),
    _node("M-002", "formal", "done", governing=["SPEC-0003"], targets=["docs/specs/queue/models"]),
    _node("T-003", "code", "pending", governing=["SPEC-0003"], targets=["src/queue"]),
    _node("B-001", "brake", "pending"),
)


def _dag_text(nodes: Sequence[specctl.DagNode]) -> str:
    return "".join(json.dumps(n.to_dict(), sort_keys=False) + "\n" for n in nodes)


WORKSPACES: Final[tuple[tuple[str, str, Mapping[str, str]], ...]] = (
    ("greenfield", "No docs yet: the stage is uninitialized.", {"README.md": "# New project\n"}),
    (
        "coverage-by-track",
        "Lean items need a citing test or declarative Verification; hardened items also "
        "need a Governing comment or declarative Enforcement. IDs outside test files cover nothing.",
        _COVERAGE_FILES,
    ),
    (
        "wave-and-claims",
        "In-progress nodes hold their claim globs; ready nodes that overlap them, an "
        "earlier wave pick, or that follow a suspect node stay out of the wave.",
        {
            "docs/specs/foundation/spec.md": _FOUNDATION,
            "docs/specs/auth/spec.md": _LEAN_SPEC,
            "docs/dag.jsonl": _dag_text(_WAVE_NODES),
        },
    ),
    (
        "spec-gates",
        "A node waits while a spec it governs is not approved or implemented (here: suspect), and a "
        "code node of a formal-tier spec waits until a formal node of that spec is done. An "
        "untargeted spec node holds the docs it edits.",
        {
            "docs/specs/foundation/spec.md": _FOUNDATION,
            "docs/specs/auth/spec.md": _spec("SPEC-0001", "auth", "suspect", "standard"),
            "docs/specs/ledger/spec.md": _spec("SPEC-0002", "ledger", "approved", "formal"),
            "docs/specs/queue/spec.md": _spec("SPEC-0003", "queue", "approved", "formal"),
            "docs/dag.jsonl": _dag_text(_GATE_NODES),
        },
    ),
)


def _status(root: pathlib.Path) -> Mapping[str, object]:
    out, err = io.StringIO(), io.StringIO()
    code = specctl.main(["status", "--root", str(root), "--json"], stdout=out, stderr=err)
    if code != 0:
        raise ContractError(f"specctl status failed ({code}): {err.getvalue().strip()}")
    payload: object = json.loads(out.getvalue())
    if not isinstance(payload, dict):
        raise ContractError("specctl status printed no JSON object")
    return payload


def _list(payload: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    value = payload.get(key)
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


_GAP_NAMES: Final[Mapping[str, str]] = {
    specctl.COVERAGE_GAP_SOURCE: "source",
    specctl.COVERAGE_GAP_TEST: "test",
}


def _expect(root: pathlib.Path) -> dict[str, object]:
    """Return the parts of `status --json` and the DAG that helmdesk must reproduce."""
    status = _status(root)
    ctx = specctl._load_audit_context(root, root / _DOCS)
    nodes = ctx.nodes
    return {
        "lifecycle_stage": status["lifecycle_stage"],
        "ready": [n.node_id for n in specctl.compute_ready_nodes(nodes, ctx.specs, docs_rel=_DOCS)],
        "active_wave": [w["id"] for w in _list(status, "active_wave")],
        "dag_counts": status["dag_counts"],
        "specs": [
            {k: s[k] for k in ("id", "status", "track", "req_count", "covered_reqs", "inv_count")}
            for s in _list(status, "specs")
        ],
        # REQ and INV items short of coverage, with what each lacks: a test, a source trace, or both.
        "uncovered": {
            item.item_id: [_GAP_NAMES[m] for m in missing]
            for sp in ctx.specs
            if sp.kind == "SPEC"
            for item, missing in specctl._coverage_gaps(ctx, sp)
        },
        # The globs each in-progress dag.jsonl node holds; a node with none, such as an
        # untargeted spike, is listed with an empty list and holds no path.
        "in_progress": [
            {"key": f"dag:{c['id']}", "claimed_by": c["claimed_by"], "globs": c["globs"]}
            for c in _list(status, "claims")
        ],
        "disputed": {n.node_id: list(n.disputed) for n in nodes if n.disputed},
    }


def build_contract() -> dict[str, object]:
    """Run specctl on every case and return the contract document."""
    workspaces: list[dict[str, object]] = []
    for name, why, files in WORKSPACES:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for rel, text in files.items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            workspaces.append({"name": name, "why": why, "files": dict(files), "expect": _expect(root)})
    return {
        "contract_version": CONTRACT_VERSION,
        "source": "specs/scripts/desk_contract.py in the skills repository; do not edit by hand.",
        "target_rule": (
            "Targets are relative globs split on '/'; a leading './', a trailing '/', and empty "
            "or '.' segments are dropped. '*' matches within one segment and '**' matches zero or "
            "more segments. Every target also claims the subtree of each path it matches, as if "
            "it ended in '/**'. An untargeted code or review node claims '**'; an untargeted spec "
            "node claims docs/specs, docs/DECISIONS.md, and docs/decisions; an untargeted formal "
            "node claims docs/specs/*/models; an untargeted brake node claims docs/gates.json; an "
            "untargeted spike claims nothing. A node holds its claim only while in_progress."
        ),
        "target_overlap": [
            {"a": a, "b": b, "overlap": specctl._paths_overlap((a,), (b,)), "why": why}
            for a, b, why in OVERLAP_CASES
        ],
        "claim_globs": [
            {
                "kind": kind,
                "targets": list(targets),
                "globs": list(specctl._claim_globs(_node("X", kind, "in_progress", targets=targets), _DOCS)),
            }
            for kind, targets in CLAIM_CASES
        ],
        "workspaces": workspaces,
    }


def render() -> str:
    return json.dumps(build_contract(), indent=2) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Exit 1 if the committed contract is stale.")
    mode.add_argument("--write", action="store_true", help="Rewrite the committed contract.")
    args = parser.parse_args(argv)
    try:
        text = render()
    except ContractError as exc:
        sys.stderr.write(f"desk_contract: {exc}\n")
        return 2
    if args.write:
        CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONTRACT_PATH.write_text(text, encoding="utf-8")
        sys.stdout.write(f"Wrote {CONTRACT_PATH}.\n")
        return 0
    if args.check:
        current = CONTRACT_PATH.read_text(encoding="utf-8") if CONTRACT_PATH.is_file() else ""
        if current == text:
            sys.stdout.write("desk-contract.json is current.\n")
            return 0
        sys.stderr.write(f"{CONTRACT_PATH} is stale. Run: {pathlib.Path(__file__).resolve()} --write\n")
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
