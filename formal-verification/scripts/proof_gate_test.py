#!/usr/bin/env python3
"""Unit tests for proof_gate.py."""

import io
import json
import pathlib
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
        self.assertEqual([(f.code, f.line) for f in sh_findings], [("FV010", 2)])

        sh_ok = "#!/bin/sh\ncbmc parser.c --unwind 17 --unwinding-assertions\n"
        self.assertEqual(proof_gate.audit_text(sh_ok, suffix=".sh", display_path="verify.sh"), [])

        c_src = "/*@ requires x > 0; ensures \\result > 0; */\n/*@ loop invariant admit; */\nint f(int x) { return x; }\n"
        c_findings = proof_gate.audit_text(c_src, suffix=".c", display_path="f.c")
        self.assertEqual([(f.code, f.line) for f in c_findings], [("FV010", 2)])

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


if __name__ == "__main__":
    unittest.main()
