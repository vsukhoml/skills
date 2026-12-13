#!/usr/bin/env -S python3 -P -B
"""Behavioral seam tests for specctl.py."""

from collections.abc import Sequence
import datetime as dt
import io
import json
import os
import pathlib
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from typing import cast
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import specctl  # noqa: E402

# Concrete prose a spec author writes over each template fill-in fragment.
AUTHORED_TEXT: dict[str, str] = {
    "Replace draft placeholders and pass `specs` Grill Mode before promoting status":
        "Callers depend on this contract once its owners agree on status",
    "State the observable failure, latency, or correctness constraint governing this capability":
        "Malformed requests corrupted shared state before this capability existed",
    "Define measurable capability target with units.": "Reject 100% of malformed requests within 50 ms.",
    "State adjacent responsibilities owned by other capabilities.": "Billing, owned by the ledger capability.",
    "must enforce its contract within bounded latency and reject malformed inputs.":
        "must reject malformed inputs within 50 ms.",
    "Define public module signatures, preconditions, and error returns here.":
        "handle(request) -> Response; raises ValidationError on malformed input.",
    "Unstructured development lets edge cases and cross-module invariants fail in production":
        "Operators lose invoices when exports fail without notice in production",
    "| Primary end-to-end walking skeleton |": "| Operator exports one invoice end to end |",
    "| Hardened production capabilities |": "| Operator exports a month of invoices |",
    "must deliver its observable result end to end.": "must write the exported invoice file.",
    "fills in the stack, language, build, and repo conventions before approval":
        "records the stack: Python 3.12, uv, pytest, ruff, and mypy --strict",
    "Satisfy capability invariants without cross-spec contradiction.": "Keep p99 export latency under 200 ms.",
    "Three-gate architectural choice requiring durable rationale.":
        "Switching the broker later needs a data migration.",
    "Failed operations leave committed": "Rejected writes leave committed",
    "Caller payloads fit within configured memory limits": "Request bodies stay under 1 MiB",
    "| Process stops mid-operation | Uncommitted state rolls back cleanly. |":
        "| Process stops mid-write | The partial write rolls back on restart. |",
    "| Payload violates schema or bounds | Entry gate returns typed validation error. |":
        "| Request body fails schema validation | The handler returns ValidationError. |",
}


def authored(text: str) -> str:
    """Return `text` with every template fill-in fragment replaced by concrete prose."""
    for fragment, prose in AUTHORED_TEXT.items():
        text = text.replace(fragment, prose)
    return text


def author_docs(root: pathlib.Path) -> None:
    """Write concrete prose over template text in every hand-written doc under docs/."""
    for md in sorted((root / "docs").rglob("*.md")):
        if md.name in ("index.md", "BACKLOG.md"):
            continue  # generated views: `render` rebuilds them
        text = md.read_text(encoding="utf-8")
        if authored(text) != text:
            md.write_text(authored(text), encoding="utf-8")


def accept_blueprint(root: pathlib.Path) -> None:
    """Write DEC-0001 and record the user's acceptance, as `specs` Explore does on a new repo."""
    author_docs(root)
    code = specctl.main(
        ["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert code == 0, "resolve DEC-0001 failed"


class CliTestCase(unittest.TestCase):
    """Runs specctl in-process and captures its exit code, stdout, and stderr."""

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        code = specctl.main(argv, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def _ok(self, argv: list[str]) -> str:
        code, out, err = self._run(argv)
        self.assertEqual(code, 0, msg=f"{argv}: {out}\n{err}")
        return out


class SpecctlBootstrapTests(CliTestCase):
    """Slice 1 tests: CLI UX, init, spec-new, dry-run, and path safety."""

    def test_unknown_subcommand_suggests_closest_match_with_exit_2(self) -> None:
        code, out, err = self._run(["verfy"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("Did you mean 'verify'?", err)

    def test_init_dry_run_writes_nothing_then_init_scaffolds_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            code_dry, out_dry, err_dry = self._run(
                ["init", "--root", str(root), "--project", "Acme Ledger", "--dry-run", "--json"]
            )
            self.assertEqual(code_dry, 0, msg=err_dry)
            payload_dry = json.loads(out_dry)
            self.assertTrue(payload_dry["dry_run"])
            self.assertFalse((root / "docs").exists())

            code, out, err = self._run(
                ["init", "--root", str(root), "--project", "Acme Ledger", "--json"]
            )
            self.assertEqual(code, 0, msg=err)
            payload = json.loads(out)
            self.assertFalse(payload["dry_run"])
            self.assertIn("docs/DECISIONS.md", payload["created"])
            self.assertIn("docs/specs/00-product/spec.md", payload["created"])
            self.assertTrue((root / "docs" / "GLOSSARY.md").is_file())
            self.assertTrue((root / "docs" / "DECISIONS.md").is_file())
            self.assertTrue((root / "docs" / "specs" / "index.md").is_file())
            self.assertTrue((root / "docs" / "gates.json").is_file())
            self.assertTrue((root / "docs" / "dag.jsonl").is_file())
            self.assertTrue((root / "docs" / "BACKLOG.md").is_file())
            self.assertFalse((root / "docs" / ".specctl").exists())

    def test_spec_new_allocates_sequential_ids_and_rejects_traversal_slugs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)

            bad_code, _, bad_err = self._run(
                ["spec-new", "../escape", "--title", "Escape", "--root", str(root)]
            )
            self.assertEqual(bad_code, 2)
            self.assertIn("invalid capability slug", bad_err.lower())

            c1, out1, err1 = self._run(
                [
                    "spec-new",
                    "auth",
                    "--title",
                    "Session authentication and revocation",
                    "--depends-on",
                    "SPEC-0000",
                    "--governed-by",
                    "DEC-0001",
                    "--with-design",
                    "--root",
                    str(root),
                    "--json",
                ]
            )
            self.assertEqual(c1, 0, msg=err1)
            res1 = json.loads(out1)
            self.assertEqual(res1["spec_id"], "SPEC-0001")
            self.assertEqual(res1["design_id"], "DESIGN-0001")

            spec_text = (root / "docs" / "specs" / "auth" / "spec.md").read_text(encoding="utf-8")
            self.assertIn("id: SPEC-0001", spec_text)
            self.assertIn("REQ-auth-0001", spec_text)
            self.assertIn("INV-auth-0001", spec_text)
            self.assertIn("ASM-auth-0001", spec_text)

            index_text = (root / "docs" / "specs" / "index.md").read_text(encoding="utf-8")
            self.assertIn("SPEC-0000", index_text)
            self.assertIn("SPEC-0001", index_text)

    def test_init_with_unreadable_gitignore_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as elsewhere:
            outside = pathlib.Path(elsewhere) / "ignore"
            outside.write_text("*.log\n", encoding="utf-8")
            cases: tuple[tuple[str, bytes | None], ...] = (("latin1", b"caf\xe9.tmp\n"), ("symlink", None))
            for name, content in cases:
                root = pathlib.Path(tmp) / name
                root.mkdir()
                gitignore = root / ".gitignore"
                if content is None:
                    gitignore.symlink_to(outside)
                else:
                    gitignore.write_bytes(content)
                code, _, err = self._run(["init", "--root", str(root)])
                self.assertEqual(code, 2, msg=f"{name}: {err}")
                self.assertFalse((root / "docs").exists(), msg=name)
            self.assertEqual((pathlib.Path(tmp) / "latin1" / ".gitignore").read_bytes(), b"caf\xe9.tmp\n")
            self.assertEqual(outside.read_text(encoding="utf-8"), "*.log\n")

    def test_init_with_docs_at_the_root_anchors_generated_view_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            res = json.loads(self._ok(["init", "--root", str(root), "--docs-dir", ".", "--json"]))
            self.assertEqual(res["gitignore_added"], [".worktrees/", "/BACKLOG.md", "/specs/index.md"])
            self.assertTrue((root / "BACKLOG.md").is_file())
            self.assertTrue((root / "specs" / "index.md").is_file())
            # A second run finds every pattern present and adds nothing.
            again = json.loads(self._ok(["init", "--root", str(root), "--docs-dir", ".", "--json"]))
            self.assertEqual(again["gitignore_added"], [])


class SpecctlDecisionAndCascadeTests(CliTestCase):
    """Slice 2 tests: Tier-1/Tier-2 decisions, supersession, reverse impact, and ack."""

    def test_decide_tier1_tier2_supersedes_and_cascades_suspect_then_ack_clears(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "auth",
                        "--title",
                        "Session tokens",
                        "--with-design",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "orders",
                        "--title",
                        "Order placement",
                        "--depends-on",
                        "SPEC-0001",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )

            # Write the drafts, accept DEC-0001, promote SPEC-0001 and SPEC-0002 to approved, and
            # seed Governing code + test.
            accept_blueprint(root)
            for cap in ("auth", "orders"):
                sp = root / "docs" / "specs" / cap / "spec.md"
                txt = sp.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1)
                txt = txt.replace("- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n", "")
                sp.write_text(txt, encoding="utf-8")

            src_dir = root / "src"
            src_dir.mkdir()
            (src_dir / "auth.py").write_text(
                "# Governing: SPEC-0001, REQ-auth-0001\ndef verify_token(tok: str) -> bool:\n    return bool(tok)\n",
                encoding="utf-8",
            )
            tests_dir = root / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_auth.py").write_text(
                "# Governing: REQ-auth-0001\ndef test_verify_token() -> None:\n    assert True\n",
                encoding="utf-8",
            )

            # Acknowledge initial baseline hashes.
            c_ack0, _, err_ack0 = self._run(["ack", "--all", "--root", str(root)])
            self.assertEqual(c_ack0, 0, msg=err_ack0)

            # Log a proposed Tier-1 decision impacting REQ-auth-0001: it lists SPEC-0002 as
            # impacted but marks nothing suspect until the user accepts it.
            c_dec1, out_dec1, err_dec1 = self._run(
                [
                    "decide",
                    "--title",
                    "Enforce sub-second revocation via epoch cache",
                    "--trigger",
                    "contradiction",
                    "--problem",
                    "Stateless 15m JWTs violate immediate seat suspension.",
                    "--decision",
                    "Validate session epoch against local cache within 1s.",
                    "--rejected",
                    "Stateless 15m JWT (disqualified: leaves 15m revocation window).",
                    "--cost",
                    "Adds 1 in-memory epoch lookup (<50 us) per request.",
                    "--impacts",
                    "REQ-auth-0001",
                    "--root",
                    str(root),
                    "--json",
                ]
            )
            self.assertEqual(c_dec1, 0, msg=err_dec1)
            dec1 = json.loads(out_dec1)
            self.assertEqual(dec1["dec_id"], "DEC-0002")
            self.assertEqual(dec1["suspect_specs"], [])
            self.assertIn("SPEC-0002", dec1["suspect_on_accept"]["specs"])
            self.assertEqual(len(dec1["governing_code_sites"]), 2)
            orders_path = root / "docs" / "specs" / "orders" / "spec.md"
            self.assertIn("status: approved", orders_path.read_text(encoding="utf-8"))

            # Accepting it runs the cascade.
            c_res1, out_res1, err_res1 = self._run(
                ["resolve", "DEC-0002", "--status", "accepted", "--root", str(root), "--json"]
            )
            self.assertEqual(c_res1, 0, msg=err_res1)
            self.assertIn("SPEC-0002", json.loads(out_res1)["suspect_specs"])
            self.assertIn("status: suspect", orders_path.read_text(encoding="utf-8"))
            self.assertIn("ack SPEC-0001 SPEC-0002 --promote-status approved", err_res1)

            # Log Tier-2 decision superseding DEC-0002 -> generates MADR file & marks DEC-0002 superseded.
            c_dec2, out_dec2, err_dec2 = self._run(
                [
                    "decide",
                    "--tier",
                    "2",
                    "--title",
                    "Switch session revocation broadcast to NATS JetStream",
                    "--trigger",
                    "architecture",
                    "--problem",
                    "Polling SQLite across 12 replicas misses the 1s revocation budget.",
                    "--decision",
                    "Push epoch invalidations over NATS JetStream fan-out.",
                    "--rejected",
                    "SQLite polling (disqualified: 2s poll interval exceeds 1s SLA).",
                    "--supersedes",
                    "DEC-0002",
                    "--impacts",
                    "SPEC-0001",
                    "--root",
                    str(root),
                    "--json",
                ]
            )
            self.assertEqual(c_dec2, 0, msg=err_dec2)
            dec2 = json.loads(out_dec2)
            self.assertEqual(dec2["dec_id"], "DEC-0003")
            self.assertEqual(dec2["status"], "proposed")
            self.assertEqual(dec2["superseded"], [])
            self.assertIn("resolve DEC-0003 --status accepted", err_dec2)
            madr_path = root / dec2["detail_file"]
            self.assertTrue(madr_path.is_file())
            self.assertIn("status: proposed", madr_path.read_text(encoding="utf-8"))
            decisions_md = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            # Proposed: Supersedes is recorded, but DEC-0002 keeps its status until approval.
            self.assertIn("Supersedes: [DEC-0002]", decisions_md)
            self.assertNotIn("superseded by DEC-0003", decisions_md)

            # The MADR still holds the scaffolded drivers, so it cannot be accepted yet.
            c_stub, _, err_stub = self._run(
                ["resolve", "DEC-0003", "--status", "accepted", "--root", str(root)]
            )
            self.assertEqual(c_stub, 2)
            self.assertIn("template text", err_stub)
            self.assertIn(dec2["detail_file"], err_stub)

            # The user approves the written DEC-0003 -> resolve applies the supersession; its
            # impacts are already suspect from DEC-0002, so nothing new is marked.
            author_docs(root)
            c_res, out_res, err_res = self._run(
                ["resolve", "DEC-0003", "--status", "accepted", "--root", str(root), "--json"]
            )
            self.assertEqual(c_res, 0, msg=err_res)
            res = json.loads(out_res)
            self.assertEqual(res["status"], "accepted")
            self.assertEqual(res["superseded"], ["DEC-0002"])
            self.assertEqual(res["suspect_specs"], [])
            decisions_md = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            self.assertIn("Status: superseded by DEC-0003 |", decisions_md)
            self.assertIn("Status: accepted | Tier: 2", decisions_md)
            self.assertIn("status: accepted", madr_path.read_text(encoding="utf-8"))

            # `impact SPEC-0001` computes transitive blast radius to SPEC-0002 and Governing code sites.
            c_imp, out_imp, err_imp = self._run(["impact", "SPEC-0001", "--root", str(root), "--json"])
            self.assertEqual(c_imp, 0, msg=err_imp)
            imp = json.loads(out_imp)
            self.assertIn("SPEC-0001", imp["impacted_specs"])
            self.assertIn("SPEC-0002", imp["impacted_specs"])

            # Acknowledge the re-aligned specs to restore status: approved and clear SP004.
            c_ack1, _, err_ack1 = self._run(
                ["ack", "SPEC-0001", "SPEC-0002", "--promote-status", "approved", "--root", str(root)]
            )
            self.assertEqual(c_ack1, 0, msg=err_ack1)
            orders_after = (root / "docs" / "specs" / "orders" / "spec.md").read_text(encoding="utf-8")
            self.assertIn("status: approved", orders_after)

            c_ver, out_ver, _ = self._run(["verify", "--root", str(root), "--json"])
            sp004 = [f for f in json.loads(out_ver)["findings"] if f["code"] == "SP004"]
            self.assertEqual(sp004, [], msg=out_ver)
            self.assertEqual(c_ver, 0, msg=out_ver)


class SpecctlDagAndGatesTests(CliTestCase):
    """Slice 3 tests: WBS DAG cycle rejection, ready wave disjoint targets, formal gate, and run-gates."""

    def test_dag_cycle_rejection_disjoint_waves_formal_guard_and_gate_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "consensus",
                        "--title",
                        "Lease fencing protocol",
                        "--tier",
                        "formal",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            # Approve SPEC-0001.
            sp = root / "docs" / "specs" / "consensus" / "spec.md"
            sp.write_text(
                sp.read_text(encoding="utf-8")
                .replace("status: draft", "status: approved", 1)
                .replace("- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n", ""),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # Add formal node M-001 and two code nodes T-001, T-002 with overlapping paths + T-003 disjoint.
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "M-001",
                        "--kind",
                        "formal",
                        "--tier",
                        "formal",
                        "--title",
                        "Model lease fencing in Quint",
                        "--gov",
                        "SPEC-0001,INV-consensus-0001",
                        "--targets",
                        "docs/specs/consensus/models/lease.qnt",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-001",
                        "--kind",
                        "code",
                        "--tier",
                        "formal",
                        "--title",
                        "Implement lease guard",
                        "--gov",
                        "REQ-consensus-0001",
                        "--targets",
                        "src/consensus/lease.py",
                        "--verify-cmd",
                        "python3 -c 'import sys; sys.exit(0)'",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )

            # Attempting to finish T-001 before M-001 is done must fail SP009 formal guard!
            self.assertEqual(
                self._run(["transition", "T-001", "in_progress", "--root", str(root)])[0], 0
            )
            c_premature, _, err_premature = self._run(
                ["transition", "T-001", "done", "--root", str(root)]
            )
            self.assertEqual(c_premature, 1)
            self.assertIn("formal", err_premature.lower())

            # Wire cycle M-001 -> T-001 -> M-001 and verify cycle rejection (exit 2).
            c_cyc1, _, _ = self._run(
                [
                    "dag-add",
                    "--id",
                    "X-001",
                    "--kind",
                    "code",
                    "--title",
                    "Node X",
                    "--blocked-by",
                    "X-002",
                    "--blocks",
                    "X-002",
                    "--root",
                    str(root),
                ]
            )
            self.assertEqual(c_cyc1, 2)

            # Complete M-001, add overlapping T-002 (`src/consensus`) and disjoint T-003 (`src/metrics.py`).
            for status in ("in_progress", "done"):
                self.assertEqual(
                    self._run(["transition", "M-001", status, "--root", str(root)])[0], 0
                )
            # T-001 goes back to pending so it rejoins the ready frontier below.
            self.assertEqual(
                self._run(["transition", "T-001", "pending", "--root", str(root)])[0], 0
            )
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-002",
                        "--kind",
                        "code",
                        "--tier",
                        "formal",
                        "--title",
                        "Add consensus epoch metrics",
                        "--gov",
                        "REQ-consensus-0001",
                        "--targets",
                        "src/consensus",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-003",
                        "--kind",
                        "code",
                        "--title",
                        "Add health endpoint",
                        "--gov",
                        "SPEC-0000",
                        "--targets",
                        "src/health.py",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            # Approve SPEC-0000 so T-003 is also ready.
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # `next --wave` must pick T-001 and T-003, excluding T-002 (`src/consensus` overlaps `src/consensus/lease.py`)!
            c_next, out_next, err_next = self._run(
                ["next", "--wave", "--root", str(root), "--json"]
            )
            self.assertEqual(c_next, 0, msg=err_next)
            wave_ids = [n["id"] for n in json.loads(out_next)["nodes"]]
            self.assertEqual(wave_ids, ["T-001", "T-003"])

            # Configure a failing gate in docs/gates.json -> transition --run-gates must fail (exit 1).
            gates_path = root / "docs" / "gates.json"
            gates_cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            gates_cfg["commands"]["lint"] = ["python3 -c 'import sys; sys.exit(1)'"]
            gates_path.write_text(json.dumps(gates_cfg), encoding="utf-8")

            self.assertEqual(
                self._run(["transition", "T-001", "in_progress", "--root", str(root)])[0], 0
            )
            c_fail_gate, _, err_fail_gate = self._run(
                ["transition", "T-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_fail_gate, 1)
            self.assertIn("lint", err_fail_gate.lower())

            # Fix gate -> transition --run-gates succeeds!
            gates_cfg["commands"]["lint"] = ["python3 -c 'import sys; sys.exit(0)'"]
            gates_path.write_text(json.dumps(gates_cfg), encoding="utf-8")
            c_pass_gate, _, err_pass_gate = self._run(
                ["transition", "T-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_pass_gate, 0, msg=err_pass_gate)


class SpecctlVerifyGateTests(CliTestCase):
    """Slice 4 tests: SP001--SP014 verification rules, strict mode, and clean fixpoint."""

    def test_verify_passes_clean_implemented_workspace_and_catches_seeded_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            self.assertEqual(
                self._run(
                    ["spec-new", "billing", "--title", "Invoice settlement", "--track", "hardened",
                     "--root", str(root)]
                )[0],
                0,
            )

            # Promote SPEC-0000 to approved and SPEC-0001 to implemented with full source + test coverage.
            author_docs(root)
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            sp1 = root / "docs" / "specs" / "billing" / "spec.md"
            sp1_clean = (
                sp1.read_text(encoding="utf-8")
                .replace("status: draft", "status: implemented", 1)
                .replace(
                    "- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n",
                    "",
                )
            )
            sp1.write_text(sp1_clean, encoding="utf-8")

            src_dir = root / "src"
            src_dir.mkdir()
            (src_dir / "billing.py").write_text(
                "# Governing: SPEC-0001, REQ-billing-0001, INV-billing-0001\n"
                "def settle() -> bool:\n    return True\n",
                encoding="utf-8",
            )
            tests_dir = root / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_billing.py").write_text(
                "def test_req_billing_0001_and_inv_billing_0001_settle() -> None:\n"
                "    assert True\n",
                encoding="utf-8",
            )
            # Customization folders across Antigravity aliases, Claude, and Codex must be skipped.
            for skip_dir in (".agents", ".agent", "_agents", "_agent", ".claude", ".codex", ".gemini"):
                alias_dir = root / skip_dir / "hooks"
                alias_dir.mkdir(parents=True)
                (alias_dir / "ignored.py").write_text(
                    "# Governing: REQ-ignored-9999\nx = 0\n",
                    encoding="utf-8",
                )

            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # Clean fixpoint must pass `verify --strict` with 0 findings!
            c_ok, out_ok, err_ok = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_ok, 0, msg=f"{out_ok}\n{err_ok}")
            res_ok = json.loads(out_ok)
            self.assertEqual(res_ok["findings"], [])

            # Saboteur: plant SP002 (broken ref), SP004 (suspect spec), SP005 (should + TBD),
            # SP006 (missing Verification), SP007 (dangling Governing), SP008 (uncovered REQ),
            # SP010 (stale index), SP012 (REQ without must).
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("status: approved", "status: suspect", 1),
                encoding="utf-8",
            )
            sp1_bad = sp1_clean.replace("depends-on: []", "depends-on: [SPEC-9999]")
            sp1_bad += (
                "\n### REQ-billing-0002: Ambiguous surcharge rule\n\n"
                "The billing module should apply a surcharge TBD.\n\n"
                "- **Enforcement:** Billing gate.\n"
            )
            sp1.write_text(sp1_bad, encoding="utf-8")
            (src_dir / "ghost.py").write_text(
                "# Governing: REQ-ghost-9999\nx = 1\n",
                encoding="utf-8",
            )

            c_bad, out_bad, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_bad, 1)
            codes = {f["code"] for f in json.loads(out_bad)["findings"]}
            for expected_code in ("SP002", "SP004", "SP005", "SP006", "SP007", "SP008", "SP012"):
                self.assertIn(expected_code, codes, msg=f"Missing {expected_code} in {codes}")

    def test_list_rules_outputs_every_rule_in_order(self) -> None:
        code, out, _ = self._run(["--list-rules"])
        self.assertEqual(code, 0)
        lines = [ln for ln in out.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 14)
        self.assertTrue(lines[0].startswith("SP001\t"))
        self.assertTrue(lines[-1].startswith("SP014\t"))

    def test_sp001_sp003_sp010_sp011_and_linter_clean_templates(self) -> None:
        # Run the linters through the gate aliases, so a wrong alias path fails here.
        doc_lint = specctl._GATE_ALIASES["@doc_lint"]
        diag_lint = specctl._GATE_ALIASES["@diagram_lint"]

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(
                self._run(["init", "--root", str(root), "--project", "Acme", "--track", "hardened"])[0], 0
            )
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "auth",
                        "--title",
                        "Token verification",
                        "--depends-on",
                        "SPEC-0000",
                        "--with-design",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "decide",
                        "--tier",
                        "2",
                        "--title",
                        "Use Ed25519 signatures",
                        "--trigger",
                        "architecture",
                        "--problem",
                        "RSA verification exceeds the 2 ms p99 budget (measured).",
                        "--decision",
                        "Sign all session tokens with Ed25519.",
                        "--rejected",
                        "RSA-2048 (disqualified: 2.4 ms verification latency).",
                        "--supersedes",
                        "DEC-0001",
                        "--impacts",
                        "SPEC-0001",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            # A Tier 2 MADR is accepted only once written; supersession of DEC-0001 applies then.
            author_docs(root)
            self.assertEqual(self._run(["resolve", "DEC-0002", "--status", "accepted", "--root", str(root)])[0], 0)
            dec_md = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            self.assertIn("Status: superseded by DEC-0002 |", dec_md)
            blueprint_madr = root / "docs" / "decisions" / "DEC-0001-foundational-blueprint.md"
            self.assertIn("status: superseded by DEC-0002", blueprint_madr.read_text(encoding="utf-8"))
            for k, nid, blk in (("formal", "M-001", ""), ("code", "T-001", "M-001"), ("review", "R-001", "T-001")):
                self.assertEqual(
                    self._run(
                        [
                            "dag-add",
                            "--id",
                            nid,
                            "--kind",
                            k,
                            "--title",
                            f"Execute {k} step",
                            "--blocked-by",
                            blk,
                            "--root",
                            str(root),
                        ]
                    )[0],
                    0,
                )

            # Verify generated Markdown templates pass doc_lint.py and diagram_lint.py with 0 findings.
            md_files = sorted((root / "docs").rglob("*.md"))
            for md in md_files:
                profile = (
                    "docs"
                    if md.name in ("GLOSSARY.md", "index.md", "BACKLOG.md", "DECISIONS.md")
                    else "decision"
                )
                proc = subprocess.run(
                    [str(doc_lint), "--profile", profile, str(md)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, msg=f"{md}: {proc.stdout}\n{proc.stderr}")

            proc_diag = subprocess.run(
                [str(diag_lint), *(str(m) for m in md_files)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_diag.returncode, 0, msg=proc_diag.stdout)

            # Approve the written SPEC-0000 while governed-by superseded DEC-0001 -> triggers SP011 CHECK!
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                authored(sp0.read_text(encoding="utf-8")).replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # A stale view outside git misleads nobody, so it is no finding.
            self.assertIn("/docs/specs/index.md", (root / ".gitignore").read_text(encoding="utf-8"))
            idx_path = root / "docs" / "specs" / "index.md"
            idx_path.write_text(idx_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            c_untracked, out_untracked, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_untracked, 0)
            self.assertNotIn("SP010", {f["code"] for f in json.loads(out_untracked)["findings"]})

            # A repo that commits the view gets SP010 CHECK: non-strict exits 0, --strict exits 1!
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "add", "-f", "docs/specs/index.md"], cwd=tmp, check=True)
            c_non_strict, out_ns, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_non_strict, 0)
            ns_codes = {f["code"] for f in json.loads(out_ns)["findings"]}
            self.assertIn("SP010", ns_codes)
            self.assertIn("SP011", ns_codes)

            c_strict, _, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_strict, 1)

            # Seed SP001 duplicate SPEC ID and SP003 spec cycle -> BLOCKING exit 1.
            sp1 = root / "docs" / "specs" / "auth" / "spec.md"
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("depends-on: []", "depends-on: [SPEC-0001]"),
                encoding="utf-8",
            )
            dup_dir = root / "docs" / "specs" / "dup"
            dup_dir.mkdir()
            (dup_dir / "spec.md").write_text(sp1.read_text(encoding="utf-8"), encoding="utf-8")
            c_cyc, out_cyc, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_cyc, 1)
            cyc_codes = {f["code"] for f in json.loads(out_cyc)["findings"]}
            self.assertIn("SP001", cyc_codes)
            self.assertIn("SP003", cyc_codes)

    def test_selective_ack_preserves_other_drift_impact_dec_and_blocks_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            root = pathlib.Path(tmp)
            outside_file = pathlib.Path(outside_tmp) / "secret.md"
            outside_file.write_text("# Outside\n", encoding="utf-8")

            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            self.assertEqual(
                self._run(["spec-new", "auth", "--title", "Auth service", "--root", str(root)])[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "orders",
                        "--title",
                        "Order workflow",
                        "--depends-on",
                        "SPEC-0001",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            accept_blueprint(root)
            for cap in ("00-product", "auth", "orders"):
                sp = root / "docs" / "specs" / cap / "spec.md"
                sp.write_text(
                    sp.read_text(encoding="utf-8")
                    .replace("status: draft", "status: approved", 1)
                    .replace("Track unresolved blocking forks here during drafting and remove this section once `specs` Grill Mode clears them:\n\n", "")
                    .replace("- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n", "")
                    .replace("## Open questions\n\n", ""),
                    encoding="utf-8",
                )

            # Add DAG node governed by child REQ-orders-0001 (not SPEC-0002 directly).
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-010",
                        "--kind",
                        "code",
                        "--title",
                        "Implement order handler",
                        "--gov",
                        "REQ-orders-0001",
                        "--targets",
                        "src/orders.py",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # An accepted decision on SPEC-0001 cascades through SPEC-0002 -> REQ-orders-0001 -> T-010!
            c_dec, out_dec, err_dec = self._run(
                [
                    "decide",
                    "--title",
                    "Rotate auth signing keys hourly",
                    "--trigger",
                    "requirement-change",
                    "--problem",
                    "24h key lifetime exceeds compliance cap.",
                    "--decision",
                    "Rotate keys every 60 minutes.",
                    "--rejected",
                    "24h static key (disqualified: compliance cap).",
                    "--impacts",
                    "SPEC-0001",
                    "--status",
                    "accepted",
                    "--root",
                    str(root),
                    "--json",
                ]
            )
            self.assertEqual(c_dec, 0, msg=err_dec)
            dec_payload = json.loads(out_dec)
            self.assertIn("T-010", dec_payload["suspect_dag_nodes"])

            # `impact DEC-0002` must resolve DEC-0002's impacts and list SPEC-0001, SPEC-0002, and T-010!
            c_imp_dec, out_imp_dec, _ = self._run(
                ["impact", "DEC-0002", "--root", str(root), "--json"]
            )
            self.assertEqual(c_imp_dec, 0)
            imp_dec = json.loads(out_imp_dec)
            self.assertIn("SPEC-0001", imp_dec["impacted_specs"])
            self.assertIn("SPEC-0002", imp_dec["impacted_specs"])
            self.assertIn("T-010", imp_dec["impacted_dag_nodes"])

            # Selectively `ack SPEC-0001`: clears SPEC-0001 while keeping SPEC-0002 and T-010 suspect!
            self.assertEqual(
                self._run(["ack", "SPEC-0001", "--root", str(root)])[0], 0
            )
            c_ver_drift, out_ver_drift, _ = self._run(
                ["verify", "--root", str(root), "--json"]
            )
            self.assertEqual(c_ver_drift, 1)
            drift_msgs = " ".join(f["message"] for f in json.loads(out_ver_drift)["findings"])
            self.assertIn("SPEC-0002", drift_msgs)
            self.assertIn("T-010", drift_msgs)
            self.assertNotIn("SPEC-0001 has status 'suspect'", drift_msgs)

            # Explicit `--promote-status implemented` on an already-approved spec must promote it!
            (root / "src").mkdir()
            (root / "src" / "auth.py").write_text(
                "# Governing: REQ-auth-0001, INV-auth-0001\nx = 1\n", encoding="utf-8"
            )
            (root / "tests").mkdir()
            (root / "tests" / "test_auth.py").write_text(
                "def test_req_auth_0001_and_inv_auth_0001() -> None:\n    assert True\n",
                encoding="utf-8",
            )
            self.assertEqual(
                self._run(
                    ["ack", "SPEC-0001", "--promote-status", "implemented", "--root", str(root)]
                )[0],
                0,
            )
            self.assertIn(
                "status: implemented",
                (root / "docs" / "specs" / "auth" / "spec.md").read_text(encoding="utf-8"),
            )

            # Intra-repo or external symlink in docs/specs must be rejected cleanly (exit 2, no crash).
            sym_dir = root / "docs" / "specs" / "linked"
            sym_dir.mkdir()
            (sym_dir / "spec.md").symlink_to(outside_file)
            c_sym, _, err_sym = self._run(["verify", "--root", str(root)])
            self.assertEqual(c_sym, 2)
            self.assertIn("symlink", err_sym.lower())

    def test_worktrees_dir_skipped_by_scans_and_repo_check_stages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # Before git init, repo-check --stage outer reports missing git & docs (exit 1).
            c_pre, out_pre, _ = self._run(
                ["repo-check", "--stage", "outer", "--root", str(root), "--json"]
            )
            self.assertEqual(c_pre, 1)
            self.assertFalse(json.loads(out_pre)["ready"])

            # Initialize git + specctl workspace, but no commit yet.
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=tmp, check=True)
            subprocess.run(["git", "config", "user.name", "Dev"], cwd=tmp, check=True)
            init_out = json.loads(self._ok(["init", "--root", str(root), "--json"]))
            self.assertEqual(
                init_out["gitignore_added"], [".worktrees/", "/docs/BACKLOG.md", "/docs/specs/index.md"]
            )

            # Outer stage is now ready, but worktree stage fails (unborn HEAD + empty gates).
            c_outer, out_outer, _ = self._run(
                ["repo-check", "--stage", "outer", "--root", str(root), "--json"]
            )
            self.assertEqual(c_outer, 0)
            self.assertTrue(json.loads(out_outer)["ready"])

            c_wt_fail, out_wt_fail, _ = self._run(
                ["repo-check", "--stage", "worktree", "--root", str(root), "--json"]
            )
            self.assertEqual(c_wt_fail, 1)
            wt_issues = " ".join(json.loads(out_wt_fail)["issues"])
            self.assertIn("HEAD", wt_issues)
            self.assertNotIn(".worktrees", wt_issues)

            # Without init's ignore line, the worktree stage reports it; a second init restores it.
            gitignore = root / ".gitignore"
            gitignore.write_text(gitignore.read_text(encoding="utf-8").replace(".worktrees/\n", ""), encoding="utf-8")
            _, out_no_ign, _ = self._run(["repo-check", "--stage", "worktree", "--root", str(root), "--json"])
            self.assertIn(".worktrees", " ".join(json.loads(out_no_ign)["issues"]))
            self.assertEqual(json.loads(self._ok(["init", "--root", str(root), "--json"]))["gitignore_added"],
                             [".worktrees/"])

            # Wire gates.json and commit baseline -> worktree stage passes!
            gates_path = root / "docs" / "gates.json"
            gates_cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            gates_cfg["commands"]["test"] = ["python3 -c 'import sys; sys.exit(0)'"]
            gates_path.write_text(json.dumps(gates_cfg, indent=2) + "\n", encoding="utf-8")

            subprocess.run(["git", "add", "."], cwd=tmp, check=True)
            subprocess.run(["git", "commit", "-m", "chore: bootstrap"], cwd=tmp, check=True, capture_output=True)

            c_wt_ok, out_wt_ok, err_wt_ok = self._run(
                ["repo-check", "--stage", "worktree", "--root", str(root), "--json"]
            )
            self.assertEqual(c_wt_ok, 0, msg=f"{out_wt_ok}\n{err_wt_ok}")
            self.assertTrue(json.loads(out_wt_ok)["ready"])

            # Ensure files inside `.worktrees/` and `.claude/worktrees/` are ignored by scans.
            wt_ghost = root / ".worktrees" / "T-001" / "src"
            wt_ghost.mkdir(parents=True)
            (wt_ghost / "bad.py").write_text("# Governing: REQ-nonexistent-9999\n", encoding="utf-8")
            claude_wt = root / ".claude" / "worktrees" / "sub-1" / "src"
            claude_wt.mkdir(parents=True)
            (claude_wt / "bad2.py").write_text("# Governing: REQ-nonexistent-8888\n", encoding="utf-8")
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                authored(sp0.read_text(encoding="utf-8")).replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)
            c_ver, out_ver, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_ver, 0, msg=out_ver)


class SpecctlReliabilityAndDeskSeamTests(CliTestCase):
    """Slice 5 tests: lock-after-gates race safety, frozen proof/gate hashes, status JSON, and @specctl gates."""

    def test_transition_run_gates_does_not_clobber_concurrent_dag_add(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # Gate command mutates dag.jsonl concurrently via a child specctl.py dag-add call!
            script_path = str(pathlib.Path(specctl.__file__).resolve())
            concurrent_cmd = (
                f"{script_path} dag-add --id T-099 --kind code "
                f"--title 'Added mid-gate' --gov SPEC-0000 --targets src/extra.py --root {root}"
            )
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-001",
                        "--kind",
                        "code",
                        "--title",
                        "Primary slice",
                        "--gov",
                        "SPEC-0000",
                        "--targets",
                        "src/main.py",
                        "--verify-cmd",
                        concurrent_cmd,
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(["transition", "T-001", "in_progress", "--root", str(root)])[0], 0
            )
            # gates.json is empty here: only the node's verify_cmd runs, so allow that explicitly.
            c_tr, _, err_tr = self._run(
                ["transition", "T-001", "done", "--run-gates", "--allow-empty-gates", "--root", str(root)]
            )
            self.assertEqual(c_tr, 0, msg=err_tr)

            nodes = {
                json.loads(ln)["id"]: json.loads(ln)["status"]
                for ln in (root / "docs" / "dag.jsonl").read_text(encoding="utf-8").splitlines()
                if ln.strip()
            }
            self.assertEqual(nodes.get("T-001"), "done")
            self.assertEqual(nodes.get("T-099"), "pending")

    def test_frozen_proof_and_brake_gates_tamper_detection_and_builtin_verify_specs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            self.assertEqual(
                self._run(
                    [
                        "spec-new",
                        "lease",
                        "--title",
                        "Permission lease protocol",
                        "--tier",
                        "formal",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            author_docs(root)
            for cap in ("00-product", "lease"):
                sp = root / "docs" / "specs" / cap / "spec.md"
                sp.write_text(
                    sp.read_text(encoding="utf-8")
                    .replace("status: draft", "status: approved", 1)
                    .replace(
                        "Track unresolved blocking forks here during drafting and remove this section once `specs` Grill Mode clears them:\n\n",
                        "",
                    )
                    .replace(
                        "- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n",
                        "",
                    )
                    .replace("## Open questions\n\n", ""),
                    encoding="utf-8",
                )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)

            # Configure portable @specctl gate + verify_specs in gates.json and complete B-001.
            gates_path = root / "docs" / "gates.json"
            gates_cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            gates_cfg["verify_specs"] = True
            gates_cfg["commands"]["lint"] = ["@specctl verify --strict"]
            gates_path.write_text(json.dumps(gates_cfg, indent=2) + "\n", encoding="utf-8")

            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "B-001",
                        "--kind",
                        "brake",
                        "--title",
                        "Wire repository gates",
                        "--gov",
                        "SPEC-0000",
                        "--targets",
                        "docs/gates.json",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(["transition", "B-001", "in_progress", "--root", str(root)])[0], 0
            )
            c_b_done, _, err_b_done = self._run(
                ["transition", "B-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_b_done, 0, msg=err_b_done)

            # Re-running `transition B-001 done` is illegal once done.
            c_refreeze, _, err_refreeze = self._run(
                ["transition", "B-001", "done", "--root", str(root)]
            )
            self.assertEqual(c_refreeze, 2)
            self.assertIn("done -> done", err_refreeze)

            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "M-001",
                        "--kind",
                        "formal",
                        "--tier",
                        "formal",
                        "--title",
                        "Prove lease safety",
                        "--gov",
                        "SPEC-0001",
                        "--blocked-by",
                        "B-001",
                        "--targets",
                        "docs/specs/lease/models",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(["transition", "M-001", "in_progress", "--root", str(root)])[0], 0
            )
            # Formal node M-001 requires `.fv-frozen.json` on disk before done --run-gates!
            c_no_proof, _, err_no_proof = self._run(
                ["transition", "M-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_no_proof, 1)
            self.assertIn(".fv-frozen.json", err_no_proof)

            # Create .fv-frozen.json -> M-001 done succeeds and status reports proof_frozen=True!
            models_dir = root / "docs" / "specs" / "lease" / "models"
            models_dir.mkdir(parents=True)
            proof_file = models_dir / ".fv-frozen.json"
            proof_file.write_text('{"frozen": true}\n', encoding="utf-8")
            c_ok_m, _, err_ok_m = self._run(
                ["transition", "M-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_ok_m, 0, msg=err_ok_m)
            c_st, out_st, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(c_st, 0)
            lease_summary = next(s for s in json.loads(out_st)["specs"] if s["id"] == "SPEC-0001")
            self.assertTrue(lease_summary["proof_frozen"])

    def test_status_lifecycle_stages_disputed_transitions_and_direct_remediations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # 1. uninitialized before init, and remediations contain no 'python3 specctl' or '&&'.
            c_st0, out_st0, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(c_st0, 0)
            self.assertEqual(json.loads(out_st0)["lifecycle_stage"], "uninitialized")

            _, out_rc, _ = self._run(
                ["repo-check", "--stage", "worktree", "--root", str(root), "--json"]
            )
            rems = " ".join(json.loads(out_rc)["remediations"])
            self.assertNotIn("python3 specctl", rems)
            self.assertNotIn("&&", rems)

            # 2. outer after init (SPEC-0000 is draft).
            self.assertEqual(self._run(["init", "--root", str(root)])[0], 0)
            _, out_st1, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st1)["lifecycle_stage"], "outer")

            # 3. planning once SPEC-0000 is approved with 0 DAG nodes.
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp0.write_text(
                sp0.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1),
                encoding="utf-8",
            )
            self.assertEqual(self._run(["render", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["ack", "--all", "--root", str(root)])[0], 0)
            _, out_st2, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st2)["lifecycle_stage"], "planning")

            # 4. formal_or_brake when B-001 is ready, then executing on T-001, then disputed blocked, then implemented.
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "B-001",
                        "--kind",
                        "brake",
                        "--title",
                        "Setup gates",
                        "--gov",
                        "SPEC-0000",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            self.assertEqual(
                self._run(
                    [
                        "dag-add",
                        "--id",
                        "T-001",
                        "--kind",
                        "code",
                        "--title",
                        "Build core",
                        "--gov",
                        "REQ-prod-0001",
                        "--blocked-by",
                        "B-001",
                        "--root",
                        str(root),
                    ]
                )[0],
                0,
            )
            _, out_st3, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st3)["lifecycle_stage"], "formal_or_brake")

            self.assertEqual(self._run(["transition", "B-001", "in_progress", "--root", str(root)])[0], 0)
            _, out_st3b, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st3b)["lifecycle_stage"], "formal_or_brake")
            self.assertEqual(self._run(["transition", "B-001", "done", "--root", str(root)])[0], 0)
            _, out_st4, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st4)["lifecycle_stage"], "executing")

            # Unknown disputed ID rejected with exit 2; valid disputed ID recorded cleanly.
            self.assertEqual(
                self._run(
                    ["transition", "T-001", "blocked", "--disputed", "REQ-bogus-9999", "--root", str(root)]
                )[0],
                2,
            )
            c_blk, out_blk, _ = self._run(
                [
                    "transition",
                    "T-001",
                    "blocked",
                    "--disputed",
                    "REQ-prod-0001",
                    "--note",
                    "3-strike failure",
                    "--root",
                    str(root),
                    "--json",
                ]
            )
            self.assertEqual(c_blk, 0)
            self.assertEqual(json.loads(out_blk)["disputed"], ["REQ-prod-0001"])

            # blocked -> done is illegal; the slice resumes through in_progress first.
            self.assertEqual(self._run(["transition", "T-001", "done", "--root", str(root)])[0], 2)
            self.assertEqual(self._run(["transition", "T-001", "in_progress", "--root", str(root)])[0], 0)
            self.assertEqual(self._run(["transition", "T-001", "done", "--root", str(root)])[0], 0)
            _, out_st5, _ = self._run(["status", "--root", str(root), "--json"])
            self.assertEqual(json.loads(out_st5)["lifecycle_stage"], "implemented")


_OPEN_BULLET = "- [Open: Confirm exact quantitative bounds and failure modes via `specs` Grill Mode.]\n"


class SpecctlConsentAndIntegrityTests(CliTestCase):
    """Slice 6 tests: DEC consent (resolve), DEC-0001 blueprint, DAG guards, IDs, and file modes."""

    def _decide(self, root: pathlib.Path, title: str, *extra: str) -> tuple[int, str, str]:
        return self._run(
            [
                "decide",
                "--title",
                title,
                "--problem",
                "Observed failure (measured).",
                "--decision",
                "Adopt the bounded fix.",
                "--rejected",
                "Status quo (disqualified: fails the bound).",
                *extra,
                "--root",
                str(root),
                "--json",
            ]
        )

    def _approve_product_spec(self, root: pathlib.Path) -> None:
        sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
        sp0.write_text(
            authored(sp0.read_text(encoding="utf-8")).replace("status: draft", "status: approved", 1),
            encoding="utf-8",
        )
        self._ok(["render", "--root", str(root)])
        self._ok(["ack", "--all", "--root", str(root)])

    def _findings(self, root: pathlib.Path) -> tuple[int, list[dict[str, object]]]:
        code, out, _ = self._run(["verify", "--root", str(root), "--json"])
        return code, list(json.loads(out)["findings"])

    def test_lean_init_records_dec0001_as_a_tier1_stack_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            payload = json.loads(self._ok(["init", "--root", str(root), "--json"]))
            self.assertEqual(payload["track"], "lean")
            self.assertNotIn("docs/decisions/DEC-0001-foundational-blueprint.md", payload["created"])
            self.assertFalse((root / "docs" / "decisions").exists())
            dec_md_path = root / "docs" / "DECISIONS.md"
            dec_md = dec_md_path.read_text(encoding="utf-8")
            self.assertIn("Status: proposed | Tier: 1", dec_md)
            self.assertNotIn("- Detail:", dec_md)
            self.assertIn("track: lean", (root / "docs" / "specs" / "00-product" / "spec.md").read_text(encoding="utf-8"))
            self.assertEqual(self._findings(root), (0, []))

            c_stub, _, err_stub = self._run(["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)])
            self.assertEqual(c_stub, 2)
            self.assertIn("still holds template text (docs/DECISIONS.md:", err_stub)
            self.assertNotIn("decisions/DEC-0001", err_stub)
            author_docs(root)
            self._ok(["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)])
            self.assertIn("Status: accepted | Tier: 1", dec_md_path.read_text(encoding="utf-8"))
            self.assertEqual(self._findings(root), (0, []))

    def test_hardened_init_writes_proposed_foundational_blueprint_dec0001_with_madr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            created = json.loads(self._ok(["init", "--root", str(root), "--track", "hardened", "--json"]))["created"]
            self.assertIn("docs/decisions/DEC-0001-foundational-blueprint.md", created)
            self.assertIn(
                "track: hardened", (root / "docs" / "specs" / "00-product" / "spec.md").read_text(encoding="utf-8")
            )
            dec_md_path = root / "docs" / "DECISIONS.md"
            dec_md = dec_md_path.read_text(encoding="utf-8")
            self.assertIn(
                "## DEC-0001: Foundational Blueprint: stack, language, build, and repo conventions", dec_md
            )
            self.assertIn("Status: proposed | Tier: 2", dec_md)
            self.assertIn("- Detail: [DEC-0001 MADR](decisions/DEC-0001-foundational-blueprint.md)", dec_md)
            self.assertIn("`specs` Explore fills in the stack", dec_md)
            madr = root / "docs" / "decisions" / "DEC-0001-foundational-blueprint.md"
            madr_text = madr.read_text(encoding="utf-8")
            self.assertIn("status: proposed", madr_text)
            self.assertIn("# DEC-0001: Foundational Blueprint", madr_text)

            # Fresh workspace is a clean fixpoint: the MADR exists (no SP011), status is valid.
            c_v, out_v, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_v, 0, msg=out_v)

            # The scaffolded stub cannot be accepted: Explore has not written the stack yet.
            c_stub, _, err_stub = self._run(["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)])
            self.assertEqual(c_stub, 2)
            self.assertIn("still holds template text (docs/DECISIONS.md:", err_stub)
            self.assertIn("docs/decisions/DEC-0001-foundational-blueprint.md:", err_stub)
            self.assertIn("Status: proposed | Tier: 2", dec_md_path.read_text(encoding="utf-8"))

            # A proposed DEC may be revised freely in place with zero hash-ack ceremony.
            author_docs(root)
            self.assertIn("records the stack: Python 3.12", dec_md_path.read_text(encoding="utf-8"))
            self.assertEqual(self._findings(root), (0, []))

            # The user approves the blueprint; the MADR mirrors the verdict.
            self._ok(["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)])
            self.assertIn("Status: accepted | Tier: 2", dec_md_path.read_text(encoding="utf-8"))
            self.assertIn("status: accepted", madr.read_text(encoding="utf-8"))
            self.assertEqual(self._findings(root), (0, []))

            # Re-running init never adds a blueprint MADR beside an existing decision log.
            madr.unlink()
            payload = json.loads(self._ok(["init", "--root", str(root), "--track", "hardened", "--json"]))
            self.assertIn("docs/DECISIONS.md", payload["skipped"])
            self.assertFalse(madr.exists())

    def test_resolve_verdicts_refusals_and_fence_aware_status_rewrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            dec_md_path = root / "docs" / "DECISIONS.md"

            c2, out2, err2 = self._decide(root, "Cap request size at 1 MiB")
            self.assertEqual(c2, 0, msg=err2)
            self.assertEqual(json.loads(out2)["status"], "proposed")
            self.assertIn("## DEC-0002: Cap request size at 1 MiB\n\nDate: ", dec_md_path.read_text(encoding="utf-8"))

            res_blk = json.loads(
                self._ok(["resolve", "DEC-0002", "--status", "blocked", "--root", str(root), "--json"])
            )
            self.assertEqual(res_blk["status"], "proposed (blocked)")
            self.assertIn("Status: proposed (blocked) | Tier: 1", dec_md_path.read_text(encoding="utf-8"))

            # --dry-run reports but writes nothing.
            before = dec_md_path.read_text(encoding="utf-8")
            self._ok(["resolve", "DEC-0002", "--status", "rejected", "--dry-run", "--root", str(root)])
            self.assertEqual(dec_md_path.read_text(encoding="utf-8"), before)

            self._ok(["resolve", "DEC-0002", "--status", "rejected", "--root", str(root)])
            self.assertIn("Status: rejected | Tier: 1", dec_md_path.read_text(encoding="utf-8"))

            # Only proposed / proposed (blocked) entries accept a verdict.
            c_again, _, err_again = self._run(
                ["resolve", "DEC-0002", "--status", "accepted", "--root", str(root)]
            )
            self.assertEqual(c_again, 2)
            self.assertIn("only proposed decisions can be resolved", err_again)
            self.assertEqual(self._run(["resolve", "DEC-0999", "--status", "accepted", "--root", str(root)])[0], 2)
            self.assertEqual(self._run(["resolve", "bogus", "--status", "accepted", "--root", str(root)])[0], 2)

            # A rejected proposal never applies its Supersedes.
            c3, _, err3 = self._decide(root, "Replace blueprint stack", "--supersedes", "DEC-0001")
            self.assertEqual(c3, 0, msg=err3)
            self._ok(["resolve", "DEC-0003", "--status", "rejected", "--root", str(root)])
            self.assertNotIn("superseded by", dec_md_path.read_text(encoding="utf-8"))

            # --supersedes must cite an existing DEC.
            c_bad, _, err_bad = self._decide(root, "Bad supersession", "--supersedes", "DEC-0999")
            self.assertEqual(c_bad, 2)
            self.assertIn("DEC-0999", err_bad)

            # decide --status accepted (approved in chat) supersedes immediately and re-acks DEC-0001.
            c4, out4, err4 = self._decide(
                root, "Adopt Rust stack", "--supersedes", "DEC-0001", "--status", "accepted"
            )
            self.assertEqual(c4, 0, msg=err4)
            self.assertEqual(json.loads(out4)["superseded"], ["DEC-0001"])
            self.assertNotIn("resolve DEC-0004", err4)
            dec_md = dec_md_path.read_text(encoding="utf-8")
            self.assertIn("Status: superseded by DEC-0004 | Tier: 1", dec_md)
            self.assertIn("Status: accepted | Tier: 1", dec_md)

            # Fenced examples are never parsed as DEC entries or Status fields, nor rewritten.
            fenced_entry = (
                "\n## DEC-0005: Document the status syntax\n\n"
                "Date: 2026-01-01 | Status: proposed | Tier: 1 | Trigger: architecture | "
                "Impacts: [] | Supersedes: none\n\n"
                "- Problem: Contributors forget the status syntax.\n"
                "- Decision: Show one example entry.\n\n"
                "```markdown\n"
                "## DEC-0099: Example only\n"
                "- Status: accepted\n"
                "```\n"
            )
            dec_md_path.write_text(dec_md + fenced_entry, encoding="utf-8")
            self._ok(["ack", "DEC-0005", "--root", str(root)])
            self._ok(["resolve", "DEC-0005", "--status", "accepted", "--root", str(root)])
            final_md = dec_md_path.read_text(encoding="utf-8")
            self.assertIn("```markdown\n## DEC-0099: Example only\n- Status: accepted\n```\n", final_md)
            self.assertIn("Date: 2026-01-01 | Status: accepted | Tier: 1", final_md)
            status_payload = json.loads(self._ok(["status", "--root", str(root), "--json"]))
            self.assertEqual(status_payload["decisions_count"], 5)

            # Every rewrite was re-acknowledged: zero findings, even under --strict.
            c_v, out_v, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_v, 0, msg=out_v)

            # verify: unknown Status is an SP011 CHECK; an unknown successor is an SP002 BLOCKING.
            dec_md_path.write_text(
                final_md.replace("Status: rejected | Tier: 1 | Trigger: requirement-change | Impacts: [] | Supersedes: [DEC-0001]",
                                 "Status: on hold | Tier: 1 | Trigger: requirement-change | Impacts: [] | Supersedes: [DEC-0001]")
                .replace("Status: rejected | Tier: 1 | Trigger: requirement-change | Impacts: [] | Supersedes: none",
                         "Status: superseded by DEC-0777 | Tier: 1 | Trigger: requirement-change | Impacts: [] | Supersedes: none"),
                encoding="utf-8",
            )
            self._ok(["ack", "--all", "--root", str(root)])
            c_bad_st, findings = self._findings(root)
            self.assertEqual(c_bad_st, 1)
            msgs = {(f["code"], str(f["message"])) for f in findings}
            self.assertTrue(any(c == "SP011" and "unknown Status 'on hold'" in m for c, m in msgs), msgs)
            self.assertTrue(any(c == "SP002" and "DEC-0777" in m for c, m in msgs), msgs)

    def test_decide_refuses_a_tier2_decision_accepted_in_one_step(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            log_before = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            code, _, err = self._decide(root, "Switch the broker", "--tier", "2", "--status", "accepted")
            self.assertEqual(code, 2)
            self.assertIn("--tier 2 cannot be recorded as accepted in one step", err)
            self.assertIn("resolve DEC-NNNN --status accepted", err)
            self.assertEqual((root / "docs" / "DECISIONS.md").read_text(encoding="utf-8"), log_before)
            self.assertFalse((root / "docs" / "decisions").exists())

    def test_transition_table_blocks_suspect_to_done_bypass_and_illegal_moves(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._approve_product_spec(root)
            for nid in ("T-001", "T-002"):
                self._ok(
                    ["dag-add", "--id", nid, "--kind", "code", "--title", f"Slice {nid}",
                     "--gov", "REQ-prod-0001", "--root", str(root)]
                )

            c_skip, _, err_skip = self._run(["transition", "T-001", "done", "--root", str(root)])
            self.assertEqual(c_skip, 2)
            self.assertIn("pending -> done", err_skip)
            self.assertIn("transition T-001 in_progress", err_skip)
            self.assertEqual(self._run(["transition", "T-001", "done", "--dry-run", "--root", str(root)])[0], 2)

            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--root", str(root)])
            for again in ("done", "in_progress", "pending"):
                c_done, _, err_done = self._run(["transition", "T-001", again, "--root", str(root)])
                self.assertEqual(c_done, 2, msg=again)
                self.assertIn(f"done -> {again}", err_done)

            # An accepted decision cascades done -> suspect; transition cannot jump suspect -> done.
            c_dec, out_dec, err_dec = self._decide(
                root, "Tighten gate latency", "--impacts", "REQ-prod-0001", "--status", "accepted"
            )
            self.assertEqual(c_dec, 0, msg=err_dec)
            self.assertIn("T-001", json.loads(out_dec)["suspect_dag_nodes"])
            c_bypass, _, err_bypass = self._run(["transition", "T-001", "done", "--root", str(root)])
            self.assertEqual(c_bypass, 2)
            self.assertIn("suspect -> done", err_bypass)
            # ack cannot jump suspect -> done either.
            c_ack, _, err_ack = self._run(["ack", "T-001", "--dag-status", "done", "--root", str(root)])
            self.assertEqual(c_ack, 2)
            self.assertIn("done", err_ack)
            _, findings = self._findings(root)
            self.assertTrue(any("T-001" in str(f["message"]) and f["code"] == "SP004" for f in findings))
            nodes = {
                json.loads(ln)["id"]: json.loads(ln)["status"]
                for ln in (root / "docs" / "dag.jsonl").read_text(encoding="utf-8").splitlines()
            }
            self.assertEqual(nodes["T-001"], "suspect")
            # transition cannot resume suspect work either; ack re-queues it once the spec is re-approved.
            c_resume, _, err_resume = self._run(["transition", "T-001", "in_progress", "--root", str(root)])
            self.assertEqual(c_resume, 2)
            self.assertIn("ack", err_resume)
            self._ok(["ack", "T-001", "--root", str(root)])
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--root", str(root)])

            # skipped only returns to pending.
            self._ok(["transition", "T-002", "skipped", "--root", str(root)])
            self.assertEqual(self._run(["transition", "T-002", "in_progress", "--root", str(root)])[0], 2)
            self._ok(["transition", "T-002", "pending", "--root", str(root)])

    def test_dag_add_existing_id_requires_update_and_notes_are_append_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._approve_product_spec(root)
            created = json.loads(
                self._ok(
                    ["dag-add", "--id", "T-001", "--kind", "code", "--title", "Drop legacy column",
                     "--gov", "SPEC-0000", "--targets", "src/db.py",
                     "--note", "One-way: drops column orders.legacy_ref", "--note", "Backup first",
                     "--root", str(root), "--json"]
                )
            )["node"]
            self.assertEqual(len(created["notes"]), 2)
            self.assertTrue(created["notes"][0].endswith(": One-way: drops column orders.legacy_ref"))
            self.assertTrue(created["notes"][1].endswith(": Backup first"))
            self._ok(["transition", "T-001", "in_progress", "--note", "started", "--root", str(root)])

            dag_path = root / "docs" / "dag.jsonl"
            before = dag_path.read_text(encoding="utf-8")
            c_dup, _, err_dup = self._run(
                ["dag-add", "--id", "T-001", "--kind", "code", "--title", "Reset", "--root", str(root)]
            )
            self.assertEqual(c_dup, 2)
            self.assertIn("already exists", err_dup)
            self.assertIn("--update", err_dup)
            self.assertEqual(dag_path.read_text(encoding="utf-8"), before)

            upd = json.loads(
                self._ok(
                    ["dag-add", "--id", "T-001", "--update", "--title", "Drop legacy column safely",
                     "--note", "Reviewed by DBA", "--root", str(root), "--json"]
                )
            )
            self.assertTrue(upd["updated"])
            self.assertEqual(upd["changed_fields"], ["title"])
            node = upd["node"]
            self.assertEqual(node["status"], "in_progress")
            self.assertEqual(node["kind"], "code")
            self.assertEqual(node["targets"], ["src/db.py"])
            self.assertEqual(node["governing"], ["SPEC-0000"])
            self.assertEqual(node["notes"][:3], json.loads(before.splitlines()[0])["notes"])
            self.assertEqual(len(node["notes"]), 5)
            self.assertIn("changed title", node["notes"][3])
            self.assertTrue(node["notes"][4].endswith(": Reviewed by DBA"))

            self.assertEqual(
                self._run(["dag-add", "--id", "T-404", "--update", "--title", "x", "--root", str(root)])[0], 2
            )
            self.assertEqual(self._run(["dag-add", "--title", "No kind", "--root", str(root)])[0], 2)

            # --update never clears suspect status on a node without re-verification.
            self._ok(["transition", "T-001", "done", "--root", str(root)])
            self._decide(root, "Tighten spine contract", "--impacts", "SPEC-0000", "--status", "accepted")
            self._ok(["dag-add", "--id", "T-001", "--update", "--note", "post-merge note", "--root", str(root)])
            c_v, findings = self._findings(root)
            self.assertEqual(c_v, 1)
            self.assertTrue(
                any(f["code"] == "SP004" and "T-001" in str(f["message"]) for f in findings), findings
            )

    def test_full_capability_slug_ids_and_prefix_collision_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "notification-email", "--title", "Email notices", "--root", str(root)])
            self._ok(["spec-new", "notification-sms", "--title", "SMS notices", "--root", str(root)])
            email = (root / "docs" / "specs" / "notification-email" / "spec.md").read_text(encoding="utf-8")
            for prefix in ("REQ", "INV", "ASM"):
                self.assertIn(f"{prefix}-notification-email-0001", email)
            _, findings = self._findings(root)
            self.assertEqual([f for f in findings if f["code"] == "SP001"], [])

            # `prod` would mint REQ-prod-0001, which SPEC-0000 already owns.
            c_col, _, err_col = self._run(["spec-new", "prod", "--title", "Production", "--root", str(root)])
            self.assertEqual(c_col, 2)
            self.assertIn("REQ-prod-0001", err_col)
            self.assertFalse((root / "docs" / "specs" / "prod").exists())

    def test_spec_new_force_keeps_ids_and_with_design_needs_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            first = json.loads(
                self._ok(["spec-new", "auth", "--title", "Auth", "--with-design", "--root", str(root), "--json"])
            )
            self.assertEqual((first["spec_id"], first["design_id"]), ("SPEC-0001", "DESIGN-0001"))
            self._ok(["spec-new", "billing", "--title", "Billing", "--root", str(root)])

            design = root / "docs" / "specs" / "auth" / "design.md"
            design_before = design.read_text(encoding="utf-8")
            c_f, out_f, err_f = self._run(
                ["spec-new", "auth", "--title", "Auth v2", "--force", "--root", str(root), "--json"]
            )
            self.assertEqual(c_f, 0, msg=err_f)
            self.assertEqual(json.loads(out_f)["spec_id"], "SPEC-0001")
            self.assertIn("impact SPEC-0001", err_f)
            spec_text = (root / "docs" / "specs" / "auth" / "spec.md").read_text(encoding="utf-8")
            self.assertIn("id: SPEC-0001", spec_text)
            self.assertIn("# SPEC-0001: Auth v2", spec_text)
            self.assertEqual(design.read_text(encoding="utf-8"), design_before)
            self.assertEqual([f for f in self._findings(root)[1] if f["code"] == "SP004"], [])

            # --with-design refuses to clobber an existing design.md without --force.
            ledger = root / "docs" / "specs" / "ledger"
            ledger.mkdir()
            (ledger / "design.md").write_text(
                "---\nid: DESIGN-0007\ngoverning: SPEC-0001\ncapability: ledger\nstatus: draft\n---\n\n# Kept\n",
                encoding="utf-8",
            )
            c_d, _, err_d = self._run(
                ["spec-new", "ledger", "--title", "Ledger", "--with-design", "--root", str(root)]
            )
            self.assertEqual(c_d, 2)
            self.assertIn("design.md", err_d)
            self.assertIn("# Kept", (ledger / "design.md").read_text(encoding="utf-8"))
            self.assertFalse((ledger / "spec.md").exists())
            forced = json.loads(
                self._ok(
                    ["spec-new", "ledger", "--title", "Ledger", "--with-design", "--force",
                     "--root", str(root), "--json"]
                )
            )
            self.assertEqual((forced["spec_id"], forced["design_id"]), ("SPEC-0003", "DESIGN-0007"))

    def test_rewritten_files_keep_mode_and_new_files_follow_umask(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            old_umask = os.umask(0o027)
            try:
                self._ok(["init", "--root", str(root)])
                for rel in ("GLOSSARY.md", "DECISIONS.md", "specs/index.md", "BACKLOG.md"):
                    mode = stat.S_IMODE((root / "docs" / rel).stat().st_mode)
                    self.assertEqual(mode, 0o640, msg=f"{rel}: {oct(mode)}")

                sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
                sp0.chmod(0o644)
                dec_md = root / "docs" / "DECISIONS.md"
                dec_md.chmod(0o664)
                author_docs(root)  # in-place writes: modes stay as set above
                self._ok(["ack", "SPEC-0000", "--promote-status", "grilled", "--root", str(root)])
                self.assertIn("status: grilled", sp0.read_text(encoding="utf-8"))
                self.assertEqual(stat.S_IMODE(sp0.stat().st_mode), 0o644)
                c_dec, _, err_dec = self._decide(root, "Pin toolchain")
                self.assertEqual(c_dec, 0, msg=err_dec)
                self.assertEqual(stat.S_IMODE(dec_md.stat().st_mode), 0o664)
            finally:
                os.umask(old_umask)

    def test_one_enforcement_rule_for_heading_and_bullet_items(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "ledger", "--title", "Ledger balances", "--track", "hardened", "--root", str(root)])
            sp = root / "docs" / "specs" / "ledger" / "spec.md"
            loose_inv = (
                "- **Loose wording (INV-ledger-0002):** The ledger must enforce balance and the latest "
                "totals stay consistent.\n\n"
            )
            sp.write_text(
                sp.read_text(encoding="utf-8")
                .replace("status: draft", "status: approved", 1)
                .replace(_OPEN_BULLET, "")
                .replace("## Lifecycle and failure coverage", loose_inv + "## Lifecycle and failure coverage")
                + "\n### REQ-ledger-0002: Prose contract\n\n"
                "When a transfer posts, the ledger must reject overdrafts. Enforced by the posting guard, "
                "and verified by overdraft seam tests.\n",
                encoding="utf-8",
            )
            _, findings = self._findings(root)
            sp006 = {str(f["message"]).split(" ", 1)[0] for f in findings if f["code"] == "SP006"}
            # Substrings like "enforce" or "test" (in "latest") no longer satisfy the clause.
            self.assertEqual(sp006, {"INV-ledger-0002"})


class SpecctlDeliveryAndPrecisionTests(CliTestCase):
    """Slice 7 tests: normative hashing, item-scoped impact, realign clearance, SP005/008/013, fast gates, spikes, brief."""

    def _approve_spec(self, path: pathlib.Path) -> None:
        text = (
            authored(path.read_text(encoding="utf-8"))
            .replace("status: draft", "status: approved", 1)
            .replace(
                "Track unresolved blocking forks here during drafting and remove this section once `specs` Grill Mode clears them:\n\n",
                "",
            )
            .replace(_OPEN_BULLET, "")
            .replace("## Open questions\n\n", "")
        )
        path.write_text(text, encoding="utf-8")

    def test_normative_hashing_item_scoped_impact_and_composes_with_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
            self._ok(["spec-new", "billing", "--title", "Billing invoices", "--root", str(root)])
            self._ok(
                [
                    "spec-new",
                    "audit",
                    "--title",
                    "Audit log",
                    "--depends-on",
                    "REQ-auth-0002",
                    "--root",
                    str(root),
                ]
            )

            auth_sp = root / "docs" / "specs" / "auth" / "spec.md"
            auth_txt = auth_sp.read_text(encoding="utf-8").replace(
                "## Invariants and assumptions",
                "### REQ-auth-0002: Password lockout\n\n"
                "When five login attempts fail, the `auth` module must lock the account for 15 minutes.\n\n"
                "- **Enforcement:** Login guard in `auth`.\n"
                "- **Verification:** Seam test citing `REQ-auth-0002`.\n\n"
                "## Invariants and assumptions",
            )
            auth_sp.write_text(auth_txt, encoding="utf-8")

            # Link billing via composes-with (peer only, never an invalidation cascade edge).
            bill_sp = root / "docs" / "specs" / "billing" / "spec.md"
            bill_sp.write_text(
                bill_sp.read_text(encoding="utf-8").replace("composes-with: []", "composes-with: [SPEC-0001]"),
                encoding="utf-8",
            )
            for p in (
                root / "docs" / "specs" / "00-product" / "spec.md",
                auth_sp,
                bill_sp,
                root / "docs" / "specs" / "audit" / "spec.md",
            ):
                self._approve_spec(p)

            self._ok(
                [
                    "dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                    "--gov", "REQ-auth-0001", "--targets", "src/auth/token.py", "--root", str(root),
                ]
            )
            self._ok(
                [
                    "dag-add", "--id", "T-002", "--kind", "code", "--title", "Lockout seam",
                    "--gov", "REQ-auth-0002", "--targets", "src/auth/lockout.py", "--root", str(root),
                ]
            )
            self._ok(["render", "--root", str(root)])
            self._ok(["ack", "--all", "--root", str(root)])

            # Non-normative prose edit in Problem and goals must NOT trigger SP004 drift!
            auth_sp.write_text(
                auth_sp.read_text(encoding="utf-8").replace(
                    "Malformed requests corrupted shared state",
                    "Clarify background context: without a cap, a burst would exhaust RAM. Malformed "
                    "requests corrupted shared state",
                ),
                encoding="utf-8",
            )
            c_clean, out_clean, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_clean, 0, msg=out_clean)

            # Decide impacting ONLY REQ-auth-0001: T-001 becomes suspect, while sibling T-002,
            # composes-with billing (SPEC-0002), and REQ-auth-0002-dependent audit (SPEC-0003) stay clean!
            dec_out = json.loads(
                self._ok(
                    [
                        "decide",
                        "--title",
                        "Shorten token TTL",
                        "--trigger",
                        "requirement-change",
                        "--problem",
                        "Long TTL increases replay window.",
                        "--decision",
                        "Cap token TTL at 5 minutes.",
                        "--rejected",
                        "30m TTL (disqualified: replay window).",
                        "--impacts",
                        "REQ-auth-0001",
                        "--status",
                        "accepted",
                        "--root",
                        str(root),
                        "--json",
                    ]
                )
            )
            self.assertEqual(dec_out["suspect_specs"], ["SPEC-0001"])
            self.assertEqual(dec_out["suspect_dag_nodes"], ["T-001"])

    def test_ack_requeues_suspect_node_which_reruns_gates_without_verify_specs_deadlock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
            self._ok(["spec-new", "billing", "--title", "Billing invoices", "--root", str(root)])
            accept_blueprint(root)
            for cap in ("00-product", "auth", "billing"):
                self._approve_spec(root / "docs" / "specs" / cap / "spec.md")

            gates_path = root / "docs" / "gates.json"
            cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            cfg["verify_specs"] = True
            cfg["commands"]["lint"] = ["python3 -c 'import sys; sys.exit(0)'"]
            gates_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

            self._ok(
                [
                    "dag-add", "--id", "T-001", "--kind", "code", "--title", "Auth slice",
                    "--gov", "REQ-auth-0001", "--targets", "src/auth.py", "--root", str(root),
                ]
            )
            self._ok(
                [
                    "dag-add", "--id", "T-002", "--kind", "code", "--title", "Billing slice",
                    "--gov", "REQ-billing-0001", "--targets", "src/billing.py", "--root", str(root),
                ]
            )
            self._ok(["render", "--root", str(root)])
            self._ok(["ack", "--all", "--root", str(root)])

            # Complete T-001, then pivot REQ-auth-0001 so T-001 becomes suspect.
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--run-gates", "--root", str(root)])
            self._ok(
                [
                    "decide", "--title", "Rotate keys hourly", "--problem", "24h is too long.",
                    "--decision", "Rotate every 60m.", "--rejected", "24h (disqualified).",
                    "--impacts", "REQ-auth-0001", "--status", "accepted", "--root", str(root),
                ]
            )
            # Re-align SPEC-0001 and ack ONLY SPEC-0001, leaving T-001 suspect.
            self._ok(["ack", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])

            # Unrelated T-002 must still pass transition done --run-gates despite T-001 being suspect!
            self._ok(["transition", "T-002", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-002", "done", "--run-gates", "--root", str(root)])

            # `ack T-001` re-queues the suspect node; `next` offers it again.
            ack_out = json.loads(self._ok(["ack", "T-001", "--root", str(root), "--json"]))
            self.assertEqual(ack_out["cleared_dag_nodes"], ["T-001"])
            ready = json.loads(self._ok(["next", "--root", str(root), "--json"]))["nodes"]
            self.assertEqual([n["id"] for n in ready], ["T-001"])

            # It re-runs its own gates, and verify_specs does not deadlock on it.
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            tr_out = json.loads(
                self._ok(["transition", "T-001", "done", "--run-gates", "--root", str(root), "--json"])
            )
            self.assertEqual(tr_out["gates_run"], ["verify_specs", "lint"])

            c_ver, out_ver, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_ver, 0, msg=out_ver)

            # The realign kind is gone; a node written by specctl <= 1.4 loads as code work.
            self.assertEqual(
                self._run(["dag-add", "--kind", "realign", "--title", "x", "--root", str(root)])[0], 2
            )
            dag_path = root / "docs" / "dag.jsonl"
            legacy = {"id": "A-001", "kind": "realign", "title": "Legacy re-align", "status": "pending",
                      "governing": ["REQ-auth-0001"], "realigns": ["T-001"]}
            dag_path.write_text(dag_path.read_text(encoding="utf-8") + json.dumps(legacy) + "\n", encoding="utf-8")
            ready = json.loads(self._ok(["next", "--root", str(root), "--json"]))["nodes"]
            self.assertEqual([(n["id"], n["kind"]) for n in ready], [("A-001", "code")])
            self.assertNotIn("realigns", ready[0])

    def test_declarative_sp008_clause_scoped_sp005_and_sp013_revisit_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "gtm", "--title", "Commercial license and privacy", "--with-design", "--root", str(root)])

            gtm_sp = root / "docs" / "specs" / "gtm" / "spec.md"
            gtm_txt = (
                "---\n"
                "id: SPEC-0001\n"
                "capability: gtm\n"
                "status: implemented\n"
                "tier: standard\n"
                "track: lean\n"
                "consumes: []\n"
                "produces: []\n"
                "depends-on: []\n"
                "composes-with: []\n"
                "governed-by: [DEC-0001]\n"
                "---\n\n"
                "# SPEC-0001: Commercial license and privacy\n\n"
                "## Problem and goals\n\n"
                "Without a license check, a copyleft package would poison commercial distribution.\n\n"
                "## Requirements\n\n"
                "### REQ-gtm-0001: Deny copyleft dependencies\n\n"
                "When CI builds a release, the license scanner must reject AGPL dependencies.\n\n"
                "- **Enforcement:** gate:spdx-license in CI.\n"
                "- **Verification:** ci-gate exits non-zero on denied SPDX.\n\n"
                "## Invariants and assumptions\n\n"
                "- **Fixed-point currency (INV-gtm-0001):** Currency amounts never use float. "
                "Enforced by type-system (`Cents` newtype), and verified by unit tests.\n"
            )
            gtm_sp.write_text(gtm_txt, encoding="utf-8")
            # Put normal rationale modal in approved design.md (must NOT trigger SP005).
            gtm_des = root / "docs" / "specs" / "gtm" / "design.md"
            gtm_des.write_text(
                authored(gtm_des.read_text(encoding="utf-8"))
                .replace("status: draft", "status: approved", 1)
                + "\nRationale: skipping this check could leak unvetted licenses.\n",
                encoding="utf-8",
            )
            # Only test coverage for INV-gtm-0001 (no dummy source Governing comment needed for type-system!).
            tests_dir = root / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_gtm.py").write_text(
                "def test_inv_gtm_0001_cents() -> None:\n    assert True\n", encoding="utf-8"
            )
            self._approve_spec(root / "docs" / "specs" / "00-product" / "spec.md")
            self._ok(["render", "--root", str(root)])
            self._ok(["ack", "--all", "--root", str(root)])

            c_ok, out_ok, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_ok, 0, msg=out_ok)

            # Log accepted security waiver with EXPIRED revisit_by -> SP013 BLOCKING!
            self._ok(
                [
                    "decide", "--title", "Temporary admin bypass", "--trigger", "scope-cut",
                    "--problem", "Legacy proxy lacks mTLS.", "--decision", "Allow loopback-only token.",
                    "--rejected", "Block launch (disqualified).", "--revisit-by", "2020-01-01",
                    "--status", "accepted", "--root", str(root),
                ]
            )
            c_exp, out_exp, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_exp, 1)
            exp_codes = {f["code"] for f in json.loads(out_exp)["findings"]}
            self.assertIn("SP013", exp_codes)

            # Superseding the expired DEC with a future-dated DEC clears SP013!
            self._ok(
                [
                    "decide", "--title", "Renew proxy mitigation", "--trigger", "scope-cut",
                    "--problem", "Proxy rollout delayed.", "--decision", "Keep loopback-only token.",
                    "--rejected", "Disable auth (disqualified).", "--supersedes", "DEC-0002",
                    "--revisit-by", "2099-12-31", "--status", "accepted", "--root", str(root),
                ]
            )
            c_renewed, out_renewed, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_renewed, 0, msg=out_renewed)

    def test_spikes_milestones_two_speed_gates_clarification_and_brief(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "search", "--title", "Full-text search", "--root", str(root)])

            # 1. Spike node K-001 is ready even while SPEC-0001 is still draft, and spikes/ is skipped by scans.
            spikes_dir = root / "spikes"
            spikes_dir.mkdir()
            (spikes_dir / "probe.py").write_text("# Governing: REQ-nonexistent-9999\n", encoding="utf-8")
            self._ok(
                [
                    "dag-add", "--kind", "spike", "--title", "Benchmark SQLite FTS5 latency",
                    "--gov", "ASM-search-0001", "--milestone", "m0", "--priority", "0",
                    "--targets", "spikes/probe.py",
                    "--verify-cmd", "python3 -c 'import sys; sys.exit(0)'",
                    "--root", str(root),
                ]
            )
            next_draft = json.loads(self._ok(["next", "--root", str(root), "--json"]))
            spike_id = next_draft["nodes"][0]["id"]
            self.assertEqual([n["id"] for n in next_draft["nodes"]], [spike_id])
            self.assertEqual(spike_id, "K-001-benchmark-sqlite-fts5")

            # Configure fast slice profile where heavy `coverage` would fail if mistakenly run on code slices.
            gates_path = root / "docs" / "gates.json"
            cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            cfg["slice_gate_profile"] = "fast"
            cfg["commands"]["fast"] = ["python3 -c 'import sys; sys.exit(0)'"]
            cfg["commands"]["coverage"] = ["python3 -c 'import sys; sys.exit(1)'"]
            gates_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

            self._ok(["transition", spike_id, "in_progress", "--root", str(root)])
            self._ok(["transition", spike_id, "done", "--run-gates", "--root", str(root)])

            # 2. Approve SPEC-0001, schedule m1/P2 ahead in file order and m0/P0 second -> `next` prioritizes m0/P0!
            self._approve_spec(root / "docs" / "specs" / "00-product" / "spec.md")
            self._approve_spec(root / "docs" / "specs" / "search" / "spec.md")
            self._ok(["ack", "--all", "--root", str(root)])

            self._ok(
                [
                    "dag-add", "--id", "T-001", "--kind", "code", "--title", "Secondary m1 polish",
                    "--gov", "REQ-search-0001", "--milestone", "m1", "--priority", "2",
                    "--targets", "src/polish.py", "--root", str(root),
                ]
            )
            self._ok(
                [
                    "dag-add", "--id", "T-002", "--kind", "code", "--title", "M0 walking skeleton",
                    "--gov", "REQ-search-0001", "--milestone", "m0", "--priority", "0",
                    "--targets", "src/skeleton.py", "--root", str(root),
                ]
            )
            self._ok(
                [
                    "dag-add", "--id", "R-001", "--kind", "review", "--title", "Closeout search",
                    "--gov", "SPEC-0001", "--blocked-by", "T-002", "--root", str(root),
                ]
            )
            ordered = [n["id"] for n in json.loads(self._ok(["next", "--root", str(root), "--json"]))["nodes"]]
            self.assertEqual(ordered, ["T-002", "T-001"])
            m0_only = [
                n["id"]
                for n in json.loads(self._ok(["next", "--milestone", "m0", "--root", str(root), "--json"]))["nodes"]
            ]
            self.assertEqual(m0_only, ["T-002"])

            # 3. Two-speed gates: T-002 (code) uses `fast` profile (passes!), R-001 (review) uses `full` (hits failing coverage!).
            self._ok(["transition", "T-002", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-002", "done", "--run-gates", "--root", str(root)])
            self._ok(["transition", "R-001", "in_progress", "--root", str(root)])
            c_rev_fail, _, err_rev = self._run(
                ["transition", "R-001", "done", "--run-gates", "--root", str(root)]
            )
            self.assertEqual(c_rev_fail, 1)
            self.assertIn("coverage", err_rev.lower())

            # 4. Clarification fast path + `brief` filters out superseded/rejected DECs.
            # --no-cascade belongs to acceptance; a proposed DEC cascades nothing anyway.
            c_nc, _, err_nc = self._run(
                [
                    "decide", "--title", "Rejected trial", "--trigger", "architecture",
                    "--problem", "Test.", "--decision", "Use X.", "--rejected", "Use Y.",
                    "--impacts", "SPEC-0001", "--no-cascade", "--root", str(root),
                ]
            )
            self.assertEqual(c_nc, 2)
            self.assertIn("--no-cascade needs --status accepted", err_nc)
            self._ok(
                [
                    "decide", "--title", "Rejected trial", "--trigger", "architecture",
                    "--problem", "Test.", "--decision", "Use X.", "--rejected", "Use Y.",
                    "--impacts", "SPEC-0001", "--root", str(root),
                ]
            )
            self._ok(["resolve", "DEC-0002", "--status", "rejected", "--root", str(root)])
            self._ok(
                [
                    "decide", "--title", "Trim leading whitespace on query", "--trigger", "clarification",
                    "--problem", "Blank queries hit FTS syntax error.", "--decision", "Trim whitespace before query.",
                    "--rejected", "Error 500 (disqualified).", "--impacts", "REQ-search-0001",
                    "--status", "accepted", "--no-cascade", "--root", str(root),
                ]
            )
            brief_node = json.loads(self._ok(["brief", "T-001", "--root", str(root), "--json"]))
            active_dec_ids = [d["id"] for d in brief_node["active_decisions"]]
            self.assertIn("DEC-0003", active_dec_ids)
            self.assertNotIn("DEC-0002", active_dec_ids)
            item_ids = [it["id"] for it in brief_node["items"]]
            self.assertIn("REQ-search-0001", item_ids)
            self.assertIn("INV-search-0001", item_ids)

            brief_md = self._ok(["brief", "SPEC-0001", "--root", str(root)])
            self.assertIn("# Brief: SPEC-0001", brief_md)
            self.assertIn("DEC-0003", brief_md)
            self.assertNotIn("DEC-0002", brief_md)

    def test_git_native_impact_and_implemented_spec_evolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=tmp, check=True)
            subprocess.run(["git", "config", "user.name", "Dev"], cwd=tmp, check=True)

            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
            self._ok(
                [
                    "spec-new", "orders", "--title", "Order placement",
                    "--depends-on", "SPEC-0001", "--root", str(root),
                ]
            )
            auth_sp = root / "docs" / "specs" / "auth" / "spec.md"
            self._approve_spec(root / "docs" / "specs" / "00-product" / "spec.md")
            self._approve_spec(auth_sp)
            self._approve_spec(root / "docs" / "specs" / "orders" / "spec.md")
            auth_sp.write_text(
                auth_sp.read_text(encoding="utf-8").replace("status: approved", "status: implemented", 1),
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "auth.py").write_text(
                "# Governing: SPEC-0001, REQ-auth-0001, INV-auth-0001\nx = 1\n", encoding="utf-8"
            )
            (root / "tests").mkdir()
            (root / "tests" / "test_auth.py").write_text(
                "def test_req_auth_0001_and_inv_auth_0001() -> None:\n    assert True\n",
                encoding="utf-8",
            )
            self._ok(["render", "--root", str(root)])
            subprocess.run(["git", "add", "."], cwd=tmp, check=True)
            subprocess.run(["git", "commit", "-m", "chore: baseline"], cwd=tmp, check=True, capture_output=True)

            # Clean tree: Git-native `impact` with no args reports empty blast radius.
            imp_empty = json.loads(self._ok(["impact", "--root", str(root), "--json"]))
            self.assertEqual(imp_empty["changed_items"], [])
            self.assertEqual(imp_empty["impacted_specs"], [])

            # Edit implemented SPEC-0001 directly: zero hash-drift lockout, and Git-native `impact` detects it!
            auth_sp.write_text(
                auth_sp.read_text(encoding="utf-8").replace(
                    "malformed inputs within 50 ms", "malformed inputs within 20 ms"
                ),
                encoding="utf-8",
            )
            c_ver, out_ver, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_ver, 0, msg=out_ver)

            imp_wt = json.loads(self._ok(["impact", "--root", str(root), "--json"]))
            self.assertEqual(imp_wt["changed_items"], ["SPEC-0001"])
            self.assertEqual(imp_wt["impacted_specs"], ["SPEC-0001", "SPEC-0002"])

            # Commit on a feature branch and test `--base main` branch-diff impact.
            subprocess.run(["git", "checkout", "-b", "feat/auth-bound"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=tmp, check=True)
            subprocess.run(["git", "commit", "-m", "docs: tighten auth bound"], cwd=tmp, check=True, capture_output=True)

            imp_branch = json.loads(self._ok(["impact", "--base", "main", "--root", str(root), "--json"]))
            self.assertEqual(imp_branch["changed_items"], ["SPEC-0001"])
            self.assertEqual(imp_branch["impacted_specs"], ["SPEC-0001", "SPEC-0002"])


_OPEN_SECTION = (
    "## Open questions\n\n"
    "Track unresolved blocking forks here during drafting and remove this section once "
    "`specs` Grill Mode clears them:\n\n" + _OPEN_BULLET
)


class SpecctlApprovalHonestyTests(CliTestCase):
    """No approving templates, accepted decisions first, real gates, accept-time cascade."""

    def _status(self, path: pathlib.Path) -> str:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("status: "):
                return line.removeprefix("status: ")
        return ""

    def test_placeholder_fragments_match_every_fresh_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--with-design", "--root", str(root)])
            # Only the hardened template carries the failure table.
            self._ok(["spec-new", "ledger", "--title", "Ledger", "--track", "hardened", "--root", str(root)])
            self._ok(
                ["decide", "--tier", "2", "--title", "Adopt a message broker", "--trigger", "architecture",
                 "--problem", "Polling misses events.", "--decision", "Use a broker.",
                 "--rejected", "Polling (disqualified: misses events).", "--root", str(root)]
            )
            docs = [md for md in sorted((root / "docs").rglob("*.md")) if md.name not in ("index.md", "BACKLOG.md")]
            fresh = "\n".join(md.read_text(encoding="utf-8") for md in docs)
            for fragment in specctl._TEMPLATE_PLACEHOLDERS:
                self.assertIn(fragment, fresh, msg="placeholder no template emits; drop it from the list")
            self.assertEqual(set(AUTHORED_TEXT), set(specctl._TEMPLATE_PLACEHOLDERS))

            author_docs(root)
            for md in docs:
                self.assertEqual(specctl._placeholder_lines(md.read_text(encoding="utf-8")), [], msg=str(md))

    def test_ack_refuses_template_text_open_markers_and_unaccepted_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
            sp0 = root / "docs" / "specs" / "00-product" / "spec.md"
            sp1 = root / "docs" / "specs" / "auth" / "spec.md"

            # Hand-flipping an unedited template to approved is a BLOCKING verify finding.
            template = sp0.read_text(encoding="utf-8")
            sp0.write_text(template.replace("status: draft", "status: approved", 1), encoding="utf-8")
            c_v, out_v, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_v, 1)
            self.assertTrue(
                any(f["code"] == "SP005" and "Unedited template text in approved SPEC-0000" in f["message"]
                    for f in json.loads(out_v)["findings"]),
                out_v,
            )
            sp0.write_text(template, encoding="utf-8")

            # Even `grilled` needs the template text replaced; nothing is written on refusal.
            before = sp1.read_text(encoding="utf-8")
            c_g, _, err_g = self._run(["ack", "SPEC-0001", "--promote-status", "grilled", "--root", str(root)])
            self.assertEqual(c_g, 2)
            self.assertIn("docs/specs/auth/spec.md:16: unedited template text", err_g)
            self.assertEqual(sp1.read_text(encoding="utf-8"), before)
            author_docs(root)
            self._ok(["ack", "SPEC-0001", "--promote-status", "grilled", "--root", str(root)])

            # `approved` also needs closed open questions and accepted governing decisions.
            sp1.write_text(
                sp1.read_text(encoding="utf-8").replace("governed-by: [DEC-0001]", "governed-by: [DEC-0001, DEC-0099]"),
                encoding="utf-8",
            )
            c_a, _, err_a = self._run(["ack", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self.assertEqual(c_a, 2)
            self.assertIn("cannot promote: 3 problem(s)", err_a)
            self.assertIn("unresolved TBD or [Open:] marker", err_a)
            self.assertIn("SPEC-0001 is governed by DEC-0001, which is 'proposed', not accepted", err_a)
            self.assertIn("SPEC-0001 is governed by unknown DEC-0099", err_a)
            self.assertEqual(self._status(sp1), "grilled")

            # Promotion is all or nothing: one blocked spec stops the whole batch.
            sp1.write_text(
                sp1.read_text(encoding="utf-8").replace(", DEC-0099]", "]"), encoding="utf-8"
            )
            self._ok(["resolve", "DEC-0001", "--status", "accepted", "--root", str(root)])
            c_b, _, err_b = self._run(
                ["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)]
            )
            self.assertEqual(c_b, 2)
            self.assertIn("cannot promote: 1 problem(s)", err_b)
            self.assertEqual((self._status(sp0), self._status(sp1)), ("draft", "grilled"))

            sp1.write_text(sp1.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
            self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self.assertEqual((self._status(sp0), self._status(sp1)), ("approved", "approved"))
            c_v2, out_v2, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_v2, 0, msg=out_v2)

    def test_ack_refuses_an_unedited_invariant_assumption_or_failure_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--track", "hardened", "--root", str(root)])
            sp1 = root / "docs" / "specs" / "auth" / "spec.md"
            written = authored(sp1.read_text(encoding="utf-8"))
            for fragment in (
                "Failed operations leave committed",
                "Caller payloads fit within configured memory limits",
                "| Process stops mid-operation | Uncommitted state rolls back cleanly. |",
                "| Payload violates schema or bounds | Entry gate returns typed validation error. |",
            ):
                sp1.write_text(written.replace(AUTHORED_TEXT[fragment], fragment), encoding="utf-8")
                c_g, _, err_g = self._run(["ack", "SPEC-0001", "--promote-status", "grilled", "--root", str(root)])
                self.assertEqual(c_g, 2, msg=fragment)
                self.assertIn("cannot promote: 1 problem(s)", err_g)
                self.assertIn("unedited template text", err_g)
            sp1.write_text(written, encoding="utf-8")
            self._ok(["ack", "SPEC-0001", "--promote-status", "grilled", "--root", str(root)])

    def test_suspect_cascade_runs_on_acceptance_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
            accept_blueprint(root)
            sp1 = root / "docs" / "specs" / "auth" / "spec.md"
            sp1.write_text(sp1.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
            self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001", "--root", str(root)])

            def propose(title: str) -> dict[str, object]:
                return dict(json.loads(self._ok(
                    ["decide", "--title", title, "--problem", "Tokens live 24h.", "--decision", "Cap at 1h.",
                     "--rejected", "24h (disqualified: replay window).", "--impacts", "REQ-auth-0001",
                     "--root", str(root), "--json"]
                )))

            # A proposal only previews its blast radius.
            dec2 = propose("Cap token lifetime")
            self.assertEqual((dec2["suspect_specs"], dec2["suspect_dag_nodes"]), ([], []))
            self.assertEqual(dec2["suspect_on_accept"], {"specs": ["SPEC-0001"], "dag_nodes": ["T-001"]})
            self.assertEqual(self._status(sp1), "approved")

            # Rejection leaves the specs alone, and --no-cascade belongs to acceptance only.
            c_nc, _, err_nc = self._run(
                ["resolve", "DEC-0002", "--status", "rejected", "--no-cascade", "--root", str(root)]
            )
            self.assertEqual(c_nc, 2)
            self.assertIn("--no-cascade needs --status accepted", err_nc)
            rej = json.loads(self._ok(["resolve", "DEC-0002", "--status", "rejected", "--root", str(root), "--json"]))
            self.assertEqual((rej["suspect_specs"], rej["suspect_dag_nodes"]), ([], []))
            self.assertEqual(self._status(sp1), "approved")

            # Acceptance with --no-cascade records the verdict and marks nothing.
            propose("Cap token lifetime again")
            quiet = json.loads(self._ok(
                ["resolve", "DEC-0003", "--status", "accepted", "--no-cascade", "--root", str(root), "--json"]
            ))
            self.assertEqual((quiet["suspect_specs"], quiet["suspect_dag_nodes"]), ([], []))
            self.assertEqual(self._status(sp1), "approved")

            # Plain acceptance cascades and names the one command that re-aligns.
            propose("Cap token lifetime at 30 minutes")
            c_acc, out_acc, err_acc = self._run(
                ["resolve", "DEC-0004", "--status", "accepted", "--root", str(root), "--json"]
            )
            self.assertEqual(c_acc, 0, msg=err_acc)
            acc = json.loads(out_acc)
            self.assertEqual((acc["suspect_specs"], acc["suspect_dag_nodes"]), (["SPEC-0001"], ["T-001"]))
            self.assertEqual(self._status(sp1), "suspect")
            self.assertIn("ack SPEC-0001 T-001 --promote-status approved", err_acc)

    @unittest.skipUnless(
        all(p.is_file() for p in specctl._GATE_ALIASES.values()), "the tech-docs linters are not installed"
    )
    def test_lint_aliases_run_the_sibling_linters_on_expanded_globs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            (root / "notes").mkdir()
            (root / "notes" / "a.md").write_text("# A\n\nShort and plain.\n", encoding="utf-8")
            (root / "notes" / "b.md").write_text("# B\n\nAlso plain.\n", encoding="utf-8")
            self.assertEqual(
                specctl._gate_argv(["@doc_lint", "--strict", "notes/*.md"], root),
                [str(specctl._GATE_ALIASES["@doc_lint"]), "--strict", "notes/a.md", "notes/b.md"],
            )
            self.assertEqual(
                specctl._gate_argv(["@proof_gate", "--strict", "notes"], root),
                [str(specctl._GATE_ALIASES["@proof_gate"]), "--strict", "notes"],
            )
            # @specctl and plain commands pass their arguments through untouched.
            self.assertEqual(specctl._gate_argv(["@specctl", "verify", "x*"], root)[1:], ["verify", "x*"])
            self.assertEqual(specctl._gate_argv(["pytest", "-k", "a*"], root), ["pytest", "-k", "a*"])

            gates = json.loads((root / "docs" / "gates.json").read_text(encoding="utf-8"))
            gates["commands"]["lint"] = ["@doc_lint notes/*.md", "@diagram_lint notes/*.md"]
            (root / "docs" / "gates.json").write_text(json.dumps(gates), encoding="utf-8")
            self._ok(["dag-add", "--id", "B-001", "--kind", "brake", "--title", "Gates", "--root", str(root)])
            self._ok(["transition", "B-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "B-001", "done", "--run-gates", "--root", str(root)])

            # A pattern that matches nothing stays literal, so the linter fails on it.
            gates["commands"]["lint"] = ["@doc_lint missing/*.md"]
            (root / "docs" / "gates.json").write_text(json.dumps(gates), encoding="utf-8")
            self._ok(["dag-add", "--id", "B-002", "--kind", "brake", "--title", "Gates", "--root", str(root)])
            self._ok(["transition", "B-002", "in_progress", "--root", str(root)])
            code, _, err = self._run(["transition", "B-002", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("gate 'lint' exited 2", err)

    def test_gated_done_needs_gate_commands_or_a_recorded_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            accept_blueprint(root)
            self._ok(["ack", "SPEC-0000", "--promote-status", "approved", "--root", str(root)])
            for nid in ("T-001", "T-002", "R-001"):
                kind = "review" if nid.startswith("R") else "code"
                self._ok(["dag-add", "--id", nid, "--kind", kind, "--title", f"Slice {nid}",
                          "--gov", "REQ-prod-0001", "--root", str(root)])
                self._ok(["transition", nid, "in_progress", "--root", str(root)])

            def node(nid: str) -> dict[str, object]:
                for ln in (root / "docs" / "dag.jsonl").read_text(encoding="utf-8").splitlines():
                    if ln.strip() and json.loads(ln)["id"] == nid:
                        return dict(json.loads(ln))
                raise AssertionError(nid)

            # Fresh gates.json has no commands: --run-gates refuses instead of passing vacuously.
            for nid in ("T-001", "R-001"):
                c_e, _, err_e = self._run(["transition", nid, "done", "--run-gates", "--root", str(root)])
                self.assertEqual(c_e, 1, msg=nid)
                self.assertIn("has no 'full' profile commands", err_e)
                self.assertIn("--allow-empty-gates", err_e)
                self.assertEqual(node(nid)["status"], "in_progress")

            # The explicit exemption passes and stays on the node's record.
            res = json.loads(self._ok(
                ["transition", "T-001", "done", "--run-gates", "--allow-empty-gates", "--root", str(root), "--json"]
            ))
            self.assertTrue(res["empty_gates_allowed"])
            self.assertEqual(node("T-001")["status"], "done")
            self.assertIn("(--allow-empty-gates)", json.dumps(node("T-001")["notes"]))

            # Skipping --run-gates still works, but says so.
            c_w, out_w, err_w = self._run(["transition", "T-002", "done", "--root", str(root)])
            self.assertEqual(c_w, 0, msg=err_w)
            self.assertIn("'T-002' marked done without running gates", err_w)
            self.assertEqual(out_w, "Transitioned T-002 -> done.\n")

            # Wired gates run and are named in the result.
            gates_path = root / "docs" / "gates.json"
            cfg = json.loads(gates_path.read_text(encoding="utf-8"))
            cfg["commands"]["test"] = ["python3 -c 'import sys; sys.exit(0)'"]
            gates_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
            c_r, out_r, err_r = self._run(["transition", "R-001", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(c_r, 0, msg=err_r)
            self.assertEqual(out_r, "Transitioned R-001 -> done (gates: test).\n")
            self.assertNotIn("empty_gates", json.dumps(node("R-001")))


class WorkspaceTestCase(CliTestCase):
    """Builds approved workspaces and git repos, and reads `status`, for end-to-end scenarios."""

    def _approved_workspace(self, root: pathlib.Path, *caps: tuple[str, str]) -> None:
        """init, add one spec per `(capability, tier)`, accept DEC-0001, and approve every spec."""
        self._ok(["init", "--root", str(root)])
        for cap, tier in caps:
            self._ok(["spec-new", cap, "--title", f"{cap.title()} capability", "--tier", tier, "--root", str(root)])
            sp = root / "docs" / "specs" / cap / "spec.md"
            sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
        accept_blueprint(root)
        spec_ids = ["SPEC-0000", *(f"SPEC-{i:04d}" for i in range(1, len(caps) + 1))]
        self._ok(["ack", *spec_ids, "--promote-status", "approved", "--root", str(root)])

    def _status(self, root: pathlib.Path) -> dict[str, object]:
        return cast(dict[str, object], json.loads(self._ok(["status", "--root", str(root), "--json"])))

    def _step(self, root: pathlib.Path) -> dict[str, str]:
        return cast(dict[str, str], self._status(root)["next"])

    def _git(self, root: pathlib.Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", "-c", "user.name=specctl-test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            cwd=root, check=True, capture_output=True, text=True,
        )
        return proc.stdout.strip()

    def _set_gates(self, root: pathlib.Path, **settings: object) -> None:
        """Merge `settings` into gates.json; a `commands` mapping merges per stage."""
        gates_path = root / "docs" / "gates.json"
        cfg = json.loads(gates_path.read_text(encoding="utf-8"))
        cfg["commands"].update(cast(dict[str, list[str]], settings.pop("commands", {})))
        cfg.update(settings)
        gates_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    def _ready_repo(self, root: pathlib.Path) -> None:
        """git init, specctl init, wire one gate command, and commit a baseline, so readiness passes."""
        self._git(root, "init", "-b", "main")
        self._ok(["init", "--root", str(root)])
        self._set_gates(root, commands={"test": ["true"]})
        self._git(root, "add", "-A")
        self._git(root, "commit", "-q", "-m", "baseline")


class SpecctlCeremonyTests(WorkspaceTestCase):
    """Derived `implemented`, test-only tracing on lean specs, deterministic plan check, `status` routing."""

    def _covered_auth_workspace(self, root: pathlib.Path) -> pathlib.Path:
        """Approve an auth spec, start one slice per item, and add a test citing both; return the spec path."""
        self._approved_workspace(root, ("auth", "standard"))
        for nid, gov in (("T-001", "REQ-auth-0001"), ("T-002", "INV-auth-0001")):
            self._ok(["dag-add", "--id", nid, "--kind", "code", "--title", f"Slice {nid}",
                      "--gov", gov, "--targets", f"src/{nid}.py", "--root", str(root)])
            self._ok(["transition", nid, "in_progress", "--root", str(root)])
        (root / "tests").mkdir()
        (root / "tests" / "test_auth.py").write_text(
            "def test_req_auth_0001_and_inv_auth_0001() -> None:\n    assert True\n", encoding="utf-8"
        )
        return root / "docs" / "specs" / "auth" / "spec.md"

    def _finish(self, root: pathlib.Path, *node_ids: str) -> None:
        for nid in node_ids:
            self._ok(["transition", nid, "done", "--root", str(root)])

    def _auth_coverage(self, root: pathlib.Path) -> tuple[str, int, int]:
        """Return SPEC-0001's effective track, covered REQ count, and REQ count from `status`."""
        specs = cast(list[dict[str, object]], self._status(root)["specs"])
        auth = next(s for s in specs if s["id"] == "SPEC-0001")
        return str(auth["track"]), cast(int, auth["covered_reqs"]), cast(int, auth["req_count"])

    def test_last_finished_node_promotes_its_covered_spec_to_implemented(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sp1 = self._covered_auth_workspace(root)

            # One slice still open: the spec stays approved.
            first = json.loads(self._ok(["transition", "T-001", "done", "--root", str(root), "--json"]))
            self.assertNotIn("implemented_specs", first)
            self.assertIn("status: approved", sp1.read_text(encoding="utf-8"))

            # The last slice finishes and tests cite every REQ/INV: no manual ack needed.
            c_last, out_last, err_last = self._run(["transition", "T-002", "done", "--root", str(root)])
            self.assertEqual(c_last, 0, msg=err_last)
            self.assertEqual(out_last, "Transitioned T-002 -> done; SPEC-0001 now implemented.\n")
            self.assertIn("status: implemented", sp1.read_text(encoding="utf-8"))
            self.assertIn("| `implemented` |", (root / "docs" / "specs" / "index.md").read_text(encoding="utf-8"))

    def test_skipping_the_last_open_node_also_promotes_its_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sp1 = self._covered_auth_workspace(root)
            self._finish(root, "T-001")
            self._ok(["transition", "T-002", "pending", "--root", str(root)])
            c_skip, out_skip, err_skip = self._run(["transition", "T-002", "skipped", "--root", str(root)])
            self.assertEqual(c_skip, 0, msg=err_skip)
            self.assertEqual(out_skip, "Transitioned T-002 -> skipped; SPEC-0001 now implemented.\n")
            self.assertIn("status: implemented", sp1.read_text(encoding="utf-8"))

    def test_reapproving_a_spec_whose_work_is_finished_restores_implemented(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sp1 = self._covered_auth_workspace(root)
            self._finish(root, "T-001", "T-002")

            # A decision that touches only an assumption makes the spec suspect but no node.
            dec = json.loads(self._ok([
                "decide", "--title", "Raise the body limit", "--problem", "Uploads exceed 1 MiB (measured).",
                "--decision", "Accept bodies up to 4 MiB.", "--rejected", "Status quo (disqualified: rejects uploads).",
                "--impacts", "ASM-auth-0001", "--status", "accepted", "--root", str(root), "--json",
            ]))
            self.assertEqual(dec["suspect_dag_nodes"], [])
            self.assertIn("status: suspect", sp1.read_text(encoding="utf-8"))

            # No node will finish again, so re-approval itself restores implemented.
            res = json.loads(self._ok(
                ["ack", "SPEC-0001", "--promote-status", "approved", "--root", str(root), "--json"]
            ))
            self.assertEqual(res["implemented_specs"], ["SPEC-0001"])
            self.assertIn("status: implemented", sp1.read_text(encoding="utf-8"))

    def test_one_node_governing_two_specs_promotes_both(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"), ("bill", "standard"))
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Shared seam",
                      "--gov", "REQ-auth-0001,INV-auth-0001,REQ-bill-0001,INV-bill-0001",
                      "--targets", "src/seam.py", "--root", str(root)])
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            (root / "tests").mkdir()
            (root / "tests" / "test_seam.py").write_text(
                "# Covers REQ-auth-0001, INV-auth-0001, REQ-bill-0001, INV-bill-0001.\n", encoding="utf-8"
            )
            res = json.loads(self._ok(["transition", "T-001", "done", "--root", str(root), "--json"]))
            self.assertEqual(sorted(res["implemented_specs"]), ["SPEC-0001", "SPEC-0002"])

    def test_both_tracks_trace_through_tests_without_source_governing_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sp1 = self._covered_auth_workspace(root)
            self._finish(root, "T-001", "T-002")

            # Lean specs trace through citing tests alone, in verify and in status.
            c_lean, out_lean, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_lean, 0, msg=out_lean)
            self.assertEqual(self._auth_coverage(root), ("lean", 1, 1))

            # Hardened specs also trace through citing tests without forcing source Governing comments.
            # Only the hardened rules ask for Enforcement and Verification clauses (SP006), which
            # the lean one-line items leave out.
            sp1.write_text(sp1.read_text(encoding="utf-8").replace("track: lean", "track: hardened"), encoding="utf-8")
            self.assertEqual(self._auth_coverage(root), ("hardened", 1, 1))
            c_hard, out_hard, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(c_hard, 1, msg=out_hard)
            self.assertEqual({f["code"] for f in json.loads(out_hard)["findings"]}, {"SP006"})

            # Code handoffs instruct plain-English rationale comments without SPEC/REQ/DEC IDs.
            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertIn("no SPEC/REQ/DEC IDs", handoff)
            self.assertNotIn("carry `Governing:` comments", handoff)

            # Source-only citations without a citing test still fail SP008.
            (root / "tests" / "test_auth.py").unlink()
            (root / "src").mkdir()
            (root / "src" / "auth.py").write_text("# Governing: REQ-auth-0001, INV-auth-0001\nx = 1\n", encoding="utf-8")
            self.assertEqual(self._auth_coverage(root), ("hardened", 0, 1))
            c_no_test, out_no_test, _ = self._run(["verify", "--root", str(root), "--json"])
            self.assertEqual(c_no_test, 1)
            sp008 = [f["message"] for f in json.loads(out_no_test)["findings"] if f["code"] == "SP008"]
            self.assertEqual(len(sp008), 2, msg=out_no_test)
            self.assertTrue(all("lacks test reference." in m for m in sp008), sp008)

    def test_uncovered_spec_stays_approved_after_its_nodes_finish(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"))
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001,INV-auth-0001", "--targets", "src/auth.py", "--root", str(root)])
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            done = json.loads(self._ok(["transition", "T-001", "done", "--root", str(root), "--json"]))
            self.assertNotIn("implemented_specs", done)
            self.assertIn(
                "status: approved", (root / "docs" / "specs" / "auth" / "spec.md").read_text(encoding="utf-8")
            )

    def test_plan_check_reports_unplanned_items_untargeted_slices_and_unmodeled_formal_specs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"), ("lease", "formal"))

            def check(*spec_ids: str) -> tuple[int, dict[str, list[str] | bool]]:
                code, out, err = self._run(["plan-check", *spec_ids, "--root", str(root), "--json"])
                self.assertIn(code, (0, 1), msg=err)
                return code, dict(json.loads(out))

            # Planning has not started anywhere: nothing to report.
            self.assertEqual(check(), (0, {"ok": True, "checked_specs": [], "gaps": []}))
            self.assertEqual(
                self._ok(["plan-check", "--root", str(root)]), "No approved spec has DAG nodes yet; nothing to check.\n"
            )

            # A spec counts once it has a node; its other items and missing targets show up.
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001", "--root", str(root)])
            code, res = check()
            self.assertEqual((code, res["checked_specs"]), (1, ["SPEC-0001"]))
            self.assertEqual(
                res["gaps"],
                [
                    "INV-auth-0001 (SPEC-0001): no DAG node governs it; name it in a node's --gov.",
                    "T-001 (code, SPEC-0001): no --targets, so waves cannot keep it apart from other slices.",
                ],
            )

            # Naming a spec checks it even before planning; a formal spec needs a formal node.
            _, lease = check("SPEC-0002")
            self.assertIn(
                "SPEC-0002 is tier: formal but no 'formal' node models it (SP009 blocks its code).",
                json.dumps(lease["gaps"]),
            )
            self.assertEqual(self._run(["plan-check", "SPEC-0099", "--root", str(root)])[0], 2)

            # A complete plan passes.
            self._ok(["dag-add", "--id", "T-001", "--update", "--targets", "src/token.py", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-002", "--kind", "code", "--title", "State guard",
                      "--gov", "INV-auth-0001", "--targets", "src/state.py", "--root", str(root)])
            self._ok(["dag-add", "--id", "M-001", "--kind", "formal", "--title", "Lease model",
                      "--gov", "REQ-lease-0001,INV-lease-0001", "--root", str(root)])
            self.assertEqual(check(), (0, {"ok": True, "checked_specs": ["SPEC-0001", "SPEC-0002"], "gaps": []}))
            self.assertEqual(
                self._ok(["plan-check", "--root", str(root)]), "Plan check passed for SPEC-0001, SPEC-0002.\n"
            )

    def test_track_defaults_to_hardened_reads_case_insensitively_and_flags_unknown_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sp1 = self._covered_auth_workspace(root)
            self._finish(root, "T-001", "T-002")
            lean_text = sp1.read_text(encoding="utf-8")

            def findings_with(track_line: str) -> list[dict[str, object]]:
                sp1.write_text(lean_text.replace("track: lean\n", track_line), encoding="utf-8")
                out = self._run(["verify", "--root", str(root), "--json"])[1]
                return cast(list[dict[str, object]], json.loads(out)["findings"])

            # No track field: defaults to hardened, so the lean one-line items now owe their
            # Enforcement and Verification clauses; citing tests still satisfy coverage.
            missing = findings_with("")
            self.assertEqual({f["code"] for f in missing}, {"SP006"})
            self.assertEqual(self._auth_coverage(root), ("hardened", 1, 1))

            # The value is read case-insensitively.
            self.assertEqual(findings_with("track: LEAN\n"), [])
            self.assertEqual(self._auth_coverage(root), ("lean", 1, 1))

            # An unknown value is flagged (SP014) and defaults to hardened.
            unknown = findings_with("track: fast\n")
            self.assertEqual(self._auth_coverage(root), ("hardened", 1, 1))
            sp014 = [f for f in unknown if f["code"] == "SP014"]
            self.assertEqual([f["severity"] for f in sp014], ["CHECK"])
            self.assertIn("declares track 'fast'", str(sp014[0]["message"]))

    def test_plan_check_counts_a_whole_spec_gov_as_governing_every_item(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"))
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Auth capability",
                      "--gov", "SPEC-0001", "--targets", "src/auth.py", "--root", str(root)])
            self.assertEqual(self._ok(["plan-check", "--root", str(root)]), "Plan check passed for SPEC-0001.\n")

    def test_status_names_the_draft_spec_that_holds_planning_and_execution_back(self) -> None:
        tool = specctl._SCRIPT_PATH
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ready_repo(root)
            self._ok(["spec-new", "auth", "--title", "Auth capability", "--root", str(root)])
            sp = root / "docs" / "specs" / "auth" / "spec.md"
            sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
            accept_blueprint(root)
            self._ok(["ack", "SPEC-0000", "--promote-status", "approved", "--root", str(root)])

            # SPEC-0000 is approved and the capability is still a draft: grill it.
            grill = {
                "skill": "specs",
                "action": "Grill SPEC-0001 to one approval checkpoint (references/grill.md).",
                "command": f"{tool} brief SPEC-0001 --root .",
            }
            self.assertEqual(self._step(root), grill)

            # A slice planned against the draft cannot start; status names the spec it waits on.
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001,INV-auth-0001", "--targets", "src/token.py", "--root", str(root)])
            self.assertEqual(self._step(root), {
                "skill": "specs",
                "action": "T-001 waits on SPEC-0001, which is not approved yet; grill it to approval.",
                "command": f"{tool} brief SPEC-0001 --root .",
            })

            # Once approved, the slice is the wave.
            self._ok(["ack", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self.assertEqual(self._step(root), {
                "skill": "dev-loop",
                "action": "Run wave T-001 serially in place (Step 2C).",
                "command": f"{tool} brief T-001 --root .",
            })

    def test_status_routes_gating_nodes_blocking_findings_completion_and_suspect_work(self) -> None:
        tool = specctl._SCRIPT_PATH
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ready_repo(root)
            self._ok(["spec-new", "auth", "--title", "Auth capability", "--root", str(root)])
            sp = root / "docs" / "specs" / "auth" / "spec.md"
            sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
            accept_blueprint(root)
            self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self._ok(["dag-add", "--id", "B-001", "--kind", "brake", "--title", "Token lint",
                      "--gov", "SPEC-0001", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001,INV-auth-0001", "--targets", "src/token.py", "--root", str(root)])

            # Guardrails come before code slices.
            self.assertEqual(self._status(root)["lifecycle_stage"], "formal_or_brake")
            self.assertEqual(self._step(root), {
                "skill": "dev-loop",
                "action": "Run formal/brake node(s) B-001 before code slices (Step 2A/2B).",
                "command": f"{tool} brief B-001 --root .",
            })
            self._ok(["transition", "B-001", "in_progress", "--root", str(root)])
            self._finish(root, "B-001")

            # A BLOCKING finding comes before the wave.
            stray = root / "src" / "stray.py"
            stray.parent.mkdir()
            stray.write_text("# Governing: REQ-auth-0099\n", encoding="utf-8")
            blocked = self._step(root)
            self.assertIn("BLOCKING verify finding(s) first; the first is SP007 at src/stray.py:1", blocked["action"])
            self.assertEqual(blocked["command"], f"{tool} verify --root . --json")
            stray.unlink()

            # The last slice finishes with tests citing every item: nothing is left to run.
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            (root / "tests").mkdir()
            (root / "tests" / "test_auth.py").write_text("# REQ-auth-0001, INV-auth-0001\n", encoding="utf-8")
            self._finish(root, "T-001")
            self.assertEqual(self._status(root)["lifecycle_stage"], "implemented")
            self.assertEqual(self._step(root), {
                "skill": "dev-loop",
                "action": "All DAG work is done. Ask the user which capability to schedule next.",
                "command": "",
            })

            # An accepted decision on a covered REQ sends the session back to the specs loop.
            self._ok(["decide", "--title", "Shorten token lifetime", "--problem", "Leaked tokens live 24 h.",
                      "--decision", "Expire tokens after 1 h.", "--rejected", "Status quo (disqualified: 24 h).",
                      "--impacts", "REQ-auth-0001", "--status", "accepted", "--root", str(root)])
            suspect = self._step(root)
            self.assertEqual(suspect["skill"], "specs")
            self.assertTrue(suspect["action"].startswith("Re-align suspect SPEC-0001"), suspect)
            self.assertEqual(suspect["command"], f"{tool} impact SPEC-0001 --root . --json")

    def test_status_alone_routes_a_fresh_session_to_its_next_step(self) -> None:
        tool = specctl._SCRIPT_PATH
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)

            def status() -> dict[str, object]:
                return self._status(root)

            def step() -> dict[str, str]:
                return self._step(root)

            # Empty directory: git first, then the docs spine.
            self.assertEqual(step(), {"skill": "specs", "action": (
                "Repo is not ready for the 'outer' stage: Git repository is not initialized."
            ), "command": "git init -b main"})
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            self.assertEqual(step()["command"], f"{tool} init --root .")

            # Initialized: grill the drafts; DEC-0001 waits on the user.
            self._ok(["init", "--root", str(root)])
            fresh = status()
            self.assertEqual(fresh["lifecycle_stage"], "outer")
            self.assertEqual(fresh["next"], {
                "skill": "specs",
                "action": "Grill SPEC-0000 to one approval checkpoint (references/grill.md).",
                "command": f"{tool} brief SPEC-0000 --root .",
            })
            self.assertEqual(
                fresh["open_decisions"],
                [{"id": "DEC-0001", "status": "proposed",
                  "title": "Foundational Blueprint: stack, language, build, and repo conventions"}],
            )
            self.assertIn(
                "Awaiting the user: DEC-0001 (proposed).",
                self._ok(["status", "--root", str(root)]),
            )

            # Approved spec without nodes: decompose it.
            self._ok(["spec-new", "auth", "--title", "Auth capability", "--root", str(root)])
            sp = root / "docs" / "specs" / "auth" / "spec.md"
            sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, ""), encoding="utf-8")
            accept_blueprint(root)
            self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            planning = status()
            self.assertEqual((planning["lifecycle_stage"], planning["open_decisions"]), ("planning", []))
            self.assertEqual(planning["next"], {
                "skill": "dev-loop",
                "action": "Decompose SPEC-0001 into DAG nodes (Step 1), then run plan-check.",
                "command": f"{tool} brief SPEC-0001 --root .",
            })

            # A ready slice needs the brake stage: a baseline commit and wired gates.
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Token seam",
                      "--gov", "REQ-auth-0001,INV-auth-0001", "--targets", "src/token.py", "--root", str(root)])
            executing = status()
            self.assertEqual(executing["lifecycle_stage"], "executing")
            readiness = cast(dict[str, object], executing["readiness"])
            self.assertEqual((readiness["stage"], readiness["ready"]), ("brake", False))
            self.assertTrue(step()["action"].startswith(
                "Repo is not ready for the 'brake' stage: Git HEAD has no commits yet"
            ), step())
            self.assertIn("Fix: Run 'git add -A'", step()["action"])
            self.assertEqual(step()["command"], "")


class DispatchTestCase(WorkspaceTestCase):
    """Helpers for workspaces with parallel slices; holds no tests itself."""

    def _dispatch_workspace(self, root: pathlib.Path) -> None:
        """Approve auth and add three code nodes: T-001 and T-002 share src/auth, T-003 is disjoint."""
        self._approved_workspace(root, ("auth", "standard"))
        for nid, gov, target in (
            ("T-001", "REQ-auth-0001", "src/auth/token.py"),
            ("T-002", "INV-auth-0001", "src/auth"),
            ("T-003", "SPEC-0001", "src/billing.py"),
        ):
            self._ok(["dag-add", "--id", nid, "--kind", "code", "--title", f"Slice {nid}",
                      "--gov", gov, "--targets", target, "--root", str(root)])

    def _claim(self, root: pathlib.Path, *flags: str) -> list[dict[str, object]]:
        payload = json.loads(self._ok(["claim", *flags, "--root", str(root), "--json"]))
        return cast(list[dict[str, object]], payload["claimed"])

    def _dag(self, root: pathlib.Path) -> dict[str, dict[str, object]]:
        lines = (root / "docs" / "dag.jsonl").read_text(encoding="utf-8").splitlines()
        return {str(obj["id"]): obj for obj in (json.loads(ln) for ln in lines if ln.strip())}

    def _wave(self, root: pathlib.Path) -> list[str]:
        payload = json.loads(self._ok(["next", "--wave", "--root", str(root), "--json"]))
        return [str(n["id"]) for n in payload["nodes"]]

    def _sliced_repo(self, root: pathlib.Path) -> str:
        """git init the dispatch workspace with a test gate, commit it, and return the base SHA."""
        self._git(root, "init", "-q", "-b", "main")
        self._dispatch_workspace(root)
        self._set_gates(root, slice_line_budget=20, commands={"test": ["true"]})
        self._git(root, "add", "-A")
        self._git(root, "commit", "-q", "-m", "baseline")
        return self._git(root, "rev-parse", "HEAD")

    def _commit_on(self, root: pathlib.Path, base: str, branch: str, files: dict[str, str], subject: str) -> None:
        """Commit `files` on a new `branch` cut from `base`, then return to main."""
        self._git(root, "checkout", "-q", "-b", branch, base)
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
            self._git(root, "add", rel)
        self._git(root, "commit", "-q", "-m", subject)
        self._git(root, "checkout", "-q", "main")


class SpecctlDispatchTests(DispatchTestCase):
    """`claim`, `brief --handoff`, `slice-check`: parallel slices that never collide."""

    _CLAIM_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z$")

    def test_claim_takes_only_work_disjoint_from_in_progress_slices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self.assertEqual(self._wave(root), ["T-001", "T-003"])

            first = self._claim(root, "--as", "worker-1")
            self.assertEqual([c["id"] for c in first], ["T-001"])
            self.assertEqual((first[0]["claimed_by"], first[0]["branch"], first[0]["worktree"]),
                             ("worker-1", "slice/T-001", ".worktrees/T-001"))
            self.assertRegex(str(first[0]["claimed_at"]), self._CLAIM_STAMP)
            t1 = self._dag(root)["T-001"]
            self.assertEqual((t1["status"], t1["claimed_by"]), ("in_progress", "worker-1"))
            self.assertTrue(str(cast(list[str], t1["notes"])[-1]).endswith("claimed by worker-1"))

            # T-002's src/auth contains T-001's file, so only T-003 is free now.
            self.assertEqual(self._wave(root), ["T-003"])
            self.assertEqual([c["id"] for c in self._claim(root, "--wave", "--as", "worker-2")], ["T-003"])
            empty = json.loads(self._ok(["claim", "--root", str(root), "--json"]))
            self.assertEqual((empty["claimed"], empty["waiting"]), ([], ["T-002"]))
            self.assertIn("Nothing to claim: T-002 overlap files that in-progress work holds.",
                          self._ok(["claim", "--root", str(root)]))

            claims = cast(list[dict[str, object]], self._status(root)["claims"])
            self.assertEqual([(c["id"], c["claimed_by"]) for c in claims],
                             [("T-001", "worker-1"), ("T-003", "worker-2")])
            self.assertIn("claim\tT-003\tworker-2\t", self._ok(["status", "--root", str(root), "--plain"]))
            self.assertIn("In progress: T-001 (worker-1, since ", self._ok(["status", "--root", str(root)]))

            # Releasing a slice clears its claim; T-001 and T-002 still collide, so the wave holds one.
            self._ok(["transition", "T-001", "pending", "--root", str(root)])
            self.assertNotIn("claimed_by", self._dag(root)["T-001"])
            self.assertEqual(self._wave(root), ["T-001"])
            # A plain transition stamps the time but names no owner.
            self._ok(["transition", "T-002", "in_progress", "--root", str(root)])
            t2 = self._dag(root)["T-002"]
            self.assertNotIn("claimed_by", t2)
            self.assertRegex(str(t2["claimed_at"]), self._CLAIM_STAMP)

    def test_claim_count_dry_run_and_untargeted_code_holding_the_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            before = (root / "docs" / "dag.jsonl").read_text(encoding="utf-8")
            code, out, err = self._run(["claim", "--count", "5", "--dry-run", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=err)
            self.assertEqual([c["id"] for c in json.loads(out)["claimed"]], ["T-001", "T-003"])
            self.assertIn("[DRY-RUN]", err)
            self.assertEqual((root / "docs" / "dag.jsonl").read_text(encoding="utf-8"), before)
            self.assertEqual(self._run(["claim", "--count", "0", "--root", str(root)])[0], 2)

            # An untargeted code node may change any file, so while it runs nothing else is free.
            self._ok(["dag-add", "--id", "T-004", "--kind", "code", "--title", "Untargeted",
                      "--gov", "SPEC-0001", "--priority", "0", "--root", str(root)])
            self.assertEqual([c["id"] for c in self._claim(root)], ["T-004"])
            self.assertEqual((self._wave(root), self._claim(root, "--wave")), ([], []))

    def test_handoff_states_contract_scope_and_done_criteria(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._set_gates(root, slice_line_budget=250, commands={"test": ["pytest -q"], "lint": ["ruff check ."]})
            self._claim(root, "--count", "1")  # T-001

            handoff = self._ok(["brief", "T-003", "--handoff", "--root", str(root)])
            self.assertIn("You own DAG node T-003 (code): Slice T-003.", handoff)
            # A whole-spec ref expands to the spec's REQ and INV statements, without clause text.
            must = handoff.split("Must hold:\n", 1)[1].split("\n")
            self.assertTrue(must[0].startswith("- REQ-auth-0001: "), must)
            self.assertTrue(must[1].startswith("- INV-auth-0001: "), must)
            self.assertNotIn("Enforcement:", handoff)
            self.assertIn("ASM-auth-0001 (docs/specs/auth/spec.md:", handoff)
            self.assertIn("Scope: change src/billing.py, plus the tests that cover them.", handoff)
            self.assertIn("Other slices hold src/auth/token.py (T-001): do not edit them.", handoff)
            self.assertIn("Never edit docs/DECISIONS.md, docs/decisions, docs/specs, docs/dag.jsonl, docs/gates.json.",
                          handoff)
            self.assertIn("Done when tests cite each ID and assert behavior; code comments explain why in plain text "
                          "(no SPEC/REQ/DEC IDs); and these exit 0: `ruff check .`, `pytest -q`.", handoff)
            self.assertIn('Start your reply with the line "Node: T-003"', handoff)
            self.assertIn('subject "T-003: <change> (REQ-auth-0001)". Past ~250 effective SLOC', handoff)
            self.assertIn("Skills: `tdd`, plus the project's coding standards for this stack.", handoff)
            self.assertIn(f"`{specctl._SCRIPT_PATH} brief T-003 --root .`", handoff)
            self.assertLess(len(handoff.split()), 260, handoff)

            # Project rules replace the full coding standards once a brake node writes them.
            rules = root / "docs" / "agents" / "implementer.md"
            rules.parent.mkdir(parents=True, exist_ok=True)
            rules.write_text("# Implementer rules\n", encoding="utf-8")
            handoff = self._ok(["brief", "T-003", "--handoff", "--root", str(root)])
            self.assertIn("Rules: `tdd` and docs/agents/implementer.md.", handoff)
            self.assertNotIn("coding standards", handoff)

            # `claim` returns a one-line prompt; with --handoff, also the text `brief --handoff` builds.
            claimed = self._claim(root, "--count", "1", "--handoff")[0]
            self.assertEqual(claimed["handoff"], handoff)
            prompt = str(claimed["prompt"])
            self.assertIn(f"Work and commit only in {root.resolve() / '.worktrees' / 'T-003'} (branch slice/T-003).",
                          prompt)
            self.assertIn(f"`{specctl._SCRIPT_PATH} brief T-003 --handoff --root {root.resolve()}`", prompt)
            self._ok(["transition", "T-003", "pending", "--root", str(root)])
            self.assertNotIn("handoff", self._claim(root, "--count", "1")[0])
            code, _, err = self._run(["brief", "SPEC-0001", "--handoff", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("--handoff needs a DAG node ID", err)

    def test_slice_check_blocks_held_and_spine_files_and_warns_on_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            base = self._sliced_repo(root)
            self._claim(root, "--wave")  # T-001 and T-003

            def commit_on(branch: str, files: dict[str, str], subject: str) -> None:
                self._commit_on(root, base, branch, files, subject)

            def check(head: str, *flags: str) -> tuple[int, dict[str, object]]:
                code, out, err = self._run(
                    ["slice-check", "T-001", "--base", base, "--head", head, *flags, "--root", str(root), "--json"]
                )
                self.assertIn(code, (0, 1), msg=err)
                return code, cast(dict[str, object], json.loads(out))

            commit_on("slice/T-001", {"src/auth/token.py": "def issue():\n    return 1\n",
                                      "tests/test_token.py": "def test_req_auth_0001():\n    pass\n"},
                      "T-001: issue tokens (REQ-auth-0001)")
            code, clean = check("slice/T-001", "--strict")
            self.assertEqual((code, clean["ok"], clean["issues"], clean["changed_lines"]), (0, True, [], 4))

            commit_on("slice/drift", {"src/other.py": "x = 1\n"}, "T-001: helper")
            self.assertEqual(check("slice/drift")[0], 0)
            code, drift = check("slice/drift", "--strict")
            self.assertEqual(code, 1)
            self.assertEqual(cast(list[dict[str, str]], drift["issues"]),
                             [{"severity": "CHECK", "path": "src/other.py", "message": "outside T-001's targets"}])

            commit_on("slice/bad", {"src/billing.py": "x = 1\n",
                                    "docs/specs/auth/spec.md": "rewritten\n",
                                    "src/auth/token.py": "".join(f"v{i} = {i}\n" for i in range(30))},
                      "wip")
            code, bad = check("slice/bad")
            self.assertEqual((code, bad["ok"]), (1, False))
            found = {(i["severity"], i["path"]) for i in cast(list[dict[str, str]], bad["issues"])}
            self.assertLessEqual({("BLOCKING", "src/billing.py"), ("BLOCKING", "docs/specs/auth/spec.md")}, found)
            messages = " ".join(i["message"] for i in cast(list[dict[str, str]], bad["issues"]))
            self.assertIn("held by in-progress work T-003", messages)
            self.assertIn("commit subject does not name T-001: wip", messages)
            self.assertIn("exceed the 20-line slice budget", messages)
            self.assertIn("Do not merge", self._run(
                ["slice-check", "T-001", "--base", base, "--head", "slice/bad", "--root", str(root)]
            )[1])

            code, _, err = self._run(["slice-check", "T-001", "--base", "no-such-ref", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("'no-such-ref' is not a commit", err)

    def test_worktree_readiness_ignores_claim_bookkeeping_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ready_repo(root)
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Slice",
                      "--targets", "src/a.py", "--root", str(root)])
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "plan")

            def ready() -> bool:
                code, out, _ = self._run(["repo-check", "--stage", "worktree", "--root", str(root), "--json"])
                self.assertIn(code, (0, 1))
                return bool(json.loads(out)["ready"])

            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self.assertTrue(ready())
            gitignore = root / ".gitignore"
            gitignore.write_text(gitignore.read_text(encoding="utf-8") + "scratch/\n", encoding="utf-8")
            self.assertFalse(ready())

    def test_missing_root_exits_2_and_unready_work_is_not_blamed_on_claims(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self._run(["status", "--root", str(pathlib.Path(tmp) / "absent")])
            self.assertEqual((code, out), (2, ""))
            self.assertIn("is not a directory", err)

            # A draft spec holds its node back; nothing is in progress.
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["spec-new", "auth", "--title", "Auth", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Slice",
                      "--gov", "REQ-auth-0001", "--targets", "src/a.py", "--root", str(root)])
            self.assertEqual(self._ok(["claim", "--root", str(root)]),
                             "Nothing to claim: no DAG node is ready. Run 'status' to see what holds work back.\n")


# A stand-in for helmdesk: it logs each call and answers from replies.json, matching
# the longest leading run of arguments (so "issue claim dag:T-001" beats "issue claim").
_FAKE_DESK = '''#!/usr/bin/env -S python3 -P -B
import json, os, pathlib, sys
state = pathlib.Path(os.environ["FAKE_DESK"])
args = [a for a in sys.argv[1:] if a != "--json"]
with (state / "calls.log").open("a", encoding="utf-8") as log:
    log.write(" ".join(args) + "\\n")
replies = json.loads((state / "replies.json").read_text(encoding="utf-8"))
reply = next((replies[" ".join(args[:n])] for n in range(len(args), 0, -1) if " ".join(args[:n]) in replies),
             {"code": 4, "message": "no such item"})
code = int(reply.get("code", 0))
if "raw" in reply:
    print(reply["raw"])
    sys.exit(code)
body = {"ok": True, "result": reply.get("result", {})} if code == 0 else {
    "ok": False, "error": {"code": "state", "message": reply.get("message", "")}}
print(json.dumps(body))
sys.exit(code)
'''


def _question(key: str, option: str, producer: str, state: str = "answered") -> dict[str, object]:
    """Return a `helmdesk show --json` result for one answered question."""
    return {"result": {"items": [{"id": "Q7", "kind": "question", "question": {
        "state": state,
        "question": {"key": key, "title": "Adopt a message broker"},
        "answer": {"option": option, "text": "", "provenance": {"producer": producer}},
    }}]}}


class SpecctlDeskTests(DispatchTestCase):
    """Glob claims shared with helmdesk, the `disputed` field, and the optional desk adapter."""

    def _fake_desk(self, base: pathlib.Path, replies: dict[str, object]) -> pathlib.Path:
        """Put a fake `helmdesk` first on PATH for this test, bound as agent dev-1; return its state dir."""
        state = base / "desk"
        (state / "bin").mkdir(parents=True, exist_ok=True)
        exe = state / "bin" / "helmdesk"
        exe.write_text(_FAKE_DESK, encoding="utf-8")
        exe.chmod(0o755)
        self._set_replies(state, replies)
        env = {"PATH": f"{state / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
               "HELMDESK_AGENT": "dev-1", "FAKE_DESK": str(state)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        return state

    def _set_replies(self, state: pathlib.Path, replies: dict[str, object]) -> None:
        (state / "replies.json").write_text(json.dumps(replies), encoding="utf-8")

    def _calls(self, state: pathlib.Path) -> list[str]:
        log = state / "calls.log"
        return log.read_text(encoding="utf-8").splitlines() if log.is_file() else []

    def test_targets_overlap_by_glob_and_untargeted_kinds_claim_as_helmdesk_does(self) -> None:
        for a, b, want in (
            ("src/auth", "src/auth/token.py", True),
            ("src/auth", "src/authz", False),
            ("src/*.py", "src/sub/a.py", False),
            ("internal/*_test.go", "internal/views_*.go", True),
            ("cmd/*/main.go", "internal/*/main.go", False),
            ("**/*.md", "README.md", True),
            ("a/*/c", "a/b", True),
            ("services/*/handlers", "services/api/handlers/user.go", True),
            ("a/**/**/b", "a/b", True),
            ("a**b", "axyb", True),
            ("./src/", "src/x.go", True),
        ):
            self.assertEqual(specctl._paths_overlap((a,), (b,)), want, msg=f"{a} vs {b}")
            self.assertEqual(specctl._paths_overlap((b,), (a,)), want, msg=f"{b} vs {a}")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"))
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Slice", "--gov", "SPEC-0001",
                      "--targets", "src/auth", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-002", "--kind", "code", "--title", "Untargeted slice",
                      "--gov", "SPEC-0001", "--root", str(root)])
            for node_id, kind in (("S-001", "spec"), ("S-002", "spec"), ("B-001", "brake"), ("B-002", "brake")):
                self._ok(["dag-add", "--id", node_id, "--kind", kind, "--title", f"{kind} work", "--root", str(root)])
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            # Untargeted code holds the whole repo, so it waits. Untargeted spec and brake
            # nodes hold the docs they edit: one of each fits beside T-001, never two alike.
            self.assertEqual(sorted(self._wave(root)), ["B-001", "S-001"])
            claims = cast(list[dict[str, object]], self._status(root)["claims"])
            self.assertEqual(claims[0]["globs"], ["src/auth"])
            self._ok(["transition", "S-001", "in_progress", "--root", str(root)])
            claims = cast(list[dict[str, object]], self._status(root)["claims"])
            self.assertEqual(claims[1]["globs"], ["docs/specs", "docs/DECISIONS.md", "docs/decisions"])

    def test_dag_add_stores_canonical_targets_and_refuses_paths_outside_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._ok(["init", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Slice",
                      "--targets", "./src/auth/,src/**/*_test.go", "--root", str(root)])
            self.assertEqual(self._dag(root)["T-001"]["targets"], ["src/auth", "src/**/*_test.go"])
            for bad in ("../shared", "/etc", "src//auth", "src/./auth", "."):
                code, _, err = self._run(["dag-add", "--id", "T-001", "--update", "--targets", bad,
                                          "--root", str(root)])
                self.assertEqual(code, 2, msg=bad)
                self.assertIn(f"invalid target '{bad}'", err)
            self.assertEqual(self._dag(root)["T-001"]["targets"], ["src/auth", "src/**/*_test.go"])

    def test_disputed_ids_stay_on_a_blocked_node_until_it_moves_on(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            code, _, err = self._run(["transition", "T-001", "pending", "--disputed", "REQ-auth-0001",
                                      "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("--disputed needs status blocked", err)
            self._ok(["transition", "T-001", "blocked", "--disputed", "REQ-auth-0001,DEC-0001",
                      "--note", "contradicts the token TTL", "--root", str(root)])
            self.assertEqual(self._dag(root)["T-001"]["disputed"], ["REQ-auth-0001", "DEC-0001"])
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self.assertNotIn("disputed", self._dag(root)["T-001"])

    def test_desk_contract_file_matches_a_fresh_run_of_its_generator(self) -> None:
        import desk_contract  # noqa: PLC0415 - sibling script, imported only for this test

        self.assertEqual(
            desk_contract.CONTRACT_PATH.read_text(encoding="utf-8"),
            desk_contract.render(),
            msg=f"Run {desk_contract.__file__} --write and commit the result.",
        )

    def test_claim_on_a_bound_desk_skips_refused_and_desk_held_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._dispatch_workspace(root)  # T-001 src/auth/token.py, T-002 src/auth, T-003 src/billing.py
            self._ok(["dag-add", "--id", "T-004", "--kind", "code", "--title", "Slice T-004", "--gov", "SPEC-0001",
                      "--targets", "src/cli", "--root", str(root)])
            state = self._fake_desk(pathlib.Path(tmp), {
                "progress": {"result": {"claims": [
                    {"issue": "I5", "key": "", "agent": "dev-9", "globs": ["src/billing.py"]}]}},
                "issue claim dag:T-001": {"code": 5, "message": "dag:T-001 is claimed by dev-7"},
                "issue claim": {"result": {}},
            })
            code, _, err = self._run(["claim", "--as", "dev-2", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("differs from HELMDESK_AGENT='dev-1'", err)

            code, out, err = self._run(["claim", "--count", "3", "--handoff", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=err)
            payload = json.loads(out)
            claimed = {c["id"]: c for c in payload["claimed"]}
            self.assertEqual(list(claimed), ["T-002", "T-004"])
            self.assertEqual({c["claimed_by"] for c in claimed.values()}, {"dev-1"})
            self.assertEqual(payload["refused"], {"T-001": "dag:T-001 is claimed by dev-7"})
            self.assertEqual(payload["waiting"], ["T-003"])
            self.assertEqual(payload["stopped"], "")
            self.assertIn("src/billing.py (I5 by dev-9)", claimed["T-002"]["handoff"])
            self.assertIn("helmdesk refused T-001", err)
            calls = self._calls(state)
            self.assertIn("issue claim dag:T-002", calls)
            self.assertNotIn("issue claim dag:T-003", calls)  # the desk already holds its file

            self._set_replies(state, {"progress": {"code": 6, "message": "helmdesk serve is not running"}})
            code, _, err = self._run(["claim", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("cannot read the desk's claims, so nothing was claimed", err)
            self.assertEqual(self._dag(root)["T-001"]["status"], "pending")

            # Other bad input, or a reply that is not JSON or lacks `claims`, is an error, never zero claims.
            bad_replies: tuple[dict[str, object], ...] = (
                {"code": 2, "message": "project 'x' is not registered"}, {"raw": "Usage: helmdesk"}, {"result": {}})
            for reply in bad_replies:
                self._set_replies(state, {"progress": reply})
                code, _, err = self._run(["claim", "--root", str(root)])
                self.assertEqual(code, 2, msg=reply)
                self.assertIn("cannot read the desk's claims", err)

            # A helmdesk build without path claims rejects `progress` as an unknown subcommand: claim locally.
            self._set_replies(state, {"progress": {"code": 2, "message": 'unknown subcommand "progress"'}})
            (state / "calls.log").unlink()
            code, out, err = self._run(["claim", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=err)
            self.assertEqual([c["id"] for c in json.loads(out)["claimed"]], ["T-003"])
            self.assertIn("this helmdesk build has no 'progress' command", err)
            self.assertNotIn("issue claim dag:T-003", self._calls(state))

    def test_a_desk_failure_mid_claim_keeps_earlier_claims_and_a_stale_own_claim_never_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._dispatch_workspace(root)  # T-001 src/auth/token.py, T-002 src/auth, T-003 src/billing.py
            # The desk still holds T-003's own claim (say, from a claim that crashed before saving).
            state = self._fake_desk(pathlib.Path(tmp), {
                "progress": {"result": {"claims": [
                    {"issue": "I9", "key": "dag:T-003", "agent": "dev-1", "globs": ["src/billing.py"]}]}},
                "issue claim dag:T-001": {"result": {}},
                "issue claim dag:T-003": {"code": 6, "message": "helmdesk serve is not running"},
            })
            code, out, err = self._run(["claim", "--wave", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=err)
            payload = json.loads(out)
            self.assertEqual([c["id"] for c in payload["claimed"]], ["T-001"])
            self.assertEqual(payload["stopped"], "helmdesk could not claim dag:T-003: helmdesk serve is not running")
            self.assertIn("kept the 1 claim(s) made before it", err)
            self.assertEqual(self._dag(root)["T-001"]["status"], "in_progress")
            self.assertIn("issue claim dag:T-003", self._calls(state))  # its own stale claim did not block it

            self._set_replies(state, {"progress": {"result": {"claims": []}},
                                      "issue claim": {"code": 6, "message": "helmdesk serve is not running"}})
            code, _, err = self._run(["claim", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("the desk could not claim any node, so nothing was claimed", err)
            self.assertEqual(self._dag(root)["T-003"]["status"], "pending")

    def test_slice_check_blocks_files_a_desk_claim_holds_and_warns_when_the_desk_is_down(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            base = self._sliced_repo(root)
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            self._commit_on(root, base, "slice/T-003", {"src/billing.py": "x = 1\n", "src/billing/café.py": "y = 2\n"},
                            "T-003: bill (SPEC-0001)")
            argv = ["slice-check", "T-003", "--base", base, "--head", "slice/T-003", "--strict",
                    "--root", str(root), "--json"]
            state = self._fake_desk(pathlib.Path(tmp), {"progress": {"result": {"claims": [
                {"issue": "I5", "key": "", "agent": "dev-9", "globs": ["src/*.py", "src/billing"]},
                {"issue": "I9", "key": "dag:T-003", "agent": "dev-1", "globs": ["src/billing.py"]}]}}})
            code, out, _ = self._run(argv)
            self.assertEqual(code, 1)
            # The non-ASCII path is read unquoted, so the claim on its directory catches it.
            self.assertEqual(json.loads(out)["issues"], [
                {"severity": "BLOCKING", "path": "src/billing.py",
                 "message": "held by in-progress work I5 by dev-9; merging both slices conflicts"},
                {"severity": "BLOCKING", "path": "src/billing/café.py",
                 "message": "held by in-progress work I5 by dev-9; merging both slices conflicts"}])

            self._set_replies(state, {"progress": {"code": 6, "message": "helmdesk serve is not running"}})
            code, out, _ = self._run(argv)
            self.assertEqual(code, 1)
            issue = json.loads(out)["issues"][0]
            self.assertEqual(issue["severity"], "CHECK")
            self.assertIn("claims of other agents were not checked", issue["message"])

            # A git read that fails (here: no such range) stops the check instead of reading as no files.
            with self.assertRaisesRegex(specctl.SpecctlError, "failed"):
                specctl._git_read_or_fail(root, ["diff", "--numstat", "-z", f"{base}...no-such-branch"])

    def test_resolve_records_desk_verdicts_and_only_the_operator_accepts_tier_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._ok(["init", "--root", str(root)])
            for tier, title in (("2", "Adopt a message broker"), ("1", "Rename the queue")):
                self._ok(["decide", "--tier", tier, "--title", title, "--trigger", "architecture",
                          "--problem", "Polling misses events.", "--decision", "Use a broker.",
                          "--rejected", "Polling (disqualified: misses events).", "--root", str(root)])
            accept_blueprint(root)
            state = self._fake_desk(pathlib.Path(tmp), {"show Q7": _question("dec:DEC-0002", "accept", "committee")})
            accept = ["resolve", "DEC-0002", "--status", "accepted", "--root", str(root)]

            for argv, reply, message in (
                (accept, None, "acceptance needs the desk answer"),
                ([*accept, "--desk-item", "Q7"], None, "answered by 'committee', not the operator"),
                ([*accept, "--desk-item", "Q7"], _question("dec:DEC-0003", "accept", "operator"),
                 "is keyed 'dec:DEC-0003', not 'dec:DEC-0002'"),
                ([*accept, "--desk-item", "Q7"], _question("dec:DEC-0002", "reject", "operator"),
                 "was answered 'reject', not 'accept'"),
                ([*accept, "--desk-item", "Q7"], _question("dec:DEC-0002", "", "operator", state="asked"),
                 "has no answer yet"),
            ):
                if reply is not None:
                    self._set_replies(state, {"show Q7": reply})
                code, _, err = self._run(argv)
                self.assertEqual(code, 2, msg=message)
                self.assertIn(message, err)
            log = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            self.assertNotIn("Desk answer:", log)

            self._set_replies(state, {"show Q7": _question("dec:DEC-0002", "accept", "relayed"),
                                      "show Q8": _question("dec:DEC-0003", "accept", "council\n## DEC-9999")})
            self._ok([*accept, "--desk-item", "Q7"])
            self._ok(["resolve", "DEC-0003", "--status", "accepted", "--desk-item", "Q8", "--root", str(root)])
            decisions = {d.dec_id: d for d in specctl.parse_decisions_log(root, root / "docs")}
            self.assertEqual((decisions["DEC-0002"].status, decisions["DEC-0003"].status), ("accepted", "accepted"))
            log = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            dec2, dec3 = log.split("## DEC-0002")[1].split("## DEC-0003")
            self.assertIn(f"- Desk answer: accept, helmdesk Q7 (producer: relayed, {specctl.today_utc()}).", dec2)
            # A producer that is not one plain token is recorded as unknown, so it cannot add lines.
            self.assertIn("- Desk answer: accept, helmdesk Q8 (producer: unknown, ", dec3)
            self.assertNotIn("DEC-9999", log)

    def test_a_desk_answer_lands_in_its_own_entry_before_any_trailing_section(self) -> None:
        text = "# Log\n\n## DEC-0001: First\n\nDate: x | Status: accepted\n\n- Problem: p.\n\n## Appendix\n\nNotes.\n"
        self.assertEqual(
            specctl._append_to_decision(text, "DEC-0001", "- Desk answer: accept."),
            "# Log\n\n## DEC-0001: First\n\nDate: x | Status: accepted\n\n- Problem: p.\n- Desk answer: accept.\n"
            "\n## Appendix\n\nNotes.\n",
        )

    def test_under_helmdesk_only_the_operator_approves_an_escalated_slice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            base = self._sliced_repo(root)
            self._set_gates(root, escalate={"paths": ["go.mod"]})
            self._git(root, "commit", "-qam", "escalate go.mod")
            self._commit_on(root, "HEAD", "slice/T-003", {"go.mod": "module x\n"}, "T-003: pin module")
            _ = base
            approve = ["slice-check", "T-003", "--base", "main", "--head", "slice/T-003",
                       "--approve-escalations", "approved", "--root", str(root)]
            state = self._fake_desk(pathlib.Path(tmp), {"progress": {"result": {"claims": []}}})

            code, _, err = self._run(approve)
            self.assertEqual(code, 2)
            self.assertIn("needs --desk-item while this agent runs under helmdesk", err)
            for reply, why in (
                (_question("esc:T-003", "approve", "council"), "answered by 'council', not the operator"),
                (_question("esc:T-001", "approve", "operator"), "keyed 'esc:T-001', not 'esc:T-003'"),
                (_question("esc:T-003", "reject", "operator"), "answered 'reject', not 'approve'"),
            ):
                self._set_replies(state, {"progress": {"result": {"claims": []}}, "show Q7": reply})
                code, _, err = self._run([*approve, "--desk-item", "Q7"])
                self.assertEqual(code, 2, msg=why)
                self.assertIn(why, err)
            self._set_replies(state, {"progress": {"result": {"claims": []}},
                                      "show Q7": _question("esc:T-003", "approve", "operator")})
            self._ok([*approve, "--desk-item", "Q7"])
            ledger = json.loads((root / ".git" / "specctl" / "slices" / "T-003.json").read_text(encoding="utf-8"))
            self.assertEqual([(a["finding"], a["by"]) for a in ledger["approved"]],
                             [("path:go.mod", "helmdesk Q7 (producer: operator)")])


class SpecctlMergeSafetyTests(DispatchTestCase):
    """Gates on the commit that merges, escalation rules, the stop cord, and first-pass yield."""

    def _gate(self, base: pathlib.Path) -> tuple[str, pathlib.Path, pathlib.Path]:
        """Return a gate command that logs each run and fails while its flag file exists."""
        script, log, flag = base / "gate.py", base / "runs.log", base / "fail.flag"
        script.write_text(
            "import pathlib, sys\n"
            "log, flag = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])\n"
            "log.write_text((log.read_text() if log.exists() else '') + 'run\\n')\n"
            "sys.exit(1 if flag.exists() else 0)\n",
            encoding="utf-8",
        )
        cmd = " ".join(shlex.quote(p) for p in (sys.executable, str(script), str(log), str(flag)))
        return cmd, log, flag

    def _runs(self, log: pathlib.Path) -> int:
        return len(log.read_text(encoding="utf-8").splitlines()) if log.is_file() else 0

    def _slice_worktree(self, root: pathlib.Path, node_id: str, files: dict[str, str]) -> pathlib.Path:
        """Start `node_id`, cut its worktree from HEAD, and commit `files` there."""
        self._ok(["transition", node_id, "in_progress", "--root", str(root)])
        self._git(root, "worktree", "add", "-q", f".worktrees/{node_id}", "-b", f"slice/{node_id}", "HEAD")
        wt = root / ".worktrees" / node_id
        for rel, text in files.items():
            (wt / rel).parent.mkdir(parents=True, exist_ok=True)
            (wt / rel).write_text(text, encoding="utf-8")
        self._git(wt, "add", "-A")
        self._git(wt, "commit", "-q", "-m", f"{node_id}: change (REQ-auth-0001)")
        return wt

    def test_run_gates_tests_the_commit_that_merges_and_transition_reuses_the_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            gate, log, flag = self._gate(pathlib.Path(tmp))
            self._set_gates(root, commands={"test": [gate]})
            self._git(root, "commit", "-qam", "counting gate")
            wt = self._slice_worktree(root, "T-003", {"src/billing.py": "x = 1\n"})
            (root / "README.md").write_text("Moved on.\n", encoding="utf-8")
            self._git(root, "add", "README.md")
            self._git(root, "commit", "-q", "-m", "integration moves")
            check = ["slice-check", "T-003", "--base", "main", "--head", "slice/T-003", "--run-gates",
                     "--root", str(root), "--json"]

            def gated() -> tuple[int, dict[str, object]]:
                code, out, _ = self._run(check)
                return code, cast(dict[str, object], json.loads(out)["gates"])

            # Not rebased: the tested tree would not be the merged one, so nothing runs.
            code, gates = gated()
            self.assertEqual((code, gates["ran"]), (1, False))
            self.assertIn("does not contain the integration tip", str(gates["why"]))
            self._git(wt, "rebase", "-q", "main")
            (wt / "scratch.txt").write_text("loose\n", encoding="utf-8")
            code, gates = gated()
            self.assertEqual((code, gates["ran"]), (1, False))
            self.assertIn("uncommitted changes", str(gates["why"]))
            (wt / "scratch.txt").unlink()
            code, out, _ = self._run([*check[:-1], "--worktree", "elsewhere"])
            self.assertEqual(code, 1)
            self.assertIn("is not a worktree of this repository", out)
            self.assertEqual(self._runs(log), 0)

            # A failing run counts on the ledger; a pass records the exact commit.
            flag.write_text("", encoding="utf-8")
            code, gates = gated()
            self.assertEqual((code, gates["ran"], gates["ok"]), (1, True, False))
            flag.unlink()
            code, gates = gated()
            self.assertEqual((code, gates["ok"]), (0, True))
            self.assertEqual(gates["commit"], self._git(wt, "rev-parse", "HEAD"))
            self.assertEqual(self._runs(log), 2)
            ledger_path = root / ".git" / "specctl" / "slices" / "T-003.json"
            self.assertEqual(json.loads(ledger_path.read_text(encoding="utf-8"))["gate_failures"], 1)

            # After the fast-forward, transition reuses the pass, unless the checkout differs.
            self._git(root, "merge", "-q", "--ff-only", "slice/T-003")
            node = specctl._find_node(specctl.load_dag_nodes(root, root / "docs"), "T-003")
            (root / "notes.txt").write_text("unrelated\n", encoding="utf-8")
            self.assertEqual(specctl._reusable_gate_run(root, root / "docs", node, "auto"), ())
            (root / "notes.txt").unlink()
            self.assertEqual(specctl._reusable_gate_run(root, root / "docs", node, "auto"), ("test",))
            code, _, err = self._run(["transition", "T-003", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(code, 0, msg=err)
            self.assertIn("Gates passed on this commit in slice-check (test); not running them again.", err)
            self.assertEqual(self._runs(log), 2)
            done = self._dag(root)["T-003"]
            self.assertEqual(done["gate_failures"], 1)
            self.assertRegex(str(done["started_at"]), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z$")
            self.assertTrue(done["finished_at"])
            self.assertFalse(ledger_path.exists())

    def test_escalation_rules_block_until_the_user_approves_each_finding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            for rel, text in (("go.mod", "module x\n"), ("migrations/001.sql", "create a;\n"), ("old.txt", "x\n")):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            self._set_gates(root, escalate={"paths": ["go.mod"], "add_only": ["migrations"],
                                            "deletions": True, "max_changed_lines": 5})
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "escalation rules")
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            self._git(root, "checkout", "-q", "-b", "slice/T-003")
            for rel, text in (("src/billing.py", "x = 1\n"), ("go.mod", "module y\n"),
                              ("migrations/001.sql", "drop a;\n"), ("migrations/002.sql", "create b;\n")):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            self._git(root, "rm", "-q", "old.txt")
            self._git(root, "add", "src", "go.mod", "migrations")
            self._git(root, "commit", "-q", "-m", "T-003: billing")
            self._git(root, "checkout", "-q", "main")
            check = ["slice-check", "T-003", "--base", "main", "--head", "slice/T-003", "--root", str(root)]

            code, out, _ = self._run([*check, "--json"])
            self.assertEqual(code, 1)
            report = json.loads(out)
            self.assertEqual(
                [(e["finding"], e["approved"]) for e in report["escalations"]],
                [("path:go.mod", False), ("add-only:migrations/001.sql", False), ("delete:old.txt", False),
                 ("size:7", False)],
            )
            code, out, _ = self._run(check)
            self.assertIn("BLOCKING go.mod: protected path (escalate.paths); needs the user's approval", out)
            self.assertIn("rerun with --approve-escalations", out)

            # The user's words approve every finding listed now; later findings need a new approval.
            self._ok([*check, "--approve-escalations", "Ship it,\n the user said"])
            self._ok(check)
            self._git(root, "checkout", "-q", "slice/T-003")
            (root / "src" / "billing.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
            self._git(root, "add", "src/billing.py")
            self._git(root, "commit", "-q", "-m", "T-003: more")
            self._git(root, "checkout", "-q", "main")
            code, out, _ = self._run(check)
            self.assertEqual(code, 1)
            self.assertIn("9 changed lines exceed escalate.max_changed_lines (5); needs the user's approval", out)
            self._ok([*check, "--approve-escalations", "Fine"])
            code, _, err = self._run([*check, "--approve-escalations", "Again"])
            self.assertEqual(code, 2)
            self.assertIn("T-003 has no escalation waiting for approval", err)

            self._ok(["transition", "T-003", "done", "--root", str(root)])
            node = self._dag(root)["T-003"]
            self.assertEqual(node["escalations"], 2)  # two approvals, covering five findings
            self.assertIn("path:go.mod by chat: Ship it, the user said", json.dumps(node["notes"]))

            for bad, why in (({"paths": "go.mod"}, "escalate.paths must be a list"),
                             ({"protected": []}, "unknown key(s): protected"),
                             ({"max_changed_lines": -1}, "max_changed_lines must be a non-negative integer")):
                self._set_gates(root, escalate=bad)
                code, _, err = self._run(check)
                self.assertEqual(code, 2, msg=why)
                self.assertIn(why, err)

    def test_the_stop_cord_sends_an_implementer_back_at_most_three_times(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            gate, log, flag = self._gate(pathlib.Path(tmp))
            self._set_gates(root, commands={"lint": [gate]})
            self._git(root, "commit", "-qam", "fast gate")
            wt = self._slice_worktree(root, "T-003", {"src/billing.py": "x = 1\n"})

            def cord(payload: object) -> tuple[int, str]:
                with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
                    code, out, _ = self._run(["stop-cord"])
                return code, out

            from_main = {"cwd": str(root), "hook_event_name": "SubagentStop",
                         "last_assistant_message": "Node: T-003\nCommits: abc"}
            self.assertEqual(cord({"cwd": str(root), "last_assistant_message": "All done."}), (0, ""))
            self.assertEqual(cord({"cwd": str(wt)}), (0, ""))  # its own worktree names the slice
            self.assertEqual(self._runs(log), 1)

            (wt / "loose.txt").write_text("x\n", encoding="utf-8")
            code, out = cord(from_main)
            self.assertEqual(code, 0)
            decision = json.loads(out)
            self.assertEqual(decision["decision"], "block")
            self.assertIn("strike 1 of 3: T-003 is not done. 1 path(s) are not committed, starting with loose.txt.",
                          decision["reason"])
            (wt / "loose.txt").unlink()
            flag.write_text("", encoding="utf-8")
            self.assertIn("strike 2 of 3", json.loads(cord(from_main)[1])["reason"])
            last = json.loads(cord(from_main)[1])["reason"]
            self.assertIn("strike 3 of 3: T-003 is not done. The gates fail: error: gate 'lint' exited 1", last)
            self.assertIn("This was the last strike", last)
            runs = self._runs(log)
            self.assertEqual(cord(from_main), (0, ""))  # the cap lets it stop, without running gates
            self.assertEqual(self._runs(log), runs)

            # Bad input or usage never traps an agent: exit 2 would block it.
            with mock.patch.object(sys, "stdin", io.StringIO("not json")):
                self.assertEqual(self._run(["stop-cord"])[0], 0)
            self.assertEqual(self._run(["stop-cord", "--strikes", "many"])[0], 1)

            self._ok(["transition", "T-003", "blocked", "--note", "3 strikes", "--root", str(root)])
            self.assertEqual(self._dag(root)["T-003"]["gate_failures"], 3)

    def test_gates_runs_a_node_s_checks_without_touching_the_dag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            gate, _, flag = self._gate(pathlib.Path(tmp))
            self._set_gates(root, commands={"test": [gate]})
            dag = (root / "docs" / "dag.jsonl").read_bytes()
            self.assertEqual(self._ok(["gates", "T-003", "--root", str(root)]),
                             "✓ Gates passed for T-003 (full: test).\n")
            flag.write_text("", encoding="utf-8")
            code, out, err = self._run(["gates", "T-003", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("✗ Gates failed for T-003", out)
            self.assertIn("gate 'test' exited 1", err)
            self.assertEqual((root / "docs" / "dag.jsonl").read_bytes(), dag)

    def test_status_reports_first_pass_yield_from_the_delivery_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--run-gates", "--root", str(root)])
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            self._set_gates(root, commands={"test": ["false"]})
            code, _, _ = self._run(["transition", "T-003", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertEqual((self._dag(root)["T-003"]["status"], self._dag(root)["T-003"]["gate_failures"]),
                             ("in_progress", 1))
            self._set_gates(root, commands={"test": ["true"]})
            self._ok(["transition", "T-003", "done", "--run-gates", "--root", str(root)])

            self.assertEqual(self._status(root)["yield"], {
                "measured": 2, "first_pass": 1, "gate_failures": 1, "escalations": 0, "median_cycle_minutes": 0,
            })
            text = self._ok(["status", "--root", str(root)])
            self.assertIn("Yield: 1 of 2 finished node(s) passed first time (50%); 1 failed gate run(s), "
                          "0 escalation(s); median 0m from first claim to done.", text)
            self.assertIn("yield\t1/2\tgate_failures=1", self._ok(["status", "--plain", "--root", str(root)]))


class SpecctlIterationTests(DispatchTestCase):
    """A design change mid-flight: what changed, delta nodes, replanning, and stale slices."""

    _NEW_REQ = (
        "### REQ-auth-0002: Password lockout\n\n"
        "When five login attempts fail, the `auth` module must lock the account for 15 minutes.\n\n"
        "- **Enforcement:** Login guard in `auth`.\n"
        "- **Verification:** Seam test citing `REQ-auth-0002`.\n\n"
        "## Invariants and assumptions"
    )

    def _pivot(self, root: pathlib.Path) -> str:
        """Accept a decision that changes REQ-auth-0001; return its ID."""
        out = json.loads(self._ok([
            "decide", "--title", "Rotate keys hourly", "--problem", "24h is too long.",
            "--decision", "Rotate every 60m.", "--rejected", "24h (disqualified).",
            "--impacts", "REQ-auth-0001", "--status", "accepted", "--root", str(root), "--json",
        ]))
        return str(out["dec_id"])

    def test_a_change_records_what_it_reached_and_ack_delta_reopens_only_that(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._ok(["dag-add", "--id", "T-004", "--kind", "code", "--title", "Token API", "--gov", "REQ-auth-0001",
                      "--blocked-by", "T-001", "--targets", "src/auth/api.py", "--root", str(root)])
            # A whole-spec node would deliver any item added later, so name the item here.
            self._ok(["dag-add", "--id", "T-003", "--update", "--gov", "REQ-auth-0001", "--root", str(root)])
            for nid in ("T-001", "T-003"):
                self._ok(["transition", nid, "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--root", str(root)])
            finished_at = self._dag(root)["T-001"]["finished_at"]
            dec = self._pivot(root)

            # Each reopened node records the decision, its own items the change reached, and what it was.
            dag = self._dag(root)
            requeues = {nid: cast(dict[str, object], dag[nid]["requeue"]) for nid in ("T-001", "T-003", "T-004")}
            self.assertEqual({nid: (r["decisions"], r["items"], r["was"]) for nid, r in requeues.items()}, {
                "T-001": ([dec], ["REQ-auth-0001"], "done"),
                "T-003": ([dec], ["REQ-auth-0001"], "in_progress"),
                "T-004": ([dec], ["REQ-auth-0001"], "pending"),
            })
            self.assertNotIn("requeue", dag["T-002"])  # INV-auth-0001 did not change

            # Re-alignment adds REQ-auth-0002; ack --delta keeps T-001 done and adds T-005 for the change.
            sp = root / "docs" / "specs" / "auth" / "spec.md"
            sp.write_text(sp.read_text(encoding="utf-8").replace("## Invariants and assumptions", self._NEW_REQ),
                          encoding="utf-8")
            res = json.loads(self._ok(["ack", "SPEC-0001", "T-001", "T-003", "T-004", "--promote-status",
                                       "approved", "--delta", "--root", str(root), "--json"]))
            delta_id = res["deltas"]["T-001"]
            self.assertEqual(res["kept_done"], ["T-001"])
            self.assertTrue(delta_id.startswith("T-005-"), delta_id)
            self.assertEqual(res["unplanned"][0]["items"], ["REQ-auth-0002"])
            self.assertIn("dag-add --id T-006-auth-password-lockout --kind code --title 'auth: Password lockout' --gov REQ-auth-0002",
                          res["unplanned"][0]["command"])
            dag = self._dag(root)
            self.assertEqual((dag["T-001"]["status"], dag["T-001"]["finished_at"]), ("done", finished_at))
            self.assertNotIn("requeue", dag["T-001"])
            delta = dag[delta_id]
            self.assertEqual((delta["status"], delta["governing"], delta["targets"], delta["blocked_by"]),
                             ("pending", ["REQ-auth-0001"], ["src/auth/token.py"], []))
            self.assertEqual(dag["T-004"]["blocked_by"], ["T-001", delta_id])  # later work waits for the delta
            self.assertEqual(dag["T-003"]["status"], "pending")

            # Handoffs say what changed; status routes to the unplanned item.
            delta_handoff = self._ok(["brief", delta_id, "--handoff", "--root", str(root)])
            # The log starts on the day the DEC was logged, since its edits can predate acceptance.
            logged = specctl.today_utc()
            self.assertIn(f"Re-queued by {dec}, which changed REQ-auth-0001. T-001 already delivers the rest; "
                          f"change only what these items now require. `git log -p --since={logged}T00:00Z "
                          "-- docs/specs/auth/spec.md` shows the spec edits.", delta_handoff)
            self.assertIn("An earlier attempt on slice/T-003 predates the change.",
                          self._ok(["brief", "T-003", "--handoff", "--root", str(root)]))
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "re-aligned")
            step = self._step(root)
            self.assertTrue(step["action"].startswith("Plan REQ-auth-0002: approved items no DAG node delivers."),
                            step)
            self.assertIn("dag-add --id T-006-auth-password-lockout", step["command"])

            # Finishing the delta clears its record.
            self._ok(["transition", delta_id, "in_progress", "--root", str(root)])
            self._ok(["transition", delta_id, "done", "--root", str(root)])
            self.assertNotIn("requeue", self._dag(root)[delta_id])
            code, _, err = self._run(["ack", "T-002", "--delta", "--dag-status", "blocked", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("--delta re-queues work as pending delta nodes", err)

    def test_slice_check_refuses_stale_slices_and_claim_flags_a_leftover_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            base = self._sliced_repo(root)
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            with mock.patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z"}):
                self._commit_on(root, base, "slice/T-003", {"src/billing.py": "x = 1\n"}, "T-003: billing")
            check = ["slice-check", "T-003", "--base", base, "--head", "slice/T-003", "--root", str(root)]
            self._ok(check)
            dec = self._pivot(root)

            code, out, _ = self._run(check)
            self.assertEqual(code, 1)
            self.assertIn("BLOCKING T-003 is suspect: an accepted decision changed its contract", out)
            # T-003 governs all of SPEC-0001; its record names the item that changed.
            self.assertEqual(cast(dict[str, object], self._dag(root)["T-003"]["requeue"])["items"], ["REQ-auth-0001"])
            self._ok(["ack", "SPEC-0001", "T-003", "--promote-status", "approved", "--root", str(root)])
            code, out, _ = self._run(check)
            self.assertEqual(code, 1)
            self.assertIn(f"BLOCKING every commit predates {dec} (", out)

            # Re-claiming says what to do with the old branch; new work on it clears the check.
            code, out, err = self._run(["claim", "--wave", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=err)
            claimed = {c["id"]: c for c in json.loads(out)["claimed"]}
            self.assertTrue(claimed["T-003"]["branch_exists"])
            self.assertIn("note: slice/T-003 exists from an earlier attempt. Resume it", err)
            self._git(root, "checkout", "-q", "slice/T-003")
            (root / "src" / "billing.py").write_text("x = 2\n", encoding="utf-8")
            self._git(root, "add", "src/billing.py")
            self._git(root, "commit", "-q", "-m", "T-003: rotate hourly (REQ-auth-0001)")
            self._git(root, "checkout", "-q", "main")
            self._ok(check)

            self._ok(["transition", "T-003", "done", "--root", str(root)])
            code, out, _ = self._run(check)
            self.assertIn("BLOCKING T-003 is done: it is already done, so this branch is stale", out)

    def test_slice_line_budget_excludes_tests_and_generated_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            base = self._sliced_repo(root)  # already sets slice_line_budget=20
            self._ok(
                [
                    "dag-add", "--id", "T-001", "--update",
                    "--targets", "src/auth/token.py,src/auth/tables_gen.py",
                    "--root", str(root),
                ]
            )
            self._claim(root, "--count", "1")  # T-001

            # 10 production lines + 40 test lines + 50 generated lines stays within the 20-line prod budget.
            self._commit_on(
                root,
                base,
                "slice/T-001",
                {
                    "src/auth/token.py": "".join(f"x{i} = {i}\n" for i in range(10)),
                    "src/auth/tables_gen.py": "".join(f"g{i} = {i}\n" for i in range(50)),
                    "tests/test_token.py": "".join(f"def test_{i}(): pass\n" for i in range(40)),
                },
                "T-001: add token helpers (REQ-auth-0001)",
            )
            code, out, err = self._run(
                ["slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--strict", "--root", str(root), "--json"]
            )
            self.assertEqual(code, 0, msg=err + out)
            report = json.loads(out)
            self.assertEqual(report["changed_lines"], 100)
            self.assertEqual(report["prod_changed_lines"], 10)
            self.assertEqual(report["prod_code_lines"], 10)
            self.assertEqual(report["test_code_lines"], 40)
            self.assertEqual(report["effective_lines"], 20)
            self.assertEqual(report["test_line_weight"], 0.25)
            self.assertEqual(report["issues"], [])

            code, text_out, _ = self._run(
                ["slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--root", str(root)]
            )
            self.assertEqual(code, 0)
            self.assertIn("100 changed line(s) (10 prod + 40 test SLOC × 0.25 = 20 effective, budget 20).", text_out)

    def test_fast_code_profile_skips_doc_linters_while_full_runs_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._set_gates(
                root,
                slice_gate_profile="fast",
                commands={
                    "fast": ["true"],
                    "lint": ["true", "@doc_lint missing/*.md", "@diagram_lint missing/*.md"],
                    "typecheck": ["true"],
                    "test": ["true"],
                },
            )
            self._claim(root, "--count", "1")  # T-001 (code)
            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertNotIn("@doc_lint", handoff)
            self.assertNotIn("@diagram_lint", handoff)
            self.assertIn("(prod code + 0.25× test code, comments excluded)", handoff)
            self.assertIn("never compress code to fit", handoff)

            # Fast profile on a code node skips @doc_lint / @diagram_lint and passes.
            self._ok(["transition", "T-001", "done", "--run-gates", "--root", str(root)])

            # Full profile still executes @doc_lint and fails on missing/*.md.
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            code, _, err = self._run(
                ["transition", "T-003", "done", "--run-gates", "--gate-profile", "full", "--root", str(root)]
            )
            self.assertEqual(code, 1)
            self.assertIn("gate 'lint' exited 2", err)

    def test_claim_create_worktrees_and_land_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._set_gates(
                root,
                slice_gate_profile="fast",
                worktree_setup=["true"],
                commands={"fast": ["true"], "lint": ["true", "true"], "typecheck": ["true"], "test": ["true"]},
            )
            self._git(root, "commit", "-qam", "configure fast gates and setup")

            claimed_out = self._ok(["claim", "--count", "1", "--create-worktrees", "--root", str(root), "--json"])
            claimed = json.loads(claimed_out)["claimed"][0]
            self.assertEqual(claimed["id"], "T-001")
            self.assertEqual(claimed["worktree_status"], "created")
            wt = root / ".worktrees" / "T-001"
            self.assertTrue(wt.is_dir())

            # Commit work in the slice worktree, and advance main with an unrelated commit so rebase runs.
            (wt / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (wt / "src" / "auth" / "token.py").write_text("# Governing: SPEC-0001, REQ-auth-0001\nx = 1\n", encoding="utf-8")
            self._git(wt, "add", "src/auth/token.py")
            self._git(wt, "commit", "-q", "-m", "T-001: implement token (REQ-auth-0001)")

            (root / "README.md").write_text("unrelated main change\n", encoding="utf-8")
            self._git(root, "add", "README.md")
            self._git(root, "commit", "-q", "-m", "main: unrelated commit")

            landed_out = self._ok(["land", "T-001", "--root", str(root), "--json"])
            landed = json.loads(landed_out)
            self.assertTrue(landed["ok"])
            self.assertTrue(landed["rebased"])
            self.assertTrue(landed["merged"])
            self.assertTrue(landed["worktree_removed"])
            self.assertTrue(landed["branch_deleted"])
            self.assertFalse(wt.exists())
            self.assertTrue((root / "src" / "auth" / "token.py").is_file())
            self.assertEqual(self._dag(root)["T-001"]["status"], "done")

    def test_single_node_spanning_two_specs_routes_serially_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            # Mark T-003 done so only T-001 is ready, and make T-001 govern both SPEC-0000 and SPEC-0001.
            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-003", "done", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--update", "--gov", "SPEC-0000,REQ-auth-0001", "--root", str(root)])
            st = json.loads(self._ok(["status", "--root", str(root), "--json"]))
            self.assertEqual(st["readiness"]["stage"], "brake")
            self.assertIn("serially in place", st["next"]["action"])

    def test_plan_check_warns_on_coarse_targets_and_linear_chains(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._ok(
                [
                    "dag-add", "--id", "T-001", "--update",
                    "--targets", "internal/a,internal/b,internal/c,internal/d",
                    "--root", str(root),
                ]
            )
            prev = "T-001"
            for idx in range(4, 8):
                nid = f"T-00{idx}"
                self._ok(
                    [
                        "dag-add", "--id", nid, "--kind", "code", "--title", f"Step {idx}",
                        "--gov", "REQ-auth-0001", "--blocked-by", prev,
                        "--targets", f"src/step{idx}.py", "--root", str(root),
                    ]
                )
                prev = nid
            for done_id in ("T-002", "T-003"):
                self._ok(["transition", done_id, "in_progress", "--root", str(root)])
                self._ok(["transition", done_id, "done", "--root", str(root)])
            report = json.loads(self._ok(["plan-check", "--root", str(root), "--json"]))
            self.assertTrue(report["ok"])
            warnings_text = " ".join(report["warnings"])
            self.assertIn("4 whole-directory targets", warnings_text)
            self.assertIn("depth-5 chain", warnings_text)

    def test_handoff_preserves_long_requirements_and_gates_dedup_verify_specs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            spec_path = root / "docs" / "specs" / "auth" / "spec.md"
            long_tail = "end-to-end-sentinel-clause"
            spec_text = spec_path.read_text(encoding="utf-8")
            padded = ("The system must validate every incoming token strictly across boundaries. " * 6) + long_tail
            spec_path.write_text(
                spec_text.replace(
                    "When a caller invokes `auth`, the `auth` module must reject malformed inputs within 50 ms.",
                    padded,
                ),
                encoding="utf-8",
            )
            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertIn(long_tail, handoff)

            # With verify_specs enabled, @specctl verify in lint is deduplicated and parallel lints succeed.
            self._set_gates(
                root,
                verify_specs=True,
                slice_gate_profile="fast",
                commands={"fast": ["true"], "lint": ["@specctl verify --strict", "true", "true"], "typecheck": ["true"]},
            )
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "T-001", "done", "--run-gates", "--root", str(root)])

    def test_wrapped_verification_clause_and_readonly_ledger_clear(self) -> None:
        body = (
            "The service must reject bad UTF-8.\n\n"
            "- **Enforcement:** Perimeter validator.\n"
            "- **Verification:** Unit tests verify UTF-8 rejection, NFC equivalence on\n"
            "  combining marks and grapheme-safe truncation on multi-codepoint sequences.\n"
            "- **Notes:** Ignore trailing bullet.\n"
        )
        ver = specctl._extract_clause_segment(body, "verification")
        self.assertIn("grapheme-safe truncation on multi-codepoint sequences.", ver)
        self.assertNotIn("Ignore trailing bullet", ver)

        with tempfile.TemporaryDirectory() as tmp:
            ledger = specctl._SliceLedger(node_id="T-035", common_dir=pathlib.Path(tmp))
            with mock.patch.object(pathlib.Path, "unlink", side_effect=OSError(30, "Read-only file system")) as unlink_m:
                ledger.clear()
                unlink_m.assert_not_called()

    def test_land_dry_run_and_preflight_guards_prevent_partial_merges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._set_gates(root, slice_gate_profile="fast", commands={"fast": ["true"], "test": ["true"]})
            self._git(root, "commit", "-qam", "configure fast gate")
            self._ok(["claim", "--count", "1", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-001"
            (wt / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (wt / "src" / "auth" / "token.py").write_text("x = 1\n", encoding="utf-8")
            self._git(wt, "add", "src/auth/token.py")
            self._git(wt, "commit", "-q", "-m", "T-001: token")

            before_head = self._git(root, "rev-parse", "HEAD").strip()

            # 1. --dry-run inspects without merging, transitioning, or removing worktree.
            dry_report = json.loads(self._ok(["land", "T-001", "--dry-run", "--root", str(root), "--json"]))
            self.assertTrue(dry_report["dry_run"])
            self.assertFalse(dry_report["merged"])
            self.assertEqual(self._git(root, "rev-parse", "HEAD").strip(), before_head)
            self.assertTrue(wt.is_dir())
            self.assertEqual(self._dag(root)["T-001"]["status"], "in_progress")

            # 2. Dirty tracked file on integration branch blocks before rebase/merge.
            (root / "docs" / "gates.json").write_text(
                (root / "docs" / "gates.json").read_text(encoding="utf-8") + "\n", encoding="utf-8"
            )
            code, _, err = self._run(["land", "T-001", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("uncommitted tracked changes", err)
            self.assertEqual(self._git(root, "rev-parse", "HEAD").strip(), before_head)
            self._git(root, "checkout", "--", "docs/gates.json")

            # 3. Illegal transition (pending -> done) fails BEFORE merging anything onto main.
            self._ok(["transition", "T-001", "pending", "--root", str(root)])
            code, _, err = self._run(["land", "T-001", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("illegal transition", err)
            self.assertEqual(self._git(root, "rev-parse", "HEAD").strip(), before_head)

            # 4. --base not matching checked-out HEAD fails cleanly.
            self._ok(["transition", "T-001", "in_progress", "--root", str(root)])
            code, _, err = self._run(["land", "T-001", "--base", "slice/T-001", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("does not match checked-out HEAD", err)

    def test_claim_explicit_node_ids_checks_readiness_and_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._ok([
                "dag-add",
                "--id", "T-009",
                "--kind", "code",
                "--title", "Blocked downstream slice",
                "--gov", "REQ-0001",
                "--blocked-by", "T-001",
                "--targets", "src/other.py",
                "--root", str(root),
            ])

            # Explicit ID skips default T-001 ordering and claims T-003 directly.
            picked = json.loads(self._ok(["claim", "T-003", "--handoff", "--root", str(root), "--json"]))
            self.assertEqual([c["id"] for c in picked["claimed"]], ["T-003"])
            self.assertIn("You own DAG node T-003", picked["claimed"][0]["handoff"])
            self.assertEqual(self._dag(root)["T-003"]["status"], "in_progress")
            self.assertEqual(self._dag(root)["T-001"]["status"], "pending")

            # Claiming two overlapping explicit IDs picks the first and reports the second as waiting.
            both = json.loads(self._ok(["claim", "T-002", "T-001", "--root", str(root), "--json"]))
            self.assertEqual([c["id"] for c in both["claimed"]], ["T-002"])
            self.assertEqual(both["waiting"], ["T-001"])

            # Error cases: unknown ID, already in_progress ID, and blocked (not ready) ID.
            code, _, err = self._run(["claim", "T-999", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("unknown DAG node: T-999", err)

            code, _, err = self._run(["claim", "T-003", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("status is 'in_progress'", err)

            code, _, err = self._run(["claim", "T-009", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("not ready", err)

    def test_max_changed_lines_excludes_tests_and_readonly_ledger_save_and_claim_rollback(self) -> None:
        # 1. escalate.max_changed_lines discounts tests (0.25 default) and excludes generated/testdata fixtures.
        rules = specctl._EscalateRules(max_changed_lines=10)
        changes = (
            specctl._SliceChange(path="internal/desk/issue.go", status="A", lines=8),
            specctl._SliceChange(path="internal/desk/issue_test.go", status="A", lines=8),
            specctl._SliceChange(path="internal/desk/testdata/golden.json", status="A", lines=500),
        )
        # 8 prod + round(8 * 0.25) = 10 effective (within 10); testdata fixture = 0.
        self.assertEqual(specctl._escalation_findings(rules, changes), [])
        # Test bloat (900 test SLOC -> +225 effective) trips max_changed_lines at default 0.25 weight,
        # while test_weight=0.0 keeps pure production-only sizing available.
        bloated = (
            specctl._SliceChange(path="internal/desk/issue.go", status="A", lines=8),
            specctl._SliceChange(path="internal/desk/issue_test.go", status="A", lines=900),
            specctl._SliceChange(path="internal/desk/testdata/golden.json", status="A", lines=500),
        )
        self.assertEqual(specctl._escalation_findings(rules, bloated, test_weight=0.0), [])
        findings_bloat = specctl._escalation_findings(rules, bloated)
        self.assertEqual(findings_bloat[0][0], "size:233")
        over = (*changes, specctl._SliceChange(path="internal/desk/types.go", status="M", lines=5))
        findings = specctl._escalation_findings(rules, over)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0][0], "size:15")

        # 2. _SliceLedger.save() tolerates EROFS/EACCES/EPERM in read-only .git sandboxes.
        with tempfile.TemporaryDirectory() as tmp:
            ledger = specctl._SliceLedger(node_id="T-025", common_dir=pathlib.Path(tmp))
            with mock.patch.object(
                specctl, "atomic_write_text", side_effect=OSError(30, "Read-only file system")
            ):
                ledger.save()  # must not raise

        # 3. claim --create-worktrees rolls back dag.jsonl and surfaces git stderr on failure.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            orig_probe = specctl._git_probe

            def _fail_wt_add(r: pathlib.Path, args_list: Sequence[str]) -> tuple[int, str]:
                if args_list[:2] == ["worktree", "add"]:
                    return 255, "fatal: Read-only file system"
                return orig_probe(r, args_list)

            with mock.patch.object(specctl, "_git_probe", side_effect=_fail_wt_add):
                code, _, err = self._run(["claim", "--wave", "--create-worktrees", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("Read-only file system", err)
            self.assertEqual(self._dag(root)["T-001"]["status"], "pending")
            self.assertEqual(self._dag(root)["T-003"]["status"], "pending")

        # 4. cmd_land surfaces GATES failure reason when slice-check gates fail.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._set_gates(root, slice_gate_profile="fast", commands={"fast": ["false"], "test": ["true"]})
            self._git(root, "commit", "-qam", "configure failing fast gate")
            self._ok(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-001"
            (wt / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (wt / "src" / "auth" / "token.py").write_text("x = 1\n", encoding="utf-8")
            self._git(wt, "add", "src/auth/token.py")
            self._git(wt, "commit", "-q", "-m", "T-001: token")
            code, _, err = self._run(["land", "T-001", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("GATES:", err)

    def test_polyglot_implementer_rules_and_specialist_gates_match_targets_and_stages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._ok([
                "dag-add", "--id", "R-001", "--kind", "review",
                "--title", "Closeout review for auth",
                "--gov", "SPEC-0001",
                "--targets", "src/auth",
                "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "S-001", "--kind", "spec",
                "--title", "Refine auth spec",
                "--gov", "SPEC-0001",
                "--targets", "docs/specs/auth/spec.md",
                "--root", str(root),
            ])

            # 1. Polyglot implementer rules: shared core + path-scoped stack files.
            impl_dir = root / "docs" / "agents" / "implementer"
            impl_dir.mkdir(parents=True, exist_ok=True)
            (root / "docs" / "agents" / "implementer.md").write_text("# Shared rules\n", encoding="utf-8")
            (impl_dir / "backend.md").write_text(
                "---\ntriggers: [src/auth/**]\n---\n# Backend rules\n",
                encoding="utf-8",
            )
            (impl_dir / "web.md").write_text(
                "---\ntriggers:\n  - \"web/**\"\n---\n# Web rules\n",
                encoding="utf-8",
            )

            h_auth = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertIn("docs/agents/implementer.md, and docs/agents/implementer/backend.md", h_auth)
            self.assertNotIn("web.md", h_auth)

            # Unmatched target warns to load the matching coding guide.
            h_bill = self._ok(["brief", "T-003", "--handoff", "--root", str(root)])
            self.assertIn("docs/agents/implementer.md", h_bill)
            self.assertIn("no file under docs/agents/implementer/ matched these targets", h_bill)
            self.assertNotIn("backend.md", h_bill)

            # 2. Path- and stage-scoped domain specialist reviewer gates.
            gates_dir = root / "docs" / "agents" / "gates"
            gates_dir.mkdir(parents=True, exist_ok=True)
            (gates_dir / "auth-code.md").write_text(
                "---\nstages: [code-review]\ntriggers:\n  - \"src/auth/**\"\n---\n# Auth code gate\n",
                encoding="utf-8",
            )
            (gates_dir / "auth-spec.md").write_text(
                "---\nstages: [spec-review]\ntriggers:\n  - \"docs/specs/**\"\n---\n# Auth spec gate\n",
                encoding="utf-8",
            )
            (gates_dir / "dual.md").write_text(
                "---\ntriggers:\n  - \"src/auth/**\"\n  - \"docs/specs/**\"\n---\n# Dual gate\n",
                encoding="utf-8",
            )

            h_rev = self._ok(["brief", "R-001", "--handoff", "--root", str(root)])
            self.assertIn("Specialist gates (run on a heavy-tier model):", h_rev)
            self.assertIn("docs/agents/gates/auth-code.md", h_rev)
            self.assertIn("docs/agents/gates/dual.md", h_rev)
            self.assertNotIn("auth-spec.md", h_rev)

            h_spec = self._ok(["brief", "S-001", "--handoff", "--root", str(root)])
            self.assertIn("Specialist gates (run on a heavy-tier model):", h_spec)
            self.assertIn("docs/agents/gates/auth-spec.md", h_spec)
            self.assertIn("docs/agents/gates/dual.md", h_spec)
            self.assertNotIn("auth-code.md", h_spec)

    def test_anticheat_scan_loop_doctor_compact_digest_and_outcome_contract(self) -> None:
        # 1. Compact failure output preserves head and tail with omission marker.
        long_out = ("HEADER_ERROR\n" + "x" * 900 + "\nFAIL: TestFinalCheck")
        compact = specctl._compact_failure_output(long_out, "", max_chars=200)
        self.assertIn("HEADER_ERROR", compact)
        self.assertIn("FAIL: TestFinalCheck", compact)
        self.assertIn("chars omitted", compact)

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            (root / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (root / "src" / "auth" / "test_token.py").write_text(
                "def test_keep():\n    assert True\n\ndef test_edit():\n    assert True\n",
                encoding="utf-8",
            )
            self._git(root, "add", "src/auth/test_token.py")
            self._git(root, "commit", "-q", "-m", "seed auth tests")
            base = self._git(root, "rev-parse", "HEAD").strip()

            # 2. Handoff includes explicit 5-value Outcome contract.
            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertIn("Outcome: READY | SPLIT | ESCALATE_SPEC | ESCALATE_SCOPE | ESCALATE_STUCK", handoff)

            # 3. Anti-cheat catches lint suppression, skipped test, and deleted test (ignores docs).
            self._ok(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-001"
            (wt / "src" / "auth" / "token.py").write_text("x = 1  # type: ignore\n", encoding="utf-8")
            (wt / "src" / "auth" / "test_token.py").write_text(
                "@pytest.mark.skip\ndef test_edit():\n    assert 1 == 1\n",
                encoding="utf-8",
            )
            (wt / "README.md").write_text("Never add //nolint or # type: ignore.\n", encoding="utf-8")
            self._git(wt, "add", "src/auth/token.py", "src/auth/test_token.py", "README.md")
            self._git(wt, "commit", "-q", "-m", "T-001: trigger anti-cheat")

            code, out, _ = self._run([
                "slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--root", str(root), "--json"
            ])
            self.assertEqual(code, 1)
            report = json.loads(out)
            esc_keys = {e["finding"]: e["message"] for e in report["escalations"]}
            self.assertIn("anticheat:src/auth/token.py", esc_keys)
            self.assertIn("lint/type suppression", esc_keys["anticheat:src/auth/token.py"])
            self.assertIn("anticheat:src/auth/test_token.py", esc_keys)
            self.assertIn("skipped test", esc_keys["anticheat:src/auth/test_token.py"])
            self.assertIn("deleted test(s): test_keep", esc_keys["anticheat:src/auth/test_token.py"])
            self.assertNotIn("anticheat:README.md", esc_keys)

            # Explicit approval clears anti-cheat escalation cleanly.
            self._ok([
                "slice-check", "T-001", "--base", base, "--head", "slice/T-001",
                "--approve-escalations", "User approved temporary suppression", "--root", str(root),
            ])

            # 4. Loop Doctor flags orphaned worktree, leftover slice branch, and missing implementer.md.
            self._ok(["transition", "T-001", "done", "--root", str(root)])
            self._ok([
                "dag-add", "--id", "B-001", "--kind", "brake", "--title", "Wire gates",
                "--gov", "SPEC-0001", "--root", str(root),
            ])
            self._ok(["transition", "B-001", "in_progress", "--root", str(root)])
            self._ok(["transition", "B-001", "done", "--root", str(root)])
            rc_doc = json.loads(self._ok(["repo-check", "--stage", "worktree", "--root", str(root), "--json"]))
            self.assertTrue(rc_doc["ready"])
            warnings_joined = "\n".join(rc_doc.get("warnings", []))
            self.assertIn("orphaned worktree .worktrees/T-001", warnings_joined)
            self.assertIn("leftover branch 'slice/T-001'", warnings_joined)
            self.assertIn("no docs/agents/implementer.md found after brake", warnings_joined)

    def test_land_dry_run_prints_blocking_issues_and_narrow_wave_beats_wide_bottleneck(self) -> None:
        # 1. Narrower-target nodes at equal priority/milestone beat wide bottleneck nodes in waves.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._ok([
                "dag-add", "--id", "T-041", "--kind", "code", "--title", "Wide bottleneck",
                "--gov", "REQ-0001", "--targets", "src/a,src/b,src/c,src/d", "--milestone", "m1",
                "--priority", "1", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-042", "--kind", "code", "--title", "Narrow slice A",
                "--gov", "REQ-0001", "--targets", "src/a,src/b", "--milestone", "m1",
                "--priority", "1", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-045", "--kind", "code", "--title", "Narrow slice C",
                "--gov", "REQ-0001", "--targets", "src/c", "--milestone", "m1",
                "--priority", "1", "--root", str(root),
            ])
            wave = json.loads(self._ok(["next", "--wave", "--milestone", "m1", "--root", str(root), "--json"]))
            self.assertEqual([n["id"] for n in wave["nodes"]], ["T-042", "T-045"])

        # 2. land --dry-run human output prints production line count and BLOCKING reasons.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._sliced_repo(root)
            self._set_gates(root, escalate={"max_changed_lines": 5}, commands={"test": ["true"]})
            self._git(root, "commit", "-qam", "set tight max_changed_lines")
            self._ok(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-001"
            (wt / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (wt / "src" / "auth" / "token.py").write_text("a=1\nb=2\nc=3\nd=4\ne=5\nf=6\n", encoding="utf-8")
            (wt / "src" / "auth" / "test_token.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
            self._git(wt, "add", "src/auth/token.py", "src/auth/test_token.py")
            self._git(wt, "commit", "-q", "-m", "T-001: over escalation cap")
            code, out, _ = self._run(["land", "T-001", "--dry-run", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("would block", out)
            self.assertIn("6 prod + 2 test SLOC × 0.25 = 6 effective", out)
            self.assertIn("BLOCKING", out)
            self.assertIn("exceed escalate.max_changed_lines (5)", out)

    def test_readable_suffixed_dag_node_ids_are_concise_and_monotonic(self) -> None:
        self.assertEqual(
            specctl._next_dag_id(["T-047"], specctl.NodeKind.CODE, "Implement escalate and issue_ruling transitions"),
            "T-048-escalate-issue-ruling",
        )
        self.assertEqual(
            specctl._next_dag_id(
                ["T-047", "T-048-escalate-issue-ruling"],
                specctl.NodeKind.CODE,
                "Implement CheckQuote, cited findings and stances",
            ),
            "T-049-checkquote-cited",
        )
        self.assertEqual(
            specctl._next_dag_id(
                [], specctl.NodeKind.REVIEW, "Closeout review and traceability audit for SPEC-0001 and SPEC-0002"
            ),
            "R-001-spec-0001-0002",
        )
        self.assertEqual(
            specctl._next_dag_id([], specctl.NodeKind.FORMAL, "Model lease fencing in Quint"),
            "M-001-lease-fencing-quint",
        )
        self.assertEqual(specctl._next_dag_id([], specctl.NodeKind.CODE, "!!!"), "T-001")
        for sample in (
            specctl._next_dag_id(["T-999"], specctl.NodeKind.CODE, "Superlongidentifiernamewithmanycharacters"),
            specctl._next_dag_id([], specctl.NodeKind.BRAKE, "Verify gates.json, worktree ignore rules and guardrails"),
        ):
            self.assertLessEqual(len(sample), 32)
            self.assertIsNotNone(specctl._LEDGER_ID_RE.fullmatch(sample), sample)

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            added = json.loads(self._ok([
                "dag-add", "--kind", "code", "--title", "Implement quote verification",
                "--gov", "REQ-0001", "--targets", "src/quote.py", "--root", str(root), "--json",
            ]))
            self.assertEqual(added["node"]["id"], "T-004-quote-verification")
            st_human = self._ok(["status", "--root", str(root)])
            self.assertIn("T-001 (Slice T-001)", st_human)
            code, _, err = self._run([
                "dag-add", "--id", "bad/id", "--kind", "code", "--title", "Bad ID", "--root", str(root),
            ])
            self.assertEqual(code, 2)
            self.assertIn("invalid DAG node ID", err)

    def test_claim_review_without_create_worktrees_uses_in_place_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._dispatch_workspace(root)
            self._ok([
                "dag-add", "--id", "R-001", "--kind", "review",
                "--title", "Closeout review for SPEC-0001",
                "--gov", "SPEC-0001", "--targets", "src/a.py", "--root", str(root),
            ])
            claimed = json.loads(self._ok(["claim", "R-001", "--root", str(root), "--json"]))
            row = claimed["claimed"][0]
            self.assertEqual(row["id"], "R-001")
            self.assertEqual(row["mode"], "in_place")
            self.assertIn("brief R-001 --root", row["brief_cmd"])
            self.assertNotIn("worktree", row)
            self.assertNotIn("branch", row)
            self.assertNotIn("prompt", row)

    def test_hardened_brake_warnings_arch_allow_anticheat_and_review_coverage_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._git(root, "init", "-q", "-b", "main")
            self._approved_workspace(root, ("auth", "standard"))
            spec_p = root / "docs" / "specs" / "auth" / "spec.md"
            spec_p.write_text(spec_p.read_text(encoding="utf-8").replace("track: lean", "track: hardened"), encoding="utf-8")
            (root / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts" / "deploy.sh").write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
            (root / "docs" / "gates.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "enforce_on_done": False,
                    "verify_specs": False,
                    "commands": {"fast": ["true"], "lint": [], "typecheck": [], "test": [], "coverage": []},
                }) + "\n",
                encoding="utf-8",
            )
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "baseline")
            rc_brake = json.loads(self._ok(["repo-check", "--stage", "brake", "--root", str(root), "--json"]))
            warns = "\n".join(rc_brake.get("warnings", []))
            self.assertIn("commands.coverage", warns)
            self.assertIn("scripts/", warns)

            # Anti-cheat flags custom //arch:allow and nosec bypasses added in a slice diff.
            self._ok([
                "dag-add", "--id", "T-001", "--kind", "code", "--title", "Add parser",
                "--gov", "REQ-auth-0001", "--targets", "src/p.go", "--root", str(root),
            ])
            (root / "src").mkdir(exist_ok=True)
            (root / "src" / "p.go").write_text("package p\n", encoding="utf-8")
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "ready")
            base_sha = self._git(root, "rev-parse", "HEAD").strip()
            self._ok(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-001"
            (wt / "src" / "p.go").write_text(
                "package p\n//arch:allow raw-open\n// #nosec G304\nfunc f() bool { return testing.Testing() }\n",
                encoding="utf-8",
            )
            self._git(wt, "add", "src/p.go")
            self._git(wt, "commit", "-q", "-m", "T-001: bypass arch (REQ-auth-0001)")
            code, out, _ = self._run([
                "slice-check", "T-001", "--base", base_sha, "--head", "slice/T-001",
                "--worktree", str(wt), "--root", str(root), "--json",
            ])
            self.assertEqual(code, 1)
            rep = json.loads(out)
            msgs = " ".join(i["message"] for i in rep["issues"])
            self.assertIn("arch:allow", msgs)
            self.assertIn("nosec", msgs)
            self.assertIn("test-mode hook in production code", msgs)

            # Review transition warns when governing spec still has uncovered items.
            self._ok([
                "dag-add", "--id", "R-001", "--kind", "review", "--title", "Closeout auth",
                "--gov", "SPEC-0001", "--targets", "src/p.go", "--root", str(root),
            ])
            self._ok(["transition", "R-001", "in_progress", "--root", str(root)])
            code_r, out_r, err_r = self._run(["transition", "R-001", "done", "--root", str(root), "--json"])
            self.assertEqual(code_r, 0, err_r)
            self.assertIn("still has", err_r)
            payload_r = json.loads(out_r)
            self.assertIn("SPEC-0001", payload_r.get("coverage_gaps", {}))

    def test_cpm_ordering_wip_cap_milestones_stale_claims_and_waivers_due(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._git(root, "init", "-q", "-b", "main")
            self._approved_workspace(root, ("auth", "standard"))
            (root / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
            (root / "docs" / "gates.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "enforce_on_done": False,
                    "verify_specs": False,
                    "max_parallel_slices": 2,
                    "commands": {"fast": ["true"], "lint": [], "typecheck": [], "test": []},
                }) + "\n",
                encoding="utf-8",
            )
            # T-001 has no children; T-002 anchors a 3-node critical chain T-002 -> T-004 -> T-005;
            # T-003 is also a leaf. At equal priority/milestone, CPM must rank T-002 first!
            self._ok([
                "dag-add", "--id", "T-001", "--kind", "code", "--title", "Leaf one",
                "--milestone", "m1", "--targets", "src/a.py", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-002", "--kind", "code", "--title", "Critical head",
                "--milestone", "m1", "--targets", "src/b.py", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-003", "--kind", "code", "--title", "Leaf two",
                "--milestone", "m1", "--targets", "src/c.py", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-004", "--kind", "code", "--title", "Critical mid",
                "--milestone", "m1", "--blocked-by", "T-002", "--targets", "src/d.py", "--root", str(root),
            ])
            self._ok([
                "dag-add", "--id", "T-005", "--kind", "code", "--title", "Critical tail",
                "--milestone", "m1", "--blocked-by", "T-004", "--targets", "src/e.py", "--root", str(root),
            ])
            # Add an upcoming waiver due in 5 days so status surfaces it.
            soon = (dt.datetime.now(dt.UTC).date() + dt.timedelta(days=5)).isoformat()
            self._ok([
                "decide", "--title", "Temp waiver", "--problem", "p", "--decision", "d",
                "--rejected", "r", "--cost", "c", "--status", "accepted",
                "--revisit-by", soon, "--no-cascade", "--root", str(root),
            ])
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "baseline")

            # Ready ordering puts T-002 (depth 3) ahead of T-001 and T-003 (depth 1).
            nxt = json.loads(self._ok(["next", "--root", str(root), "--json"]))
            self.assertEqual([n["id"] for n in nxt["nodes"]], ["T-002", "T-001", "T-003"])

            # claim --wave honors max_parallel_slices=2: claims T-002 and T-001, leaves T-003 waiting.
            claimed = json.loads(self._ok(["claim", "--wave", "--root", str(root), "--json"]))
            self.assertEqual([c["id"] for c in claimed["claimed"]], ["T-002", "T-001"])

            # A second claim --wave while 2/2 are in progress claims 0 (WIP cap reached).
            code_wip, out_wip, err_wip = self._run(["claim", "--wave", "--root", str(root), "--json"])
            self.assertEqual(code_wip, 0)
            self.assertEqual(json.loads(out_wip)["claimed"], [])
            self.assertIn("WIP cap reached (2/2", err_wip)

            # Backdate T-002's claimed_at by 3 hours to trigger stale-claim detection.
            dag_p = root / "docs" / "dag.jsonl"
            old_ts = (dt.datetime.now(dt.UTC) - dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%MZ")
            rows = [json.loads(ln) for ln in dag_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
            for r in rows:
                if r["id"] == "T-002":
                    r["claimed_at"] = old_ts
            dag_p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

            st_json = json.loads(self._ok(["status", "--root", str(root), "--json"]))
            self.assertEqual(st_json["milestones"]["m1"], {"done": 0, "in_progress": 2, "blocked": 0, "total": 5})
            self.assertEqual(st_json["critical_path"]["nodes"], ["T-002", "T-004", "T-005"])
            self.assertEqual([s["id"] for s in st_json["stale_claims"]], ["T-002"])
            self.assertEqual([w["revisit_by"] for w in st_json["expiring_waivers"]], [soon])

            st_human = self._ok(["status", "--root", str(root)])
            self.assertIn("Milestones: m1 0/5 done (2 in progress)", st_human)
            self.assertIn("Critical path (3): T-002 -> T-004 -> T-005", st_human)
            self.assertIn("Stale claims: T-002", st_human)
            self.assertIn("Waivers due:", st_human)

    def test_stop_cord_allows_escalate_and_split_and_repo_check_detects_interrupted_ops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            self._ok(["claim", "T-003", "--create-worktrees", "--root", str(root)])
            wt = root / ".worktrees" / "T-003"
            (wt / "src").mkdir(exist_ok=True)
            (wt / "src" / "billing.py").write_text("x = 1\n", encoding="utf-8")
            self._git(wt, "add", "src/billing.py")
            self._git(wt, "commit", "-q", "-m", "T-003: add billing")
            # Dirty file in worktree would normally trigger stop-cord block, but ESCALATE_* / SPLIT pass through.
            (wt / "loose.txt").write_text("wip\n", encoding="utf-8")
            for outcome in ("ESCALATE_SPEC", "ESCALATE_SCOPE", "ESCALATE_STUCK", "SPLIT"):
                payload = {
                    "cwd": str(root),
                    "hook_event_name": "SubagentStop",
                    "last_assistant_message": f"Node: T-003\nOutcome: {outcome}\nNeeds human choice.",
                }
                with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
                    code, out, _ = self._run(["stop-cord"])
                self.assertEqual((code, out), (0, ""), outcome)
            (wt / "loose.txt").unlink()

            # Simulate an interrupted rebase inside .worktrees/T-003 AND an already-merged slice branch.
            self._git(root, "merge", "--ff-only", "slice/T-003")
            gd = specctl._git_dir_for_worktree(wt)
            self.assertIsNotNone(gd)
            assert gd is not None
            (gd / "rebase-merge").mkdir()
            rc_wt = json.loads(self._ok(["repo-check", "--stage", "worktree", "--root", str(root), "--json"]))
            warns = "\n".join(rc_wt.get("warnings", []))
            self.assertIn("interrupted git rebase in .worktrees/T-003", warns)
            self.assertIn("slice/T-003 appears already merged into HEAD", warns)

    def test_handoff_scoping_note_split_gov_warning_and_bare_id_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            # Bare numeric --id on creation prints a descriptive-ID hint in human mode.
            code, _, err = self._run([
                "dag-add", "--id", "T-050", "--kind", "code", "--title", "Implement review views",
                "--gov", "REQ-auth-0001,REQ-auth-0002", "--targets", "src/views.py", "--root", str(root),
            ])
            self.assertEqual(code, 0)
            self.assertIn("omit --id on new nodes", err)

            # Omitting --id generates a descriptive ID without the hint.
            code_auto, out_auto, err_auto = self._run([
                "dag-add", "--kind", "code", "--title", "Implement audit export",
                "--gov", "REQ-auth-0001", "--targets", "src/export.py", "--root", str(root),
            ])
            self.assertEqual(code_auto, 0)
            self.assertIn("T-051-audit-export", out_auto)
            self.assertNotIn("omit --id", err_auto)

            # Without substantive notes, brief --handoff omits Scope note (even after claiming).
            self._ok(["claim", "T-050", "--root", str(root)])
            handoff_plain = self._ok(["brief", "T-050", "--handoff", "--root", str(root)])
            self.assertNotIn("Scope note:", handoff_plain)

            # Updating with a split note without narrowing --gov emits a warning AND surfaces Scope note in handoff.
            code_upd, _, err_upd = self._run([
                "dag-add", "--id", "T-050", "--update",
                "--note", "Wave engine moved to T-051; keep only pure view formatting (~250 prod lines).",
                "--root", str(root),
            ])
            self.assertEqual(code_upd, 0)
            self.assertIn("note mentions a split, but --gov was not narrowed", err_upd)

            handoff_noted = self._ok(["brief", "T-050", "--handoff", "--root", str(root)])
            self.assertIn("Scope note: Wave engine moved to T-051; keep only pure view formatting", handoff_noted)

            # Narrowing --gov alongside a split note does NOT warn.
            code_upd2, _, err_upd2 = self._run([
                "dag-add", "--id", "T-050", "--update",
                "--gov", "REQ-auth-0001",
                "--note", "Split into 2 slices: pure view formatting only.",
                "--root", str(root),
            ])
            self.assertEqual(code_upd2, 0)
            self.assertNotIn("--gov was not narrowed", err_upd2)

            # Adding a cross-slice handoff note preserves earlier substantive scoping notes in order.
            code_upd3, _, _ = self._run([
                "dag-add", "--id", "T-050", "--update",
                "--note", "From T-051: ParseDagJSONL defaults absent priority to 1.",
                "--root", str(root),
            ])
            self.assertEqual(code_upd3, 0)

            handoff_multi = self._ok(["brief", "T-050", "--handoff", "--root", str(root)])
            self.assertIn("Scope notes:", handoff_multi)
            self.assertIn("- Wave engine moved to T-051; keep only pure view formatting (~250 prod lines).", handoff_multi)
            self.assertIn("- Split into 2 slices: pure view formatting only.", handoff_multi)
            self.assertIn("- From T-051: ParseDagJSONL defaults absent priority to 1.", handoff_multi)
            self.assertNotIn("dag-add --update changed", handoff_multi)
            self.assertNotIn("claimed by", handoff_multi)
            self.assertLess(
                handoff_multi.index("Wave engine moved to T-051"),
                handoff_multi.index("From T-051: ParseDagJSONL"),
            )

    def test_missing_gate_binary_does_not_count_as_gate_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            self._set_gates(root, commands={"lint": ["nonexistent_tool_xyz_999 --check"], "test": []})
            self._git(root, "add", "docs/gates.json")
            self._git(root, "commit", "-q", "-m", "wire missing gate binary")

            self._ok(["transition", "T-003", "in_progress", "--root", str(root)])
            code, _, err = self._run(["transition", "T-003", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(code, 1)
            self.assertIn("not found on PATH", err)
            self.assertIn("not counted as a code gate failure", err)
            nodes = specctl.load_dag_nodes(root, root / "docs")
            t3 = next(n for n in nodes if n.node_id == "T-003")
            self.assertEqual(t3.gate_failures, 0)

            # Contrast: a real non-zero exit DOES increment gate_failures.
            self._set_gates(root, commands={"lint": [f"{sys.executable} -c 'import sys; sys.exit(2)'"], "test": []})
            code2, _, _ = self._run(["transition", "T-003", "done", "--run-gates", "--root", str(root)])
            self.assertEqual(code2, 1)
            nodes2 = specctl.load_dag_nodes(root, root / "docs")
            t3_after = next(n for n in nodes2 if n.node_id == "T-003")
            self.assertEqual(t3_after.gate_failures, 1)

    def test_effective_sloc_excludes_comments_blanks_and_discounts_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            base = self._sliced_repo(root)  # slice_line_budget=20
            self._ok([
                "dag-add", "--id", "T-001", "--update",
                "--targets", "src/auth/token.py,src/auth/guard.go",
                "--root", str(root),
            ])
            self._claim(root, "--count", "1")

            py_src = (
                '"""Module docstring.\n'
                "Second docstring line.\n"
                '"""\n'
                "\n"
                "# Governing: SPEC-0001, REQ-auth-0001\n"
                "def check(v: int) -> bool:\n"
                '    """Single-line docstring."""\n'
                "    # explain guard\n"
                "    return v > 0  # inline comment still counts as code\n"
            )  # 2 code lines out of 9 raw lines
            go_src = (
                "// Package auth verifies tokens.\n"
                "// Governing: SPEC-0001, REQ-auth-0001\n"
                "package auth\n"
                "\n"
                "/*\n"
                " * Multi-line block comment.\n"
                " */\n"
                "func Valid(x int) bool {\n"
                "    /* inline block */ return x > 0 // trailing comment\n"
                "}\n"
            )  # 4 code lines out of 10 raw lines
            test_src = (
                "# Test file header comment\n\n"
                + "".join(f"# comment {i}\ndef test_case_{i}():\n    assert True\n\n" for i in range(10))
            )  # 20 code lines out of 42 raw lines (discounted at 0.25 -> 5 effective)

            self._commit_on(
                root,
                base,
                "slice/T-001",
                {
                    "src/auth/token.py": py_src,
                    "src/auth/guard.go": go_src,
                    "tests/test_token.py": test_src,
                },
                "T-001: add token and guard with comments (REQ-auth-0001)",
            )
            rep = json.loads(
                self._ok(["slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--root", str(root), "--json"])
            )
            self.assertEqual(rep["changed_lines"], 61)
            self.assertEqual(rep["prod_code_lines"], 6)
            self.assertEqual(rep["test_code_lines"], 20)
            self.assertEqual(rep["effective_lines"], 11)  # 6 + round(20 * 0.25)
            self.assertEqual(rep["issues"], [])

            # Raising test_line_weight to 1.0 makes 6 + 20 = 26 > 20 and triggers the budget warning.
            self._set_gates(root, test_line_weight=1.0)
            rep_full = json.loads(
                self._ok(["slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--root", str(root), "--json"])
            )
            self.assertEqual(rep_full["effective_lines"], 26)
            self.assertTrue(any("exceed the 20-line slice budget" in i["message"] for i in rep_full["issues"]))

            # Invalid test_line_weight raises a clear usage error.
            for bad_weight in (-0.1, 1.5, True, "0.25"):
                self._set_gates(root, test_line_weight=bad_weight)
                code_bad, _, err_bad = self._run(
                    ["slice-check", "T-001", "--base", base, "--head", "slice/T-001", "--root", str(root)]
                )
                self.assertEqual(code_bad, 2)
                self.assertIn("test_line_weight must be a number between 0.0 and 1.0", err_bad)

    def test_claim_create_worktrees_refuses_dirty_integration_and_brake_warns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            # Dirtying a tracked file outside DAG bookkeeping triggers a brake warning and blocks
            # claim --create-worktrees without mutating dag.jsonl or creating a worktree.
            gates_path = root / "docs" / "gates.json"
            gates_path.write_text(gates_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            rc_brake = json.loads(self._ok(["repo-check", "--stage", "brake", "--root", str(root), "--json"]))
            self.assertTrue(any("docs/gates.json" in w for w in rc_brake.get("warnings", [])))

            code, _, err = self._run(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn("uncommitted tracked changes (docs/gates.json)", err)
            self.assertFalse((root / ".worktrees" / "T-001").exists())
            t1 = next(n for n in specctl.load_dag_nodes(root, root / "docs") if n.node_id == "T-001")
            self.assertEqual(t1.status, specctl.NodeStatus.PENDING)

            # Committing the integration edit allows claim --create-worktrees; dirty dag.jsonl alone is fine.
            self._git(root, "add", "docs/gates.json")
            self._git(root, "commit", "-q", "-m", "update gates")
            self._ok(["claim", "T-001", "--create-worktrees", "--root", str(root)])
            self.assertTrue((root / ".worktrees" / "T-001").exists())

    def test_governing_comment_anchored_ignores_string_literals_and_accepts_doc_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            (root / "src" / "auth").mkdir(parents=True, exist_ok=True)
            (root / "src" / "auth" / "scanner.go").write_text(
                "package auth\n"
                "// Governing: REQ-auth-0001\n"
                "/// Governing: SPEC-0001\n"
                "//! Governing: INV-auth-0001\n"
                'var fake = "// Governing: REQ-ghost-9999"\n'
                'var fakePy = "# Governing: REQ-ghost-8888"\n',
                encoding="utf-8",
            )
            (root / "tests").mkdir(exist_ok=True)
            (root / "tests" / "scanner_test.go").write_text(
                "package auth\n"
                "// Covers REQ-auth-0001 and INV-auth-0001\n"
                'const fixture = "// Governing: REQ-nonexistent-0001"\n',
                encoding="utf-8",
            )
            sites = specctl.scan_governing_comments(root, root / "docs")
            found_ids = {cid for site in sites for cid in site.ids}
            self.assertIn("REQ-auth-0001", found_ids)
            self.assertIn("SPEC-0001", found_ids)
            self.assertIn("INV-auth-0001", found_ids)
            self.assertNotIn("REQ-ghost-9999", found_ids)
            self.assertNotIn("REQ-ghost-8888", found_ids)
            self.assertNotIn("REQ-nonexistent-0001", found_ids)
            # Strict verify passes with zero SP007 false positives on fixture strings.
            code, _, err = self._run(["verify", "--strict", "--root", str(root)])
            self.assertEqual(code, 0, err)

    def test_doc_proliferation_warnings_on_implementer_spec_and_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "repo"
            root.mkdir()
            self._sliced_repo(root)
            # Small docs emit zero proliferation warnings.
            rc_clean = json.loads(self._ok(["repo-check", "--stage", "brake", "--root", str(root), "--json"]))
            clean_warns = "\n".join(rc_clean.get("warnings", []))
            self.assertNotIn("non-blank lines", clean_warns)

            # Oversized implementer.md, polyglot stack rule, spec.md, and DECISIONS.md each warn
            # without breaking verify --strict.
            impl_dir = root / "docs" / "agents" / "implementer"
            impl_dir.mkdir(parents=True, exist_ok=True)
            (root / "docs" / "agents" / "implementer.md").write_text(
                "# Core rules\n" + "".join(f"- rule {i}\n" for i in range(40)),
                encoding="utf-8",
            )
            (impl_dir / "rust.md").write_text(
                "---\ntriggers: ['src/**']\n---\n" + "".join(f"- rust rule {i}\n" for i in range(55)),
                encoding="utf-8",
            )
            spec_p = root / "docs" / "specs" / "auth" / "spec.md"
            spec_p.write_text(
                spec_p.read_text(encoding="utf-8") + "\n" + "".join(f"Detail line {i}.\n" for i in range(605)),
                encoding="utf-8",
            )
            dec_p = root / "docs" / "DECISIONS.md"
            dec_p.write_text(
                dec_p.read_text(encoding="utf-8") + "\n" + "".join(f"Context line {i}.\n" for i in range(455)),
                encoding="utf-8",
            )

            rc_bloated = json.loads(self._ok(["repo-check", "--stage", "brake", "--root", str(root), "--json"]))
            warns = "\n".join(rc_bloated.get("warnings", []))
            self.assertIn("docs/agents/implementer.md", warns)
            self.assertIn("budget 35", warns)
            self.assertIn("docs/agents/implementer/rust.md", warns)
            self.assertIn("budget 50", warns)
            self.assertIn("docs/specs/auth/spec.md", warns)
            self.assertIn("docs/DECISIONS.md", warns)
            # Must stay non-blocking for verify --strict.
            code, _, err = self._run(["verify", "--strict", "--root", str(root)])
            self.assertEqual(code, 0, err)


class SpecctlLeanCeremonyTests(WorkspaceTestCase):
    """Size budget at `ack`, full gates on a spec's last slice, clip pointers, clarification guard, archive."""

    _DECIDE_TAIL = ["--problem", "p", "--decision", "d", "--rejected", "r", "--status", "accepted", "--no-cascade"]

    def _draft_auth(self, root: pathlib.Path, extra: str) -> pathlib.Path:
        """init, draft a lean auth spec with `extra` appended, and accept DEC-0001; return the spec path."""
        self._ok(["init", "--root", str(root)])
        self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
        sp = root / "docs" / "specs" / "auth" / "spec.md"
        sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, "") + "\n" + extra, encoding="utf-8")
        accept_blueprint(root)
        return sp

    def test_ack_enforces_the_track_size_budget_and_records_a_waiver(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            rules = "".join(
                f"- Rule {i} (REQ-auth-{i:04d}): When called, the module must return rule {i}.\n" for i in range(2, 15)
            )
            sp = self._draft_auth(root, rules)
            ack = ["ack", "SPEC-0001", "--promote-status", "approved", "--root", str(root)]
            code, _, err = self._run(ack)
            self.assertEqual(code, 2)
            self.assertIn("15 REQ/INV items exceed the lean budget (120 lines, 12 items)", err)
            self.assertIn("--allow-oversize", err)
            self.assertIn("status: draft", sp.read_text(encoding="utf-8"))

            self._ok([*ack, "--allow-oversize", "one seam: user accepted"])
            text = sp.read_text(encoding="utf-8")
            self.assertIn("status: approved", text)
            self.assertIn('15 items: one seam: user accepted"', text)

            # The waiver covers the accepted size and smaller, not growth.
            def overrun() -> str:
                doc = next(d for d in specctl.load_all_specs(root, root / "docs") if d.doc_id == "SPEC-0001")
                return specctl._size_overrun(root, doc)

            self.assertEqual(overrun(), "")
            sp.write_text(text + "- Rule 15 (REQ-auth-0015): When called, the module must return rule 15.\n",
                          encoding="utf-8")
            self.assertIn("16 REQ/INV items", overrun())

    def test_last_slice_of_a_spec_without_a_review_node_runs_the_full_profile(self) -> None:
        def gates_run(root: pathlib.Path, node_id: str) -> list[str]:
            out = self._ok(["transition", node_id, "done", "--run-gates", "--root", str(root), "--json"])
            return cast(list[str], json.loads(out)["gates_run"])

        def two_slices(root: pathlib.Path) -> None:
            self._approved_workspace(root, ("auth", "standard"))
            for nid, gov in (("T-001", "REQ-auth-0001"), ("T-002", "INV-auth-0001")):
                self._ok(["dag-add", "--id", nid, "--kind", "code", "--title", f"Slice {nid}",
                          "--gov", gov, "--targets", f"src/{nid}.py", "--root", str(root)])
                self._ok(["transition", nid, "in_progress", "--root", str(root)])
            self._set_gates(root, slice_gate_profile="fast", commands={"fast": ["true"], "test": ["true"]})

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            two_slices(root)
            self.assertNotIn("test", gates_run(root, "T-001"))
            last = gates_run(root, "T-002")
            self.assertIn("fast", last)
            self.assertIn("test", last)

        # A review node closes the spec with the full profile, so the last slice stays fast.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            two_slices(root)
            self._ok(["dag-add", "--id", "R-001", "--kind", "review", "--title", "Close auth",
                      "--gov", "SPEC-0001", "--blocked-by", "T-002", "--root", str(root)])
            self.assertNotIn("test", gates_run(root, "T-001"))
            self.assertNotIn("test", gates_run(root, "T-002"))

    def test_handoff_points_at_the_spec_when_it_clips_an_item(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            long_rule = "When called, the module must " + "check the session token and " * 20 + "answer."
            rules = f"- Long rule (REQ-auth-0002): {long_rule}\n" + "".join(
                f"- Rule {i} (REQ-auth-{i:04d}): When called, the module must return rule {i}.\n" for i in range(3, 6)
            )
            self._draft_auth(root, rules)
            self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])
            self._ok(["dag-add", "--id", "T-001", "--kind", "code", "--title", "Auth", "--gov", "SPEC-0001",
                      "--targets", "src/auth.py", "--root", str(root)])
            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            clipped = [ln for ln in handoff.splitlines() if "(clipped: read docs/specs/auth/spec.md:" in ln]
            self.assertEqual(len(clipped), 1, msg=handoff)
            self.assertTrue(clipped[0].startswith("- REQ-auth-0002: "), msg=clipped[0])

    def test_self_accepted_clarification_must_not_change_a_must_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._git(root, "init", "-b", "main")
            self._approved_workspace(root, ("auth", "standard"))
            self._git(root, "add", "-A")
            self._git(root, "commit", "-q", "-m", "baseline")
            sp = root / "docs" / "specs" / "auth" / "spec.md"
            text = sp.read_text(encoding="utf-8")
            clarify = ["decide", "--title", "Clarify", "--trigger", "clarification", *self._DECIDE_TAIL,
                       "--root", str(root)]

            sp.write_text(text.replace("inputs within 50 ms.", "inputs within 500 ms."), encoding="utf-8")
            code, _, err = self._run(clarify)
            self.assertEqual(code, 2)
            self.assertIn("changes normative text: REQ-auth-0001", err)
            # The user can still accept the same change: a proposed DEC is not refused.
            self._ok(["decide", "--title", "Loosen", "--trigger", "clarification", "--problem", "p",
                      "--decision", "d", "--rejected", "r", "--root", str(root)])

            # Prose outside the `must` sentences is free to change.
            sp.write_text(text.replace("Reject 100% of", "Reject all"), encoding="utf-8")
            self._ok(clarify)

    def test_archive_decisions_moves_retired_entries_and_keeps_their_ids_known(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._approved_workspace(root, ("auth", "standard"))
            self._ok(["decide", "--title", "Use polling", *self._DECIDE_TAIL, "--root", str(root)])
            self._ok(["decide", "--title", "Use a broker", "--supersedes", "DEC-0002", *self._DECIDE_TAIL,
                      "--root", str(root)])
            res = json.loads(self._ok(["archive-decisions", "--root", str(root), "--json"]))
            self.assertEqual((res["archived"], res["archive"]), (["DEC-0002"], "docs/DECISIONS-ARCHIVE.md"))
            log = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
            self.assertNotIn("## DEC-0002", log)
            self.assertIn("## DEC-0003", log)
            self.assertIn("## DEC-0002: Use polling", (root / "docs" / res_name(res)).read_text(encoding="utf-8"))

            # The archived ID still resolves (DEC-0003 supersedes it) and is never reused.
            code, out, _ = self._run(["verify", "--strict", "--root", str(root), "--json"])
            self.assertEqual(code, 0, msg=out)
            new = json.loads(self._ok(["decide", "--title", "Next", *self._DECIDE_TAIL, "--root", str(root), "--json"]))
            self.assertEqual(new["dec_id"], "DEC-0004")
            again = json.loads(self._ok(["archive-decisions", "--root", str(root), "--json"]))
            self.assertEqual(again["archived"], [])


class SpecctlHandoffFocusTests(WorkspaceTestCase):
    """A handoff shows the node's own items, its latest note whole, and its own decisions first."""

    _ACCEPTED = ["--problem", "p", "--decision", "d", "--rejected", "r", "--status", "accepted", "--no-cascade"]

    def _auth_with_rules(self, root: pathlib.Path) -> None:
        """Approve a lean auth spec holding REQ-auth-0001 to REQ-auth-0004, INV-auth-0001 and ASM-auth-0001."""
        self._ok(["init", "--root", str(root)])
        self._ok(["spec-new", "auth", "--title", "Session tokens", "--root", str(root)])
        sp = root / "docs" / "specs" / "auth" / "spec.md"
        rules = "".join(
            f"- Rule {i} (REQ-auth-{i:04d}): When called, the module must return rule {i}.\n" for i in range(2, 5)
        )
        sp.write_text(sp.read_text(encoding="utf-8").replace(_OPEN_SECTION, "") + "\n" + rules, encoding="utf-8")
        accept_blueprint(root)
        self._ok(["ack", "SPEC-0000", "SPEC-0001", "--promote-status", "approved", "--root", str(root)])

    def _code_node(self, root: pathlib.Path, node_id: str, gov: str) -> None:
        self._ok(["dag-add", "--id", node_id, "--kind", "code", "--title", f"Build {node_id}", "--gov", gov,
                  "--targets", f"src/{node_id}.py", "--root", str(root)])

    def test_a_spec_id_next_to_named_items_does_not_expand_to_the_whole_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._auth_with_rules(root)
            self._code_node(root, "T-001", "SPEC-0001,REQ-auth-0003")
            self._ok(["dag-add", "--id", "R-001", "--kind", "review", "--title", "Close auth", "--gov", "SPEC-0001",
                      "--blocked-by", "T-001", "--root", str(root)])
            must = re.compile(r"^- ((?:REQ|INV)-auth-\d{4}):", re.M)

            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertEqual(must.findall(handoff), ["REQ-auth-0003"], msg=handoff)
            # The commit subject cites the node's own item, not the spec's first one.
            self.assertIn('subject "T-001: <change> (REQ-auth-0003)"', handoff)
            self.assertIn("Also in force, read when relevant: INV-auth-0001 (", handoff)

            brief = self._ok(["brief", "T-001", "--root", str(root)])
            governing = brief.split("\nGoverning items:\n", 1)[1]
            self.assertTrue(governing.startswith("- REQ-auth-0003 "), msg=governing)
            self.assertNotIn("REQ-auth-0002", governing)
            self.assertIn("INV-auth-0001", governing)

            # A node that names no item of the spec still gets all of it.
            review = self._ok(["brief", "R-001", "--handoff", "--root", str(root)])
            self.assertEqual(
                set(must.findall(review)),
                {"REQ-auth-0001", "REQ-auth-0002", "REQ-auth-0003", "REQ-auth-0004", "INV-auth-0001"},
            )

    def test_the_latest_note_reaches_the_handoff_whole_and_brief_prints_every_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._auth_with_rules(root)
            self._code_node(root, "T-001", "REQ-auth-0002")
            self._ok(["claim", "T-001", "--root", str(root)])
            older = "From T-000: " + "the parser keeps its own buffer; " * 20
            finding = "R-001 review, BLOCKING first. " + "(1) the token check must reject expired sessions; " * 16
            for note in (older, finding):
                self._ok(["dag-add", "--id", "T-001", "--update", "--note", note, "--root", str(root)])

            handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
            self.assertIn(f"- {finding.strip()}\n", handoff)
            clipped = [ln for ln in handoff.splitlines() if ln.startswith("- From T-000: ")]
            self.assertEqual(len(clipped), 1, msg=handoff)
            self.assertTrue(clipped[0].endswith("(clipped: the `brief` command below prints it whole)"))

            brief = self._ok(["brief", "T-001", "--root", str(root)])
            notes = brief.split("\nNotes:\n", 1)[1].split("\n\n", 1)[0]
            self.assertIn(older.strip(), notes)
            self.assertIn(finding.strip(), notes)
            self.assertNotIn("claimed by", notes)
            plain = self._ok(["brief", "T-001", "--plain", "--root", str(root)])
            self.assertEqual(sum(1 for ln in plain.splitlines() if ln.startswith("note\t")), 2)

    def test_handoff_lists_the_decisions_that_bear_on_the_node_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._auth_with_rules(root)
            # The node holds REQ-auth-0002 and INV-auth-0001, and names DEC-0004 in --gov.
            for title, impacts in (
                ("Use argon2", "REQ-auth-0001"),  # DEC-0002: unrelated
                ("Cache tokens", "REQ-auth-0001,REQ-auth-0002,REQ-auth-0003"),  # DEC-0003: broad
                ("Log in UTC", "REQ-auth-0001"),  # DEC-0004: named by the node
                ("Pin TLS", "REQ-auth-0002,INV-auth-0001"),  # DEC-0005: both of the node's items
                ("Rotate keys", "REQ-auth-0002"),  # DEC-0006: narrow
            ):
                self._ok(["decide", "--title", title, "--impacts", impacts, *self._ACCEPTED, "--root", str(root)])
            self._code_node(root, "T-001", "SPEC-0001,REQ-auth-0002,INV-auth-0001,DEC-0004")

            def shown() -> list[str]:
                handoff = self._ok(["brief", "T-001", "--handoff", "--root", str(root)])
                line = next(ln for ln in handoff.splitlines() if ln.startswith("Decisions: "))
                self.assertIn("1 more in `brief`", line)
                return re.findall(r"DEC-\d{4}", line)

            # DEC-0001 is the spec's governed-by; the unrelated DEC-0002 is the one left to `brief`.
            self.assertEqual(shown(), ["DEC-0004", "DEC-0005", "DEC-0006", "DEC-0003", "DEC-0001"])
            # A decision the node's note cites counts as named.
            self._ok(["dag-add", "--id", "T-001", "--update", "--note", "Hash as DEC-0002 says.", "--root", str(root)])
            self.assertEqual(shown(), ["DEC-0004", "DEC-0002", "DEC-0005", "DEC-0006", "DEC-0003"])

    def test_the_reply_asks_for_item_evidence_in_a_bounded_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._auth_with_rules(root)
            self._code_node(root, "T-001", "REQ-auth-0002")
            self._ok(["dag-add", "--id", "R-001", "--kind", "review", "--title", "Close auth", "--gov", "SPEC-0001",
                      "--blocked-by", "T-001", "--root", str(root)])

            def reply(node_id: str) -> str:
                return self._ok(["brief", node_id, "--handoff", "--root", str(root)]).rstrip("\n").splitlines()[-1]

            code = reply("T-001")
            self.assertTrue(code.startswith('Start your reply with the line "Node: T-001"'), msg=code)
            self.assertIn('Then ≤30 lines: the test proving each must-hold item (or "none"),', code)
            self.assertIn("commits, deviations. Cite file:line, not diffs or logs.", code)
            self.assertNotIn("BLOCKING finding", code)
            self.assertIn("Then ≤30 lines plus one per finding: ", reply("R-001"))
            self.assertIn("each BLOCKING finding with its file:line", reply("R-001"))


def res_name(res: dict[str, object]) -> str:
    """Return the archive's file name from an `archive-decisions` JSON result."""
    return pathlib.PurePosixPath(str(res["archive"])).name


if __name__ == "__main__":
    unittest.main()
