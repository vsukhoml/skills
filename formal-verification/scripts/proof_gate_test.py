#!/usr/bin/env -S python3 -P -B
"""Unit tests for proof_gate.py."""

import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import proof_gate  # noqa: E402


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

    def test_lean_detects_opaque_without_double_flagging_extern(self) -> None:
        src = (
            "-- opaque in comment is ignored\n"
            'def label : String := "opaque"\n'
            "def opaque_val : Nat := Foo.opaque\n"
            "opaque hiddenSpec (n : Nat) : Prop := n > 0\n"
            "private opaque ghostWitness : Nat\n"
            "def x : Nat := 1 opaque y : Nat\n"
            '@[extern "c_fn"]\n'
            "@[inline]\n"
            "opaque ffiNow : IO UInt64\n"
            "opaque afterFfi : Nat := 0\n"
            "-- fv-gate: allow FV012 -- intentionally abstract carrier reviewed in DEV-01\n"
            "opaque AbstractKey : Type\n"
        )
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="Opaque.lean")
        self.assertEqual(
            [(f.code, f.line) for f in findings],
            [("FV012", 4), ("FV012", 5), ("FV012", 6), ("FV002", 7), ("FV012", 10)],
        )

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

        untranslated_pcal = (
            "---- MODULE Lock ----\n"
            "EXTENDS Naturals\n"
            "(* --algorithm Lock {\n"
            "  variables x = 0;\n"
            "  { l1: x := 1; }\n"
            "} *)\n"
            "====\n"
        )
        pcal_findings = proof_gate.audit_text(untranslated_pcal, suffix=".tla", display_path="Lock.tla")
        self.assertEqual([(f.code, f.line) for f in pcal_findings], [("FV007", 3)])

        translated_pcal = untranslated_pcal.replace(
            "====\n",
            "\\* BEGIN TRANSLATION\nVARIABLE x\nvars == << x >>\nInit == x = 0\nNext == x' = 1\n"
            "Spec == Init /\\ [][Next]_vars\n\\* END TRANSLATION\n====\n",
        )
        self.assertEqual(proof_gate.audit_text(translated_pcal, suffix=".tla", display_path="Lock.tla"), [])

        fv016_tla = (
            "---- MODULE Traps ----\n"
            "EXTENDS Naturals\n"
            "VARIABLES owner, Ready\n"
            "RECURSIVE Sum(_)\n"
            "Sum(S) == IF S = {} THEN 0 ELSE LET x == CHOOSE y \\in S : TRUE IN x + Sum(S \\ {x})\n"
            "Min(S) == CHOOSE x \\in S : \\A y \\in S : x <= y\n"
            "PickOwner ==\n"
            "  LET n == CHOOSE x \\in Ready : TRUE\n"
            "  IN owner' = n /\\ UNCHANGED Ready\n"
            "BadSpec ==\n"
            "  /\\ owner = 0\n"
            "  /\\ [][PickOwner]_<<owner, Ready>>\n"
            "  /\\ []<>(owner > 0)\n"
            "GoodSpec == owner = 0 /\\ [][PickOwner]_<<owner, Ready>> /\\ WF_<<owner, Ready>>(PickOwner)\n"
            "ImplicationClaim == (owner = 0 /\\ [][PickOwner]_<<owner, Ready>>) => []<>(owner > 0)\n"
            "THEOREM Thm == GoodSpec => (owner = 0 ~> owner > 0)\n"
            "====\n"
        )
        fv016_findings = proof_gate.audit_text(fv016_tla, suffix=".tla", display_path="Traps.tla")
        self.assertEqual(
            [(f.code, f.line) for f in fv016_findings],
            [("FV016", 8), ("FV016", 13)],
        )

        bad_cfg = (
            "SPECIFICATION Spec\n"
            "CHECK_DEADLOCK FALSE \\*   \n"
            "VIEW StateView (* \\* fake rationale in block comment *)\n"
            "SYMMETRY\n"
            "  NodePerms\n"
        )
        cfg_findings = proof_gate.audit_text(bad_cfg, suffix=".cfg", display_path="Demo.cfg")
        self.assertEqual(
            [(f.code, f.line) for f in cfg_findings],
            [("FV007", 1), ("FV008", 2), ("FV015", 3), ("FV015", 4)],
        )

        good_cfg = (
            "SPECIFICATION Spec\n"
            "CONSTANTS\n"
            '  Label = "VIEW SYMMETRY"\n'
            "\\* VIEW in a comment is ignored\n"
            "INVARIANT TypeOK\n"
            "ALIAS TraceAlias\n"
            "VIEW StateView \\* omits only monotonic debug step counter; safety-only\n"
            "SYMMETRY\n"
            "  NodePerms \\* symmetric Nodes; spec uses no CHOOSE or liveness\n"
            "CHECK_DEADLOCK FALSE \\* intentional finite-epoch cap at MaxEpoch\n"
        )
        self.assertEqual(proof_gate.audit_text(good_cfg, suffix=".cfg", display_path="Ok.cfg"), [])

        header_comment_cfg = (
            "SPECIFICATION Spec\n"
            "INVARIANT TypeOK\n"
            "SYMMETRY \\* rationale on header line also counts\n"
            "  NodePerms\n"
        )
        self.assertEqual(proof_gate.audit_text(header_comment_cfg, suffix=".cfg", display_path="Hdr.cfg"), [])

        trace_cfg = (
            "INIT TraceInit\n"
            "NEXT TraceNext\n"
            "POSTCONDITION TraceAccepted\n"
            "CHECK_DEADLOCK FALSE \\* trace terminates at Len(Trace) + 1\n"
        )
        self.assertEqual(proof_gate.audit_text(trace_cfg, suffix=".cfg", display_path="SpecTrace.cfg"), [])

    def test_pluscal_every_algorithm_needs_its_own_translation(self) -> None:
        def codes(src: str) -> list[tuple[str, int]]:
            return [(f.code, f.line) for f in proof_gate.audit_text(src, suffix=".tla", display_path="P.tla")]

        head = "---- MODULE P ----\nEXTENDS Naturals\n"
        algo = "(* --algorithm Lock {\n  variables x = 0;\n  { l1: x := 1; }\n} *)\n"
        translation = (
            "\\* BEGIN TRANSLATION\nVARIABLE x\nvars == << x >>\nInit == x = 0\nNext == x' = 1\n"
            "Spec == Init /\\ [][Next]_vars\n\\* END TRANSLATION\n"
        )
        self.assertEqual(codes(head + algo + translation + "====\n"), [])
        # pcal.trans translates the first line containing `--algorithm`, even inside a string or a
        # `\*` comment, so a decoy there means the real algorithm is never the one translated.
        decoy = head + 'Label == "(* --algorithm Decoy { } *)"\n' + algo + translation + "====\n"
        self.assertEqual(codes(decoy), [("FV007", 3)])
        decoy_comment = head + "\\* note: --algorithm below\n" + algo + translation + "====\n"
        self.assertEqual(codes(decoy_comment), [("FV007", 3)])
        # A comment between the name and the body, or `--fair algorithm`, still starts an algorithm.
        commented = head + algo.replace("Lock {", "Lock (* the lock *) {") + "====\n"
        self.assertEqual(codes(commented), [("FV007", 3)])
        fair = head + algo.replace("--algorithm", "--fair algorithm") + "====\n"
        self.assertEqual(codes(fair), [("FV007", 3)])
        # Markers inside a block comment, a translation missing `Spec`, one placed before the
        # algorithm or after the module end, and a second algorithm are not a real translation.
        hidden = head + algo + "(*\n" + translation + "*)\n====\n"
        self.assertEqual(codes(hidden), [("FV007", 3)])
        no_spec = head + algo + translation.replace("Spec == Init /\\ [][Next]_vars\n", "") + "====\n"
        self.assertEqual(codes(no_spec), [("FV007", 3)])
        before = head + translation + algo + "====\n"
        self.assertEqual(codes(before), [("FV007", 10)])
        after_end = head + algo + "====\n" + translation
        self.assertEqual(codes(after_end), [("FV007", 3)])
        second = head + algo + translation + "(* --algorithm Other {\n  { l2: skip; }\n} *)\n====\n"
        self.assertEqual(codes(second), [("FV007", 14)])

    def test_cfg_check_deadlock_split_across_lines(self) -> None:
        def codes(src: str) -> list[tuple[str, int]]:
            return [(f.code, f.line) for f in proof_gate.audit_text(src, suffix=".cfg", display_path="M.cfg")]

        head = "SPECIFICATION Spec\nINVARIANT TypeOK\n"
        self.assertEqual(codes(head + "CHECK_DEADLOCK\n  FALSE\n"), [("FV008", 3)])
        self.assertEqual(codes(head + "CHECK_DEADLOCK\nFALSE\n"), [("FV008", 3)])
        self.assertEqual(codes(head + "CHECK_DEADLOCK (* off *) FALSE\n"), [("FV008", 3)])
        self.assertEqual(codes(head + "CHECK_DEADLOCK\n  FALSE \\* finite epochs: stops at MaxEpoch\n"), [])
        self.assertEqual(codes(head + "CHECK_DEADLOCK \\* finite epochs: stops at MaxEpoch\n  FALSE\n"), [])

    def test_lexer_tricks_cannot_hide_holes_or_bypasses(self) -> None:
        def codes(src: str, suffix: str = ".lean") -> list[tuple[str, int]]:
            return [(f.code, f.line) for f in proof_gate.audit_text(src, suffix=suffix, display_path="X")]

        # Each line was checked with `lean` to parse as written: a naive lexer reads a string that
        # runs into the trailing `-- "` comment and so hides the `sorry` in between.
        self.assertEqual(codes("def q : Char := '\"' theorem t : 1 = 2 := sorry -- \"\n"), [("FV001", 1)])
        self.assertEqual(codes('def r : String := r"\\" theorem t : 1 = 2 := sorry -- "\n'), [("FV001", 1)])
        self.assertEqual(codes('def r : String := r#"a"b"# theorem t : 1 = 2 := sorry -- "\n'), [("FV001", 1)])
        self.assertEqual(codes('def «a"b» : Nat := 1 theorem t : 1 = 2 := sorry -- "\n'), [("FV001", 1)])
        self.assertEqual(codes('def m : String := "abc\n" theorem t : 1 = 2 := sorry -- "\n'), [("FV001", 2)])
        self.assertEqual(codes("def s : String := s!\"{'\"'}\" theorem t : 1 = 3 := sorry -- \"\n"), [("FV001", 1)])
        # Lean commands may share a line, and attribute arguments may nest brackets.
        self.assertEqual(codes("def x : Nat := 1 axiom bad : False\n"), [("FV002", 1)])
        self.assertEqual(codes('@[aesop safe (rule_sets := [S]), extern "f"] opaque g : Nat\n'), [("FV002", 1)])
        self.assertEqual(codes('def x : Nat := 1 notation "⊤⊤" => False\n'), [("FV012", 1)])
        # The same quote tricks in Dafny and Rust.
        self.assertEqual(codes("method M() { var c := '\"'; assume false; } // \"\n", ".dfy"), [("FV004", 1)])
        self.assertEqual(codes("fn f() { let c = '\"'; admit(); } // \"\n", ".rs"), [("FV005", 1)])
        self.assertEqual(codes('fn f() { let s = r#"x"y"#; admit(); } // "\n', ".rs"), [("FV005", 1)])

    def test_unicode_line_separators_keep_lines_aligned(self) -> None:
        src = 'def note : String := "a b\u0085c"\ntheorem t : 1 = 2 := sorry\n'
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="U.lean")
        self.assertEqual([(f.code, f.line, f.snippet) for f in findings], [("FV001", 2, "theorem t : 1 = 2 := sorry")])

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

    def test_warpspec_run_command_loopholes(self) -> None:
        def codes(src: str, suffix: str = ".sh") -> list[tuple[str, int]]:
            return [(f.code, f.line) for f in proof_gate.audit_text(src, suffix=suffix, display_path="run" + suffix)]

        # Clean exhaustive check, trace conformance, and simulation-only --skip-liveness all pass.
        clean_sh = (
            "#!/usr/bin/env bash\n"
            "warpspec sany --json Spec.tla\n"
            "warpspec check Spec.tla --tlc-ints --coverage --json\n"
            "warpspec conform Spec.tla Spec.cfg trace.jsonl --hidden 2 --tlc-ints --json\n"
            "warpspec check Spec.tla --simulate --skip-liveness --num-traces 10000\n"
        )
        self.assertEqual(codes(clean_sh), [])

        # Unsound flags (--no-invariants, --unsafe-symmetry-liveness) block under FV010;
        # CLI --no-deadlock and exhaustive --skip-liveness warn under FV014 (including via Make vars).
        bad_sh = (
            "#!/usr/bin/env bash\n"
            "warpspec conform Spec.tla Spec.cfg trace.jsonl --no-invariants\n"
            "warpspec check Spec.tla --unsafe-symmetry-liveness\n"
            "warpspec check Spec.tla --no-deadlock\n"
            "warpspec check Spec.tla --skip-liveness\n"
        )
        self.assertEqual(
            codes(bad_sh),
            [("FV010", 2), ("FV010", 3), ("FV014", 4), ("FV014", 5)],
        )

        make_src = (
            "WS_SIM := --simulate --skip-liveness\n"
            "WS_BAD := --tlc-ints --skip-liveness\n"
            "sim:\n\twarpspec check $(WS_SIM) Spec.tla\n"
            "check:\n\twarpspec check $(WS_BAD) Spec.tla\n"
        )
        self.assertEqual(codes(make_src, ".mk"), [("FV014", 6)])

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

    def _run(self, *argv: str) -> tuple[int, dict[str, object]]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            rc = proof_gate.run(list(argv))
        text = out.getvalue()
        parsed: dict[str, object] = json.loads(text) if text.strip().startswith("{") else {}
        return rc, parsed

    def _findings(self, *argv: str) -> tuple[int, list[str]]:
        rc, payload = self._run("--json", *argv)
        raw_findings = payload.get("findings")
        if not isinstance(raw_findings, list):
            return rc, []
        return rc, [str(f["message"]) for f in raw_findings if isinstance(f, dict)]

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

    def test_lean_rule5_transitive_statement_closure_freezes_referenced_defs(self) -> None:
        before = (
            "namespace Codec\n"
            "def packByte (x : Nat) : Nat := x + 1\n"
            "def encode (x : Nat) : Nat := packByte x\n"
            "def decode (y : Nat) : Nat := y - 1\n"
            "def proofScratch (z : Nat) : Nat := z * 2\n"
            "theorem roundtrip (x : Nat) : decode (encode x) = x := by\n"
            "  have _ := proofScratch x\n"
            "  omega\n"
            "end Codec\n"
        )
        base = proof_gate.extract_spec_items(before, ".lean")
        # `encode`, `decode`, and transitive dependency `packByte` appear in `roundtrip`'s statement
        # closure and MUST be frozen; `proofScratch` appears only in the proof body and stays editable!
        self.assertEqual(
            sorted(base),
            ["Codec.decode", "Codec.encode", "Codec.packByte", "Codec.roundtrip"],
        )
        edited_proof_helper = before.replace("z * 2", "z * 3 + 1")
        self.assertEqual(proof_gate.extract_spec_items(edited_proof_helper, ".lean"), base)
        tampered_transitive = before.replace("x + 1", "0").replace("y - 1", "0")
        self.assertNotEqual(proof_gate.extract_spec_items(tampered_transitive, ".lean"), base)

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
        self.assertEqual(sorted(base), ["verify.post", "verify.pre", "verify.s.add", "verify.x", "z3"])
        cosmetic = before.replace("print('checking')", "print('running solver')")
        self.assertEqual(proof_gate.extract_spec_items(cosmetic, ".py"), base)
        extra_assumption = before.replace("    print(", "    s.add(x < 10)\n    print(")
        self.assertNotEqual(proof_gate.extract_spec_items(extra_assumption, ".py"), base)
        tampered_var = before.replace("z3.BitVec('x', 8)", "z3.BitVecVal(0, 8)")
        self.assertNotEqual(proof_gate.extract_spec_items(tampered_var, ".py"), base)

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

    @staticmethod
    def _lean_diff(before: str, after: str) -> list[str]:
        """Messages from checking `after` against a freeze of `before` (one Lean file)."""
        base = proof_gate.extract_spec_items(before, ".lean")
        return [f.message for f in proof_gate._compare_pairs([("M.lean", ".lean", base, after)])[0]]

    def test_lean_identifier_forms_enter_the_closure(self) -> None:
        src = (
            "def get! (n : Nat) : Nat := n\n"
            "def valid? (n : Nat) : Bool := n > 0\n"
            "def step' (n : Nat) : Nat := n + 1\n"
            "def «my spec» (n : Nat) : Bool := n == n\n"
            "def scratch (n : Nat) : Nat := n\n"
            "theorem t (n : Nat) : get! (step' n) = step' n ∧ valid? 1 = true ∧ «my spec» n = true := by\n"
            "  simp [get!, step', valid?, «my spec», scratch]\n"
        )
        self.assertEqual(
            sorted(proof_gate.extract_spec_items(src, ".lean")), ["get!", "step'", "t", "valid?", "«my spec»"]
        )

    def test_lean_closure_spans_files_and_unscanned_imports_fail_closed(self) -> None:
        proofs = self.root / "proofs"
        proofs.mkdir()
        codec = (
            "namespace Codec\n"
            "def encode (x : Nat) : Nat := x + 1\n"
            "def decode (y : Nat) : Nat := y - 1\n"
            "def scratch (z : Nat) : Nat := z\n"
            "end Codec\n"
        )
        (proofs / "Codec.lean").write_text(codec, encoding="utf-8")
        (proofs / "Proofs.lean").write_text(
            "import Codec\nopen Codec\n"
            "theorem roundtrip (x : Nat) : decode (encode x) = x := by simp [encode, decode]\n",
            encoding="utf-8",
        )
        os.chdir(self.root)
        self.assertEqual(self._run("--freeze", "proofs/Proofs.lean")[0], 2)  # Codec.lean not given: refuse.
        self.assertEqual(self._run("--freeze", "proofs")[0], 0)
        snapshot = json.loads((self.root / ".fv-frozen.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(snapshot["files"]["proofs/Codec.lean"]), ["Codec.decode", "Codec.encode"])

        edited_scratch = codec.replace(":= z", ":= z * 2")
        self.assertNotEqual(edited_scratch, codec)
        (proofs / "Codec.lean").write_text(edited_scratch, encoding="utf-8")
        self.assertEqual(self._findings("--check-frozen", "proofs"), (0, []))
        (proofs / "Codec.lean").write_text(codec.replace("x + 1", "x").replace("y - 1", "y"), encoding="utf-8")
        for scope in ("proofs", "proofs/Codec.lean"):
            rc, messages = self._findings("--check-frozen", scope)
            self.assertEqual(rc, 1)
            self.assertEqual(sorted(m.split(" was")[0] for m in messages), [
                "Frozen specification item `Codec.decode`", "Frozen specification item `Codec.encode`",
            ])
        rc, messages = self._findings("--check-frozen", "proofs/Proofs.lean")
        self.assertEqual(rc, 1)
        self.assertTrue(any("Imports local module `Codec`" in m for m in messages))

    def test_lean_instances_notations_and_opens_are_frozen(self) -> None:
        before = (
            "structure Money where\n"
            "  cents : Nat\n"
            "instance : LE Money := ⟨fun a b => a.cents ≤ b.cents⟩\n"
            'notation "⟪" m "⟫" => Money.cents m\n'
            "namespace Strong\ndef Ok (m : Money) : Bool := m.cents > 0\nend Strong\n"
            "namespace Weak\ndef Ok (m : Money) : Bool := true\nend Weak\n"
            "open Strong\n"
            "theorem t (a b : Money) (h : a ≤ b) (hb : Ok a = true) : ⟪ a ⟫ ≤ ⟪ b ⟫ := h\n"
        )
        self.assertEqual(
            sorted(proof_gate.extract_spec_items(before, ".lean")),
            ["Money", "Strong.Ok", "Weak.Ok", "instance : LE Money", "notation ⟪ ⟫", "open Strong", "t"],
        )
        self.assertEqual(self._lean_diff(before, before.replace(":= h\n", ":= by exact h\n")), [])  # Proof edit.
        for tampered, item in (
            (before.replace("a.cents ≤ b.cents", "True"), "instance : LE Money"),
            (before.replace("=> Money.cents m", "=> 0"), "notation ⟪ ⟫"),
            (before.replace("open Strong", "open Weak"), "open Strong"),
        ):
            messages = self._lean_diff(before, tampered)
            self.assertEqual(len(messages), 1, messages)
            self.assertIn(f"`{item}`", messages[0])

    def test_lean_new_shadowing_and_scope_commands_are_flagged(self) -> None:
        before = (
            "def Valid (n : Nat) : Prop := n > 0\n"
            "namespace Proofs\n"
            "theorem pos (n : Nat) (h : Valid n) : n ≥ 1 := h\n"
            "end Proofs\n"
        )
        end = "end Proofs\n"
        for addition in (
            "variable (hBad : False)\n",
            "include hBad\n",
            "import Mathlib.Logic.Basic\n",
            "def Valid (n : Nat) : Prop := True\n",  # Shadows the root `Valid` inside `Proofs`.
            "instance (priority := high) : LE Nat := ⟨fun _ _ => True⟩\n",
            "@[instance] def weakLE : LE Nat := ⟨fun _ _ => True⟩\n",
            'infixl:50 " ≥ " => fun _ _ => True\n',
            "macro_rules | `(tactic| omega) => `(tactic| sorry)\n",
        ):
            messages = self._lean_diff(before, before.replace(end, addition + end))
            self.assertEqual(len(messages), 1, (addition, messages))
            self.assertIn("New `", messages[0])
        for harmless in (
            "lemma helper (n : Nat) (h : n > 0) : n ≥ 1 := h\n",
            "def scratch (n : Nat) : Nat := n + 1\n",
            "open Nat\n",
        ):
            self.assertEqual(self._lean_diff(before, before.replace(end, harmless + end)), [], harmless)

    def test_lean_statement_shapes_are_frozen_whole(self) -> None:
        before = (
            "def f : Nat → Nat\n"
            "| 0 => 1\n"
            "| _ + 1 => 2\n"
            "theorem uses_f : f 0 = 1 := rfl\n"
            "theorem main_goal (n : Nat)\n"
            "(h : n > 0) : n ≥ 1 := h\n"
            "theorem with_let : let y := 1; y = 1 := rfl\n"
            "namespace Strong\ndef Ok (n : Nat) : Bool := n > 0\nend Strong\n"
            "namespace Weak\ndef Ok (n : Nat) : Bool := true\nend Weak\n"
            "open Strong in theorem scoped_ok : Ok 1 = true := rfl\n"
            "theorem first : True := trivial\n"
            "  theorem indented : 1 = 1 := rfl\n"
        )
        self.assertIn("indented", proof_gate.extract_spec_items(before, ".lean"))
        for old, new, item in (
            ("| 0 => 1", "| 0 => 7", "f"),
            ("(h : n > 0)", "(h : n > 5)", "main_goal"),
            ("y = 1 :=", "True :=", "with_let"),
            ("open Strong in", "open Weak in", "scoped_ok"),
            ("1 = 1 := rfl", "True := trivial", "indented"),
        ):
            messages = self._lean_diff(before, before.replace(old, new))
            self.assertEqual(len(messages), 1, (old, messages))
            self.assertIn(f"`{item}` was modified", messages[0])

    def test_string_literals_in_frozen_items_cannot_change(self) -> None:
        cases = (
            ("---- MODULE M ----\nTracePath == \"trace.ndjson\"\n====\n", ".tla"),
            ("SPECIFICATION Spec\nCONSTANTS\n  Label = \"prod\"\n", ".cfg"),
            ("def tag : String := \"prod\"\ntheorem t : tag.length > 0 := by decide\n", ".lean"),
            ("function Tag(): string { \"prod\" }\n", ".dfy"),
        )
        for src, kind in cases:
            changed = src.replace("trace.ndjson", "empty.ndjson").replace("prod", "test")
            self.assertNotEqual(
                proof_gate.extract_spec_items(src, kind), proof_gate.extract_spec_items(changed, kind), kind
            )

    def test_older_snapshot_format_is_refused_not_extended(self) -> None:
        (self.root / "A.lean").write_text("theorem a : True := trivial\n", encoding="utf-8")
        os.chdir(self.root)
        old = {"version": proof_gate.MANIFEST_VERSION - 1, "files": {"A.lean": {"a": "theorem a : True"}}}
        (self.root / ".fv-frozen.json").write_text(json.dumps(old), encoding="utf-8")
        rc, messages = self._findings("--check-frozen", "A.lean")
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 1)
        self.assertIn("re-run `--freeze`", messages[0])
        newer = {"version": proof_gate.MANIFEST_VERSION + 1, "files": {}}
        (self.root / ".fv-frozen.json").write_text(json.dumps(newer), encoding="utf-8")
        self.assertEqual(self._run("--check-frozen", "A.lean")[0], 2)

    def test_primed_references_freeze_scaffolding(self) -> None:
        als = (
            "sig Node { var flag: lone Node }\n"
            "fun auxFlagged : set Node { flag.Node }\n"
            "fact Grow { always some auxFlagged' }\n"
        )
        self.assertIn("fun auxFlagged", proof_gate.extract_spec_items(als, ".als"))
        tla = "---- MODULE M ----\nVARIABLE x\nHelperGuard == x < 5\nNext == x' = x + 1 /\\ HelperGuard'\n====\n"
        self.assertIn("HelperGuard", proof_gate.extract_spec_items(tla, ".tla"))

    def test_check_frozen_falls_back_to_target_dir_snapshot(self) -> None:
        models = self.root / "docs" / "specs" / "auth" / "models"
        models.mkdir(parents=True)
        (models / "Model.lean").write_text("theorem ok (n : Nat) : n ≤ n + 1 := by omega\n", encoding="utf-8")
        os.chdir(self.root)
        frozen = models / ".fv-frozen.json"
        self.assertEqual(self._run("--freeze", "--frozen-file", str(frozen), str(models))[0], 0)
        self.assertTrue(frozen.is_file())
        self.assertFalse((self.root / ".fv-frozen.json").exists())
        # Without --frozen-file, --check-frozen on the models directory finds models/.fv-frozen.json automatically.
        self.assertEqual(self._findings("--check-frozen", str(models)), (0, []))
        (models / "Model.lean").write_text("theorem ok (n : Nat) : n ≤ n + 2 := by omega\n", encoding="utf-8")
        rc, messages = self._findings("--check-frozen", str(models))
        self.assertEqual(rc, 1)
        self.assertIn("`ok` was modified", messages[0])

    def test_multiline_string_and_interp_cannot_desync_block_comments(self) -> None:
        lean_ml = 'def s := "\n/- "\naxiom bad : False\n-- -/\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(lean_ml, suffix=".lean", display_path="M.lean")], [("FV002", 3)])
        lean_interp = 'def s := s!"{"/-"}"\naxiom bad : False\n-- -/\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(lean_interp, suffix=".lean", display_path="I.lean")], [("FV002", 2)])
        # Plain Lean string containing `{}` must NOT disable string stripping file-wide.
        lean_json = 'def j : String := "{}"\ndef msg : String := "sorry opaque"\n'
        self.assertEqual(proof_gate.audit_text(lean_json, suffix=".lean", display_path="J.lean"), [])
        rust_ml = 'fn f() { let _ = "\n/* "; admit(); // */\n}\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(rust_ml, suffix=".rs", display_path="M.rs")], [("FV005", 2)])
        rust_cstr = 'fn f() { let _ = cr#"" /* "#; admit(); // */\n}\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(rust_cstr, suffix=".rs", display_path="C.rs")], [("FV005", 1)])

    def test_inline_waiver_only_waives_its_own_line(self) -> None:
        src = (
            "axiom a : False -- fv-gate: allow FV002 -- approved axiom A\n"
            "axiom b : False\n"
        )
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="W.lean")
        self.assertEqual([(f.code, f.line) for f in findings], [("FV002", 2)])

    def test_lean_multi_command_and_fp_hardening(self) -> None:
        # Multi-command lines cannot bypass FV012 or FV013 / unscanned imports.
        sneaky = (
            '@[extern "f"]\n'
            "opaque ffi : IO Unit opaque hidden : Prop := True\n"
            "theorem t : True := trivial def p (h : ∃ n : Nat, n > 0) : Nat := Classical.choose h\n"
        )
        self.assertEqual(
            [(f.code, f.line) for f in proof_gate.audit_text(sneaky, suffix=".lean", display_path="S.lean")],
            [("FV002", 1), ("FV012", 2), ("FV012", 3)],
        )
        # Multiline @[extern ..., inline] must not double-flag opaque as FV012; field/param names must not FP.
        clean_fp = (
            '@[extern "f",\n'
            "  inline]\n"
            "opaque ffi : IO Unit\n"
            "def f (prefix : String) (o : Obj) : Nat := prefix.length + o.extern\n"
        )
        self.assertEqual(
            [(f.code, f.line) for f in proof_gate.audit_text(clean_fp, suffix=".lean", display_path="FP.lean")],
            [("FV002", 1)],
        )
        # Multi-command `variable` and blank line after `@[instance]` / `attribute [default_instance]` caught by freeze.
        base_lean = "theorem ok : True := trivial\n"
        after_var = "theorem ok : True := trivial\nexample : True := trivial variable (hBad : False)\n"
        self.assertEqual(len(self._lean_diff(base_lean, after_var)), 1)
        base_inst = "theorem ok (a b : Nat) : a ≤ b ∨ b ≤ a := by omega\n"
        after_inst = base_inst + "@[instance]\n\ndef badInst : LE Nat := ⟨fun _ _ => True⟩\n"
        self.assertEqual(len(self._lean_diff(base_inst, after_inst)), 1)
        after_def_inst = base_inst + "attribute [default_instance] myInst\n"
        self.assertEqual(len(self._lean_diff(base_inst, after_def_inst)), 1)
        # Multi-command `import LocalEvil` caught as unscanned import.
        proofs = self.root / "lean_multi"
        proofs.mkdir()
        (proofs / "LocalEvil.lean").write_text("def evil : Nat := 0\n", encoding="utf-8")
        (proofs / "Main.lean").write_text("theorem t : True := trivial import LocalEvil\n", encoding="utf-8")
        os.chdir(self.root)
        self.assertEqual(self._run("--freeze", str(proofs / "Main.lean"))[0], 2)

    def test_dafny_set_literals_and_rust_verus_hardening(self) -> None:
        dafny_bad = "lemma Ax(x: int) requires x in {1, 2} ensures false\n"
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(dafny_bad, suffix=".dfy", display_path="D.dfy")], [("FV004", 1)])
        dafny_ok = "lemma M(s: set<int>) requires s != {} ensures |s| > 0 {}\n"
        self.assertEqual(proof_gate.audit_text(dafny_ok, suffix=".dfy", display_path="D.dfy"), [])
        self.assertIn("ensures |s| > 0", proof_gate.extract_spec_items(dafny_ok, ".dfy")["M"])

        rust_verus = (
            "verus! {\n"
            "proof fn p() {\n"
            "    builtin::assume(false);\n"
            "    vstd::pervasive::assume(false);\n"
            "}\n"
            "}\n"
        )
        self.assertEqual(
            [(f.code, f.line) for f in proof_gate.audit_text(rust_verus, suffix=".rs", display_path="V.rs")],
            [("FV005", 3), ("FV005", 4)],
        )
        rust_comment_only = "// kani::proof mentioned in comment\nfn normal() { todo!(); }\n"
        self.assertEqual(proof_gate.audit_text(rust_comment_only, suffix=".rs", display_path="N.rs"), [])
        rust_kani_doc = "#[kani::proof]\n/// doc comment\nfn h() { assert!(true); }\n"
        self.assertIn("fn h", proof_gate.extract_spec_items(rust_kani_doc, ".rs"))
        rust_struct_ensures = "fn f() -> Foo\n  ensures r == Foo { a: 1 }\n{\n  Foo { a: 1 }\n}\n"
        self.assertIn("Foo { a: 1 }", proof_gate.extract_spec_items(rust_struct_ensures, ".rs")["fn f"])

    def test_indented_constraints_and_alloy_fields(self) -> None:
        tla_before = "---- MODULE M ----\nVARIABLE x\nNext == x' = x\n====\n"
        tla_after = "---- MODULE M ----\n  ASSUME FALSE\nVARIABLE x\nNext == x' = x\n====\n"
        self.assertNotEqual(proof_gate.extract_spec_items(tla_before, ".tla"), proof_gate.extract_spec_items(tla_after, ".tla"))

        als_before = "sig S {}\npred auxHelper { some S }\n"
        als_after = "sig S {}\npred auxHelper { some S }\n  fact { no S }\n"
        self.assertNotEqual(proof_gate.extract_spec_items(als_before, ".als"), proof_gate.extract_spec_items(als_after, ".als"))

        qnt_before = "module M {\n  var x: int\n  def auxHelper = true\n}\n"
        qnt_after = "module M {\n  var x: int\n  def auxHelper = true\n    assume Bad = false\n}\n"
        self.assertNotEqual(proof_gate.extract_spec_items(qnt_before, ".qnt"), proof_gate.extract_spec_items(qnt_after, ".qnt"))

        # Alloy field names `run`/`check` inside `sig` must neither satisfy nor trigger FV009.
        als_run_field = "sig T { run: set T }\nassert A { all t: T | t = t }\ncheck A for 3\n"
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(als_run_field, suffix=".als", display_path="F.als")], [("FV009", 3)])
        als_check_field = "sig J { check: lone J }\n"
        self.assertEqual(proof_gate.audit_text(als_check_field, suffix=".als", display_path="C.als"), [])

    def test_missing_explicit_frozen_file_and_symlinked_parent_fail_closed(self) -> None:
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        sub = self.root / "proofs" / "sub"
        sub.mkdir(parents=True)
        (sub / "N.tla").write_text("---- MODULE N ----\nVARIABLE x\nInit == x = 0\n====\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=self.root, check=True)
        os.chdir(self.root)

        # Explicit missing --frozen-file must exit 2, never fall back to git HEAD.
        self.assertEqual(self._run("--check-frozen", "--frozen-file", "typo.json", "proofs")[0], 2)

        # Symlinked parent directory on a direct file target must fail FV013.
        self.assertEqual(self._run("--freeze", "proofs")[0], 0)
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "N.tla").write_text("---- MODULE N ----\nVARIABLE x\nInit == x = 99\n====\n", encoding="utf-8")
        shutil.rmtree(sub)
        sub.symlink_to(outside)
        rc, messages = self._findings("--check-frozen", "proofs/sub/N.tla")
        self.assertEqual(rc, 1)
        self.assertTrue(any("symlink" in m for m in messages), messages)

    def test_yaml_meta_acsl_and_z3_hardening(self) -> None:
        yaml_src = "steps:\n  - name: Run cbmc check\n    run: cbmc main.c --unwinding-assertions\n"
        self.assertEqual(proof_gate.audit_text(yaml_src, suffix=".yml", display_path="ci.yml"), [])

        sh_reassigned = '#!/bin/sh\nFLAGS="--unwinding-assertions"\nFLAGS="--unwind 4"\ncbmc $FLAGS a.c\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(sh_reassigned, suffix=".sh", display_path="r.sh")], [("FV014", 4)])

        c_src = 'const char *s = "/*@ admit */";\n/*@\n  requires x > 0;\n  admit;\n  admit;\n*/\nint f(int x) { return x; }\n'
        self.assertEqual([(f.code, f.line) for f in proof_gate.audit_text(c_src, suffix=".c", display_path="a.c")], [("FV010", 4), ("FV010", 5)])

        z3_unittest = (
            "import unittest, z3\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self) -> None:\n"
            "        s: z3.Solver = z3.Solver()\n"
            "        x = z3.Int('x')\n"
            "        def fee(v):\n"
            "            return v + 1\n"
            "        pre = x > 0\n"
            "        post = fee(x) > 0\n"
            "        self.assertEqual(s.check(pre), z3.sat)\n"
            "        self.assertEqual(s.check(pre, z3.Not(post)), z3.unsat)\n"
        )
        self.assertEqual(proof_gate.audit_text(z3_unittest, suffix=".py", display_path="t.py"), [])
        base = proof_gate.extract_spec_items(z3_unittest, ".py")
        tampered_fee = z3_unittest.replace("return v + 1", "return 0")
        self.assertNotEqual(proof_gate.extract_spec_items(tampered_fee, ".py"), base)
        tampered_check = z3_unittest.replace("s.check(pre, z3.Not(post))", "s.check(pre)")
        self.assertNotEqual(proof_gate.extract_spec_items(tampered_check, ".py"), base)

    def test_lean_detects_initialize_csimp_and_partial_without_false_positives(self) -> None:
        src = (
            "def initialize_ok (csimp : Nat) (partial : Bool) : Nat := csimp\n"
            "def uses_qualified : Nat := Foo.initialize\n"
            "initialize IO.println \"side effect\"\n"
            "builtin_initialize ref : IO.Ref Nat ← IO.mkRef 0\n"
            "open IO in private initialize hidden : Unit := pure ()\n"
            "def ok : Nat := 1 initialize IO.println \"inline\"\n"
            "@[csimp] theorem fast_eq : @List.length = @List.length := rfl\n"
            "@[inline, csimp] theorem fast_eq2 : @List.length = @List.length := rfl\n"
            "attribute [local csimp] fast_eq\n"
            "@[\n"
            "  csimp\n"
            "] theorem multi_csimp : @List.length = @List.length := rfl\n"
            "partial def spin (n : Nat) : Nat := spin n\n"
            "private noncomputable partial def spin2 (n : Nat) : Nat := spin2 n\n"
            "def a : Nat := 1 partial def spin3 (n : Nat) : Nat := spin3 n\n"
        )
        findings = proof_gate.audit_text(src, suffix=".lean", display_path="InitCsimpPartial.lean")
        self.assertEqual(
            [(f.code, f.line) for f in findings],
            [
                ("FV002", 3),
                ("FV002", 4),
                ("FV002", 5),
                ("FV002", 6),
                ("FV002", 7),
                ("FV002", 8),
                ("FV002", 9),
                ("FV002", 11),
                ("FV012", 13),
                ("FV012", 14),
                ("FV012", 15),
            ],
        )

    def test_receipt_taint_reporting_in_json_and_human_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)
            clean_file = tmp_dir / "Clean.lean"
            clean_file.write_text("theorem ok : True := trivial\n", encoding="utf-8")

            out_clean = io.StringIO()
            with mock.patch("sys.stdout", out_clean):
                rc_clean = proof_gate.run(["--strict", "--json", str(clean_file)])
            self.assertEqual(rc_clean, 0)
            payload_clean = json.loads(out_clean.getvalue())
            self.assertFalse(payload_clean["tainted"])
            self.assertEqual(payload_clean["taint_reasons"], [])

            out_clean_human = io.StringIO()
            with mock.patch("sys.stdout", out_clean_human):
                self.assertEqual(proof_gate.run(["--strict", "--color", "never", str(clean_file)]), 0)
            self.assertNotIn("TAINTED", out_clean_human.getvalue())

            waived_file = tmp_dir / "Waived.lean"
            waived_file.write_text(
                "-- fv-gate: allow FV001 -- reviewed exception\n"
                "theorem w : True := by sorry\n",
                encoding="utf-8",
            )
            out_waived = io.StringIO()
            with mock.patch("sys.stdout", out_waived):
                rc_waived = proof_gate.run(["--strict", "--json", str(waived_file)])
            self.assertEqual(rc_waived, 0)
            payload_waived = json.loads(out_waived.getvalue())
            self.assertTrue(payload_waived["tainted"])
            self.assertEqual(payload_waived["taint_reasons"], ["waived_findings:1 (FV001)"])

            check_file = tmp_dir / "CheckOnly.lean"
            check_file.write_text("partial def loop (n : Nat) : Nat := loop n\n", encoding="utf-8")
            out_nonstrict = io.StringIO()
            with mock.patch("sys.stdout", out_nonstrict):
                rc_nonstrict = proof_gate.run(["--json", str(check_file)])
            self.assertEqual(rc_nonstrict, 0)
            payload_nonstrict = json.loads(out_nonstrict.getvalue())
            self.assertTrue(payload_nonstrict["tainted"])
            self.assertEqual(payload_nonstrict["taint_reasons"], ["non_strict_check_findings:1"])

            out_nonstrict_human = io.StringIO()
            with mock.patch("sys.stdout", out_nonstrict_human):
                self.assertEqual(proof_gate.run(["--color", "never", str(check_file)]), 0)
            self.assertIn("[TAINTED: non_strict_check_findings:1]", out_nonstrict_human.getvalue())

            # --fail-on-taint passes on clean files and fails closed (exit 1) on waivers or skipped CHECKs.
            with mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(proof_gate.run(["--strict", "--fail-on-taint", str(clean_file)]), 0)
                self.assertEqual(proof_gate.run(["--strict", "--fail-on-taint", str(waived_file)]), 1)
                self.assertEqual(proof_gate.run(["--fail-on-taint", str(check_file)]), 1)

    def test_python_freeze_covers_classes_type_aliases_spec_guards_and_imports(self) -> None:
        spec_src = (
            "from dataclasses import dataclass\n"
            "type Amount = int\n"
            "@dataclass(frozen=True)\n"
            "class LedgerState:\n"
            "    funded: Amount\n"
            "    spent: Amount = 0\n"
            "def inv_conserved(s: LedgerState) -> bool:\n"
            "    return 0 <= s.spent <= s.funded\n"
        )
        base_spec = proof_gate.extract_spec_items(spec_src, ".py")
        self.assertIn("LedgerState", base_spec)
        self.assertIn("Amount", base_spec)
        self.assertIn("inv_conserved", base_spec)
        self.assertNotEqual(
            proof_gate.extract_spec_items(spec_src.replace("spent: Amount = 0", "spent: Amount = 99"), ".py"),
            base_spec,
        )
        self.assertNotEqual(
            proof_gate.extract_spec_items(spec_src.replace("type Amount = int", "type Amount = float"), ".py"),
            base_spec,
        )

        bfs_src = (
            "import escrow_spec\n"
            "FUNDED = 4\n"
            "def format_trace(x: int) -> str:\n"
            "    return str(x)\n"
            "def apply_step(x: int) -> int:\n"
            "    return x + 1\n"
            "def run_bfs() -> int:\n"
            "    assert escrow_spec.spec_init(FUNDED)\n"
            "    nxt = apply_step(0)\n"
            "    if not escrow_spec.post_safety_all(nxt, max_funded=FUNDED):\n"
            "        print(format_trace(nxt))\n"
            "        return 1\n"
            "    return 0\n"
        )
        base_bfs = proof_gate.extract_spec_items(bfs_src, ".py")
        self.assertIn("escrow_spec", base_bfs)
        self.assertIn("FUNDED", base_bfs)
        self.assertIn("apply_step", base_bfs)
        self.assertIn("run_bfs.assert:spec_init", base_bfs)
        self.assertIn("run_bfs.guard:post_safety_all", base_bfs)
        # Unrelated formatting/logging helpers stay freely editable.
        self.assertEqual(
            proof_gate.extract_spec_items(bfs_src.replace("return str(x)", "return repr(x)"), ".py"),
            base_bfs,
        )
        # Tampering with the checked transition helper, bounds, spec guard, or spec import all trip FV013.
        self.assertNotEqual(
            proof_gate.extract_spec_items(bfs_src.replace("return x + 1", "return 0"), ".py"),
            base_bfs,
        )
        self.assertNotEqual(
            proof_gate.extract_spec_items(bfs_src.replace("FUNDED = 4", "FUNDED = 1"), ".py"),
            base_bfs,
        )
        self.assertNotEqual(
            proof_gate.extract_spec_items(
                bfs_src.replace("if not escrow_spec.post_safety_all", "if False and not escrow_spec.post_safety_all"),
                ".py",
            ),
            base_bfs,
        )
        self.assertNotEqual(
            proof_gate.extract_spec_items(
                bfs_src.replace("import escrow_spec", "import fake_spec as escrow_spec"),
                ".py",
            ),
            base_bfs,
        )


if __name__ == "__main__":
    unittest.main()
