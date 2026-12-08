#!/usr/bin/env -S python3 -P -B
"""Unit tests for export_uspto_docx.py.

Run from any working directory:
  <path>/export_uspto_docx_test.py -v
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
# Keep the skill directory free of __pycache__ when the tests run.
sys.dont_write_bytecode = True

import export_uspto_docx  # pylint: disable=wrong-import-position

_W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
_A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'

_TEMPLATE_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / 'assets'
    / 'uspto_initial_filing_template_2025_08.docx'
)

_STAGE2_DRAFT_MD = """\
> **Patent Counsel Cover Note:** Claim support matrix verified against FIG. 1
> and FIG. 2. Do not include this banner in the Patent Center DOCX body.

<!-- Internal drafting note: verify provisional serial number in ADS -->

# DIFFERENTIAL CHECKPOINT HANDOFF BETWEEN EXECUTION HARNESSES

> Cover note blockquote under title that must also be stripped.

# CROSS-REFERENCE TO RELATED APPLICATIONS

[0001] Not Applicable.

# BACKGROUND

[0002] Long-running automated tasks are often executed by an execution harness
that maintains an execution graph in volatile memory. Conventional approaches
serialize the entire graph during migration and re-evaluate unmodified nodes.

# BRIEF SUMMARY OF THE INVENTION

[0003] In one general aspect, this specification describes a method and system
for handing off execution using a differential checkpoint structure
`checkpoint_delta_t` with **zero** redundant node evaluation and *minimal*
serialization overhead.

# BRIEF DESCRIPTION OF THE DRAWINGS

[0004] FIG. 1 is a block diagram of an example system architecture.

[0005] FIG. 2 is a flow diagram of an example handoff process.

# DETAILED DESCRIPTION

## System Architecture

[0006] FIG. 1 shows an orchestration controller 102 coupled to a first
execution harness 104 and a second execution harness 106. The orchestration
controller 102 computes a digest `sha256_merkle_root` over modified nodes of
an execution graph 108.

[0007] FIG. 2 shows operations 202, 204, and 206 performed by the orchestration
controller 102 during live handoff.

<!-- PAGE BREAK -->

# CLAIMS

What is claimed is:

1. A computer-implemented method comprising:
   receiving, by an orchestration controller, a handoff trigger during
   execution of a first execution harness maintaining an execution graph in
   volatile memory;
   computing, by the orchestration controller, a differential checkpoint
   encoding one or more modified nodes of the execution graph relative to a
   baseline digest; and
   instantiating, by the orchestration controller, a second execution harness
   from the differential checkpoint without re-evaluating unmodified nodes of
   the execution graph.

2. The computer-implemented method of claim 1, wherein computing the
differential checkpoint comprises hashing payloads of the one or more modified
nodes into a Merkle subtree digest.

<!-- PAGE BREAK -->

# ABSTRACT OF THE DISCLOSURE

An orchestration controller receives a handoff trigger while a first execution
harness executes a task using an execution graph in volatile memory. The
orchestration controller computes a differential checkpoint encoding nodes that
changed relative to a baseline digest and instantiates a second execution
harness from the differential checkpoint without re-evaluating unchanged nodes.

# DRAWINGS

```mermaid
flowchart TD
  A["Orchestration Controller 102"] --> B["First Harness 104"]
  A --> C["Second Harness 106"]
```

```dot
digraph G {
  n202 -> n204 -> n206;
}
```
"""


def _w_tag(local: str) -> str:
  """Returns a qualified WordprocessingML tag name."""
  return f'{{{_W_NS}}}{local}'


def _mutate_docx_xml(
    src_docx: pathlib.Path,
    dst_docx: pathlib.Path,
    part_name: str,
    mutator: Callable[[ET.Element], None],
) -> None:
  """Copies src_docx to dst_docx while mutating one XML archive member."""
  with zipfile.ZipFile(src_docx, 'r') as src_zf:
    with zipfile.ZipFile(
        dst_docx, 'w', compression=zipfile.ZIP_DEFLATED
    ) as dst_zf:
      for info in src_zf.infolist():
        raw = src_zf.read(info.filename)
        if info.filename == part_name:
          root = ET.fromstring(raw)
          mutator(root)
          raw = ET.tostring(root, encoding='utf-8', xml_declaration=True)
        dst_zf.writestr(info.filename, raw)


class ExportUsptoDocxTest(unittest.TestCase):
  """Tests for USPTO Patent Center DOCX export and offline validation."""

  def test_raw_bundled_template_triggers_custom_xml_and_sdt(self) -> None:
    self.assertTrue(_TEMPLATE_PATH.is_file())
    findings = export_uspto_docx.validate_docx(_TEMPLATE_PATH)
    codes = {f.code for f in findings if f.severity == 'ERROR'}
    self.assertIn('DOCX-CUSTOM-XML', codes)
    self.assertIn('DOCX-SDT-CONTROL', codes)

    buf = io.StringIO()
    orig_stdout = sys.stdout
    try:
      sys.stdout = buf
      rc = export_uspto_docx.main(
          ['--validate-only', str(_TEMPLATE_PATH), '--json']
      )
    finally:
      sys.stdout = orig_stdout
    self.assertEqual(rc, 1)
    payload = json.loads(buf.getvalue())
    self.assertGreaterEqual(payload['error_count'], 2)

  def test_export_stage2_markdown_and_separate_dir_clean(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      md_path = tmp_dir / 'draft.md'
      out_docx = tmp_dir / 'application.docx'
      sep_dir = tmp_dir / 'separate'
      md_path.write_text(_STAGE2_DRAFT_MD, encoding='utf-8')

      buf = io.StringIO()
      orig_stdout = sys.stdout
      try:
        sys.stdout = buf
        rc = export_uspto_docx.main([
            str(md_path),
            '-o',
            str(out_docx),
            '--separate-dir',
            str(sep_dir),
            '--strict',
        ])
      finally:
        sys.stdout = orig_stdout

      self.assertEqual(rc, 0, msg=buf.getvalue())
      output_text = buf.getvalue()
      self.assertIn('0 ERROR, 0 WARNING', output_text)

      expected_files = (
          out_docx,
          sep_dir / 'specification.docx',
          sep_dir / 'claims.docx',
          sep_dir / 'abstract.docx',
      )
      for docx_file in expected_files:
        self.assertTrue(docx_file.is_file(), msg=str(docx_file))
        findings = export_uspto_docx.validate_docx(docx_file)
        self.assertEqual(findings, (), msg=f'{docx_file}: {findings}')

      self._verify_combined_docx_structure(out_docx)

  def _verify_combined_docx_structure(self, docx_path: pathlib.Path) -> None:
    with zipfile.ZipFile(docx_path, 'r') as zf:
      names = zf.namelist()
      self.assertFalse(any(n.startswith('customXml/') for n in names))
      self.assertFalse(any(n.startswith('word/glossary/') for n in names))
      self.assertIn('word/footer2.xml', names)
      footer_xml = zf.read('word/footer2.xml').decode('utf-8')
      self.assertIn('PAGE', footer_xml)
      self.assertIn('NUMPAGES', footer_xml)

      doc_root = ET.fromstring(zf.read('word/document.xml'))

    body = doc_root.find(_w_tag('body'))
    self.assertIsNotNone(body)
    assert body is not None

    paragraphs = [p for p in body if p.tag == _w_tag('p')]
    texts = [
        ''.join(t.text for t in p.iter(_w_tag('t')) if t.text)
        for p in paragraphs
    ]
    full_text = '\n'.join(texts)

    # Cover-note blockquotes, HTML comments, and DRAWINGS/mermaid stripped.
    self.assertNotIn('Patent Counsel Cover Note', full_text)
    self.assertNotIn('Cover note blockquote', full_text)
    self.assertNotIn('Internal drafting note', full_text)
    self.assertNotIn('DRAWINGS\nflowchart', full_text)
    self.assertNotIn('flowchart TD', full_text)
    self.assertNotIn('digraph G', full_text)
    self.assertNotIn('DRAWINGS', texts)

    # Title heading + title text emitted cleanly.
    self.assertEqual(texts[0], 'TITLE OF THE INVENTION')
    self.assertIn(
        'DIFFERENTIAL CHECKPOINT HANDOFF BETWEEN EXECUTION HARNESSES', texts[1]
    )

    # Section headings have no bold/underline, 12pt (sz=24), 1.5 line spacing.
    bg_idx = texts.index('BACKGROUND')
    bg_para = paragraphs[bg_idx]
    self.assertIsNone(bg_para.find(f'.//{_w_tag("b")}'))
    self.assertIsNone(bg_para.find(f'.//{_w_tag("u")}'))
    spacing = bg_para.find(f'{_w_tag("pPr")}/{_w_tag("spacing")}')
    self.assertIsNotNone(spacing)
    assert spacing is not None
    self.assertEqual(spacing.get(_w_tag('line')), '360')

    # Single explicit page break immediately before CLAIMS and ABSTRACT.
    claims_idx = texts.index('CLAIMS')
    abs_idx = texts.index('ABSTRACT OF THE DISCLOSURE')
    page_br_xpath = f'.//{_w_tag("br")}[@{_w_tag("type")}="page"]'
    self.assertGreater(claims_idx, 1)
    self.assertIsNotNone(paragraphs[claims_idx - 1].find(page_br_xpath))
    self.assertIsNone(paragraphs[claims_idx - 2].find(page_br_xpath))
    self.assertIsNotNone(paragraphs[abs_idx - 1].find(page_br_xpath))
    self.assertIsNone(paragraphs[abs_idx - 2].find(page_br_xpath))

    # Inline backtick spans rendered in Courier New without backticks.
    self.assertNotIn('`', full_text)
    courier_texts = []
    for run in body.iter(_w_tag('r')):
      rfonts = run.find(f'{_w_tag("rPr")}/{_w_tag("rFonts")}')
      if rfonts is not None and rfonts.get(_w_tag('ascii')) == 'Courier New':
        courier_texts.append(
            ''.join(t.text for t in run.iter(_w_tag('t')) if t.text)
        )
    self.assertIn('checkpoint_delta_t', courier_texts)
    self.assertIn('sha256_merkle_root', courier_texts)

    # Static claim numbering and indented clause continuation paragraphs.
    self.assertTrue(
        any(t.startswith('1. A computer-implemented') for t in texts)
    )
    self.assertTrue(
        any(t.startswith('2. The computer-implemented') for t in texts)
    )
    indented = [
        p
        for p in paragraphs
        if p.find(f'{_w_tag("pPr")}/{_w_tag("ind")}') is not None
    ]
    self.assertGreaterEqual(len(indented), 3)

    # Letter geometry on sectPr.
    sect_pr = body.find(_w_tag('sectPr'))
    self.assertIsNotNone(sect_pr)
    assert sect_pr is not None
    pg_sz = sect_pr.find(_w_tag('pgSz'))
    assert pg_sz is not None
    self.assertEqual(pg_sz.get(_w_tag('w')), '12240')
    self.assertEqual(pg_sz.get(_w_tag('h')), '15840')

  def test_existing_title_of_invention_heading_not_duplicated(self) -> None:
    md = (
        '# TITLE OF THE INVENTION\n\n'
        'ADAPTIVE HARDWARE KEY ROTATION\n\n'
        '# BACKGROUND\n\n'
        '[0001] Background paragraph.\n'
    )
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      md_path = tmp_dir / 'title.md'
      out_docx = tmp_dir / 'title.docx'
      md_path.write_text(md, encoding='utf-8')
      export_uspto_docx.export_markdown_to_docx(
          markdown_path=md_path, output_path=out_docx, page_size='a4'
      )
      self.assertEqual(export_uspto_docx.validate_docx(out_docx), ())
      with zipfile.ZipFile(out_docx, 'r') as zf:
        root = ET.fromstring(zf.read('word/document.xml'))
      texts = [
          ''.join(t.text for t in p.iter(_w_tag('t')) if t.text)
          for p in root.iter(_w_tag('p'))
      ]
      self.assertEqual(texts.count('TITLE OF THE INVENTION'), 1)
      pg_sz = root.find(f'.//{_w_tag("pgSz")}')
      assert pg_sz is not None
      self.assertEqual(pg_sz.get(_w_tag('w')), '11906')
      self.assertEqual(pg_sz.get(_w_tag('h')), '16838')

  def _make_clean_docx(self, tmp_dir: pathlib.Path) -> pathlib.Path:
    md_path = tmp_dir / 'base.md'
    clean_docx = tmp_dir / 'clean.docx'
    md_path.write_text(_STAGE2_DRAFT_MD, encoding='utf-8')
    export_uspto_docx.export_markdown_to_docx(
        markdown_path=md_path, output_path=clean_docx
    )
    return clean_docx

  def test_validator_catches_injected_unsupported_font(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      clean = self._make_clean_docx(tmp_dir)
      bad_font_docx = tmp_dir / 'roboto.docx'

      def _inject_roboto(root: ET.Element) -> None:
        rfonts = root.find(f'.//{_w_tag("rFonts")}')
        assert rfonts is not None
        rfonts.set(_w_tag('ascii'), 'Roboto')

      _mutate_docx_xml(
          clean, bad_font_docx, 'word/document.xml', _inject_roboto
      )
      findings = export_uspto_docx.validate_docx(bad_font_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-FONT-UNSUPPORTED'
              and f.severity == 'ERROR'
              and 'Roboto' in f.message
              for f in findings
          ),
          msg=str(findings),
      )

  def test_validator_catches_autonum_and_local_hyperlink_fields(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      clean = self._make_clean_docx(tmp_dir)
      bad_fld_docx = tmp_dir / 'autonum.docx'

      def _inject_fields(root: ET.Element) -> None:
        first_p = root.find(f'.//{_w_tag("p")}')
        assert first_p is not None
        run = ET.SubElement(first_p, _w_tag('r'))
        instr = ET.SubElement(run, _w_tag('instrText'))
        instr.text = ' AUTONUM '
        fld = ET.SubElement(first_p, _w_tag('fldSimple'))
        fld.set(_w_tag('instr'), 'HYPERLINK \\l "claim1"')

      _mutate_docx_xml(clean, bad_fld_docx, 'word/document.xml', _inject_fields)
      findings = export_uspto_docx.validate_docx(bad_fld_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-BAD-FIELD'
              and f.severity == 'ERROR'
              and 'AUTONUM' in f.message
              and 'local HYPERLINK' in f.message
              for f in findings
          ),
          msg=str(findings),
      )

  def test_validator_catches_landscape_and_narrow_margins(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      clean = self._make_clean_docx(tmp_dir)
      landscape_docx = tmp_dir / 'landscape.docx'
      narrow_docx = tmp_dir / 'narrow.docx'

      def _make_landscape(root: ET.Element) -> None:
        pg_sz = root.find(f'.//{_w_tag("pgSz")}')
        assert pg_sz is not None
        pg_sz.set(_w_tag('orient'), 'landscape')
        pg_sz.set(_w_tag('w'), '15840')
        pg_sz.set(_w_tag('h'), '12240')

      def _make_narrow_margin(root: ET.Element) -> None:
        pg_mar = root.find(f'.//{_w_tag("pgMar")}')
        assert pg_mar is not None
        pg_mar.set(_w_tag('left'), '1000')

      _mutate_docx_xml(
          clean, landscape_docx, 'word/document.xml', _make_landscape
      )
      _mutate_docx_xml(
          clean, narrow_docx, 'word/document.xml', _make_narrow_margin
      )

      land_findings = export_uspto_docx.validate_docx(landscape_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-PAGE-GEOM' and f.severity == 'ERROR'
              for f in land_findings
          )
      )

      narrow_findings = export_uspto_docx.validate_docx(narrow_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-PAGE-GEOM' and f.severity == 'WARNING'
              for f in narrow_findings
          )
      )
      buf = io.StringIO()
      orig_stdout = sys.stdout
      try:
        sys.stdout = buf
        rc_non_strict = export_uspto_docx.main(
            ['--validate-only', str(narrow_docx)]
        )
        rc_strict = export_uspto_docx.main(
            ['--validate-only', str(narrow_docx), '--strict']
        )
      finally:
        sys.stdout = orig_stdout
      self.assertEqual(rc_non_strict, 0)
      self.assertEqual(rc_strict, 1)

  def test_validator_catches_missing_headings_and_embedded_media(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      clean = self._make_clean_docx(tmp_dir)
      no_head_docx = tmp_dir / 'no_headings.docx'
      media_docx = tmp_dir / 'media.docx'

      def _strip_headings(root: ET.Element) -> None:
        body = root.find(_w_tag('body'))
        assert body is not None
        sect_pr = body.find(_w_tag('sectPr'))
        for child in list(body):
          body.remove(child)
        para = ET.SubElement(body, _w_tag('p'))
        run = ET.SubElement(para, _w_tag('r'))
        txt = ET.SubElement(run, _w_tag('t'))
        txt.text = '[0001] Unheaded paragraph text only.'
        if sect_pr is not None:
          body.append(sect_pr)

      _mutate_docx_xml(
          clean, no_head_docx, 'word/document.xml', _strip_headings
      )
      findings = export_uspto_docx.validate_docx(no_head_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-NO-HEADING' and f.severity == 'ERROR'
              for f in findings
          )
      )

      with zipfile.ZipFile(clean, 'r') as src_zf:
        with zipfile.ZipFile(
            media_docx, 'w', compression=zipfile.ZIP_DEFLATED
        ) as dst_zf:
          for info in src_zf.infolist():
            dst_zf.writestr(info.filename, src_zf.read(info.filename))
          dst_zf.writestr('word/media/image1.png', b'\x89PNG\r\n\x1a\n')

      media_findings = export_uspto_docx.validate_docx(media_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-EMBEDDED-MEDIA' and f.severity == 'WARNING'
              for f in media_findings
          )
      )
      self.assertEqual(
          len([f for f in media_findings if f.severity == 'ERROR']), 0
      )

  def _export_xml(
      self,
      md: str,
      tmp_dir: pathlib.Path,
      extra_args: tuple[str, ...] = (),
  ) -> tuple[int, str, ET.Element | None]:
    md_path = tmp_dir / 'in.md'
    out_docx = tmp_dir / 'out.docx'
    md_path.write_text(md, encoding='utf-8')
    buf = io.StringIO()
    orig_stdout = sys.stdout
    try:
      sys.stdout = buf
      rc = export_uspto_docx.main(
          [str(md_path), '-o', str(out_docx), *extra_args]
      )
    finally:
      sys.stdout = orig_stdout
    if not out_docx.is_file():
      return rc, buf.getvalue(), None
    with zipfile.ZipFile(out_docx, 'r') as zf:
      root = ET.fromstring(zf.read('word/document.xml'))
    return rc, buf.getvalue(), root

  def test_math_operators_tables_lists_title_and_subsup_preserved(self) -> None:
    md = (
        '\ufeff# Abstract Syntax Tree Compression\n\n'
        '# BACKGROUND\n\n'
        '[0001] Value a * b plus c * d with 2**32 and V_ret and \\*star\\*.\n\n'
        '# DETAILED DESCRIPTION\n\n'
        '### Summary\n\n'
        '[0002] Formula H<sub>2</sub>O and x<sup>2</sup> with $y = mx + b$.\n\n'
        '| Param | Min |\n|---|---|\n| V_ret | 0.65 V |\n\n'
        '* First item\n* Second item\n\n'
        '~~~python\n# comment stays code\nx = 1\n~~~\n\n'
        '# CLAIMS\n\n'
        '**1.** A method comprising:\n'
        '   computing a * b across\n'
        '10. The value stays inside claim one.\n\n'
        '2\\. The method of claim 1, wherein V_ret exceeds 0.65 V.\n\n'
        '# ABSTRACT OF THE DISCLOSURE\n\n'
        'A method compresses an abstract syntax tree using a * b.\n'
    )
    with tempfile.TemporaryDirectory() as tmp:
      rc, out, root = self._export_xml(md, pathlib.Path(tmp))
      self.assertEqual(rc, 0, msg=out)
      self.assertIn('MD-EQUATION', out)
      assert root is not None
      texts = [
          ''.join(t.text for t in p.iter(_w_tag('t')) if t.text)
          for p in root.iter(_w_tag('p'))
      ]
      joined = '\n'.join(texts)
      self.assertEqual(texts[0], 'TITLE OF THE INVENTION')
      self.assertIn('Abstract Syntax Tree Compression', texts[1])
      self.assertIn('a * b plus c * d with 2**32 and V_ret and *star*', joined)
      self.assertNotIn('SUMMARY OF THE INVENTION', texts)
      self.assertNotIn('COMMENT STAYS CODE', texts)
      self.assertIsNotNone(root.find(f'.//{_w_tag("tbl")}'))
      valigns = {
          va.get(_w_tag('val')) for va in root.iter(_w_tag('vertAlign'))
      }
      self.assertEqual(valigns, {'subscript', 'superscript'})
      self.assertTrue(any('10. The value stays inside' in t for t in texts))

  def test_provisional_amendment_bad_encoding_and_fidelity_guard(self) -> None:
    prov_md = (
        '# HARDWARE LATCH\n\n# DETAILED DESCRIPTION\n\n'
        '[0001] A latch holds state across sleep.\n'
    )
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      sep = tmp_dir / 'sep'
      rc_bad, _, _ = self._export_xml(prov_md, tmp_dir)
      self.assertEqual(rc_bad, 1)
      rc_ok, _, _ = self._export_xml(
          prov_md, tmp_dir, ('--provisional', '--separate-dir', str(sep))
      )
      self.assertEqual(rc_ok, 0)
      self.assertTrue((sep / 'specification.docx').is_file())
      self.assertFalse((sep / 'claims.docx').exists())
      self.assertFalse((sep / 'abstract.docx').exists())

      # Non-UTF-8 input exits 2 with no output file created.
      bad_enc = tmp_dir / 'cp1252.md'
      bad_out = tmp_dir / 'cp1252.docx'
      bad_enc.write_bytes(b'# Title\n\n# DETAILED DESCRIPTION\n\x93hi\x94\n')
      err = io.StringIO()
      orig_err = sys.stderr
      try:
        sys.stderr = err
        rc_enc = export_uspto_docx.main(
            [str(bad_enc), '-o', str(bad_out), '--provisional']
        )
      finally:
        sys.stderr = orig_err
      self.assertEqual(rc_enc, 2)
      self.assertFalse(bad_out.exists())

      # --amendment renders underline, strike-through, literal [[..]], Canceled.
      reply_md = (
          '# AMENDMENTS TO THE CLAIMS\n\n'
          '1. (Currently amended) A mug with ~~plastic~~ <u>ceramic</u> '
          'and [[a]]<u>one</u> wall.\n\n'
          '2. (Canceled)\n\n'
          '# REMARKS\n\nClaim 1 is amended.\n'
      )
      rc_am, out_am, root_am = self._export_xml(
          reply_md, tmp_dir, ('--amendment',)
      )
      self.assertEqual(rc_am, 0, msg=out_am)
      assert root_am is not None
      self.assertIsNotNone(root_am.find(f'.//{_w_tag("strike")}'))
      self.assertIsNotNone(root_am.find(f'.//{_w_tag("u")}'))
      am_text = ''.join(t.text for t in root_am.iter(_w_tag('t')) if t.text)
      self.assertIn('[[a]]', am_text)
      self.assertIn('2. (Canceled)', am_text)

      # Fidelity guard catches silently dropped source text.
      clean_docx = tmp_dir / 'out.docx'
      lossy_docx = tmp_dir / 'lossy.docx'

      def _drop_word(root: ET.Element) -> None:
        for t in root.iter(_w_tag('t')):
          if t.text and 'ceramic' in t.text:
            t.text = t.text.replace('ceramic', '')

      _mutate_docx_xml(clean_docx, lossy_docx, 'word/document.xml', _drop_word)
      md_in = tmp_dir / 'in.md'
      fid = export_uspto_docx.check_content_fidelity(
          md_in.read_text(encoding='utf-8'), lossy_docx, amendment=True
      )
      self.assertTrue(
          any(f.severity == 'ERROR' and 'ceramic' in f.message for f in fid),
          msg=str(fid),
      )

  def test_multiclause_amendments_and_canceled_ranges(self) -> None:
    reply_md = (
        '# Amendments to the Claims\n\n'
        '1. (Currently amended) A method comprising:\n'
        '   ~~receiving an old packet;\n'
        '   logging the old packet;~~\n'
        '   <u>receiving a signed frame;\n'
        '   verifying a digest of the signed frame; and\n'
        '   latching a counter value</u>.\n\n'
        '2-4. (Canceled)\n\n'
        '5. (Original) The method of claim 1, wherein the digest is SHA-256.\n\n'
        'Claims 6-7 (Not entered)\n\n'
        '8. (New) The method of claim 1, wherein the counter value is monotonic.\n\n'
        '# Remarks\n\n'
        'Claims 1, 5, and 8 are pending.\n'
    )
    with tempfile.TemporaryDirectory() as tmp:
      rc, out, root = self._export_xml(
          reply_md, pathlib.Path(tmp), ('--amendment', '--strict')
      )
      self.assertEqual(rc, 0, msg=out)
      assert root is not None
      para_texts = [
          ''.join(t.text for t in p.iter(_w_tag('t')) if t.text)
          for p in root.iter(_w_tag('p'))
      ]
      joined = '\n'.join(para_texts)
      # No raw <u>, </u>, or ~~ markers leaked into the DOCX text.
      self.assertNotIn('<u>', joined)
      self.assertNotIn('</u>', joined)
      self.assertNotIn('~~', joined)
      self.assertIn('2-4. (Canceled)', para_texts)
      self.assertIn('Claims 6-7 (Not entered)', para_texts)
      self.assertTrue(any(t.startswith('5. (Original)') for t in para_texts))
      self.assertTrue(any(t.startswith('8. (New)') for t in para_texts))
      # All three added clauses are underlined; both deleted clauses struck.
      underlined = [
          ''.join(t.text for t in r.iter(_w_tag('t')) if t.text)
          for r in root.iter(_w_tag('r'))
          if r.find(f'{_w_tag("rPr")}/{_w_tag("u")}') is not None
      ]
      struck = [
          ''.join(t.text for t in r.iter(_w_tag('t')) if t.text)
          for r in root.iter(_w_tag('r'))
          if r.find(f'{_w_tag("rPr")}/{_w_tag("strike")}') is not None
      ]
      self.assertIn('verifying a digest of the signed frame; and', ''.join(underlined))
      self.assertIn('logging the old packet;', ''.join(struck))

  def test_validator_rejects_bare_field_summary_and_anchor_hyperlink(
      self,
  ) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      clean = self._make_clean_docx(tmp_dir)
      bare_docx = tmp_dir / 'bare_summary.docx'
      anchor_docx = tmp_dir / 'anchor_hl.docx'

      def _only_bare_headings(root: ET.Element) -> None:
        body = root.find(_w_tag('body'))
        assert body is not None
        sect_pr = body.find(_w_tag('sectPr'))
        for child in list(body):
          body.remove(child)
        for label in ('FIELD', 'SUMMARY'):
          p = ET.SubElement(body, _w_tag('p'))
          r = ET.SubElement(p, _w_tag('r'))
          t = ET.SubElement(r, _w_tag('t'))
          t.text = label
        if sect_pr is not None:
          body.append(sect_pr)

      _mutate_docx_xml(
          clean, bare_docx, 'word/document.xml', _only_bare_headings
      )
      bare_findings = export_uspto_docx.validate_docx(bare_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-NO-HEADING' and f.severity == 'ERROR'
              for f in bare_findings
          ),
          msg=str(bare_findings),
      )

      def _inject_anchor_hyperlink(root: ET.Element) -> None:
        first_p = root.find(f'.//{_w_tag("p")}')
        assert first_p is not None
        hl = ET.SubElement(first_p, _w_tag('hyperlink'))
        hl.set(_w_tag('anchor'), 'bookmark_1')
        r = ET.SubElement(hl, _w_tag('r'))
        t = ET.SubElement(r, _w_tag('t'))
        t.text = 'Jump'

      _mutate_docx_xml(
          clean, anchor_docx, 'word/document.xml', _inject_anchor_hyperlink
      )
      hl_findings = export_uspto_docx.validate_docx(anchor_docx)
      self.assertTrue(
          any(
              f.code == 'DOCX-BAD-FIELD'
              and f.severity == 'ERROR'
              and 'local HYPERLINK' in f.message
              for f in hl_findings
          ),
          msg=str(hl_findings),
      )

      # Verify _sanitize_document_rels strips image/media relationships.
      rels_xml = (
          b'<?xml version="1.0" encoding="UTF-8"?>'
          b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
          b'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
          b'</Relationships>'
      )
      sanitized = export_uspto_docx._sanitize_document_rels(rels_xml)
      self.assertIn(b'styles.xml', sanitized)
      self.assertNotIn(b'image1.png', sanitized)


_SMALL_APP_MD = """\
# CACHE EVICTION BY WRITE-BACK COST

# BACKGROUND

[0001] A cache evicts entries when it is full.

# DETAILED DESCRIPTION

[0002] A controller 102 scores each entry by write-back cost.

# CLAIMS

1. A method comprising scoring a cache entry by a write-back cost.

# ABSTRACT OF THE DISCLOSURE

A controller scores cache entries by write-back cost and evicts the entry
with the lowest score.
"""

_REPLY_MD = """\
IN THE UNITED STATES PATENT AND TRADEMARK OFFICE
Applicant: Example Storage LLC          Application No.: 19/204,618
Filing date: 2026-03-02           Confirmation No.: 4821

AMENDMENT AND RESPONSE TO OFFICE ACTION

# AMENDMENTS TO THE CLAIMS

1. (Currently Amended) A method comprising scoring a cache entry by a
<u>write-back</u> cost.

# REMARKS

Claim 1 is amended. This paragraph is wrapped in the source
and stays one paragraph in the document.

Respectfully submitted,
/Maria K. Oyelaran/
Maria K. Oyelaran, inventor and applicant
"""


def _docx_paragraphs(path: pathlib.Path) -> list[str]:
  """Returns the text of each paragraph, with '|' at every line break."""
  with zipfile.ZipFile(path) as archive:
    root = ET.fromstring(archive.read('word/document.xml'))
  paragraphs = []
  for para in root.iter(_w_tag('p')):
    parts = []
    for node in para.iter():
      if node.tag == _w_tag('t'):
        parts.append(node.text or '')
      elif node.tag == _w_tag('br') and not node.attrib:
        parts.append('|')
    paragraphs.append(''.join(parts))
  return paragraphs


class ReviewFixesTest(unittest.TestCase):
  """Rejected output, unresolved markers, reply layout, and drop warnings."""

  def _export(
      self, tmp: pathlib.Path, text: str, *flags: str
  ) -> tuple[int, str, pathlib.Path]:
    md_path = tmp / 'draft.md'
    md_path.write_text(text, encoding='utf-8')
    out = tmp / 'out.docx'
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
      code = export_uspto_docx.main([str(md_path), '-o', str(out), *flags])
    return code, buf.getvalue(), out

  def test_error_leaves_no_deliverable_named_file(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      tmp_dir = pathlib.Path(tmp)
      no_claims = _SMALL_APP_MD.split('# CLAIMS')[0]
      code, text, out = self._export(tmp_dir, no_claims)
      self.assertEqual(code, 1)
      self.assertIn('MD-NO-CLAIMS', text)
      self.assertIn('DOCX-REJECTED', text)
      self.assertFalse(out.exists())
      self.assertTrue((tmp_dir / 'out.rejected.docx').is_file())
      code, text, out = self._export(tmp_dir, _SMALL_APP_MD)
      self.assertEqual(code, 0, msg=text)
      self.assertTrue(out.is_file())
      self.assertFalse((tmp_dir / 'out.rejected.docx').exists())

  def test_unresolved_markers_and_template_slots_are_errors(self) -> None:
    cases = (
        ('controller 102 scores', 'controller 102 {mechanism} scores'),
        ('controller 102 scores',
         'controller 102 {INVENTOR_CONFIRM: is one chip} scores'),
        ('controller 102 scores', 'controller 102 [Open: which?] scores'),
    )
    for old, new in cases:
      with self.subTest(new=new), tempfile.TemporaryDirectory() as tmp:
        code, text, out = self._export(
            pathlib.Path(tmp), _SMALL_APP_MD.replace(old, new)
        )
        self.assertEqual(code, 1)
        self.assertIn('[ERROR] MD-MARKER', text)
        self.assertFalse(out.exists())

  def test_applicant_fill_warns_and_set_notation_passes(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      text_in = _SMALL_APP_MD.replace(
          'controller 102 scores',
          'controller 102 with the pair {slot, parity} and the code '
          '`{mechanism}` filed as {APPLICANT_FILL: number} scores',
      )
      code, text, out = self._export(pathlib.Path(tmp), text_in)
      self.assertEqual(code, 0, msg=text)
      self.assertIn('[WARNING] MD-APPLICANT-FILL', text)
      self.assertNotIn('MD-MARKER', text)
      self.assertTrue(out.is_file())

  def test_reply_caption_and_signature_keep_their_lines(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
      code, text, out = self._export(
          pathlib.Path(tmp), _REPLY_MD, '--amendment'
      )
      self.assertEqual(code, 0, msg=text)
      paragraphs = _docx_paragraphs(out)
      self.assertTrue(paragraphs[0].startswith(
          'IN THE UNITED STATES PATENT AND TRADEMARK OFFICE|Applicant:'
      ))
      self.assertEqual(paragraphs[0].count('|'), 2)
      signature = [p for p in paragraphs if p.startswith('Respectfully')]
      self.assertEqual(
          signature,
          ['Respectfully submitted,|/Maria K. Oyelaran/|'
           'Maria K. Oyelaran, inventor and applicant'],
      )
      remark = [p for p in paragraphs if p.startswith('Claim 1 is amended')]
      self.assertEqual(len(remark), 1)
      self.assertNotIn('|', remark[0])

  def test_dropped_text_and_stray_sections_are_reported(self) -> None:
    cases = (
        ('> Cover note for counsel.\n\n' + _SMALL_APP_MD,
         '[INFO] MD-BLOCKQUOTE-DROPPED'),
        (_SMALL_APP_MD.replace(
            '1. A method', '> A note inside the claims.\n\n1. A method'),
         '[WARNING] MD-CLAIMS-BLOCKQUOTE-DROPPED'),
        (_SMALL_APP_MD + '\n# APPENDIX A\n\nExtra text.\n',
         '[WARNING] MD-UNKNOWN-SECTION'),
        ('Stray line before the title.\n\n' + _SMALL_APP_MD,
         '[WARNING] MD-TEXT-BEFORE-TITLE'),
    )
    for text_in, expected in cases:
      with self.subTest(expected=expected):
        tmp_ctx = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_ctx.cleanup)
        tmp = tmp_ctx.name
        code, text, _ = self._export(pathlib.Path(tmp), text_in)
        self.assertEqual(code, 0, msg=text)
        self.assertIn(expected, text)
    with tempfile.TemporaryDirectory() as tmp:
      code, text, _ = self._export(pathlib.Path(tmp), _SMALL_APP_MD, '--strict')
      self.assertEqual(code, 0, msg=text)
      self.assertNotIn('WARNING]', text)


if __name__ == '__main__':
  unittest.main()
