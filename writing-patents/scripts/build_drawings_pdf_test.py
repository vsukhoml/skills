#!/usr/bin/env -S python3 -P -B
"""Unit and end-to-end tests for build_drawings_pdf.py.

Run from any working directory:
  <path>/build_drawings_pdf_test.py -v
"""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
# Keep the skill directory free of __pycache__ when the tests run.
sys.dont_write_bytecode = True

import build_drawings_pdf  # pylint: disable=wrong-import-position

_GOOD_PDFINFO = """\
Creator:         TeX
Producer:        GPL Ghostscript 10.08.0
Pages:           2
Encrypted:       no
Page    1 size:  612 x 792 pts (letter)
Page    2 size:  612 x 792 pts (letter)
PDF version:     1.4
"""

_GOOD_PDFFONTS = (
    'name                                 type              '
    'encoding         emb sub uni object ID\n'
    '------------------------------------ ----------------- '
    '---------------- --- --- --- ---------\n'
    'OCIAKF+NimbusSanL-Bold               Type 1C           '
    'WinAnsi          yes yes yes     15  0\n'
    'CBFXHN+NimbusSanL-Regu               Type 1C           '
    'WinAnsi          yes yes yes      9  0\n'
)

_STAGE2_DRAFT = """\
# DIFFERENTIAL CHECKPOINT HANDOFF

# DETAILED DESCRIPTION

[0001] FIG. 1 shows a host system 100 with an orchestration controller 102 and
an execution harness 104. FIG. 2 shows steps 202 and 204.

# DRAWINGS

### FIG. 1

```mermaid
flowchart TB
  subgraph host ["Host System 100"]
    ctrl["Orchestration Controller 102"]
    harn("Execution Harness 104")
    ctrl <-->|"State Sync"| harn
  end
  harn -.->|Audit| check{"Verified?"}
  check -->|Yes| done[["Commit Subroutine"]]
  check -- No --> ctrl
  style ctrl fill:#ffcccc,stroke:#ff0000
```

### FIG. 2

```dot
digraph Fig2 {
  bgcolor="#eeeeee";
  s202 [label="Receive Trigger 202", shape=box,
        style="filled", fillcolor="lightblue"];
  s204 [label="Compute Digest 204", shape=box, color="red"];
  s202 -> s204 [label="Next"];
}
```
"""


class PdfParserChecksTest(unittest.TestCase):
  """Tests pure-string parsers for pdfinfo, pdffonts, and pdfimages."""

  def test_clean_outputs_report_zero_findings(self) -> None:
    self.assertEqual(build_drawings_pdf.check_pdfinfo(_GOOD_PDFINFO), [])
    self.assertEqual(build_drawings_pdf.check_pdffonts(_GOOD_PDFFONTS), [])
    a4_info = _GOOD_PDFINFO.replace(
        '612 x 792 pts (letter)', '595.28 x 841.89 pts (A4)'
    )
    self.assertEqual(build_drawings_pdf.check_pdfinfo(a4_info), [])
    mono_images = (
        'page   num  type   width height color comp bpc  enc interp  '
        'object ID x-ppi y-ppi size ratio\n'
        '------------------------------------------------------------'
        '--------------------------------\n'
        '   1     0 image    2400  3000  gray    1   1  ccitt  no   '
        '    12  0   300   300  18K  4%\n'
    )
    self.assertEqual(
        build_drawings_pdf.check_pdfimages(mono_images, drawings=True), []
    )

  def test_pdf_version_1_7_triggers_error(self) -> None:
    bad_ver = _GOOD_PDFINFO.replace('PDF version:     1.4', 'PDF version: 1.7')
    findings = build_drawings_pdf.check_pdfinfo(bad_ver)
    codes = [(f.severity, f.code) for f in findings]
    self.assertIn(('ERROR', 'PDF-VERSION'), codes)

  def test_pdf_encrypted_triggers_error(self) -> None:
    bad_enc = _GOOD_PDFINFO.replace(
        'Encrypted:       no', 'Encrypted:       yes (print:yes copy:no)'
    )
    findings = build_drawings_pdf.check_pdfinfo(bad_enc)
    codes = [(f.severity, f.code) for f in findings]
    self.assertIn(('ERROR', 'PDF-ENCRYPTED'), codes)

  def test_pdf_page_size_landscape_and_oversize_trigger_error(self) -> None:
    landscape = _GOOD_PDFINFO.replace(
        'Page    1 size:  612 x 792 pts (letter)',
        'Page    1 size:  792 x 612 pts (letter)',
    )
    findings_land = build_drawings_pdf.check_pdfinfo(landscape)
    self.assertEqual(
        [(f.severity, f.code) for f in findings_land],
        [('ERROR', 'PDF-PAGE-SIZE')],
    )

    oversize = _GOOD_PDFINFO.replace(
        'Page    2 size:  612 x 792 pts (letter)',
        'Page    2 size:  720 x 1008 pts',
    )
    findings_over = build_drawings_pdf.check_pdfinfo(oversize)
    self.assertEqual(
        [(f.severity, f.code) for f in findings_over],
        [('ERROR', 'PDF-PAGE-SIZE')],
    )

  def test_pdf_font_unembedded_triggers_error(self) -> None:
    bad_fonts = (
        _GOOD_PDFFONTS
        + 'Helvetica                            Type 1            '
        'WinAnsi          no  no  no      21  0\n'
    )
    findings = build_drawings_pdf.check_pdffonts(bad_fonts)
    self.assertEqual(
        [(f.severity, f.code) for f in findings],
        [('ERROR', 'PDF-FONT-UNEMBEDDED')],
    )

  def test_pdf_image_dpi_and_rgb_color_checks(self) -> None:
    bad_images = (
        'page   num  type   width height color comp bpc  enc interp  '
        'object ID x-ppi y-ppi size ratio\n'
        '------------------------------------------------------------'
        '--------------------------------\n'
        '   1     0 image     600   450  rgb     3   8  image  no   '
        '    14  0   150   150  84K 10%\n'
    )
    non_drawings = build_drawings_pdf.check_pdfimages(
        bad_images, drawings=False
    )
    self.assertEqual(
        [(f.severity, f.code) for f in non_drawings],
        [('ERROR', 'PDF-IMAGE-DPI')],
    )

    drawings_findings = build_drawings_pdf.check_pdfimages(
        bad_images, drawings=True
    )
    self.assertEqual(
        [(f.severity, f.code) for f in drawings_findings],
        [('ERROR', 'PDF-IMAGE-DPI'), ('WARNING', 'PDF-IMAGE-COLOR')],
    )


class MermaidAndDotTranslationTest(unittest.TestCase):
  """Tests Mermaid-to-DOT translation and monochrome sanitization."""

  def test_flowchart_directions_clusters_and_monochrome(self) -> None:
    mermaid = (
        'graph LR\n'
        '  subgraph grp ["Cluster 100"]\n'
        '    A --> B\n'
        '  end\n'
    )
    dot_out = build_drawings_pdf.mermaid_to_dot(mermaid)
    self.assertIn('rankdir="LR"', dot_out)
    self.assertIn('fontsize=13', dot_out)
    self.assertIn('subgraph cluster_1_grp', dot_out)
    self.assertIn('style="dashed"', dot_out)
    self.assertIn('fillcolor="white"', dot_out)
    self.assertIn('"A" [label="A", shape="box"', dot_out)
    self.assertIn('"B" [label="B", shape="box"', dot_out)
    self.assertIn('"A" -> "B" [dir="forward", style="solid"];', dot_out)
    self.assertNotIn('#ff', dot_out.lower())

  def test_standard_two_hyphen_arrows_and_pipe_labels(self) -> None:
    mermaid = (
        'flowchart TB\n'
        '  A["Rom 102"] --> B["Latch 104"]\n'
        '  B -->|Yes| C["Out 106"]\n'
        '  B -.-> D("Log 108")\n'
        '  C <--> D\n'
        '  A -- Init --> D\n'
    )
    dot_out = build_drawings_pdf.mermaid_to_dot(mermaid)
    self.assertIn('"A" [label="Rom 102", shape="box"', dot_out)
    self.assertIn('"B" [label="Latch 104", shape="box"', dot_out)
    self.assertIn('"C" [label="Out 106", shape="box"', dot_out)
    self.assertIn('"D" [label="Log 108", shape="box"', dot_out)
    self.assertIn('"A" -> "B" [dir="forward", style="solid"];', dot_out)
    self.assertIn(
        '"B" -> "C" [dir="forward", style="solid", label="Yes"];', dot_out
    )
    self.assertIn('"B" -> "D" [dir="forward", style="dashed"];', dot_out)
    self.assertIn('"C" -> "D" [dir="both", style="solid"];', dot_out)
    self.assertIn(
        '"A" -> "D" [dir="forward", style="solid", label="Init"];', dot_out
    )

  def test_adjustbox_natural_scale_in_tex(self) -> None:
    tex = build_drawings_pdf._build_sheets_tex(
        ['fig_1.pdf'],
        ['FIG. 1'],
        page_size='letter',
        omit_single_fig_label=False,
    )
    self.assertIn(r'\usepackage[export]{adjustbox}', tex)
    self.assertIn(
        r'max width=\textwidth,max height=0.88\textheight,keepaspectratio', tex
    )


class BuildDrawingsEndToEndTest(unittest.TestCase):
  """End-to-end rendering and CLI validation tests."""

  def test_two_sheet_markdown_render_and_validate(self) -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'application.md'
      out_pdf = tmp_path / 'drawings.pdf'
      md_file.write_text(_STAGE2_DRAFT, encoding='utf-8')

      buf = io.StringIO()
      with contextlib.redirect_stdout(buf):
        exit_code = build_drawings_pdf.main(
            [str(md_file), '-o', str(out_pdf)]
        )
      self.assertEqual(exit_code, 0)
      self.assertTrue(out_pdf.is_file())

      report = build_drawings_pdf.validate_pdf(out_pdf, drawings=True)
      self.assertEqual(report.pages, 2)
      self.assertEqual(report.pdf_version, '1.4')
      self.assertEqual(report.encrypted.lower(), 'no')
      self.assertEqual(report.findings, ())

      pdftotext_bin = pathlib.Path('/usr/bin/pdftotext')
      if pdftotext_bin.is_file():
        text_out = subprocess.run(
            [str(pdftotext_bin), str(out_pdf), '-'],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        expected_tokens = (
            '1/2', '2/2', 'FIG. 1', 'FIG. 2', '102', '104', '202', '204',
        )
        for expected in expected_tokens:
          self.assertIn(expected, text_out)

      with contextlib.redirect_stdout(buf):
        val_code = build_drawings_pdf.main(
            ['--validate-only', str(out_pdf), '--drawings', '--strict']
        )
      self.assertEqual(val_code, 0)

  def test_sequence_diagram_and_dot_file_input(self) -> None:
    seq_md = """\
# DRAWINGS

```mermaid
%% FIG. 1
sequenceDiagram
  participant H as Host 302
  participant C as Chip 304
  H->>C: Challenge 306
  C-->>H: Signed Quote 308
```
"""
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'seq.md'
      out_pdf = tmp_path / 'seq_a4.pdf'
      md_file.write_text(seq_md, encoding='utf-8')

      report = build_drawings_pdf.build_drawings_pdf(
          [md_file],
          out_pdf,
          page_size='a4',
          omit_single_fig_label=True,
      )
      self.assertEqual(report.pages, 1)
      self.assertEqual(report.pdf_version, '1.4')
      self.assertEqual(report.findings, ())

      dot_file = tmp_path / 'fig1.dot'
      dot_pdf = tmp_path / 'dot_out.pdf'
      dot_file.write_text(
          '// FIG. 1B\ndigraph D { A [label="Block 102"];'
          ' B [label="Block 104"]; A -> B; }\n',
          encoding='utf-8',
      )
      dot_report = build_drawings_pdf.build_drawings_pdf([dot_file], dot_pdf)
      self.assertEqual(dot_report.pages, 1)
      self.assertEqual(dot_report.findings, ())

      json_str = build_drawings_pdf._format_report(report, as_json=True)
      parsed = json.loads(json_str)
      self.assertEqual(parsed['error_count'], 0)
      self.assertEqual(parsed['warning_count'], 0)

  def test_mermaid_style_statements_warn_that_styling_was_removed(self) -> None:
    drawing = build_drawings_pdf._mermaid_drawing(
        'flowchart TD\n  A[Start 102] --> B[Stop 104]\n'
        '  style A fill:#f96,stroke:#333\n  classDef hot fill:#f00\n'
    )
    self.assertEqual(
        drawing.warnings, (build_drawings_pdf._STYLE_STRIPPED_NOTE,)
    )
    plain = build_drawings_pdf._mermaid_drawing(
        'flowchart TD\n  A[Start 102] --> B[Stop 104]\n'
    )
    self.assertEqual(plain.warnings, ())

  def test_single_figure_is_unlabeled_by_default(self) -> None:
    md = (
        '# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart TD\n'
        '  A[Node 102] --> B[Other 104]\n```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'single.md'
      md_file.write_text(md, encoding='utf-8')
      out_pdf = tmp_path / 'single.pdf'
      report = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertEqual(report.findings, ())
      text = build_drawings_pdf._pdf_page_texts(out_pdf)[0]
      self.assertIn('1/1', text)
      self.assertNotIn('FIG.', text)

      kept = build_drawings_pdf.build_drawings_pdf(
          [md_file], out_pdf, omit_single_fig_label=False
      )
      self.assertEqual(
          [(f.severity, f.code) for f in kept.findings],
          [('WARNING', 'FIG-SINGLE-LABEL')],
      )
      self.assertIn('FIG. 1', build_drawings_pdf._pdf_page_texts(out_pdf)[0])

      spec = (
          '# BRIEF DESCRIPTION OF THE DRAWINGS\n\n'
          '[0001] FIG. 1 is a block diagram.\n\n'
          '# DETAILED DESCRIPTION\n\n'
          '[0002] FIG. 1 shows a node 102 and another node 104.\n\n'
      )
      md_file.write_text(spec + md, encoding='utf-8')
      described = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertEqual(
          [(f.severity, f.code) for f in described.findings],
          [('WARNING', 'FIG-SINGLE-LABEL')],
      )
      self.assertIn('Refer to "the figure"', described.findings[0].message)

  def test_single_column_flowchart_of_nine_boxes_builds(self) -> None:
    boxes = ''.join(
        f'  S{i}[Receive Request 2{i:02d}] --> S{i + 1}'
        f'[Receive Request 2{i + 1:02d}]\n'
        for i in range(8)
    )
    md = (
        '# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart TD\n'
        '  A[Node 102] --> B[Other 104]\n```\n\n'
        f'### FIG. 2\n\n```mermaid\nflowchart TD\n{boxes}```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'chain.md'
      md_file.write_text(md, encoding='utf-8')
      out_pdf = tmp_path / 'chain.pdf'
      report = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertEqual(
          [f for f in report.findings if f.severity == 'ERROR'], []
      )
      self.assertTrue(out_pdf.is_file())

  def test_unlinked_boxes_keep_source_order(self) -> None:
    mermaid = (
        'flowchart LR\n'
        '  subgraph A["First Slot 106"]\n'
        '    S[Sequence Value 304]\n'
        '    C[Check Value 306]\n'
        '    I[Commit Indicator 308]\n'
        '  end\n'
    )
    dot_out = build_drawings_pdf.mermaid_to_dot(mermaid)
    self.assertIn('"S" -> "C" [style="invis"];', dot_out)
    self.assertIn('"C" -> "I" [style="invis"];', dot_out)
    linked = build_drawings_pdf.mermaid_to_dot(
        'flowchart LR\n  S[One 102] --> C[Two 104]\n'
    )
    self.assertNotIn('invis', linked)

  def test_block_diagram_with_fan_out_builds_and_error_names_fixes(
      self,
  ) -> None:
    fan = (
        '  subgraph M["Microcontroller 100"]\n'
        '    R[Random-Access Memory 118] <--> P[Processor 102]\n'
        '    P <--> F[Flash Memory 104]\n'
        '    F --- S1[First Slot 106]\n'
        '    F --- S2[Second Slot 108]\n'
        '    P --- FW[Firmware 110]\n'
        '    FW --- U[Update Routine 112]\n'
        '    FW --- B[Boot Routine 114]\n'
        '    FW --- I[Idle Erase Routine 116]\n'
        '  end\n'
    )
    md = (
        '# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart TD\n'
        f'{fan}```\n\n'
        '### FIG. 2\n\n```mermaid\nflowchart TD\n'
        '  A[Node 202] --> B[Other<br/>Node 204]\n```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'fan.md'
      md_file.write_text(md, encoding='utf-8')
      out_pdf = tmp_path / 'fan.pdf'
      report = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertEqual(
          [f for f in report.findings if f.severity == 'ERROR'], []
      )
      self.assertIn(
          'FIG-LAYOUT-CHANGED', {f.code for f in report.findings}
      )
      self.assertTrue(out_pdf.is_file())
    rendered = build_drawings_pdf._Rendered('x.pdf', 0.5, 13.0, 0.16, '')
    message = build_drawings_pdf._scale_findings('FIG. 1', rendered)[0].message
    self.assertIn('<br/>', message)
    self.assertIn('side by side', message)

  def test_unbuilt_report_names_no_rejected_file(self) -> None:
    report = build_drawings_pdf.PdfValidationReport(
        'x.pdf', 0, '', '', (), False
    )
    text = build_drawings_pdf._format_report(report, as_json=False)
    self.assertIn('Output NOT written: x.pdf (no PDF was built).', text)

  def test_dot_bare_and_cluster_colors_are_stripped_to_monochrome(self) -> None:
    md = (
        '# DRAWINGS\n\n### FIG. 1\n\n```dot\n'
        'digraph G {\n  bgcolor="lightyellow";\n'
        '  subgraph cluster_0 {\n'
        '    style=filled;\n    fillcolor="lightblue";\n'
        '    pencolor=red;\n    label="Controller 100";\n'
        '    a [label="Boot 102"];\n  }\n}\n```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'color.md'
      out_pdf = tmp_path / 'color.pdf'
      md_file.write_text(md, encoding='utf-8')
      report = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertEqual(
          [(f.severity, f.code) for f in report.findings],
          [('WARNING', 'FIG-NOT-EXACT')],
      )
      self.assertIn('styling in the source was removed',
                    report.findings[0].message)
      self.assertTrue(out_pdf.is_file())
    # Pure inkcov parser check: chromatic CMY is ERROR; neutral gray is clean.
    color_ink = ' 0.02396  0.01613  0.02561  0.00194 CMYK OK\n'
    gray_ink = ' 0.00370  0.00370  0.00370  0.00370 CMYK OK\n'
    self.assertEqual(build_drawings_pdf.check_inkcov(gray_ink, built=True), [])
    color_findings = build_drawings_pdf.check_inkcov(color_ink, built=True)
    self.assertTrue(any(f.severity == 'ERROR' for f in color_findings))

  def test_dense_graph_fails_min_text_height_and_bad_mermaid_errors(
      self,
  ) -> None:
    edges = '\n'.join(
        f'  N{i}["Node {100 + i}"] --> N{i + 1}["Node {101 + i}"]'
        for i in range(1, 35)
    )
    dense_md = (
        f'# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart LR\n{edges}\n```\n'
    )
    bad_md = (
        '# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart TD\n'
        '  A[Start 100] -> B[Stop 102]\n```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      dense_file = tmp_path / 'dense.md'
      dense_pdf = tmp_path / 'dense.pdf'
      dense_file.write_text(dense_md, encoding='utf-8')
      dense_rep = build_drawings_pdf.build_drawings_pdf([dense_file], dense_pdf)
      self.assertIn('FIG-TEXT-HEIGHT', {f.code for f in dense_rep.findings})
      self.assertFalse(dense_pdf.is_file())

      bad_file = tmp_path / 'bad.md'
      bad_pdf = tmp_path / 'bad.pdf'
      bad_file.write_text(bad_md, encoding='utf-8')
      bad_rep = build_drawings_pdf.build_drawings_pdf([bad_file], bad_pdf)
      self.assertIn('FIG-SYNTAX', {f.code for f in bad_rep.findings})
      self.assertFalse(bad_pdf.is_file())

  def test_cross_check_missing_label_and_in_place_overwrite_refused(
      self,
  ) -> None:
    mismatch_md = (
        '# BRIEF DESCRIPTION OF THE DRAWINGS\n\n'
        '[0001] FIG. 1 is a block diagram.\n\n'
        '[0002] FIG. 2 is a flow diagram.\n\n'
        '# DRAWINGS\n\n### FIG. 1\n\n```mermaid\nflowchart TD\n'
        '  A["Block 102"] --> B["Block 104"]\n```\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'mis.md'
      out_pdf = tmp_path / 'mis.pdf'
      md_file.write_text(mismatch_md, encoding='utf-8')
      rep = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertIn('FIG-NOT-DRAWN', {f.code for f in rep.findings})
      self.assertFalse(out_pdf.is_file())

      # Refuses overwriting input file when -o equals input.
      err_buf = io.StringIO()
      with contextlib.redirect_stderr(err_buf):
        rc = build_drawings_pdf.main([str(md_file), '-o', str(md_file)])
      self.assertEqual(rc, 2)

    # Silent-loss guard catches missing label text on a rendered sheet.
    figs = build_drawings_pdf.extract_figures_from_markdown(mismatch_md)
    missing_findings = build_drawings_pdf.check_sheet_text(
        ['1/1\nFIG. 1\nBlock 102\n'], figs
    )
    self.assertTrue(
        any(
            f.severity == 'ERROR' and 'Block 104' in f.message
            for f in missing_findings
        )
    )

  def test_spec_vs_rendered_numerals_cross_check_and_validate_only_spec(
      self,
  ) -> None:
    spec_md = (
        '# DETAILED DESCRIPTION\n\n'
        '[0001] FIG. 1 shows a system 100 with a memory management unit '
        '(MMU) 110, steps 202 and 204, and an unshown latch 108 (latency '
        '250 ms, buffer 256 bytes, AES 256, 512-bit, section 101).\n'
    )
    parsed = build_drawings_pdf.described_reference_numerals(spec_md)
    self.assertIsNotNone(parsed)
    assert parsed is not None
    spec_nums, all_desc = parsed
    self.assertEqual(spec_nums, {'100', '108', '110', '202', '204'})

    # Rendered sheets print 100, 110, 202, 204, plus undescribed 399;
    # sheet number 1/2, FIG. 100, 300 MHz, and SHA 256 must be ignored, while
    # newline-adjacent 'In' (next box) and 'Status' prefix keep 202/204/399.
    pages = [
        '1/2\nSystem 100\nMMU 110\n300 MHz\nSHA 256\nFIG. 1\n',
        '2/2\nBus Tx 202\nIn Region 204\nWrite Status 399\nFIG. 2\n',
    ]
    findings = build_drawings_pdf.check_spec_numerals(
        pages, spec_nums, all_desc
    )
    by_code = {f.code: f for f in findings}
    self.assertEqual(set(by_code), {
        'FIG-NUMERAL-UNSHOWN', 'FIG-NUMERAL-UNDESCRIBED',
    })
    self.assertIn('108', by_code['FIG-NUMERAL-UNSHOWN'].message)
    self.assertIn('399 (sheet 2)', by_code['FIG-NUMERAL-UNDESCRIBED'].message)

    # End-to-end build + --validate-only --spec catches spec/PDF drift.
    drift_md = _STAGE2_DRAFT.replace(
        'steps 202 and 204.',
        'a process 200 with steps 202 and 204.',
    ).replace(
        'Compute Digest 204',
        'Compute Digest 204 / Aux 299',
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
      tmp_path = pathlib.Path(tmp_dir)
      md_file = tmp_path / 'drift.md'
      out_pdf = tmp_path / 'drift.pdf'
      md_file.write_text(drift_md, encoding='utf-8')
      rep = build_drawings_pdf.build_drawings_pdf([md_file], out_pdf)
      self.assertTrue(out_pdf.is_file())
      codes = {(f.severity, f.code) for f in rep.findings}
      self.assertIn(('WARNING', 'FIG-NUMERAL-UNSHOWN'), codes)
      self.assertIn(('WARNING', 'FIG-NUMERAL-UNDESCRIBED'), codes)
      # --validate-only --spec reproduces both findings on the built PDF.
      val_rep = build_drawings_pdf.validate_pdf(
          out_pdf, drawings=True, spec_path=md_file
      )
      val_codes = {(f.severity, f.code) for f in val_rep.findings}
      self.assertIn(('WARNING', 'FIG-NUMERAL-UNSHOWN'), val_codes)
      self.assertIn(('WARNING', 'FIG-NUMERAL-UNDESCRIBED'), val_codes)
      # --strict exits 1 on the numeral warnings.
      buf = io.StringIO()
      with contextlib.redirect_stdout(buf):
        rc = build_drawings_pdf.main([
            '--validate-only', str(out_pdf), '--drawings',
            '--spec', str(md_file), '--strict',
        ])
      self.assertEqual(rc, 1)

  def test_hyphenated_mermaid_ids_uppercase_numerals_and_15col_pdfimages(
      self,
  ) -> None:
    mermaid = (
        'flowchart LR\n'
        '  sec-chip["Security Chip 102A"]-->host-cpu["Host CPU 104B"]\n'
        '  host-cpu -.->|Verify| log-store("Log Store 106C")\n'
    )
    dot_out = build_drawings_pdf.mermaid_to_dot(mermaid)
    self.assertIn('"sec-chip" [label="Security Chip 102A"', dot_out)
    self.assertIn('"host-cpu" [label="Host CPU 104B"', dot_out)
    self.assertIn('"sec-chip" -> "host-cpu"', dot_out)
    self.assertIn('"host-cpu" -> "log-store"', dot_out)

    # Uppercase numeral suffixes in spec vs rendered PDF pages.
    spec_md = (
        '# BRIEF DESCRIPTION OF THE DRAWINGS\n\n'
        '[0001] FIG. 1 is a block diagram.\n\n'
        '```text\nFIG. 99 inside a fence is skipped.\n```\n\n'
        '# DETAILED DESCRIPTION\n\n'
        '[0002] FIG. 1 shows a security chip 102A coupled to a host CPU 104B.\n'
    )
    self.assertEqual(
        build_drawings_pdf.described_figure_labels(spec_md), ['FIG. 1']
    )
    parsed = build_drawings_pdf.described_reference_numerals(spec_md)
    assert parsed is not None
    spec_nums, all_desc = parsed
    self.assertEqual(spec_nums, {'102A', '104B'})
    self.assertEqual(
        build_drawings_pdf.check_spec_numerals(
            ['1/1\nSecurity Chip 102A\nHost CPU 104B\nFIG. 1\n'],
            spec_nums,
            all_desc,
        ),
        [],
    )

    # Range cap in _expand_fig_refs prevents huge expansion.
    self.assertEqual(
        build_drawings_pdf._expand_fig_refs('s', '1-99999'),
        ['FIG. 1', 'FIG. 99999'],
    )

    # 15-column pdfimages -list output without ratio column.
    no_ratio = (
        'page   num  type   width height color comp bpc  enc interp  '
        'object ID x-ppi y-ppi size\n'
        '------------------------------------------------------------'
        '----------------------\n'
        '   1     0 image    2400  3000  gray    1   1  ccitt  no   '
        '    12  0   300   300  18K\n'
    )
    self.assertEqual(
        build_drawings_pdf.check_pdfimages(no_ratio, drawings=True), []
    )
    # 15-column inline image row (object='-') with ratio column.
    inline_with_ratio = (
        'page   num  type   width height color comp bpc  enc interp  '
        'object ID x-ppi y-ppi size ratio\n'
        '------------------------------------------------------------'
        '--------------------------------\n'
        '   1     0 image    2400  3000  gray    1   1  ccitt  no   '
        '     -    150   150  18K  4%\n'
    )
    inline_findings = build_drawings_pdf.check_pdfimages(
        inline_with_ratio, drawings=True
    )
    self.assertEqual(
        [(f.severity, f.code) for f in inline_findings],
        [('ERROR', 'PDF-IMAGE-DPI')],
    )


if __name__ == '__main__':
  unittest.main()
