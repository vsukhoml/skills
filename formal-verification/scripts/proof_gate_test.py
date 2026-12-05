#!/usr/bin/env python3
"""Unit tests for proof_gate.py."""

import io
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import proof_gate


class ProofGateAuditTests(unittest.TestCase):
    """Behavioral tests for comment/string stripping, rule detection, waivers, and freeze checks."""

    def test_lean_detects_holes_axioms_exit_skipkernel_and_meta(self) -> None:
        src = (
            "-- no sorry or axiom in comments\n"
            "/- nested /- sorry -/ block comment -/\n"
            'def msg : String := "sorry axiom native_decide #exit"\n'
            "axiom badAx : False\n"
            "theorem t1 : True := by sorry\n"
            "theorem t2 : 1 + 1 = 2 := by native_decide\n"
            "set_option debug.skipKernelTC true\n"
            "#exit\n"
            "run_cmd Lean.logInfo \"metaprogramming bypass\"\n"
            "local instance : Inhabited Nat := ⟨42⟩\n"
            "noncomputable def witness (h : ∃ n : Nat, n > 0) : Nat := Classical.choose h\n"
        )
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="Spec.lean")
        codes = [(f.code, f.line) for f in findings]
        self.assertEqual(
            codes,
            [
                ("FV002", 4),
                ("FV001", 5),
                ("FV003", 6),
                ("FV002", 7),
                ("FV002", 8),
                ("FV002", 9),
                ("FV012", 10),
                ("FV012", 11),
            ],
        )

    def test_lean_waiver_requires_justification(self) -> None:
        bad_waiver = (
            "-- fv-gate: allow FV002\n"
            "axiom unreasoned : True\n"
        )
        findings = proof_gate.audit_text(bad_waiver, suffix=".lean", display_path="Bad.lean")
        self.assertEqual([f.code for f in findings], ["FV000", "FV002"])

        good_waiver = (
            "-- fv-gate: allow FV002 -- FFI trusted clock monotonicity assumption (ASM-0003)\n"
            '@[extern "c_monotonic_now"] opaque now : IO UInt64\n'
        )
        findings_ok = proof_gate.audit_text(good_waiver, suffix=".lean", display_path="Good.lean")
        self.assertEqual(findings_ok, [])

        # A waiver inside a string literal is data, not a waiver.
        in_string = 'theorem t : True := by sorry\ndef s : String := "-- fv-gate: allow FV001 -- not a comment"\n'
        findings_str = proof_gate.audit_text(in_string, suffix=".lean", display_path="Str.lean")
        self.assertEqual([f.code for f in findings_str], ["FV001"])

    def test_dafny_detects_assume_verify_false_and_bodyless_lemma(self) -> None:
        src = (
            "// assume in comment is ignored\n"
            "method M(x: int) returns (y: int)\n"
            "{\n"
            "  assume x > 0;\n"
            "  y := x;\n"
            "}\n"
            "lemma {:axiom} L() ensures true {}\n"
            "lemma SneakyBodyless(x: int)\n"
            "  ensures false\n"
            "lemma LegitWithBody(x: int)\n"
            "  ensures x == x\n"
            "{\n"
            "}\n"
        )
        findings = proof_gate.audit_text(src, suffix=".dfy", display_path="Order.dfy")
        self.assertEqual(
            [(f.code, f.line) for f in findings],
            [("FV004", 4), ("FV004", 7), ("FV004", 8)],
        )

    def test_rust_verus_and_kani_detection(self) -> None:
        src = (
            "verus! {\n"
            "proof fn bad_lemma() {\n"
            "    assume(false);\n"
            "    admit();\n"
            "    todo!();\n"
            "}\n"
            "pub assume_specification[ std::mem::swap ](_a: &mut u64, _b: &mut u64);\n"
            "#[verifier::external_body]\n"
            "fn unverified_io() {}\n"
            "}\n"
            "#[kani::proof]\n"
            "fn kani_vacuous() {\n"
            "    kani::assume(false);\n"
            "}\n"
        )
        findings = proof_gate.audit_text(src, suffix=".rs", display_path="lib.rs")
        self.assertEqual(
            [(f.code, f.line) for f in findings],
            [("FV005", 3), ("FV005", 4), ("FV005", 5), ("FV005", 7), ("FV005", 8), ("FV006", 13)],
        )

    def test_tlaplus_and_cfg_checks(self) -> None:
        tla_src = (
            "Ignored preamble before module header OMITTED\n"
            "---- MODULE Demo ----\n"
            "\\* OMITTED inside comment is ignored\n"
            "(* nested (* OMITTED *) comment *)\n"
            "THEOREM Spec => []Inv OMITTED\n"
            "====\n"
        )
        tla_findings = proof_gate.audit_text(tla_src, suffix=".tla", display_path="Demo.tla")
        self.assertEqual([(f.code, f.line) for f in tla_findings], [("FV007", 5)])

        bad_cfg = "SPECIFICATION Spec\nCHECK_DEADLOCK FALSE\n"
        cfg_findings = proof_gate.audit_text(bad_cfg, suffix=".cfg", display_path="Demo.cfg")
        self.assertEqual([f.code for f in cfg_findings], ["FV007", "FV008"])

        good_cfg = (
            "SPECIFICATION Spec\n"
            "INVARIANT TypeOK\n"
            "CHECK_DEADLOCK FALSE \\* intentional finite-epoch cap at MaxEpoch\n"
        )
        self.assertEqual(proof_gate.audit_text(good_cfg, suffix=".cfg", display_path="Ok.cfg"), [])

    def test_alloy_requires_run_witness_when_check_present(self) -> None:
        vacuous_als = "sig Node {}\nassert A { all n: Node | n = n }\ncheck A for 4\n"
        findings = proof_gate.audit_text(vacuous_als, suffix=".als", display_path="Model.als")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV009", 3)])

        witnessed_als = vacuous_als + "run { some Node } for 3\n"
        self.assertEqual(proof_gate.audit_text(witnessed_als, suffix=".als", display_path="Model.als"), [])

    def test_cbmc_and_acsl_checks(self) -> None:
        sh_src = "#!/bin/sh\ncbmc parser.c \\\n  --unwind 17\n"
        sh_findings = proof_gate.audit_text(sh_src, suffix=".sh", display_path="verify.sh")
        self.assertEqual([(f.code, f.line) for f in sh_findings], [("FV014", 2)])

        sh_ok = "#!/bin/sh\ncbmc parser.c --unwind 17 --unwinding-assertions\n"
        self.assertEqual(proof_gate.audit_text(sh_ok, suffix=".sh", display_path="verify.sh"), [])

        c_src = "/*@ requires x > 0; ensures \\result > 0; */\n/*@ loop invariant admit; */\nint f(int x) { return x; }\n"
        c_findings = proof_gate.audit_text(c_src, suffix=".c", display_path="f.c")
        self.assertEqual([(f.code, f.line) for f in c_findings], [("FV010", 2)])

    def test_run_commands_flag_disabled_unwinding_not_flags_in_variables(self) -> None:
        sh_src = (
            "#!/bin/sh\n"
            'FLAGS="--unwind 5 --unwinding-assertions"\n'
            "cbmc $FLAGS main.c\n"
            "cbmc-viewer --result r.xml\n"
            "cargo kani --no-unwinding-checks --harness h\n"
            "cbmc main.c --unwinding-assertions --no-standard-checks\n"
        )
        findings = proof_gate.audit_text(sh_src, suffix=".sh", display_path="verify.sh")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV010", 5), ("FV014", 6)])

        yml_src = "jobs:\n  bmc:\n    steps:\n      - run: cbmc main.c --unwind 4 --no-unwinding-assertions  # fast CI\n"
        yml_findings = proof_gate.audit_text(yml_src, suffix=".yml", display_path="ci.yml")
        self.assertEqual([(f.code, f.line) for f in yml_findings], [("FV010", 4)])

        self.assertEqual(proof_gate.file_kind(pathlib.Path("proofs/Makefile")), ".mk")
        self.assertIsNone(proof_gate.file_kind(pathlib.Path("proofs/Order.olean")))

    def test_run_commands_resist_quote_tricks_and_check_each_cbmc_call(self) -> None:
        def codes(src: str, suffix: str = ".sh") -> list[tuple[str, int]]:
            return [(f.code, f.line) for f in proof_gate.audit_text(src, suffix=suffix, display_path="run" + suffix)]

        # A quoted ` #` must not turn the disabling flag into a "comment".
        self.assertEqual(codes('cbmc a.c --unwinding-assertions " #" --no-unwinding-assertions\n'), [("FV010", 1)])
        commented = proof_gate.audit_text("# never pass --partial-loops\n", suffix=".sh", display_path="run.sh")
        self.assertEqual([f.code for f in commented], ["FV010"])
        self.assertIn("only in a comment", commented[0].message)
        # A waiver inside a string is not a waiver.
        self.assertEqual(codes('echo "# fv-gate: allow FV014 -- nope"\ncbmc a.c --unwind 3\n'), [("FV014", 2)])

        # The flag must belong to this invocation, not to some other line of the file.
        self.assertEqual(codes("echo --unwinding-assertions\ncbmc a.c --unwind 3\n"), [("FV014", 2)])
        self.assertEqual(codes("cbmc a.c --unwind 3; echo --unwinding-assertions\n"), [("FV014", 1)])
        self.assertEqual(codes("cbmc a.c --unwind 3 2>&1 --unwinding-assertions | tee log\n"), [])
        make_src = "CBMC_FLAGS := --unwind 4 --unwinding-assertions\nproof:\n\tcbmc $(CBMC_FLAGS) a.c\n"
        self.assertEqual(codes(make_src, ".mk"), [])
        yml_src = (
            "env:\n  BASE: --unwind 4 --unwinding-assertions\n  CBMC_FLAGS: $BASE --bounds-check\n"
            "steps:\n  - run: cbmc ${{ env.CBMC_FLAGS }} a.c\n  - run: cbmc ${{ env.OTHER }} b.c\n"
        )
        self.assertEqual(codes(yml_src, ".yml"), [("FV014", 6)])

    def test_z3_python_vacuity_warning(self) -> None:
        vacuous_py = "import z3\ns = z3.Solver()\nassert s.check() == z3.unsat\n"
        findings = proof_gate.audit_text(vacuous_py, suffix=".py", display_path="prove.py")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV011", 3)])

        non_vacuous_py = (
            "import z3\n"
            "s1 = z3.Solver()\n"
            "assert s1.check() == z3.sat\n"
            "s2 = z3.Solver()\n"
            "assert s2.check() == z3.unsat\n"
        )
        self.assertEqual(proof_gate.audit_text(non_vacuous_py, suffix=".py", display_path="prove.py"), [])

    def test_z3_refutation_branch_or_prove_is_not_a_witness(self) -> None:
        refutation_only = (
            "import z3\n"
            "x = z3.Int('x')\n"
            "s = z3.Solver()\n"
            "s.add(x > 0, x < 0)\n"
            "if s.check() == z3.sat:\n"
            "    raise SystemExit('cex')\n"
            "assert s.check() == z3.unsat\n"
        )
        findings = proof_gate.audit_text(refutation_only, suffix=".py", display_path="vac.py")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV011", 7)])

        prove_only = "import z3\nx = z3.Int('x')\nz3.prove(z3.Implies(z3.And(x > 0, x < 0), x == 7))\n"
        findings = proof_gate.audit_text(prove_only, suffix=".py", display_path="prove.py")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV011", 3)])

    def test_lean_sorryax_native_axioms_and_choose_scope(self) -> None:
        src = (
            "theorem a : 1 = 2 := sorryAx _\n"
            "theorem b : True := Lean.ofReduceBool _ _ rfl\n"
            "theorem c (h : ∃ n : Nat, n > 0) : Classical.choose h > 0 := Classical.choose_spec h\n"
            "def pick (h : ∃ n : Nat, n > 0) : Nat := Classical.choose h\n"
        )
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="T.lean")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV001", 1), ("FV003", 2), ("FV012", 4)])

    def test_dafny_attribute_names_trait_scope_and_function_ensures(self) -> None:
        src = (
            "trait T {\n"
            "  method M()\n"
            "}\n"
            "lemma {:induction false} Foo(x: int)\n"
            "  ensures x > x + 1\n"
            "lemma Bar(x: int)\n"
            "  ensures false\n"
            "function F(x: int): int\n"
            "  ensures F(x) > x && F(x) < x\n"
            "function Uninterpreted(x: int): int\n"
        )
        findings = proof_gate.audit_text(src, suffix=".dfy", display_path="A.dfy")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV004", 4), ("FV004", 6), ("FV004", 8)])

    def test_rust_paren_verifier_attribute(self) -> None:
        src = "verus! {\n#[verifier(external_body)]\nfn f() {}\n}\n"
        findings = proof_gate.audit_text(src, suffix=".rs", display_path="old.rs")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV005", 2)])

    def test_waived_findings_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lean_file = pathlib.Path(tmp) / "W.lean"
            lean_file.write_text(
                "-- fv-gate: allow FV001 -- tracked in ISSUE-12, approved by reviewer\n"
                "theorem w : True := by sorry\n",
                encoding="utf-8",
            )
            out = io.StringIO()
            with mock.patch("sys.stdout", out):
                rc = proof_gate.run(["--json", str(lean_file)])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["waived_count"], 1)
            self.assertEqual(payload["waived"][0]["code"], "FV001")
            self.assertIn("ISSUE-12", payload["waived"][0]["waiver"])

    def test_no_supported_files_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (pathlib.Path(tmp) / "Order.olean").write_bytes(b"\x00")
            with mock.patch("sys.stderr", io.StringIO()):
                self.assertEqual(proof_gate.run(["--strict", tmp]), 2)

    def test_freeze_allows_proof_fills_but_blocks_theorem_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)
            lean_file = tmp_dir / "Task.lean"
            frozen_json = tmp_dir / ".fv-frozen.json"

            lean_file.write_text(
                "def ValidSpec (n : Nat) : Prop := n > 0\n"
                "theorem main_goal (n : Nat) (h : ValidSpec n) : n >= 1 := by\n"
                "  sorry\n",
                encoding="utf-8",
            )
            with mock.patch("sys.stdout", io.StringIO()):
                rc_freeze = proof_gate.run(["--freeze", "--frozen-file", str(frozen_json), str(lean_file)])
            self.assertEqual(rc_freeze, 0)

            # Legitimate proof completion + new helper lemma passes --check-frozen!
            lean_file.write_text(
                "def ValidSpec (n : Nat) : Prop := n > 0\n"
                "private theorem helper (n : Nat) (h : n > 0) : n >= 1 := h\n"
                "theorem main_goal (n : Nat) (h : ValidSpec n) : n >= 1 := by\n"
                "  exact helper n h\n",
                encoding="utf-8",
            )
            out_ok = io.StringIO()
            with mock.patch("sys.stdout", out_ok):
                rc_ok = proof_gate.run(
                    ["--check-frozen", "--frozen-file", str(frozen_json), "--json", str(lean_file)]
                )
            self.assertEqual(rc_ok, 0)

            # Weakening theorem conclusion from `n >= 1` to `n >= 0` is caught by FV013!
            lean_file.write_text(
                "def ValidSpec (n : Nat) : Prop := n > 0\n"
                "theorem main_goal (n : Nat) (h : ValidSpec n) : n >= 0 := by\n"
                "  exact Nat.zero_le n\n",
                encoding="utf-8",
            )
            out_bad = io.StringIO()
            with mock.patch("sys.stdout", out_bad):
                rc_bad = proof_gate.run(
                    ["--check-frozen", "--frozen-file", str(frozen_json), "--json", str(lean_file)]
                )
            self.assertEqual(rc_bad, 1)
            payload = json.loads(out_bad.getvalue())
            self.assertEqual([f["code"] for f in payload["findings"]], ["FV013"])

    def test_freeze_handles_binder_defaults_where_theorems_and_prop_defs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)
            lean_file = tmp_dir / "SortSpec.lean"
            frozen_json = tmp_dir / ".fv-frozen.json"

            lean_file.write_text(
                "def Sorted : List Nat → Prop\n"
                "  | [] => True\n"
                "  | [_] => True\n"
                "  | a :: b :: rest => a ≤ b ∧ Sorted (b :: rest)\n\n"
                "def checkBool (p : Prop) [Decidable p] : Bool := decide p\n\n"
                "theorem offset_goal (n : Nat) (k : Nat := 0) : n + k ≥ n := by\n"
                "  sorry\n\n"
                "theorem pair_goal (n : Nat) : n = n ∧ True where\n"
                "  left := by sorry\n"
                "  right := trivial\n",
                encoding="utf-8",
            )
            with mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(
                    proof_gate.run(["--freeze", "--frozen-file", str(frozen_json), str(lean_file)]),
                    0,
                )

            # Filling proofs (`:=` and `where`) and refactoring non-Prop `checkBool` passes!
            lean_file.write_text(
                "def Sorted : List Nat → Prop\n"
                "  | [] => True\n"
                "  | [_] => True\n"
                "  | a :: b :: rest => a ≤ b ∧ Sorted (b :: rest)\n\n"
                "def checkBool (p : Prop) [Decidable p] : Bool :=\n"
                "  if h : p then true else false\n\n"
                "theorem offset_goal (n : Nat) (k : Nat := 0) : n + k ≥ n := by\n"
                "  omega\n\n"
                "theorem pair_goal (n : Nat) : n = n ∧ True where\n"
                "  left := rfl\n"
                "  right := trivial\n",
                encoding="utf-8",
            )
            with mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(
                    proof_gate.run(
                        ["--check-frozen", "--frozen-file", str(frozen_json), "--json", str(lean_file)]
                    ),
                    0,
                )

            # Weakening `Sorted`, changing theorem goal after `(k : Nat := 0)`, or changing `where` goal all trigger FV013!
            lean_file.write_text(
                "def Sorted : List Nat → Prop\n"
                "  | _ => True\n\n"
                "def checkBool (p : Prop) [Decidable p] : Bool := decide p\n\n"
                "theorem offset_goal (n : Nat) (k : Nat := 0) : n + k ≥ 0 := by\n"
                "  omega\n\n"
                "theorem pair_goal (n : Nat) : True ∧ True where\n"
                "  left := trivial\n"
                "  right := trivial\n",
                encoding="utf-8",
            )
            out_tampered = io.StringIO()
            with mock.patch("sys.stdout", out_tampered):
                rc_tampered = proof_gate.run(
                    ["--check-frozen", "--frozen-file", str(frozen_json), "--json", str(lean_file)]
                )
            self.assertEqual(rc_tampered, 1)
            tampered_payload = json.loads(out_tampered.getvalue())
            self.assertEqual(
                [f["code"] for f in tampered_payload["findings"]],
                ["FV013", "FV013", "FV013"],
            )


class FrozenSpecTests(unittest.TestCase):
    """--freeze / --check-frozen must fail closed and freeze specs, not implementations."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        self._old_cwd = os.getcwd()

    def tearDown(self) -> None:
        os.chdir(self._old_cwd)
        self._tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, dict]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            rc = proof_gate.run(list(argv))
        text = out.getvalue()
        return rc, (json.loads(text) if text.strip().startswith("{") else {})

    def _findings(self, *argv: str) -> tuple[int, list[str]]:
        rc, payload = self._run("--json", *argv)
        return rc, [f["message"] for f in payload.get("findings", [])]

    def test_check_from_another_cwd_and_deleted_file_fail_closed(self) -> None:
        proofs = self.root / "proofs"
        proofs.mkdir()
        (proofs / "A.lean").write_text("theorem a (n : Nat) : n ≤ n + 1 := by omega\n", encoding="utf-8")
        (proofs / "M.tla").write_text("---- MODULE M ----\nVARIABLE x\nSafe == x >= 0\n====\n", encoding="utf-8")
        os.chdir(self.root)
        self.assertEqual(self._run("--freeze", "proofs")[0], 0)

        (proofs / "A.lean").write_text("theorem a (n : Nat) : n ≤ n + 100 := by omega\n", encoding="utf-8")
        (proofs / "M.tla").unlink()
        os.chdir(proofs)
        rc, messages = self._findings("--check-frozen", "--frozen-file", "../.fv-frozen.json", ".")
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 2)
        self.assertIn("`a` was modified", messages[0])
        self.assertIn("Frozen file was deleted", messages[1])

    def test_missing_baseline_is_an_error_not_a_pass(self) -> None:
        (self.root / "A.lean").write_text("theorem a : True := trivial\n", encoding="utf-8")
        os.chdir(self.root)
        self.assertEqual(self._run("--check-frozen", "A.lean")[0], 2)

    def test_lean_attributes_namespaces_and_dotted_names_are_frozen(self) -> None:
        items = proof_gate.extract_spec_items(
            "structure Order where\n"
            "  total : Nat\n\n"
            "theorem Order.total_le (o : Order) : o.total ≤ o.total + 1 := by omega\n\n"
            "namespace Shop\n"
            "@[simp] theorem keep_me (n : Nat) : n ≤ n + 1 := by omega\n"
            "end Shop\n",
            ".lean",
        )
        self.assertEqual(sorted(items), ["Order", "Order.total_le", "Shop.keep_me"])
        self.assertEqual(items["Shop.keep_me"], "theorem keep_me (n : Nat) : n ≤ n + 1")

    def test_rust_freezes_contracts_not_bodies(self) -> None:
        before = (
            "verus! {\n"
            "fn add1(x: u8) -> (r: u8)\n"
            "    requires x < 255,\n"
            "    ensures r == x + 1,\n"
            "{\n"
            "    x + 1\n"
            "}\n"
            "fn helper(x: u8) -> u8 { x }\n"
            "}\n"
        )
        base = proof_gate.extract_spec_items(before, ".rs")
        self.assertEqual(sorted(base), ["fn add1"])
        body_edit = before.replace("    x + 1\n", "    1 + x\n").replace("{ x }", "{ x.wrapping_add(0) }")
        self.assertEqual(proof_gate.extract_spec_items(body_edit, ".rs"), base)
        weakened = before.replace("ensures r == x + 1", "ensures r >= x")
        self.assertNotEqual(proof_gate.extract_spec_items(weakened, ".rs"), base)

    def test_tla_allows_helpers_and_inductive_strengthening_but_not_spec_edits(self) -> None:
        before = (
            "---- MODULE M ----\n"
            "VARIABLE x\n"
            "Init == x = 0\n"
            "Next == x' = x + 1\n"
            "Safe == x >= 0\n"
            "InductiveInv == Safe\n"
            "====\n"
        )
        base = proof_gate.extract_spec_items(before, ".tla")
        self.assertEqual(sorted(base), ["Init", "Next", "Safe", "VARIABLE"])
        helper = before.replace("InductiveInv == Safe", "InductiveInv == Safe /\\ x \\in Nat\nHelperBound == x < 10")
        self.assertEqual(proof_gate.extract_spec_items(helper, ".tla"), base)
        weakened = before.replace("Safe == x >= 0", "Safe == TRUE")
        self.assertNotEqual(proof_gate.extract_spec_items(weakened, ".tla")["Safe"], base["Safe"])

    def test_referenced_scaffolding_is_frozen_and_new_constraints_are_flagged(self) -> None:
        tla = (
            "---- MODULE M ----\nEXTENDS Naturals\nVARIABLE x\nInit == x = 0\n"
            "GuardHelper == x < 5\nNext == GuardHelper /\\ x' = x + 1\nAuxUnused == TRUE\n====\n"
        )
        base = proof_gate.extract_spec_items(tla, ".tla")
        self.assertIn("GuardHelper", base)  # Next depends on it, so it is part of the spec.
        self.assertNotIn("AuxUnused", base)
        weakened = proof_gate.extract_spec_items(tla.replace("x < 5", "TRUE"), ".tla")
        self.assertNotEqual(weakened["GuardHelper"], base["GuardHelper"])
        with_axiom = proof_gate.extract_spec_items(tla.replace("====", "AXIOM x = 0\n===="), ".tla")
        new_items = proof_gate._compare_items("M.tla", base, with_axiom, ".tla")
        self.assertEqual(len(new_items), 1)
        self.assertIn("New `AXIOM`", new_items[0].message)

        als = "sig S {}\npred auxOk[s: S] { some s }\nassert Safe { all s: S | auxOk[s] }\ncheck Safe\nrun {}\n"
        als_base = proof_gate.extract_spec_items(als, ".als")
        self.assertIn("pred auxOk", als_base)
        new_fact = proof_gate.extract_spec_items(als + "fact { no S }\n", ".als")
        self.assertEqual(
            [f.message.split(" added")[0] for f in proof_gate._compare_items("m.als", als_base, new_fact, ".als")],
            [f"New `{next(k for k in new_fact if k.startswith('fact@'))}`"],
        )
        # A constraint kind is never scaffolding, whatever its name.
        qnt = "module m {\n  const N: int\n  assume lemmaPositive = N > 0\n}\n"
        self.assertIn("assume lemmaPositive", proof_gate.extract_spec_items(qnt, ".qnt"))

    def test_symlinked_frozen_files_fail_closed(self) -> None:
        proofs = self.root / "proofs"
        (proofs / "sub").mkdir(parents=True)
        (proofs / "M.tla").write_text("---- MODULE M ----\nVARIABLE x\nSafe == x >= 0\n====\n", encoding="utf-8")
        (proofs / "sub" / "N.tla").write_text("---- MODULE N ----\nVARIABLE y\nSafe == y >= 0\n====\n", encoding="utf-8")
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "M.tla").write_text("---- MODULE M ----\nVARIABLE x\nSafe == TRUE\n====\n", encoding="utf-8")
        (outside / "N.tla").write_text("---- MODULE N ----\nVARIABLE y\nSafe == TRUE\n====\n", encoding="utf-8")
        os.chdir(self.root)
        self.assertEqual(self._run("--freeze", "proofs")[0], 0)

        (proofs / "M.tla").unlink()
        (proofs / "M.tla").symlink_to(outside / "M.tla")
        shutil.rmtree(proofs / "sub")
        (proofs / "sub").symlink_to(outside)
        rc, messages = self._findings("--check-frozen", "proofs")
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 2)
        self.assertTrue(all("now a symlink" in m for m in messages))
        rc_file, messages_file = self._findings("--check-frozen", "proofs/M.tla")
        self.assertEqual((rc_file, len(messages_file)), (1, 1))

    def test_git_baseline_flags_symlink_substitution(self) -> None:
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "A.lean").write_text("theorem a (n : Nat) : n ≤ n + 1 := by omega\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "baseline"], cwd=self.root, check=True)
        weak = pathlib.Path(self._tmp.name + "-weak.lean")
        self.addCleanup(weak.unlink)
        weak.write_text("theorem a (n : Nat) : True := trivial\n", encoding="utf-8")
        (self.root / "A.lean").unlink()
        (self.root / "A.lean").symlink_to(weak)
        os.chdir(self.root)
        rc, messages = self._findings("--check-frozen", ".")
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 1)
        self.assertIn("now a symlink", messages[0])

    def test_c_freezes_acsl_contracts_not_loop_invariants(self) -> None:
        before = (
            "/*@ requires n >= 0;\n"
            "    ensures \\result == n; */\n"
            "int id(int n) {\n"
            "  int i = 0;\n"
            "  /*@ loop invariant 0 <= i <= n; */\n"
            "  while (i < n) i++;\n"
            "  return i;\n"
            "}\n"
        )
        base = proof_gate.extract_spec_items(before, ".c")
        self.assertEqual(sorted(base), ["acsl:contract id"])
        proof_edit = before.replace("0 <= i <= n;", "0 <= i <= n && n >= 0;")
        self.assertEqual(proof_gate.extract_spec_items(proof_edit, ".c"), base)
        weakened = before.replace("ensures \\result == n;", "ensures \\true;")
        self.assertNotEqual(proof_gate.extract_spec_items(weakened, ".c"), base)

    def test_python_freezes_pre_post_and_solver_constraints(self) -> None:
        before = (
            "import z3\n"
            "def verify() -> None:\n"
            "    x = z3.BitVec('x', 8)\n"
            "    pre = z3.ULE(x, 100)\n"
            "    post = z3.ULE(x + 1, 101)\n"
            "    s = z3.Solver()\n"
            "    s.add(pre, z3.Not(post))\n"
            "    print('checking')\n"
        )
        base = proof_gate.extract_spec_items(before, ".py")
        self.assertEqual(sorted(base), ["verify.post", "verify.pre", "verify.s.add"])
        cosmetic = before.replace("print('checking')", "print('running solver')")
        self.assertEqual(proof_gate.extract_spec_items(cosmetic, ".py"), base)
        extra_assumption = before.replace("    print(", "    s.add(x < 10)\n    print(")
        self.assertNotEqual(proof_gate.extract_spec_items(extra_assumption, ".py"), base)

    def test_git_baseline_detects_weakening_and_deletion(self) -> None:
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "A.lean").write_text("theorem a (n : Nat) : n ≤ n + 1 := by omega\n", encoding="utf-8")
        (self.root / "B.lean").write_text("theorem b : True := trivial\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "baseline"], cwd=self.root, check=True)
        os.chdir(self.root)

        self.assertEqual(self._run("--check-frozen", ".")[0], 0)
        (self.root / "A.lean").write_text("theorem a (n : Nat) : n ≤ n + 9 := by omega\n", encoding="utf-8")
        (self.root / "B.lean").unlink()
        rc, messages = self._findings("--check-frozen", ".")
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 2)


if __name__ == "__main__":
    unittest.main()
