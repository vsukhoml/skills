#!/usr/bin/env -S python3 -P -B
"""USPTO Patent Center DOCX exporter and offline validator.

Mode A exports a Stage 2 Markdown patent application draft into a clean Patent
Center-ready DOCX archive (plus optional separate specification, claims, and
abstract DOCX files) built from the bundled official USPTO template with all
content controls, custom XML, glossary parts, figure blocks, and unsupported
fonts stripped. Pipe tables become Word tables, each list item becomes one
paragraph with a literal marker, and a content fidelity check compares the
text of every written DOCX with the source Markdown, so text that was lost or
changed is reported as an ERROR instead of passing silently. Unresolved
{INVENTOR_CONFIRM: ...} and [Open: ...] markers and unfilled {template slots}
are an ERROR as well. When a run reports an ERROR, every DOCX it wrote is
renamed to <name>.rejected.docx, so no file with a deliverable name is left.

Mode B validates any DOCX archive offline against USPTO Patent Center's
documented DOCX errors and warnings (custom XML, content controls, 28-font
allowlist, forbidden fields, page geometry, section headings, embedded media).

Severity: ERROR means Patent Center rejects the file, or content was lost or
changed; WARNING means a Patent Center warning or something a human must check
(text dropped under DRAWINGS or inside CLAIMS blockquotes, link targets, an
unknown section, text before the title); INFO reports a cover-note blockquote
that is left out on purpose and never affects the exit code.

Uses only the Python standard library.
Exit codes:
  0  No ERROR findings (and no WARNING findings when --strict is set).
  1  At least one ERROR finding (or WARNING finding under --strict).
  2  Input/output file or CLI argument error (unreadable or non-UTF-8 input,
     bad template); no output file is written or left behind.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import json
import os
import pathlib
import re
import sys
import types
import xml.etree.ElementTree as ET
import zipfile

_DEFAULT_TEMPLATE_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / 'assets'
    / 'uspto_initial_filing_template_2025_08.docx'
)

_W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
_R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
_M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
_WP_NS = (
    'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
)
_MC_NS = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
_W14_NS = 'http://schemas.microsoft.com/office/word/2010/wordml'
_W15_NS = 'http://schemas.microsoft.com/office/word/2012/wordml'
_V_NS = 'urn:schemas-microsoft-com:vml'
_O_NS = 'urn:schemas-microsoft-com:office:office'
_XML_NS = 'http://www.w3.org/XML/1998/namespace'
_CT_NS = 'http://schemas.openxmlformats.org/package/2006/content-types'
_PKG_REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'

_NS_PREFIXES = (
    ('w', _W_NS),
    ('r', _R_NS),
    ('a', _A_NS),
    ('m', _M_NS),
    ('wp', _WP_NS),
    ('mc', _MC_NS),
    ('w14', _W14_NS),
    ('w15', _W15_NS),
    ('v', _V_NS),
    ('o', _O_NS),
)

for _pfx, _uri in _NS_PREFIXES:
  ET.register_namespace(_pfx, _uri)

_FALLBACK_FONT = 'Times New Roman'
_CODE_FONT = 'Courier New'

_ALLOWED_FONTS = (
    'Arial',
    'Arial Black',
    'Arial Narrow',
    'Arial Rounded Mt',
    'Arial Unicode Ms',
    'Batang',
    'Batangche',
    'Calibri',
    'Cambria',
    'Cambria Math',
    'Castellar',
    'Courier New',
    'Georgia',
    'Liberation Sans',
    'Lucida Sans',
    'MingLiU ExtB',
    'Monaco',
    'MS mincho',
    'MS pmincho',
    'PmingLiU ExtB',
    'STIXGeneral',
    'Symbol',
    'Tahoma',
    'Times',
    'Times New Roman',
    'Trebuchet MS',
    'Verdana',
    'Wide Latin',
)
_ALLOWED_FONTS_LOWER = frozenset(font.lower() for font in _ALLOWED_FONTS)

_PAGE_SIZES = types.MappingProxyType({
    'letter': (12240, 15840),
    'a4': (11906, 16838),
})
_MAX_PAGE_WIDTH_TWIPS = 12260
_MAX_PAGE_HEIGHT_TWIPS = 16858
_MARGIN_ONE_INCH_TWIPS = 1440
_HEADER_FOOTER_TWIPS = 720
_MIN_LEFT_MARGIN_TWIPS = 1417
_MIN_OTHER_MARGIN_TWIPS = 1134

_TITLE_HEADINGS = frozenset({
    'INVENTION TITLE',
    'TITLE OF INVENTION',
    'TITLE OF THE INVENTION',
})

_CLAIMS_HEADINGS = frozenset({
    'CLAIM',
    'CLAIM LISTING',
    'CLAIM OR CLAIMS',
    'CLAIMED',
    'CLAIMED ARE',
    'CLAIMS',
    'CLAIMS LIST',
    'CLAIMS LISTING',
    'EXEMPLARY CLAIMS',
    'I CLAIM',
    'IN THE CLAIMS',
    'LIST OF CLAIMS',
    'LIST OF THE CLAIMS',
    'LISTING OF CLAIMS',
    'LISTING OF THE CLAIMS',
    'PATENT CLAIMS',
    'THE CLAIMS',
    'THE FOLLOWING IS CLAIMED',
    'WE CLAIM',
    'WE HEREBY CLAIM',
    'WHAT IS CLAIMED',
    'WHAT IS CLAIMED IS',
    'WHAT IS PUT FORTH IS',
})

_ABSTRACT_HEADINGS = frozenset({
    'ABSTRACT',
    'ABSTRACT CLEAN',
    'ABSTRACT OF DISCLOSURE',
    'ABSTRACT OF INVENTION',
    'ABSTRACT OF THE DISCLOSURE',
    'ABSTRACT OF THE INVENTION',
    'DISCLOSURE ABSTRACT',
    'IN THE ABSTRACT',
    'INVENTION ABSTRACT',
})

_DRAWINGS_HEADINGS = frozenset({
    'DRAWING',
    'DRAWING SECTION',
    'DRAWING SHEETS',
    'DRAWINGS',
    'FIG',
    'FIGS',
    'FIGURE',
    'FIGURES',
    'IMAGE',
    'IMAGES',
})

_SPEC_RECOGNIZED_HEADINGS = frozenset({
    'ACKNOWLEDGMENT OF GOVERNMENT SUPPORT',
    'BACKGROUND',
    'BACKGROUND ART',
    'BACKGROUND DISCLOSURE',
    'BACKGROUND OF DISCLOSURE',
    'BACKGROUND OF INVENTION',
    'BACKGROUND OF PRESENT INVENTION',
    'BACKGROUND OF THE DISCLOSURE',
    'BACKGROUND OF THE INVENTION',
    'BACKGROUND OF THE PRESENT INVENTION',
    'BEST MODE FOR CARRYING OUT EXAMPLE EMBODIMENTS',
    'BEST MODE FOR CARRYING OUT INVENTION',
    'BEST MODE FOR CARRYING OUT THE EXAMPLE EMBODIMENTS',
    'BEST MODE FOR CARRYING OUT THE INVENTION',
    'BRIEF DESCRIPTION OF DRAWINGS',
    'BRIEF DESCRIPTION OF FIGURES',
    'BRIEF DESCRIPTION OF SEVERAL VIEWS OF THE DRAWINGS',
    'BRIEF DESCRIPTION OF THE DRAWINGS',
    'BRIEF DESCRIPTION OF THE FIGURES',
    'BRIEF DESCRIPTION OF THE SEVERAL VIEWS OF THE DRAWINGS',
    'BRIEF STATEMENT OF INVENTION',
    'BRIEF STATEMENT OF THE INVENTION',
    'BRIEF STATEMENT OF THE PRIOR ART',
    'BRIEF SUMMARY',
    'BRIEF SUMMARY OF THE INVENTION',
    'CROSS REFERENCE TO PATENT APPLICATIONS',
    'CROSS REFERENCE TO RELATED APPLICATIONS',
    'CROSS REFERENCE TO RELATED PATENT APPLICATIONS',
    'CROSS REFERENCES',
    'CROSS REFERENCES TO OTHER MATERIALS',
    'CROSS REFERENCES TO PRIORITY APPLICATIONS',
    'CROSS-REFERENCE TO PATENT APPLICATIONS',
    'CROSS-REFERENCE TO RELATED APPLICATIONS',
    'CROSS-REFERENCE TO RELATED PATENT APPLICATIONS',
    'CROSS-REFERENCES',
    'DESCRIPTION',
    'DESCRIPTION OF DRAWINGS',
    'DESCRIPTION OF INVENTION',
    'DESCRIPTION OF RELATED ART',
    'DESCRIPTION OF THE DRAWINGS',
    'DESCRIPTION OF THE INVENTION',
    'DESCRIPTION OF THE PRIOR ART',
    'DESCRIPTION OF THE RELATED ART',
    'DETAILED DESCRIPTION',
    'DETAILED DESCRIPTION OF A PREFERRED EMBODIMENTS',
    'DETAILED DESCRIPTION OF DRAWINGS',
    'DETAILED DESCRIPTION OF EXEMPLARY EMBODIMENTS',
    'DETAILED DESCRIPTION OF INVENTION',
    'DETAILED DESCRIPTION OF PREFERRED EMBODIMENTS',
    'DETAILED DESCRIPTION OF THE DRAWINGS',
    'DETAILED DESCRIPTION OF THE INVENTION',
    'FEDERAL FUNDS STATEMENT',
    'FEDERALLY SPONSORED RESEARCH',
    'FEDERALLY SPONSORED RESEARCH AND DEVELOPMENT',
    'FEDERALLY SPONSORED RIGHTS',
    'FIELD AND BACKGROUND OF THE INVENTION',
    'FIELD OF DISCLOSURE',
    'FIELD OF INVENTION',
    'FIELD OF THE INVENTION',
    'GOVERNMENT INTEREST',
    'GOVERNMENT RIGHTS IN THE INVENTION',
    'IN THE SPECIFICATION',
    'INCORPORATION BY REFERENCE',
    (
        'INCORPORATION-BY-REFERENCE OF MATERIAL SUBMITTED ON A COMPACT DISC '
        'OR AS A TEXT FILE VIA THE PATENT ELECTRONIC SYSTEM'
    ),
    'INVENTION DESCRIPTION',
    'INVENTION SPECIFICATION',
    'INVENTION SUMMRY',
    'JOINT RESEARCH AGREEMENT',
    'OBJECT AND SUMMARY OF THE INVENTION',
    'OBJECT OF THE INVENTION',
    'ORIGIN OF THE INVENTION',
    'PRIOR ART',
    'REFERENCE TO RELATED APPLICATIONS',
    'REFERENCE TO RELATED PATENTS',
    'RELATED APPLICATIONS',
    'RIGHTS TO INVENTION UNDER FEDERAL RESEARCH',
    'SPECIFICATION',
    (
        'STATEMENT AS TO RIGHTS TO INVENTIONS MADE UNDER FEDERALLY SPONSORED '
        'RESEARCH AND DEVELOPMENT'
    ),
    'STATEMENT OF FEDERALLY SPONSORED RESEARCH',
    'STATEMENT OF GOVERNMENT INTEREST',
    'STATEMENT REGARDING FEDERALLY SPONSORED RESEARCH OR DEVELOPMENT',
    'STATEMENT REGARDING PRIOR DISCLOSURES BY THE INVENTOR OR A JOINT INVENTOR',
    'SUMMARY OF PREFERRED EMBODIMENTS',
    'SUMMARY OF THE INVENTION',
    'SUMMARY OF THE PREFERRED EMBODIMENTS',
    'TECHNICAL FIELD',
    'TECHNICAL FIELD OF THE INVENTION',
    'THE NAMES OF THE PARTIES TO A JOINT RESEARCH AGREEMENT',
})

_RECOGNIZED_SECTION_HEADINGS = (
    _TITLE_HEADINGS
    | _SPEC_RECOGNIZED_HEADINGS
    | _CLAIMS_HEADINGS
    | _ABSTRACT_HEADINGS
)

# Headings accepted in the Markdown input. Bare TITLE, FIELD, and SUMMARY are
# not in Patent Center's recognized heading list, so they are only read here
# and mapped via _CANONICAL_HEADING_MAP to their canonical forms.
_TITLE_INPUT_HEADINGS = _TITLE_HEADINGS | {'TITLE'}
_SPEC_INPUT_HEADINGS = _SPEC_RECOGNIZED_HEADINGS | {'FIELD', 'SUMMARY'}
_SECTION_HEADING_KEYS = (
    _RECOGNIZED_SECTION_HEADINGS | _DRAWINGS_HEADINGS
    | {'TITLE', 'FIELD', 'SUMMARY'}
)

_CANONICAL_HEADING_MAP = types.MappingProxyType({
    'TITLE': 'TITLE OF THE INVENTION',
    'ABSTRACT': 'ABSTRACT OF THE DISCLOSURE',
    'BRIEF SUMMARY': 'BRIEF SUMMARY OF THE INVENTION',
    'CLAIM LISTING': 'CLAIMS',
    'CLAIMS LISTING': 'CLAIMS',
    'FIELD': 'FIELD OF THE INVENTION',
    'INVENTION TITLE': 'TITLE OF THE INVENTION',
    'SUMMARY': 'SUMMARY OF THE INVENTION',
    'TITLE OF INVENTION': 'TITLE OF THE INVENTION',
})

_PAGE_BREAK_SENTINEL = '\x00PAGE_BREAK\x00'
_HTML_PAGE_BREAK_RE = re.compile(r'<!--\s*PAGE\s+BREAK\s*-->', re.IGNORECASE)
_LATEX_PAGE_BREAK_RE = re.compile(
    r'^[ \t]*\\(?:newpage|pagebreak)\b[ \t]*$', re.MULTILINE
)
_HTML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
# Markers and template slots that must not reach a filed document.
_UNRESOLVED_MARKER_RE = re.compile(
    r'\{INVENTOR_CONFIRM:[^}]*\}|\[Open:[^\]]*\]'
)
_APPLICANT_FILL_RE = re.compile(r'\{APPLICANT_FILL:[^}]*\}')
_TEMPLATE_SLOT_RE = re.compile(r'(?<![\w}^_\\$])\{([^{}\n]{1,400})\}')
_SLOT_SINGLE_TERM_RE = re.compile(
    r'^[A-Za-z][A-Za-z0-9_\-]*(?:\s+[A-Za-z0-9_\-]+){0,2}$'
)
_INLINE_CODE_RE = re.compile(r'`[^`\n]*`')
_INLINE_MATH_RE = re.compile(r'\$\$.*?\$\$|\$[^$\n]+\$', re.DOTALL)
_SIGNATURE_START_RE = re.compile(r'(?i)^respectfully\s+submitted\b')
_S_SIGNATURE_RE = re.compile(r'^/[^/\n]+/$')
_XML_ILLEGAL_RE = re.compile(
    '[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]'
)
_FENCE_OPEN_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
_DIAGRAM_INFO_RE = re.compile(
    r'[ \t]*(?:mermaid|dot|graphviz)\b', re.IGNORECASE
)
_HEADING_RE = re.compile(r'^(#{1,6})[ \t]+(\S.*?)[ \t]*$')
_HRULE_RE = re.compile(r'^[ \t]*([-*_])(?:[ \t]*\1){2,}[ \t]*$')
_BULLET_RE = re.compile(r'^([ \t]*)([-*+])[ \t]+(\S.*)$')
_ORDERED_RE = re.compile(r'^([ \t]*)(\d{1,4}[.)])[ \t]+(\S.*)$')
_TABLE_DELIM_RE = re.compile(
    r'^[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$'
)
_TABLE_PIPE_RE = re.compile(r'(?<!\\)\|')
_CLAIM_START_RE = re.compile(
    r'^[ \t]*(?:\*\*|__)?(\d+)(?:\*\*|__)?\\?\.(?:\*\*|__)?[ \t]+(\S.*)$'
)
_CLAIM_RANGE_RE = re.compile(
    r'^[ \t]*(?:Claims?[ \t]+)?'
    r'(?:\*\*|__)?(\d+)(?:\*\*|__)?\\?\.?[ \t]*'
    r'(?:[-–—]|to|through)[ \t]*'
    r'(?:\*\*|__)?(\d+)(?:\*\*|__)?\\?\.?(?:\*\*|__)?[ \t]+'
    r'(\([ \t]*(?:cancell?ed|not[ \t]+entered)[ \t]*\)\.?)[ \t]*$',
    re.IGNORECASE,
)
_OPEN_MARK = types.MappingProxyType({'u': '<u>', 'strike': '~~'})
_CLOSE_MARK = types.MappingProxyType({'u': '</u>', 'strike': '~~'})
_SUBSTEP_RE = re.compile(
    r'^\(?(?:[a-z]|[ivx]{1,5}|\d{1,2})\)[ \t]', re.IGNORECASE
)
_ELEMENT_END_RE = re.compile(
    r'(?:[:;,]|[;,][ \t]+(?:and|or))$', re.IGNORECASE
)
_BR_TAG_RE = re.compile(r'<br[ \t]*/?>', re.IGNORECASE)
_INLINE_TAG_RE = re.compile(r'<(sub|sup|u)>', re.IGNORECASE)
_INLINE_TAG_CLOSE_RES = types.MappingProxyType({
    name: re.compile(f'</{name}>', re.IGNORECASE)
    for name in ('sub', 'sup', 'u')
})
_INLINE_TAG_FLAGS = types.MappingProxyType({
    'sub': 'sub',
    'sup': 'sup',
    'u': 'underline',
})
_ASCII_PUNCT = frozenset('!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~')
_BULLET_MARK = '\u2022'
_LIST_HANGING_TWIPS = 360
# Private-use code points that stand for escapes, code spans, and equations
# while emphasis is parsed. The exporter and the fidelity model use
# different planes on purpose.
_ATOM_BASE = 0xF0000
_REF_ATOM_BASE = 0x100000

# Fidelity model (see _FidelityModel): regular expressions that restate the
# inline rules of _parse_inline_spans independently of its scanner code.
_FIDELITY_BREAK = '\uffff'
_REF_ATOM_RE = re.compile(
    r'\\([!-/:-@\[-`{-~])'
    r'|(?<!`)(`+)(?!`)(.+?)(?<!`)\2(?!`)'
    r'|\$\$(.+?)\$\$'
    r'|\$(?![\s$])([^$]*?)(?<!\s)\$(?!\d)',
    re.DOTALL,
)
_REF_SPAN_RE = re.compile(
    r'!?\[([^\]]+)\]\([^)]+\)'
    r'|<(sub|sup|u)>(.*?)</\2>'
    r'|<br[ \t]*/?>'
    r'|(?<![^\W_])(?<!\*)(\*{1,3})(?![\s*])(.+?)(?<![\s*])\4(?![^\W_])(?!\*)'
    r'|(?<![^\W_])(?<!_)(_{1,3})(?![\s_])(.+?)(?<![\s_])\6(?![^\W_])(?!_)'
    r'|(?<!~)~~(?![\s~])(.+?)(?<![\s~])~~(?!~)',
    re.DOTALL | re.IGNORECASE,
)
_REF_HARD_BREAK_RE = re.compile(r'(?<!\\)\\$')
_REF_BULLET_RE = re.compile(r'^[ \t]*[-*+][ \t]+(?=\S)')
_REF_ORDERED_RE = re.compile(r'^[ \t]*(\d{1,4})[.)][ \t]+\S')
_REF_HEADING_RE = re.compile(r'(#{1,6})[ \t]+(\S.*)$')

_BAD_FIELD_PATTERNS = (
    ('AUTONUM', re.compile(r'\bAUTONUM(?:LGL|OUT)?\b', re.IGNORECASE)),
    ('PAGEREF', re.compile(r'\bPAGEREF\b', re.IGNORECASE)),
    ('REF', re.compile(r'\bREF\s+', re.IGNORECASE)),
    ('AUTHOR', re.compile(r'\bAUTHOR\b', re.IGNORECASE)),
    ('USERNAME', re.compile(r'\bUSERNAME\b', re.IGNORECASE)),
    ('FILENAME', re.compile(r'\bFILENAME\b', re.IGNORECASE)),
    ('MERGEFIELD', re.compile(r'\bMERGEFIELD\b', re.IGNORECASE)),
)
_HYPERLINK_FIELD_RE = re.compile(r'\bHYPERLINK\b(.*)$', re.IGNORECASE)
_EXTERNAL_URL_RE = re.compile(r'\b(?:https?://|mailto:)', re.IGNORECASE)
_BOOKMARK_SWITCH_RE = re.compile(r'\\l\b', re.IGNORECASE)

_RFONTS_ATTRS = ('ascii', 'hAnsi', 'eastAsia', 'cs')


@dataclasses.dataclass(frozen=True)
class Finding:
  """A single deterministic Patent Center DOCX validation result.

  Attributes:
    severity: 'ERROR', 'WARNING', or 'INFO' (never affects the exit code).
    code: Stable rule identifier (e.g., 'DOCX-CUSTOM-XML').
    message: Human-readable explanation of the issue.
  """

  severity: str
  code: str
  message: str


@dataclasses.dataclass(frozen=True)
class _TextSpan:
  """Formatted inline run span extracted from Markdown prose."""

  text: str
  bold: bool = False
  italic: bool = False
  code: bool = False
  sub: bool = False
  sup: bool = False
  underline: bool = False
  strike: bool = False
  math: bool = False


@dataclasses.dataclass(frozen=True)
class _DocBlock:
  """Logical block ready to render as an OOXML paragraph or table.

  Attributes:
    kind: 'heading', 'subheading', 'paragraph', 'claim_clause', 'list_item',
      'code', 'cell', 'table', or 'page_break'.
    text: Markdown text of the block (unused for tables and page breaks).
    indent_twips: Left indent.
    space_after: Paragraph spacing after, in twentieths of a point.
    marker: Literal list marker of a 'list_item' (bullet or its number).
    literal: True when text must be printed as is, without inline parsing.
    rows: Cell texts of a 'table', one tuple per row.
  """

  kind: str
  text: str = ''
  indent_twips: int = 0
  space_after: int = 120
  marker: str = ''
  literal: bool = False
  rows: tuple[tuple[str, ...], ...] = ()


@dataclasses.dataclass(frozen=True)
class _SrcLine:
  """One source line classified by the fence and heading scanner.

  Attributes:
    kind: 'text', 'heading', 'code' (listing line), 'diagram' (line of a
      mermaid/dot block), or 'break' (fence boundary).
    text: Line text; for a heading, the text after the '#' characters.
    level: Heading level, 0 for other lines.
  """

  kind: str
  text: str = ''
  level: int = 0


@dataclasses.dataclass(frozen=True)
class _ParsedApplication:
  """Structured blocks across specification, claims, and abstract."""

  spec_blocks: tuple[_DocBlock, ...]
  claims_blocks: tuple[_DocBlock, ...]
  abstract_blocks: tuple[_DocBlock, ...]
  claim_count: int = 0


def _w_tag(local: str) -> str:
  """Returns a qualified WordprocessingML tag or attribute name."""
  return f'{{{_W_NS}}}{local}'


def _local_name(tag: str) -> str:
  """Extracts the local XML name without namespace URI."""
  return tag.rsplit('}', 1)[-1] if '}' in tag else tag


def _parse_int(value: str | None) -> int | None:
  """Parses an integer XML attribute safely."""
  if value is None:
    return None
  try:
    return int(value.strip())
  except ValueError:
    return None


def _normalize_heading_key(raw: str) -> str:
  """Normalizes a heading string for USPTO section matching."""
  cleaned = re.sub(r'[*_`]+', '', raw)
  cleaned = re.sub(r'\s+', ' ', cleaned).strip().rstrip(':').strip()
  return cleaned.upper()


class InputError(OSError):
  """Raised when the Markdown input cannot be read or has nothing to export."""


def _note_once(
    notes: list[Finding],
    severity: str,
    code: str,
    message: str,
) -> None:
  """Appends a finding unless one with the same code is already recorded."""
  if all(finding.code != code for finding in notes):
    notes.append(Finding(severity, code, message))


def _sanitize_text(text: str) -> tuple[str, int]:
  """Removes characters that XML 1.0 forbids; returns text and their count."""
  text = text.replace('\r\n', '\n').replace('\r', '\n')
  count = len(_XML_ILLEGAL_RE.findall(text))
  if count:
    text = text.replace('\x0b', ' ').replace('\x0c', ' ')
    text = _XML_ILLEGAL_RE.sub('', text)
  return text, count


def _load_markdown(path: pathlib.Path) -> tuple[str, list[Finding]]:
  """Reads a UTF-8 draft (a BOM is allowed) and removes illegal characters.

  Args:
    path: Markdown input file.

  Returns:
    The cleaned text and the findings raised while cleaning it.

  Raises:
    InputError: The file cannot be read or is not UTF-8.
  """
  try:
    raw = path.read_bytes()
  except OSError as err:
    raise InputError(f'cannot read {path}: {err.strerror or err}') from err
  try:
    text = raw.decode('utf-8-sig')
  except UnicodeDecodeError as err:
    raise InputError(
        f'{path} is not valid UTF-8 (first bad byte at offset {err.start}); '
        're-save the draft as UTF-8.'
    ) from err
  text, count = _sanitize_text(text)
  findings: list[Finding] = []
  if count:
    findings.append(
        Finding(
            'WARNING',
            'MD-CONTROL-CHARS',
            f'{count} control character(s) that XML 1.0 forbids were removed '
            'from the input; check the text around them.',
        )
    )
  return text, findings


def _strip_comments(markdown_text: str) -> str:
  """Removes HTML comments and turns page-break markers into sentinels."""
  text = markdown_text.replace('\r\n', '\n').replace('\r', '\n')
  text = _HTML_PAGE_BREAK_RE.sub(f'\n{_PAGE_BREAK_SENTINEL}\n', text)
  text = _LATEX_PAGE_BREAK_RE.sub(f'\n{_PAGE_BREAK_SENTINEL}\n', text)
  return _HTML_COMMENT_RE.sub('', text)


def _is_diagram_info(info: str) -> bool:
  """Returns True when a fence info string names a mermaid or dot diagram."""
  return bool(_DIAGRAM_INFO_RE.match(info))


def _scan_lines(cleaned: str, notes: list[Finding]) -> list[_SrcLine]:
  """Classifies lines as heading, text, listing code, diagram, or break.

  Both ``` and ~~~ fences are tracked, so a '# comment' inside a listing is
  never read as a heading.
  """
  out: list[_SrcLine] = []
  fence = ''
  diagram = False
  for raw in cleaned.split('\n'):
    if fence:
      body = raw.strip()
      if len(body) >= len(fence) and set(body) == {fence[0]}:
        fence = ''
        out.append(_SrcLine('break'))
      else:
        out.append(_SrcLine('diagram' if diagram else 'code', raw))
      continue
    opened = _FENCE_OPEN_RE.match(raw)
    if opened and not ('`' in opened.group(1) and '`' in opened.group(2)):
      fence = opened.group(1)
      diagram = _is_diagram_info(opened.group(2))
      out.append(_SrcLine('break'))
      continue
    heading = _HEADING_RE.match(raw)
    if heading:
      out.append(_SrcLine('heading', heading.group(2), len(heading.group(1))))
    else:
      out.append(_SrcLine('text', raw))
  if fence:
    notes.append(
        Finding(
            'ERROR',
            'MD-UNCLOSED-FENCE',
            f'A {fence} code fence is never closed; all text after it was '
            'read as a listing or diagram.',
        )
    )
  return out


class _Sectioner:
  """Decides which filing part each Markdown heading opens.

  The exporter and the fidelity model share this policy, so both agree on
  the text that is dropped or renamed on purpose (DRAWINGS, cover notes,
  canonical heading names). bucket is 'spec', 'claims', 'abstract', or
  'drawings'; body_seen turns True at the first section after the title.
  """

  def __init__(self, amendment: bool = False) -> None:
    self.bucket = 'spec'
    self.body_seen = False
    self._amendment = amendment
    self._h1_seen = False
    self._nested = False

  def classify(self, level: int, plain: str) -> tuple[str, str]:
    """Returns (role, text) for a heading and updates the active part.

    Args:
      level: Number of leading '#' characters.
      plain: Heading text with inline markup removed.

    Returns:
      A role and its text: 'title' (the invention title), 'section' (the
      USPTO heading to print), 'sub' (plain, a sub-heading), or 'drop'.
    """
    key = _normalize_heading_key(plain)
    shown = re.sub(r'\s+', ' ', plain).strip()
    first_h1 = level == 1 and not self._h1_seen
    self._h1_seen = self._h1_seen or level == 1
    if (
        first_h1
        and not self.body_seen
        and not self._amendment
        and key not in _SECTION_HEADING_KEYS
    ):
      self.bucket = 'spec'
      self._nested = False
      return 'title', shown
    part = self._part_for(level, key)
    if part is None:
      return ('drop', '') if self.bucket == 'drawings' else ('sub', plain)
    if level == 1:
      self._nested = part != 'title'
    self.bucket = 'spec' if part == 'title' else part
    self.body_seen = self.body_seen or part != 'title'
    if part == 'drawings':
      return 'drop', ''
    if key in _SECTION_HEADING_KEYS:
      return 'section', _CANONICAL_HEADING_MAP.get(key, key)
    return 'section', shown.rstrip(':').strip().upper()

  def _part_for(self, level: int, key: str) -> str | None:
    """Returns the part a section heading opens, or None for a sub-heading.

    Headings of level 3 to 6 are always sub-headings. A level-2 heading
    under a level-1 section is a sub-heading too, except CLAIMS and
    ABSTRACT, which never appear inside the description.
    """
    if level > 2:
      return None
    nested = level == 2 and self._nested
    if key in _CLAIMS_HEADINGS:
      return 'claims'
    if self._amendment and key.endswith('CLAIMS'):
      return 'claims'
    if key in _ABSTRACT_HEADINGS:
      return 'abstract'
    if key in _DRAWINGS_HEADINGS:
      return None if nested and self.bucket == 'spec' else 'drawings'
    if nested:
      return None
    if key in _TITLE_INPUT_HEADINGS:
      return 'title'
    if key in _SPEC_INPUT_HEADINGS or level == 1:
      return 'spec'
    return None


def _append_page_break(blocks: list[_DocBlock]) -> None:
  """Appends a page break only when preceded by content and not duplicated."""
  if blocks and blocks[-1].kind != 'page_break':
    blocks.append(_DocBlock(kind='page_break'))


def _trim_edge_page_breaks(
    blocks: Sequence[_DocBlock],
) -> tuple[_DocBlock, ...]:
  """Removes leading, trailing, and consecutive duplicate page breaks."""
  cleaned: list[_DocBlock] = []
  for blk in blocks:
    if blk.kind == 'page_break':
      if not cleaned or cleaned[-1].kind == 'page_break':
        continue
    cleaned.append(blk)
  while cleaned and cleaned[-1].kind == 'page_break':
    cleaned.pop()
  return tuple(cleaned)


def _split_hard_break(line: str) -> tuple[str, bool]:
  """Returns the stripped line and whether it ends with a hard line break."""
  hard = line.endswith('  ')
  text = line.strip()
  if text.endswith('\\') and not text.endswith('\\\\'):
    return text[:-1].rstrip(), True
  return text, hard


def _join_hard_breaks(parts: Sequence[tuple[str, bool]]) -> str:
  """Joins wrapped lines with spaces and hard-broken lines with newlines."""
  pieces = [text + ('\n' if hard else ' ') for text, hard in parts]
  return ''.join(pieces).strip()


def _match_list_item(raw: str, last: str) -> tuple[str, int, str] | None:
  """Returns (marker, left indent, text) when raw starts a list item.

  A numbered item interrupts a paragraph only when its number is 1, so a
  wrapped line such as '10. The value' stays in its paragraph.
  """
  bullet = _BULLET_RE.match(raw)
  ordered = _ORDERED_RE.match(raw)
  if bullet:
    lead, marker, rest = bullet.group(1), _BULLET_MARK, bullet.group(3)
  elif ordered and (last != 'para' or int(ordered.group(2)[:-1]) == 1):
    lead, marker, rest = ordered.groups()
  else:
    return None
  level = min(len(lead.expandtabs(4)) // 2, 3)
  return marker, 720 + _LIST_HANGING_TWIPS * level, rest


def _is_table_start(lines: Sequence[_SrcLine], idx: int) -> bool:
  """Returns True when a pipe-table header and delimiter row start at idx."""
  if '|' not in lines[idx].text or idx + 1 >= len(lines):
    return False
  below = lines[idx + 1]
  return (
      below.kind == 'text'
      and '|' in below.text
      and bool(_TABLE_DELIM_RE.match(below.text))
  )


def _split_table_row(line: str) -> tuple[str, ...]:
  """Splits a pipe-table row into trimmed cell texts."""
  body = line.strip()
  if body.startswith('|'):
    body = body[1:]
  if body.endswith('|') and not body.endswith('\\|'):
    body = body[:-1]
  return tuple(cell.strip() for cell in _TABLE_PIPE_RE.split(body))


class _ProseBuilder:
  """Builds paragraph, list-item, table, and listing blocks from prose."""

  def __init__(
      self,
      strip_blockquotes: bool,
      notes: list[Finding],
      keep_breaks: bool = False,
      amendment: bool = False,
  ) -> None:
    self.blocks: list[_DocBlock] = []
    self._strip_quotes = strip_blockquotes
    self._notes = notes
    self._keep_breaks = keep_breaks
    self._amendment = amendment
    self._parts: list[tuple[str, bool]] = []
    self._marker = ''
    self._indent = 0
    self._last = 'blank'

  def feed(self, lines: Sequence[_SrcLine]) -> None:
    """Consumes all lines of one section body."""
    idx = 0
    while idx < len(lines):
      idx = self._consume(lines, idx)
    self.flush()

  def flush(self) -> None:
    """Emits the pending paragraph or list item, if any.

    In a reply (amendment mode) the caption before the first heading and
    the signature block keep one line per source line: 'Applicant: ...' and
    'Filing date: ...' are separate rows, and the S-signature stands on its
    own line above the printed name (37 CFR 1.4(d)(2)).
    """
    parts = self._parts
    if parts and not self._marker and (
        self._keep_breaks or (self._amendment and self._is_signature(parts))
    ):
      parts = [(text, True) for text, _ in parts]
    text = _join_hard_breaks(parts)
    if text and self._marker:
      self.blocks.append(
          _DocBlock(
              kind='list_item',
              text=text,
              indent_twips=self._indent,
              marker=self._marker,
          )
      )
    elif text:
      self.blocks.append(_DocBlock(kind='paragraph', text=text))
    self._parts = []
    self._marker = ''
    self._last = 'blank'

  @staticmethod
  def _is_signature(parts: Sequence[tuple[str, bool]]) -> bool:
    """Reports whether the pending paragraph is a signature block."""
    return bool(_SIGNATURE_START_RE.match(parts[0][0])) or any(
        _S_SIGNATURE_RE.match(text) for text, _ in parts
    )

  def _consume(self, lines: Sequence[_SrcLine], idx: int) -> int:
    """Handles the line at idx and returns the index of the next line."""
    line = lines[idx]
    raw = line.text
    stripped = raw.strip()
    if line.kind == 'code':
      self.flush()
      if stripped:
        text = raw.rstrip().expandtabs(4)
        self.blocks.append(_DocBlock(kind='code', text=text, space_after=0))
    elif stripped == _PAGE_BREAK_SENTINEL:
      self.flush()
      _append_page_break(self.blocks)
    elif line.kind != 'text' or not stripped or _HRULE_RE.match(raw):
      self.flush()
      if self.blocks and self.blocks[-1].kind == 'code':
        self.blocks[-1] = dataclasses.replace(self.blocks[-1], space_after=120)
    elif stripped.startswith('>'):
      if self._strip_quotes or not stripped[1:].strip():
        if stripped[1:].strip():
          _note_once(
              self._notes,
              'INFO',
              'MD-BLOCKQUOTE-DROPPED',
              'Blockquote text before the first section was not exported '
              f'(first: "{stripped[1:].strip()[:60]}"); a blockquote there '
              'is read as a cover note. Write it as plain text if it '
              'belongs in the document.',
          )
        self.flush()
      else:
        self._add(stripped[1:])
    elif _is_table_start(lines, idx):
      return self._table(lines, idx)
    else:
      self._text(raw)
    return idx + 1

  def _add(self, raw: str) -> None:
    """Appends a wrapped line to the pending paragraph or list item."""
    self._parts.append(_split_hard_break(raw))
    self._last = 'list' if self._marker else 'para'

  def _text(self, raw: str) -> None:
    """Adds a text line, starting a list item when it carries a marker."""
    item = _match_list_item(raw, self._last)
    if item is None:
      self._add(raw)
      return
    if self._last == 'para' and not self._parts[-1][0].endswith(':'):
      _note_once(
          self._notes,
          'WARNING',
          'MD-LIST-IN-PARAGRAPH',
          'A list starts inside a paragraph without a blank line or a colon '
          f'before it (first: "{raw.strip()[:60]}"); check that the marker '
          'is a list marker and not an operator or a number.',
      )
    self.flush()
    self._marker, self._indent, rest = item
    self._add(rest)

  def _table(self, lines: Sequence[_SrcLine], idx: int) -> int:
    """Consumes the pipe table that starts at idx; returns the next index."""
    self.flush()
    rows = [_split_table_row(lines[idx].text)]
    idx += 2
    while idx < len(lines) and lines[idx].kind == 'text':
      text = lines[idx].text
      if '|' not in text or text.lstrip().startswith('>'):
        break
      rows.append(_split_table_row(text))
      idx += 1
    self.blocks.append(_DocBlock(kind='table', rows=tuple(rows)))
    return idx


def _parse_prose_blocks(
    lines: Sequence[_SrcLine],
    strip_blockquotes: bool,
    notes: list[Finding],
    keep_breaks: bool = False,
    amendment: bool = False,
) -> list[_DocBlock]:
  """Parses specification or abstract lines into document blocks.

  Args:
    lines: Scanned lines of one section body.
    strip_blockquotes: Drop '>' cover notes instead of keeping their text.
    notes: Receives findings a human must check.
    keep_breaks: Keep one output line per source line (reply caption).
    amendment: The document is a reply; a signature block keeps its lines.

  Returns:
    Paragraph, list-item, table, listing, and page-break blocks.
  """
  builder = _ProseBuilder(strip_blockquotes, notes, keep_breaks, amendment)
  builder.feed(lines)
  return builder.blocks


def _propagate_claim_markings(clauses: Sequence[str]) -> list[str]:
  """Closes and reopens unclosed <u> / ~~ spans across claim clause blocks."""
  out: list[str] = []
  open_stack: list[str] = []
  for raw in clauses:
    text = raw
    prefix_parts: list[str] = []
    if open_stack:
      # If a carried-over strike closes immediately at the start of this clause,
      # consume the leading '~~' so prepending '~~' does not create '~~~~'.
      if open_stack[-1] == 'strike' and text.startswith('~~') and not text.startswith('~~~'):
        open_stack.pop()
        text = text[2:]
      prefix_parts = [_OPEN_MARK[m] for m in open_stack]

    pos = 0
    length = len(text)
    while pos < length:
      ch = text[pos]
      if ch == '\\' and text[pos + 1 : pos + 2] in _ASCII_PUNCT:
        pos += 2
        continue
      if ch == '`':
        pos = _scan_code_span(text, pos)[0]
        continue
      if ch == '<':
        lower3 = text[pos : pos + 3].lower()
        lower4 = text[pos : pos + 4].lower()
        if lower3 == '<u>':
          if 'u' not in open_stack:
            open_stack.append('u')
          pos += 3
          continue
        if lower4 == '</u>':
          if 'u' in open_stack:
            open_stack.remove('u')
          pos += 4
          continue
      elif ch == '~':
        run = _run_length(text, pos)
        if run == 2:
          if 'strike' in open_stack:
            if pos == 0 or not text[pos - 1].isspace():
              open_stack.remove('strike')
          elif pos + 2 < length and not text[pos + 2].isspace():
            open_stack.append('strike')
        pos += run
        continue
      pos += 1

    suffix = ''.join(_CLOSE_MARK[m] for m in reversed(open_stack))
    rebuilt = ''.join(prefix_parts) + text + suffix
    out.append(rebuilt)
  return out


class _ClaimsBuilder:
  """Builds claim paragraphs; claim numbering survives sub-headings.

  A line opens a new claim only when it carries the next claim number, so a
  wrapped line such as '10. The value' stays inside the current claim. Inside
  a claim, a new element starts after a line that ends with ':', ';', or ','
  (optionally followed by 'and' or 'or'), at a sub-step label such as '(a)',
  at a list marker, and after a blank line; other lines are wrapped text.
  """

  def __init__(self, notes: list[Finding], blocks: list[_DocBlock]) -> None:
    self.blocks = blocks
    self.count = 0
    self._notes = notes
    self._intro: list[str] = []
    self._elements: list[tuple[int, list[str]]] = []
    self._open = False
    self._after_gap = True

  def feed(self, lines: Sequence[_SrcLine]) -> None:
    """Consumes the lines of one CLAIMS body chunk."""
    for line in lines:
      self._after_gap = self._line(line)
    self.flush()

  def flush(self) -> None:
    """Emits the pending preamble paragraph and claim elements."""
    self._flush_intro()
    if not self._elements:
      self._open = False
      return
    clause_texts = _propagate_claim_markings(
        [' '.join(parts) for _, parts in self._elements]
    )
    last = len(self._elements) - 1
    for idx, ((indent, _), clause_text) in enumerate(
        zip(self._elements, clause_texts)
    ):
      self.blocks.append(
          _DocBlock(
              kind='claim_clause',
              text=clause_text,
              indent_twips=indent,
              space_after=160 if idx == last else 0,
          )
      )
    self._elements = []
    self._open = False

  def _flush_intro(self) -> None:
    """Emits the text collected before the first claim as a paragraph."""
    if self._intro:
      text = ' '.join(self._intro)
      self.blocks.append(_DocBlock(kind='paragraph', text=text))
      self._intro = []

  def _line(self, line: _SrcLine) -> bool:
    """Handles one line; returns True when it was a gap, not claim text."""
    raw = line.text
    stripped = raw.strip()
    if line.kind == 'code':
      if stripped:
        self.flush()
        text = raw.rstrip().expandtabs(4)
        self.blocks.append(_DocBlock(kind='code', text=text))
    elif stripped == _PAGE_BREAK_SENTINEL:
      self.flush()
      _append_page_break(self.blocks)
    elif (
        line.kind != 'text'
        or not stripped
        or stripped.startswith('>')
        or _HRULE_RE.match(raw)
    ):
      if stripped.startswith('>') and stripped[1:].strip():
        _note_once(
            self._notes,
            'WARNING',
            'MD-CLAIMS-BLOCKQUOTE-DROPPED',
            'Blockquote text inside CLAIMS was not exported (first: '
            f'"{stripped[1:].strip()[:60]}"); a claim is never written as '
            'a blockquote.',
        )
      self._flush_intro()
      self._open = False
    else:
      self._text(raw)
      return False
    return True

  def _text(self, raw: str) -> None:
    """Adds a claim-start line, a claim element line, or preamble text."""
    bullet = _BULLET_RE.match(raw)
    body = bullet.group(3) if bullet else raw
    text = _split_hard_break(body)[0]
    span = _CLAIM_RANGE_RE.match(body)
    if span:
      lo, hi = int(span.group(1)), int(span.group(2))
      if lo == self.count + 1 and lo <= hi:
        self.flush()
        self.count = hi
        self._elements = [(0, [text])]
        self._open = False
        return
      if self._after_gap and raw[:1].strip():
        _note_once(
            self._notes,
            'WARNING',
            'MD-CLAIM-SEQUENCE',
            f'A line that looks like claims {lo}-{hi} follows claim '
            f'{self.count} and was not started as a new claim; number the '
            'claims consecutively from 1.',
        )
    start = _CLAIM_START_RE.match(body)
    number = int(start.group(1)) if start else 0
    if start and number == self.count + 1:
      self.flush()
      self.count = number
      rest = _split_hard_break(start.group(2))[0]
      self._elements = [(0, [f'{start.group(1)}. {rest}'])]
    elif not self._elements:
      self._intro.append(text)
    elif self._open and not bullet and not _SUBSTEP_RE.match(text):
      self._elements[-1][1].append(text)
    else:
      spaces = raw.expandtabs(4)
      lead = len(spaces) - len(spaces.lstrip(' '))
      indent = 1440 if lead >= 10 else 1080 if lead >= 6 else 720
      self._elements.append((indent, [text]))
    if start and number != self.count and self._after_gap and raw[:1].strip():
      _note_once(
          self._notes,
          'WARNING',
          'MD-CLAIM-SEQUENCE',
          f'A line that looks like claim {number} follows claim {self.count} '
          'and was not started as a new claim; number the claims '
          'consecutively from 1.',
      )
    self._open = not _ELEMENT_END_RE.search(text)


def _is_dropped_text(line: _SrcLine) -> bool:
  """Returns True for a line under DRAWINGS that holds text, not markup."""
  text = line.text.strip()
  if line.kind == 'code':
    return bool(text)
  return (
      line.kind == 'text'
      and bool(text)
      and not text.startswith('>')
      and text != _PAGE_BREAK_SENTINEL
      and not _HRULE_RE.match(text)
  )


def _inline_findings(
    blocks: Sequence[_DocBlock],
    amendment: bool,
) -> list[Finding]:
  """Reports equations, dropped link targets, and amendment markings."""
  equations = 0
  marks = 0
  targets: list[str] = []
  for block in blocks:
    if block.literal or block.kind in ('heading', 'code', 'page_break'):
      continue
    for text in [cell for row in block.rows for cell in row] or [block.text]:
      spans = _parse_inline_spans(text, targets)
      equations += sum(1 for span in spans if span.math)
      marks += sum(1 for span in spans if span.underline or span.strike)
  findings: list[Finding] = []
  if equations:
    findings.append(
        Finding(
            'WARNING',
            'MD-EQUATION',
            f'{equations} equation(s) written with $ delimiters were '
            'exported as plain text without the dollar signs; check every '
            'symbol and its font by hand.',
        )
    )
  if targets:
    findings.append(
        Finding(
            'WARNING',
            'MD-LINK-TARGET',
            f'{len(targets)} link or image target(s) were dropped and only '
            f'the link text was kept (first: "{targets[0][:60]}").',
        )
    )
  if marks and not amendment:
    findings.append(
        Finding(
            'WARNING',
            'MD-AMENDMENT-MARKS',
            f'{marks} underlined (<u>) or struck-through (~~) span(s) found; '
            'these markings are only for amendments (use --amendment for a '
            'claims listing or reply).',
        )
    )
  return findings


def _is_template_slot(content: str) -> bool:
  """Reports whether the text between braces reads as an unfilled slot.

  A slot is a short term ('mechanism') or an instruction of four or more
  words. Comma lists of short items ('{slot, parity}') and expressions
  ('{x | x > 0}') are set notation.
  """
  content = content.strip()
  if not re.search(r'[A-Za-z]{2}', content):
    return False
  if _SLOT_SINGLE_TERM_RE.match(content):
    return True
  if re.search(r'[|=<>]', content):
    return False
  return len(content.split()) >= 4


def _marker_findings(blocks: Sequence[_DocBlock]) -> list[Finding]:
  """Reports markers and template slots that would reach the document.

  Code listings, inline code spans, and '$...$' math are not searched.
  """
  texts: list[str] = []
  for block in blocks:
    if block.kind in ('code', 'page_break'):
      continue
    texts.extend([cell for row in block.rows for cell in row] or [block.text])
  prose = '\n'.join(
      _INLINE_MATH_RE.sub('', _INLINE_CODE_RE.sub('', text)) for text in texts
  )
  findings: list[Finding] = []
  unresolved = _UNRESOLVED_MARKER_RE.findall(prose)
  remaining = _APPLICANT_FILL_RE.sub('', _UNRESOLVED_MARKER_RE.sub('', prose))
  slots = [
      match.group(0) for match in _TEMPLATE_SLOT_RE.finditer(remaining)
      if _is_template_slot(match.group(1))
  ]
  if unresolved or slots:
    sample = (unresolved + slots)[0]
    findings.append(
        Finding(
            'ERROR',
            'MD-MARKER',
            f'{len(unresolved)} unresolved {{INVENTOR_CONFIRM: ...}} / '
            f'[Open: ...] marker(s) and {len(slots)} unfilled template '
            f'slot(s) would be written into the document (first: '
            f'"{sample[:60]}"); resolve them in the source.',
        )
    )
  fills = _APPLICANT_FILL_RE.findall(prose)
  if fills:
    findings.append(
        Finding(
            'WARNING',
            'MD-APPLICANT-FILL',
            f'{len(fills)} {{APPLICANT_FILL: ...}} slot(s) were written '
            f'into the document as text (first: "{fills[0][:60]}"); fill '
            'them before filing.',
        )
    )
  return findings


class _Assembler:
  """Routes scanned lines into specification, claims, and abstract blocks.

  In amendment mode every part goes to one list in source order, because a
  reply document has no fixed section order.
  """

  def __init__(self, notes: list[Finding], amendment: bool = False) -> None:
    self._notes = notes
    self._amendment = amendment
    self._sectioner = _Sectioner(amendment)
    spec: list[_DocBlock] = []
    self._parts: dict[str, list[_DocBlock]] = {
        'spec': spec,
        'claims': spec if amendment else [],
        'abstract': spec if amendment else [],
        'drawings': [],
    }
    self._claims = _ClaimsBuilder(notes, self._parts['claims'])
    self._dropped: list[str] = []
    self._stray_diagrams = 0
    self._heading_seen = False

  def body(self, lines: Sequence[_SrcLine]) -> None:
    """Parses the lines between two headings into the active part."""
    bucket = self._sectioner.bucket
    kept = [line for line in lines if line.kind != 'diagram']
    if bucket == 'drawings':
      self._dropped.extend(
          line.text.strip() for line in kept if _is_dropped_text(line)
      )
      return
    if len(kept) != len(lines):
      self._stray_diagrams += 1
    if bucket == 'claims':
      self._claims.feed(kept)
    else:
      strip_quotes = not self._sectioner.body_seen
      if not self._heading_seen and not self._amendment:
        stray = [line.text.strip() for line in kept if _is_dropped_text(line)]
        if stray:
          self._notes.append(
              Finding(
                  'WARNING',
                  'MD-TEXT-BEFORE-TITLE',
                  f'{len(stray)} line(s) of text come before the title '
                  f'heading (first: "{stray[0][:60]}") and are exported '
                  'above TITLE OF THE INVENTION; move or delete them.',
              )
          )
      self._parts[bucket].extend(
          _parse_prose_blocks(
              kept, strip_quotes, self._notes,
              keep_breaks=self._amendment and not self._heading_seen,
              amendment=self._amendment,
          )
      )

  def heading(self, line: _SrcLine) -> None:
    """Adds the block or blocks for one heading line."""
    plain = _plain_text(line.text)
    role, text = self._sectioner.classify(line.level, plain)
    self._heading_seen = True
    if (
        role == 'section'
        and not self._amendment
        and _normalize_heading_key(plain) not in _SECTION_HEADING_KEYS
    ):
      _note_once(
          self._notes,
          'WARNING',
          'MD-UNKNOWN-SECTION',
          f'Section heading "{text[:60]}" is not one of the 37 CFR 1.77(b) '
          'sections; its text is exported as part of the specification, '
          'before the claims, wherever it stands in the draft. Make it a '
          'sub-heading of the detailed description or remove it.',
      )
    target = self._parts[self._sectioner.bucket]
    if role == 'title':
      target.append(_DocBlock(kind='heading', text='TITLE OF THE INVENTION'))
      target.append(_DocBlock(kind='paragraph', text=text, literal=True))
    elif role == 'section':
      if self._amendment:
        _append_page_break(target)
      target.append(_DocBlock(kind='heading', text=text))
    elif role == 'sub':
      target.append(_DocBlock(kind='subheading', text=line.text))

  def result(self) -> _ParsedApplication:
    """Returns the parsed parts and records the source-level findings."""
    if self._dropped:
      self._notes.append(
          Finding(
              'WARNING',
              'MD-DRAWINGS-TEXT',
              f'{len(self._dropped)} line(s) of text under DRAWINGS were '
              f'not exported (first: "{self._dropped[0][:60]}"); only '
              'figure blocks belong there.',
          )
      )
    if self._stray_diagrams:
      self._notes.append(
          Finding(
              'WARNING',
              'MD-DIAGRAM-DROPPED',
              'A mermaid or dot block outside the DRAWINGS section was not '
              'exported; figures are filed separately as drawings.',
          )
      )
    spec = _trim_edge_page_breaks(self._parts['spec'])
    claims: tuple[_DocBlock, ...] = ()
    abstract: tuple[_DocBlock, ...] = ()
    if not self._amendment:
      claims = _trim_edge_page_breaks(self._parts['claims'])
      abstract = _trim_edge_page_breaks(self._parts['abstract'])
    self._notes.extend(
        _inline_findings(spec + claims + abstract, self._amendment)
    )
    self._notes.extend(_marker_findings(spec + claims + abstract))
    return _ParsedApplication(
        spec_blocks=spec,
        claims_blocks=claims,
        abstract_blocks=abstract,
        claim_count=self._claims.count,
    )


def parse_stage2_markdown(
    markdown_text: str,
    notes: list[Finding] | None = None,
    amendment: bool = False,
) -> _ParsedApplication:
  """Parses Stage 2 Markdown into specification, claims, and abstract blocks.

  Args:
    markdown_text: Text of the draft.
    notes: Optional list that receives source-level findings.
    amendment: Parse a claims listing or reply: no title detection, all
      sections kept in source order in spec_blocks.

  Returns:
    The blocks of each filing part and the number of claims.
  """
  notes = [] if notes is None else notes
  assembler = _Assembler(notes, amendment)
  pending: list[_SrcLine] = []
  for line in _scan_lines(_strip_comments(markdown_text), notes):
    if line.kind != 'heading':
      pending.append(line)
      continue
    assembler.body(pending)
    pending = []
    assembler.heading(line)
  assembler.body(pending)
  return assembler.result()


def _run_length(text: str, pos: int) -> int:
  """Returns the length of the run of text[pos] that starts at pos."""
  end = pos
  while end < len(text) and text[end] == text[pos]:
    end += 1
  return end - pos


def _scan_code_span(text: str, pos: int) -> tuple[int, tuple[str, str]]:
  """Scans the backtick run at pos and returns (end, atom).

  The atom is a 'code' span when a closing run of the same length exists,
  and the literal backtick run otherwise.
  """
  size = _run_length(text, pos)
  j = text.find('`', pos + size)
  while j >= 0:
    run = _run_length(text, j)
    if run == size:
      content = text[pos + size : j]
      if content.strip() and content[0] == ' ' == content[-1]:
        content = content[1:-1]
      return j + size, ('code', content)
    j = text.find('`', j + run)
  return pos + size, ('lit', text[pos : pos + size])


def _scan_math(text: str, pos: int) -> tuple[int, tuple[str, str]] | None:
  """Scans a $$...$$ or $...$ equation at pos; returns (end, atom) or None.

  A single '$' opens an equation only when a non-space follows it, and
  closes one only when a non-space precedes it and no digit follows it, so
  prices such as '$5 and $10' stay literal.
  """
  if text.startswith('$$', pos):
    end = text.find('$$', pos + 3)
    if end < 0:
      return None
    return end + 2, ('math', text[pos + 2 : end].strip())
  end = text.find('$', pos + 1)
  if end <= pos + 1 or text[pos + 1].isspace() or text[end - 1].isspace():
    return None
  if text[end + 1 : end + 2].isdecimal():
    return None
  return end + 1, ('math', text[pos + 1 : end])


def _extract_atoms(text: str) -> tuple[str, list[tuple[str, str]]]:
  """Replaces escapes, code spans, and equations with placeholder chars.

  Args:
    text: Markdown text of one block.

  Returns:
    The working string and the atoms. An atom is ('lit', literal text),
    ('code', code text), or ('math', equation text); placeholder number n
    is chr(_ATOM_BASE + n).
  """
  atoms: list[tuple[str, str]] = []
  out: list[str] = []
  pos = 0
  while pos < len(text):
    ch = text[pos]
    found = None
    if ch == '\\' and text[pos + 1 : pos + 2] in _ASCII_PUNCT:
      found = (pos + 2, ('lit', text[pos + 1]))
    elif ch == '`':
      found = _scan_code_span(text, pos)
    elif ch == '$':
      found = _scan_math(text, pos)
    if found is None:
      out.append(ch)
      pos += 1
      continue
    pos, atom = found
    out.append(chr(_ATOM_BASE + len(atoms)))
    atoms.append(atom)
  return ''.join(out), atoms


_InlineMatch = tuple[int, str, _TextSpan]


class _InlineWalker:
  """Walks working text and collects styled spans.

  Handles emphasis ('*' and '_'), strike-through ('~~'), <sub>, <sup>, <u>,
  <br>, and links; everything else is literal text.
  """

  def __init__(
      self,
      atoms: Sequence[tuple[str, str]],
      dropped: list[str] | None,
  ) -> None:
    self.spans: list[_TextSpan] = []
    self._atoms = atoms
    self._dropped = dropped

  def walk(self, work: str, style: _TextSpan) -> None:
    """Emits spans for work, recursing into nested constructs."""
    buf: list[str] = []
    pos = 0
    while pos < len(work):
      found = self._construct(work, pos, style)
      if found is None:
        step = _run_length(work, pos) if work[pos] in '*_~' else 1
        buf.append(work[pos : pos + step])
        pos += step
        continue
      self._emit(''.join(buf), style)
      buf = []
      pos, body, inner = found
      self.walk(body, inner)
    self._emit(''.join(buf), style)

  def _construct(
      self, work: str, pos: int, style: _TextSpan
  ) -> _InlineMatch | None:
    """Returns (end, inner text, inner style) for a construct at pos."""
    ch = work[pos]
    if ch in '*_~':
      return self._delimited(work, pos, style)
    if ch == '<':
      return self._tag(work, pos, style)
    if ch == '[' or (ch == '!' and work.startswith('[', pos + 1)):
      return self._link(work, pos, style)
    return None

  def _delimited(
      self, work: str, pos: int, style: _TextSpan
  ) -> _InlineMatch | None:
    """Matches strictly flanked emphasis or a '~~' strike-through at pos.

    The opening run must be followed by a non-space and the closing run,
    of the same length, preceded by one. '*' and '_' runs are also not
    allowed to open after, or close before, a letter or digit.
    """
    mark = work[pos]
    size = _run_length(work, pos)
    start = pos + size
    in_word = mark == '~'
    if size > 3 or (in_word and size != 2):
      return None
    if start >= len(work) or work[start].isspace():
      return None
    if not in_word and pos > 0 and work[pos - 1].isalnum():
      return None
    j = start
    while j < len(work):
      if work[j] != mark:
        j += 1
        continue
      run = _run_length(work, j)
      after = j + run
      closes = run == size and not work[j - 1].isspace()
      if closes and (in_word or not work[after : after + 1].isalnum()):
        return after, work[start:j], _delimited_style(style, mark, size)
      j = after
    return None

  def _tag(
      self, work: str, pos: int, style: _TextSpan
  ) -> _InlineMatch | None:
    """Matches <sub>, <sup>, or <u> with its closing tag, or a <br> tag."""
    opened = _INLINE_TAG_RE.match(work, pos)
    if opened:
      name = opened.group(1).lower()
      closed = _INLINE_TAG_CLOSE_RES[name].search(work, opened.end())
      if closed is None:
        return None
      inner = dataclasses.replace(style, **{_INLINE_TAG_FLAGS[name]: True})
      return closed.end(), work[opened.end() : closed.start()], inner
    br = _BR_TAG_RE.match(work, pos)
    return (br.end(), '\n', style) if br else None

  def _link(
      self, work: str, pos: int, style: _TextSpan
  ) -> _InlineMatch | None:
    """Matches [text](target) or ![alt](target); the target is dropped."""
    open_at = pos + 1 if work[pos] == '!' else pos
    close = work.find(']', open_at + 1)
    if close <= open_at + 1 or not work.startswith('(', close + 1):
      return None
    end = work.find(')', close + 2)
    if end <= close + 2:
      return None
    if self._dropped is not None:
      self._dropped.append(work[close + 2 : end])
    return end + 1, work[open_at + 1 : close], style

  def _emit(self, work: str, style: _TextSpan) -> None:
    """Appends work in the given style, expanding atom placeholders."""
    buf: list[str] = []
    for ch in work:
      number = ord(ch) - _ATOM_BASE
      if not 0 <= number < len(self._atoms):
        buf.append(ch)
        continue
      kind, content = self._atoms[number]
      if kind == 'lit':
        buf.append(content)
        continue
      self._push(''.join(buf), style)
      buf = []
      flags = {'code': kind == 'code', 'math': kind == 'math'}
      self._push(content, dataclasses.replace(style, **flags))
    self._push(''.join(buf), style)

  def _push(self, text: str, style: _TextSpan) -> None:
    """Records one span unless its text is empty."""
    if text:
      self.spans.append(dataclasses.replace(style, text=text))


def _delimited_style(style: _TextSpan, mark: str, size: int) -> _TextSpan:
  """Returns style with the emphasis of a delimiter run of size added."""
  if mark == '~':
    return dataclasses.replace(style, strike=True)
  return dataclasses.replace(
      style,
      bold=style.bold or size >= 2,
      italic=style.italic or size != 2,
  )


def _parse_inline_spans(
    text: str,
    dropped: list[str] | None = None,
) -> Sequence[_TextSpan]:
  """Splits Markdown text into plain, emphasis, code, and marked spans.

  '*', '**', and '_' are emphasis only when the opening delimiter is followed
  by a non-space and the closing one is preceded by a non-space, and never
  inside a word or number, so 'a * b', '2**32', and 'V_ret' stay literal. A
  backslash before ASCII punctuation yields the literal character.

  Args:
    text: Markdown text of one block.
    dropped: Optional list that receives the targets of links and images.

  Returns:
    The spans in reading order.
  """
  work, atoms = _extract_atoms(text)
  walker = _InlineWalker(atoms, dropped)
  walker.walk(work, _TextSpan(text=''))
  return tuple(walker.spans)


def _plain_text(text: str) -> str:
  """Returns text with inline Markdown markup removed."""
  return ''.join(span.text for span in _parse_inline_spans(text))


def _make_run_element(
    text: str,
    font_name: str = _FALLBACK_FONT,
    bold: bool = False,
    italic: bool = False,
    marks: Sequence[str] = (),
) -> ET.Element:
  """Builds a WordprocessingML <w:r> element in 12pt allowed font.

  Args:
    text: Run text; a newline becomes a line break (<w:br>).
    font_name: Allowlisted font of the run.
    bold: Bold run.
    italic: Italic run.
    marks: Any of 'strike', 'underline', 'sub', and 'sup'.

  Returns:
    The run element.
  """
  run = ET.Element(_w_tag('r'))
  r_pr = ET.SubElement(run, _w_tag('rPr'))
  r_fonts = ET.SubElement(r_pr, _w_tag('rFonts'))
  for attr in _RFONTS_ATTRS:
    r_fonts.set(_w_tag(attr), font_name)
  if bold:
    ET.SubElement(r_pr, _w_tag('b'))
  if italic:
    ET.SubElement(r_pr, _w_tag('i'))
  if 'strike' in marks:
    ET.SubElement(r_pr, _w_tag('strike'))
  sz = ET.SubElement(r_pr, _w_tag('sz'))
  sz.set(_w_tag('val'), '24')
  sz_cs = ET.SubElement(r_pr, _w_tag('szCs'))
  sz_cs.set(_w_tag('val'), '24')
  if 'underline' in marks:
    ET.SubElement(r_pr, _w_tag('u')).set(_w_tag('val'), 'single')
  if 'sub' in marks or 'sup' in marks:
    value = 'subscript' if 'sub' in marks else 'superscript'
    ET.SubElement(r_pr, _w_tag('vertAlign')).set(_w_tag('val'), value)
  for idx, piece in enumerate(_XML_ILLEGAL_RE.sub('', text).split('\n')):
    if idx:
      ET.SubElement(run, _w_tag('br'))
    if piece:
      t_el = ET.SubElement(run, _w_tag('t'))
      if piece != piece.strip() or '  ' in piece:
        t_el.set(f'{{{_XML_NS}}}space', 'preserve')
      t_el.text = piece
  return run


def _append_runs(
    para: ET.Element,
    block: _DocBlock,
    plain: bool = False,
) -> None:
  """Appends the runs for the text of block to para.

  Args:
    para: Target <w:p> element.
    block: Block whose text is rendered.
    plain: Ignore bold and italic (used for sub-headings).
  """
  if block.literal or block.kind == 'code':
    font = _CODE_FONT if block.kind == 'code' else _FALLBACK_FONT
    if block.text:
      para.append(_make_run_element(block.text, font_name=font))
    return
  for span in _parse_inline_spans(block.text):
    marks = [
        name
        for name in ('strike', 'underline', 'sub', 'sup')
        if getattr(span, name)
    ]
    para.append(
        _make_run_element(
            span.text,
            font_name=_CODE_FONT if span.code else _FALLBACK_FONT,
            bold=span.bold and not plain,
            italic=span.italic and not plain,
            marks=marks,
        )
    )


def _render_block_to_paragraph(block: _DocBlock) -> ET.Element:
  """Converts a _DocBlock (any kind but 'table') into a <w:p> element."""
  para = ET.Element(_w_tag('p'))
  if block.kind == 'page_break':
    run = ET.SubElement(para, _w_tag('r'))
    br = ET.SubElement(run, _w_tag('br'))
    br.set(_w_tag('type'), 'page')
    return para

  p_pr = ET.SubElement(para, _w_tag('pPr'))
  spacing = ET.SubElement(p_pr, _w_tag('spacing'))
  spacing.set(_w_tag('line'), '360')
  spacing.set(_w_tag('lineRule'), 'auto')

  if block.kind == 'heading':
    ET.SubElement(p_pr, _w_tag('keepNext'))
    spacing.set(_w_tag('before'), '120')
    spacing.set(_w_tag('after'), '120')
    para.append(_make_run_element(block.text.upper(), font_name=_FALLBACK_FONT))
    return para

  if block.kind == 'subheading':
    ET.SubElement(p_pr, _w_tag('keepNext'))
    spacing.set(_w_tag('before'), '160')
    spacing.set(_w_tag('after'), '80')
    _append_runs(para, block, plain=True)
    return para

  spacing.set(_w_tag('before'), '0')
  spacing.set(_w_tag('after'), str(block.space_after))
  if block.indent_twips > 0:
    ind = ET.SubElement(p_pr, _w_tag('ind'))
    ind.set(_w_tag('left'), str(block.indent_twips))
    if block.kind == 'list_item':
      ind.set(_w_tag('hanging'), str(_LIST_HANGING_TWIPS))
  if block.kind == 'list_item':
    marker = _make_run_element(block.marker)
    ET.SubElement(marker, _w_tag('tab'))
    para.append(marker)
  _append_runs(para, block)
  return para


def _render_table(block: _DocBlock, width_twips: int) -> ET.Element:
  """Builds a <w:tbl> with black single borders and one paragraph per cell.

  The header row is an ordinary row, so its text stays in the document.
  """
  columns = max(len(row) for row in block.rows)
  col_width = str(width_twips // columns)
  tbl = ET.Element(_w_tag('tbl'))
  tbl_pr = ET.SubElement(tbl, _w_tag('tblPr'))
  tbl_w = ET.SubElement(tbl_pr, _w_tag('tblW'))
  tbl_w.set(_w_tag('w'), str(width_twips))
  tbl_w.set(_w_tag('type'), 'dxa')
  borders = ET.SubElement(tbl_pr, _w_tag('tblBorders'))
  for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
    edge = ET.SubElement(borders, _w_tag(side))
    edge.set(_w_tag('val'), 'single')
    edge.set(_w_tag('sz'), '4')
    edge.set(_w_tag('space'), '0')
    edge.set(_w_tag('color'), '000000')
  grid = ET.SubElement(tbl, _w_tag('tblGrid'))
  for _ in range(columns):
    ET.SubElement(grid, _w_tag('gridCol')).set(_w_tag('w'), col_width)
  for row in block.rows:
    tr = ET.SubElement(tbl, _w_tag('tr'))
    for idx in range(columns):
      tc = ET.SubElement(tr, _w_tag('tc'))
      tc_w = ET.SubElement(ET.SubElement(tc, _w_tag('tcPr')), _w_tag('tcW'))
      tc_w.set(_w_tag('w'), col_width)
      tc_w.set(_w_tag('type'), 'dxa')
      text = row[idx] if idx < len(row) else ''
      cell = _DocBlock(kind='cell', text=text, space_after=0)
      tc.append(_render_block_to_paragraph(cell))
  return tbl


def _combine_application_blocks(
    parsed: _ParsedApplication,
) -> tuple[_DocBlock, ...]:
  """Combines specification, claims, and abstract with single page breaks."""
  combined: list[_DocBlock] = list(parsed.spec_blocks)
  if parsed.claims_blocks:
    _append_page_break(combined)
    combined.extend(parsed.claims_blocks)
  if parsed.abstract_blocks:
    _append_page_break(combined)
    combined.extend(parsed.abstract_blocks)
  return _trim_edge_page_breaks(combined)


def _prune_mc_ignorable(root: ET.Element) -> None:
  """Prunes mc:Ignorable prefixes to namespaces actually present in root."""
  used_uris: set[str] = set()
  for elem in root.iter():
    if elem.tag.startswith('{'):
      used_uris.add(elem.tag[1:].split('}', 1)[0])
    for attr_key in elem.attrib:
      if attr_key.startswith('{'):
        used_uris.add(attr_key[1:].split('}', 1)[0])

  prefix_to_uri = dict(_NS_PREFIXES)
  ign_attr = f'{{{_MC_NS}}}Ignorable'
  for elem in root.iter():
    if ign_attr in elem.attrib:
      kept = [
          pfx
          for pfx in elem.attrib[ign_attr].split()
          if prefix_to_uri.get(pfx) in used_uris
      ]
      if kept:
        elem.set(ign_attr, ' '.join(kept))
      else:
        del elem.attrib[ign_attr]


def _serialize_xml(
    root: ET.Element,
    default_namespace: str | None = None,
) -> bytes:
  """Serializes an ElementTree root to UTF-8 XML bytes cleanly."""
  _prune_mc_ignorable(root)
  if default_namespace is not None:
    ET.register_namespace('', default_namespace)
  return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _sanitize_content_types(xml_bytes: bytes) -> bytes:
  """Removes customXml and glossary Override entries from [Content_Types]."""
  root = ET.fromstring(xml_bytes)
  to_remove: list[ET.Element] = []
  for child in root:
    if _local_name(child.tag) == 'Override':
      part = child.get('PartName', '').lower()
      ctype = child.get('ContentType', '').lower()
      if (
          part.startswith('/customxml/')
          or part.startswith('/word/glossary/')
          or part.startswith('/word/media/')
          or 'customxml' in ctype
          or 'glossary' in ctype
      ):
        to_remove.append(child)
  for child in to_remove:
    root.remove(child)
  return _serialize_xml(root, default_namespace=_CT_NS)


def _sanitize_document_rels(xml_bytes: bytes) -> bytes:
  """Removes customXml, glossary, and image/media relationships."""
  root = ET.fromstring(xml_bytes)
  to_remove: list[ET.Element] = []
  for child in root:
    if _local_name(child.tag) == 'Relationship':
      rel_type = child.get('Type', '').lower()
      target = child.get('Target', '').lower()
      if (
          rel_type.endswith('/customxml')
          or rel_type.endswith('/glossarydocument')
          or rel_type.endswith('/image')
          or 'customxml' in target
          or 'glossary/' in target
          or 'media/' in target
      ):
        to_remove.append(child)
  for child in to_remove:
    root.remove(child)
  return _serialize_xml(root, default_namespace=_PKG_REL_NS)


def _unwrap_sdt_elements(parent: ET.Element) -> bool:
  """Recursively removes or unwraps any <w:sdt> elements under parent."""
  changed = False
  idx = 0
  while idx < len(parent):
    child = parent[idx]
    if _local_name(child.tag) == 'sdt':
      changed = True
      parent.remove(child)
      continue
    if _unwrap_sdt_elements(child):
      changed = True
    idx += 1
  return changed


def _sanitize_fonts_in_tree(root: ET.Element, part_name: str) -> bool:
  """Replaces any non-allowlisted font name in root with Times New Roman."""
  changed = False
  if part_name == 'word/fontTable.xml':
    seen_names: set[str] = set()
    to_remove: list[ET.Element] = []
    for child in list(root):
      if _local_name(child.tag) != 'font':
        continue
      name_attr = _w_tag('name')
      raw_name = child.get(name_attr, '').strip()
      if not raw_name or raw_name.lower() not in _ALLOWED_FONTS_LOWER:
        raw_name = _FALLBACK_FONT
        child.set(name_attr, _FALLBACK_FONT)
        changed = True
      for sub in list(child):
        if _local_name(sub.tag) == 'altName':
          alt_val = sub.get(_w_tag('val'), '').strip()
          if alt_val and alt_val.lower() not in _ALLOWED_FONTS_LOWER:
            child.remove(sub)
            changed = True
      key = raw_name.lower()
      if key in seen_names:
        to_remove.append(child)
        changed = True
      else:
        seen_names.add(key)
    for child in to_remove:
      root.remove(child)
    for required_font in (_FALLBACK_FONT, _CODE_FONT):
      if required_font.lower() not in seen_names:
        font_el = ET.SubElement(root, _w_tag('font'))
        font_el.set(_w_tag('name'), required_font)
        seen_names.add(required_font.lower())
        changed = True
    return changed

  for elem in root.iter():
    lname = _local_name(elem.tag)
    if lname == 'rFonts':
      for attr in _RFONTS_ATTRS:
        qattr = _w_tag(attr)
        val = elem.get(qattr)
        if val is not None and val.strip():
          if val.strip().lower() not in _ALLOWED_FONTS_LOWER:
            elem.set(qattr, _FALLBACK_FONT)
            changed = True
    elif lname in ('latin', 'ea', 'cs', 'font') and elem.tag.startswith(
        f'{{{_A_NS}}}'
    ):
      tface = elem.get('typeface')
      if tface is not None and tface.strip():
        if tface.strip().lower() not in _ALLOWED_FONTS_LOWER:
          elem.set('typeface', _FALLBACK_FONT)
          changed = True
    elif lname == 'mathFont':
      qval = f'{{{_M_NS}}}val'
      val = elem.get(qval)
      if val is not None and val.strip():
        if val.strip().lower() not in _ALLOWED_FONTS_LOWER:
          elem.set(qval, _FALLBACK_FONT)
          changed = True
    elif lname == 'sym':
      qfont = _w_tag('font')
      val = elem.get(qfont)
      if val is not None and val.strip():
        if val.strip().lower() not in _ALLOWED_FONTS_LOWER:
          elem.set(qfont, _FALLBACK_FONT)
          changed = True
  return changed


def _build_clean_sect_pr(
    template_doc_root: ET.Element,
    page_size: str,
) -> ET.Element:
  """Builds a clean <w:sectPr> preserving header/footer refs and geometry."""
  width, height = _PAGE_SIZES[page_size]
  sect_pr = ET.Element(_w_tag('sectPr'))

  tpl_sect = None
  for elem in template_doc_root.iter(_w_tag('sectPr')):
    tpl_sect = elem
  if tpl_sect is not None:
    for child in tpl_sect:
      cname = _local_name(child.tag)
      if cname in ('headerReference', 'footerReference'):
        copied = ET.Element(child.tag, dict(child.attrib))
        sect_pr.append(copied)

  pg_sz = ET.SubElement(sect_pr, _w_tag('pgSz'))
  pg_sz.set(_w_tag('w'), str(width))
  pg_sz.set(_w_tag('h'), str(height))

  pg_mar = ET.SubElement(sect_pr, _w_tag('pgMar'))
  for side in ('top', 'right', 'bottom', 'left'):
    pg_mar.set(_w_tag(side), str(_MARGIN_ONE_INCH_TWIPS))
  pg_mar.set(_w_tag('header'), str(_HEADER_FOOTER_TWIPS))
  pg_mar.set(_w_tag('footer'), str(_HEADER_FOOTER_TWIPS))
  pg_mar.set(_w_tag('gutter'), '0')

  cols = ET.SubElement(sect_pr, _w_tag('cols'))
  cols.set(_w_tag('space'), '720')
  doc_grid = ET.SubElement(sect_pr, _w_tag('docGrid'))
  doc_grid.set(_w_tag('linePitch'), '360')
  return sect_pr


def _build_document_xml(
    template_doc_bytes: bytes,
    blocks: Sequence[_DocBlock],
    page_size: str,
) -> bytes:
  """Constructs a clean word/document.xml for the given logical blocks."""
  tpl_root = ET.fromstring(template_doc_bytes)
  doc_root = ET.Element(_w_tag('document'))
  body = ET.SubElement(doc_root, _w_tag('body'))
  width = _PAGE_SIZES[page_size][0] - 2 * _MARGIN_ONE_INCH_TWIPS
  for block in blocks:
    if block.kind == 'table':
      # The empty paragraph keeps adjacent tables apart and gives Word the
      # paragraph it needs after a table at the end of the body.
      body.append(_render_table(block, width))
      spacer = _DocBlock(kind='paragraph', space_after=0)
      body.append(_render_block_to_paragraph(spacer))
    else:
      body.append(_render_block_to_paragraph(block))
  body.append(_build_clean_sect_pr(tpl_root, page_size=page_size))
  return _serialize_xml(doc_root)


def _write_docx_from_template(
    template_path: pathlib.Path,
    output_path: pathlib.Path,
    blocks: Sequence[_DocBlock],
    page_size: str,
) -> None:
  """Writes a sanitized DOCX archive using template_path as base package."""
  output_path.parent.mkdir(parents=True, exist_ok=True)
  with zipfile.ZipFile(template_path, 'r') as src_zf:
    tpl_doc_bytes = src_zf.read('word/document.xml')
    new_doc_bytes = _build_document_xml(
        tpl_doc_bytes, blocks=blocks, page_size=page_size
    )
    with zipfile.ZipFile(
        output_path, 'w', compression=zipfile.ZIP_DEFLATED
    ) as dst_zf:
      for info in src_zf.infolist():
        name = info.filename
        low = name.lower()
        if (
            low.startswith('customxml/')
            or low.startswith('word/glossary/')
            or low.startswith('word/media/')
        ):
          continue
        raw = src_zf.read(name)
        if name == '[Content_Types].xml':
          data = _sanitize_content_types(raw)
        elif name == 'word/_rels/document.xml.rels':
          data = _sanitize_document_rels(raw)
        elif name == 'word/document.xml':
          data = new_doc_bytes
        elif name.startswith('word/') and name.endswith('.xml'):
          part_root = ET.fromstring(raw)
          sdt_changed = _unwrap_sdt_elements(part_root)
          font_changed = _sanitize_fonts_in_tree(part_root, part_name=name)
          data = (
              _serialize_xml(part_root)
              if (sdt_changed or font_changed)
              else raw
          )
        else:
          data = raw
        dst_zf.writestr(name, data)


@dataclasses.dataclass(frozen=True)
class ExportOptions:
  """Options of one export run.

  Attributes:
    page_size: 'letter' or 'a4'.
    template_path: Base USPTO initial filing DOCX template.
    provisional: CLAIMS and ABSTRACT are optional and omitted when absent.
    amendment: Claims listing or reply document: amendment markings are
      expected and the 37 CFR 1.77(b) sections are not required.
  """

  page_size: str = 'letter'
  template_path: pathlib.Path = _DEFAULT_TEMPLATE_PATH
  provisional: bool = False
  amendment: bool = False


_SEPARATE_FILES = (
    ('spec', 'specification.docx'),
    ('claims', 'claims.docx'),
    ('abstract', 'abstract.docx'),
)
_ExportJob = tuple[pathlib.Path, str, Sequence[_DocBlock]]


def _has_text(blocks: Sequence[_DocBlock]) -> bool:
  """Returns True when blocks hold more than headings and page breaks."""
  skipped = ('heading', 'subheading', 'page_break')
  return any(block.kind not in skipped for block in blocks)


def _required_part_findings(
    parsed: _ParsedApplication,
    provisional: bool,
) -> list[Finding]:
  """Reports a missing specification, claim set, or abstract.

  Missing claims or a missing abstract are an ERROR for a non-provisional
  application. A provisional may omit both; an empty CLAIMS or ABSTRACT
  heading is then only a WARNING.
  """
  findings: list[Finding] = []
  if not _has_text(parsed.spec_blocks):
    findings.append(
        Finding(
            'ERROR',
            'MD-NO-SPECIFICATION',
            'The draft has no specification text.',
        )
    )
  severity = 'WARNING' if provisional else 'ERROR'
  hint = '' if provisional else ' (a provisional needs --provisional)'
  no_claims = parsed.claim_count == 0
  if no_claims and (parsed.claims_blocks or not provisional):
    findings.append(
        Finding(
            severity,
            'MD-NO-CLAIMS',
            f'No numbered claim was found under a CLAIMS heading{hint}.',
        )
    )
  no_abstract = not _has_text(parsed.abstract_blocks)
  if no_abstract and (parsed.abstract_blocks or not provisional):
    findings.append(
        Finding(
            severity,
            'MD-NO-ABSTRACT',
            f'No abstract text was found under an ABSTRACT heading{hint}.',
        )
    )
  return findings


def _plan_files(
    parsed: _ParsedApplication,
    output_path: pathlib.Path | None,
    separate_dir: pathlib.Path | None,
) -> list[_ExportJob]:
  """Lists (path, part name, blocks) for every DOCX file of the run."""
  jobs: list[_ExportJob] = []
  if output_path is not None:
    jobs.append((output_path, 'all', _combine_application_blocks(parsed)))
  if separate_dir is not None:
    blocks = {
        'spec': parsed.spec_blocks,
        'claims': parsed.claims_blocks,
        'abstract': parsed.abstract_blocks,
    }
    for part, filename in _SEPARATE_FILES:
      jobs.append((separate_dir / filename, part, blocks[part]))
  return jobs


def _write_files(
    jobs: Sequence[_ExportJob],
    options: ExportOptions,
) -> list[tuple[pathlib.Path, str]]:
  """Writes every job to a temporary file, then renames all of them.

  A job without blocks (a part the draft does not have) is not written, and
  a stale file of that name is removed. When anything fails, no output file
  is created or replaced.

  Args:
    jobs: Files to write, from _plan_files.
    options: Page size and template.

  Returns:
    (path, part name) of each file written.
  """
  staged: list[tuple[pathlib.Path, pathlib.Path]] = []
  written: list[tuple[pathlib.Path, str]] = []
  try:
    for dest, part, blocks in jobs:
      if not blocks:
        continue
      tmp = dest.with_name(dest.name + '.tmp')
      staged.append((tmp, dest))
      _write_docx_from_template(
          template_path=options.template_path,
          output_path=tmp,
          blocks=blocks,
          page_size=options.page_size,
      )
      written.append((dest, part))
    for tmp, dest in staged:
      os.replace(tmp, dest)
  except BaseException:
    for tmp, _ in staged:
      tmp.unlink(missing_ok=True)
    raise
  for dest, _, blocks in jobs:
    if not blocks:
      dest.unlink(missing_ok=True)
  return written


def _run_export(
    markdown_path: pathlib.Path,
    output_path: pathlib.Path | None,
    separate_dir: pathlib.Path | None,
    options: ExportOptions,
) -> tuple[str, list[Finding], list[tuple[pathlib.Path, str]]]:
  """Parses the draft and writes the requested DOCX files.

  Returns:
    The cleaned source text, the source-level findings, and (path, part
    name) of each file written.

  Raises:
    InputError: Unreadable or empty input, or an unusable output path.
    ValueError: Unsupported page size.
  """
  if options.page_size not in _PAGE_SIZES:
    raise ValueError(f'Unsupported page size: {options.page_size}')
  if output_path is not None and (
      output_path.resolve() == markdown_path.resolve()
  ):
    raise InputError('the output path is the input file')
  if options.amendment and separate_dir is not None:
    raise InputError('--separate-dir cannot be combined with --amendment')
  text, notes = _load_markdown(markdown_path)
  parsed = parse_stage2_markdown(text, notes, options.amendment)
  if not (parsed.spec_blocks or parsed.claims_blocks or parsed.abstract_blocks):
    raise InputError(f'{markdown_path} has no text to export')
  if not options.amendment:
    notes.extend(_required_part_findings(parsed, options.provisional))
  jobs = _plan_files(parsed, output_path, separate_dir)
  return text, notes, _write_files(jobs, options)


def export_markdown_to_docx(
    markdown_path: pathlib.Path,
    output_path: pathlib.Path | None = None,
    separate_dir: pathlib.Path | None = None,
    page_size: str = 'letter',
    template_path: pathlib.Path = _DEFAULT_TEMPLATE_PATH,
    provisional: bool = False,
    amendment: bool = False,
) -> Sequence[pathlib.Path]:
  """Exports a Stage 2 Markdown draft into one or more clean USPTO DOCX files.

  This writes the files only. Use export_and_validate to also get the
  findings, including the content fidelity check.

  Args:
    markdown_path: Input Stage 2 Markdown file path.
    output_path: Combined DOCX destination path, if requested.
    separate_dir: Directory for specification.docx, claims.docx, abstract.docx;
      a part that the draft does not have gets no file.
    page_size: 'letter' or 'a4'.
    template_path: Bundled USPTO initial filing DOCX template path.
    provisional: See ExportOptions.
    amendment: See ExportOptions.

  Returns:
    Sequence of generated DOCX file paths.
  """
  options = ExportOptions(page_size, template_path, provisional, amendment)
  written = _run_export(markdown_path, output_path, separate_dir, options)[2]
  return tuple(path for path, _ in written)


def export_and_validate(
    markdown_path: pathlib.Path,
    output_path: pathlib.Path | None = None,
    separate_dir: pathlib.Path | None = None,
    options: ExportOptions = ExportOptions(),
) -> list[tuple[pathlib.Path, tuple[Finding, ...]]]:
  """Exports a draft and validates every file written.

  Args:
    markdown_path: Input Stage 2 Markdown file path.
    output_path: Combined DOCX destination path, if requested.
    separate_dir: Directory for the separate section files, if requested.
    options: Page size, template, and document type.

  Returns:
    (path, findings) pairs. The first pair is the Markdown input when it has
    source-level findings; the others are the DOCX files with their
    validate_docx and check_content_fidelity findings.
  """
  text, notes, written = _run_export(
      markdown_path, output_path, separate_dir, options
  )
  results: list[tuple[pathlib.Path, tuple[Finding, ...]]] = []
  if notes:
    results.append((markdown_path, tuple(notes)))
  for path, part in written:
    findings = list(
        validate_docx(path, require_heading=not options.amendment)
    )
    findings.extend(
        check_content_fidelity(text, path, part, options.amendment)
    )
    results.append((path, tuple(findings)))
  return _reject_on_error(results, markdown_path)


def _rejected_path(path: pathlib.Path) -> pathlib.Path:
  """Returns the name a DOCX gets when the run reports an ERROR."""
  return path.with_name(path.stem + '.rejected' + path.suffix)


def _reject_on_error(
    results: list[tuple[pathlib.Path, tuple[Finding, ...]]],
    markdown_path: pathlib.Path,
) -> list[tuple[pathlib.Path, tuple[Finding, ...]]]:
  """Keeps deliverable file names only for a run without an ERROR.

  When any finding of the run is an ERROR, every DOCX written is renamed to
  '<name>.rejected.docx', so no file with a deliverable name is left for a
  caller that collects the output directory. A clean run removes a stale
  '<name>.rejected.docx' of an earlier run.
  """
  failed = any(
      finding.severity == 'ERROR'
      for _, findings in results for finding in findings
  )
  final: list[tuple[pathlib.Path, tuple[Finding, ...]]] = []
  for path, findings in results:
    if path == markdown_path:
      final.append((path, findings))
      continue
    rejected = _rejected_path(path)
    if failed:
      os.replace(path, rejected)
      note = Finding(
          'WARNING',
          'DOCX-REJECTED',
          f'The run reported an ERROR: {path.name} was not written; the '
          f'file is kept as {rejected.name} for inspection only.',
      )
      final.append((rejected, findings + (note,)))
    else:
      rejected.unlink(missing_ok=True)
      final.append((path, findings))
  return final


def _collect_bad_fields(root: ET.Element) -> list[str]:
  """Extracts forbidden field tokens and internal bookmark hyperlinks."""
  instructions: list[str] = []
  has_anchor_hyperlink = False
  for elem in root.iter():
    lname = _local_name(elem.tag)
    if lname == 'fldSimple':
      instr = elem.get(_w_tag('instr')) or elem.get('instr') or ''
      if instr.strip():
        instructions.append(instr.strip())
    elif lname == 'instrText' and elem.text and elem.text.strip():
      instructions.append(elem.text.strip())
    elif lname == 'hyperlink' and (
        elem.get(_w_tag('anchor')) or elem.get('anchor')
    ):
      has_anchor_hyperlink = True

  # Also reconstruct multi-run complex fields per paragraph.
  for para in root.iter(_w_tag('p')):
    in_field = False
    chunks: list[str] = []
    for elem in para.iter():
      lname = _local_name(elem.tag)
      if lname == 'fldChar':
        ftype = elem.get(_w_tag('fldCharType'), '')
        if ftype == 'begin':
          in_field = True
          chunks = []
        elif ftype in ('separate', 'end') and in_field:
          joined = ''.join(chunks).strip()
          if joined:
            instructions.append(joined)
          in_field = False
          chunks = []
      elif in_field and lname == 'instrText' and elem.text:
        chunks.append(elem.text)

  bad_hits: list[str] = []
  if has_anchor_hyperlink:
    bad_hits.append('local HYPERLINK')
  for instr in instructions:
    for label, pattern in _BAD_FIELD_PATTERNS:
      if pattern.search(instr) and label not in bad_hits:
        bad_hits.append(label)
    hl_match = _HYPERLINK_FIELD_RE.search(instr)
    if hl_match:
      tail = hl_match.group(1)
      is_local = bool(_BOOKMARK_SWITCH_RE.search(tail)) or not bool(
          _EXTERNAL_URL_RE.search(tail)
      )
      if is_local and 'local HYPERLINK' not in bad_hits:
        bad_hits.append('local HYPERLINK')
  return bad_hits


def _collect_unsupported_fonts(root: ET.Element) -> set[str]:
  """Returns font names in an XML part outside the 28-font USPTO allowlist."""
  unsupported: set[str] = set()

  def _check(candidate: str | None) -> None:
    if candidate is None:
      return
    cleaned = candidate.strip()
    if cleaned and cleaned.lower() not in _ALLOWED_FONTS_LOWER:
      unsupported.add(cleaned)

  for elem in root.iter():
    lname = _local_name(elem.tag)
    if lname == 'font' and elem.tag.startswith(f'{{{_W_NS}}}'):
      _check(elem.get(_w_tag('name')) or elem.get('name'))
    elif lname == 'altName' and elem.tag.startswith(f'{{{_W_NS}}}'):
      _check(elem.get(_w_tag('val')) or elem.get('val'))
    elif lname == 'rFonts':
      for attr in _RFONTS_ATTRS:
        _check(elem.get(_w_tag(attr)) or elem.get(attr))
    elif lname in ('latin', 'ea', 'cs', 'font') and elem.tag.startswith(
        f'{{{_A_NS}}}'
    ):
      _check(elem.get('typeface'))
    elif lname == 'mathFont':
      _check(elem.get(f'{{{_M_NS}}}val') or elem.get('val'))
    elif lname == 'sym':
      _check(elem.get(_w_tag('font')) or elem.get('font'))
  return unsupported


def validate_docx(
    docx_path: pathlib.Path,
    require_heading: bool = True,
) -> Sequence[Finding]:
  """Validates a DOCX file offline against USPTO Patent Center rules.

  Args:
    docx_path: Path to the target .docx archive.
    require_heading: Report a file without any recognized USPTO section
      heading. False for amendment documents, which have other headings.

  Returns:
    Sequence of Finding objects with 'ERROR' or 'WARNING' severities.
  """
  findings: list[Finding] = []
  try:
    zf = zipfile.ZipFile(docx_path, 'r')
  except zipfile.BadZipFile as err:
    raise OSError(f'Invalid ZIP/DOCX archive: {err}') from err

  with zf:
    names = zf.namelist()
    custom_entries = [
        n
        for n in names
        if n.lower().startswith('customxml/') or '/customxml/' in n.lower()
    ]
    custom_rels: list[str] = []
    for rel_name in names:
      if not rel_name.endswith('.rels'):
        continue
      rel_root = ET.fromstring(zf.read(rel_name))
      for child in rel_root:
        if _local_name(child.tag) == 'Relationship':
          rtype = child.get('Type', '').lower()
          target = child.get('Target', '').lower()
          if 'customxml' in rtype or 'customxml' in target:
            custom_rels.append(rel_name)
    if custom_entries or custom_rels:
      findings.append(
          Finding(
              'ERROR',
              'DOCX-CUSTOM-XML',
              'Archive contains customXml parts or customXml relationships '
              'rejected by Patent Center.',
          )
      )

    sdt_parts: list[str] = []
    unsupported_fonts: set[str] = set()
    bad_fields: list[str] = []
    doc_root: ET.Element | None = None

    for name in names:
      if not (name.startswith('word/') and name.endswith('.xml')):
        continue
      root = ET.fromstring(zf.read(name))
      if name == 'word/document.xml':
        doc_root = root
      if any(_local_name(el.tag) == 'sdt' for el in root.iter()):
        sdt_parts.append(name)
      unsupported_fonts.update(_collect_unsupported_fonts(root))
      for hit in _collect_bad_fields(root):
        if hit not in bad_fields:
          bad_fields.append(hit)

    if sdt_parts:
      joined_parts = ', '.join(sorted(sdt_parts))
      findings.append(
          Finding(
              'ERROR',
              'DOCX-SDT-CONTROL',
              f'Content controls (<w:sdt>) present in {joined_parts}; '
              'remove all content controls before Patent Center upload.',
          )
      )

    if unsupported_fonts:
      sample = ', '.join(sorted(unsupported_fonts))
      findings.append(
          Finding(
              'ERROR',
              'DOCX-FONT-UNSUPPORTED',
              f'Unsupported font(s) outside the 28-font USPTO allowlist: '
              f'{sample}.',
          )
      )

    if bad_fields:
      joined_fields = ', '.join(bad_fields)
      findings.append(
          Finding(
              'ERROR',
              'DOCX-BAD-FIELD',
              f'Disallowed Word automation field(s) detected: {joined_fields}.',
          )
      )

    if doc_root is None:
      findings.append(
          Finding(
              'ERROR',
              'DOCX-NO-HEADING',
              'Missing word/document.xml main document part.',
          )
      )
      return tuple(findings)

    # Page geometry checks across all <w:sectPr> elements in word/document.xml.
    geom_error_msgs: list[str] = []
    geom_warn_msgs: list[str] = []
    sect_prs = list(doc_root.iter(_w_tag('sectPr')))
    if not sect_prs:
      geom_warn_msgs.append('Missing <w:sectPr> page setup.')
    for sect in sect_prs:
      pg_sz = sect.find(_w_tag('pgSz'))
      if pg_sz is not None:
        orient = (
            (pg_sz.get(_w_tag('orient')) or pg_sz.get('orient') or '')
            .strip()
            .lower()
        )
        width = _parse_int(pg_sz.get(_w_tag('w')) or pg_sz.get('w'))
        height = _parse_int(pg_sz.get(_w_tag('h')) or pg_sz.get('h'))
        if orient == 'landscape':
          geom_error_msgs.append('Landscape orientation is rejected.')
        if (width is not None and width > _MAX_PAGE_WIDTH_TWIPS) or (
            height is not None and height > _MAX_PAGE_HEIGHT_TWIPS
        ):
          geom_error_msgs.append(
              f'Page size ({width}x{height} twips) exceeds Letter/A4 ceiling.'
          )
      pg_mar = sect.find(_w_tag('pgMar'))
      if pg_mar is None:
        geom_warn_msgs.append('Missing <w:pgMar> page margins.')
      else:
        left = _parse_int(pg_mar.get(_w_tag('left')) or pg_mar.get('left'))
        top = _parse_int(pg_mar.get(_w_tag('top')) or pg_mar.get('top'))
        right = _parse_int(pg_mar.get(_w_tag('right')) or pg_mar.get('right'))
        bottom = _parse_int(
            pg_mar.get(_w_tag('bottom')) or pg_mar.get('bottom')
        )
        if (
            left is None
            or left < _MIN_LEFT_MARGIN_TWIPS
            or top is None
            or top < _MIN_OTHER_MARGIN_TWIPS
            or right is None
            or right < _MIN_OTHER_MARGIN_TWIPS
            or bottom is None
            or bottom < _MIN_OTHER_MARGIN_TWIPS
        ):
          geom_warn_msgs.append(
              f'Margins (L={left}, T={top}, R={right}, B={bottom} twips) '
              'narrower than 37 CFR 1.52 minimums (L>=1417, T/R/B>=1134).'
          )

    if geom_error_msgs:
      findings.append(
          Finding('ERROR', 'DOCX-PAGE-GEOM', ' '.join(geom_error_msgs))
      )
    if geom_warn_msgs:
      findings.append(
          Finding('WARNING', 'DOCX-PAGE-GEOM', ' '.join(geom_warn_msgs))
      )

    # Recognized USPTO section heading check on standalone paragraphs.
    body = doc_root.find(_w_tag('body'))
    has_recognized_heading = False
    if body is not None:
      for child in body:
        if _local_name(child.tag) != 'p':
          continue
        if any(_local_name(el.tag) == 'sdt' for el in child.iter()):
          continue
        para_text = ''.join(
            el.text for el in child.iter(_w_tag('t')) if el.text
        )
        norm = _normalize_heading_key(para_text)
        if norm in _RECOGNIZED_SECTION_HEADINGS:
          has_recognized_heading = True
          break

    if require_heading and not has_recognized_heading:
      findings.append(
          Finding(
              'ERROR',
              'DOCX-NO-HEADING',
              'No recognized USPTO section heading found on its own paragraph.',
          )
      )

    media_entries = [n for n in names if n.lower().startswith('word/media/')]
    has_drawing = any(
        _local_name(el.tag) == 'drawing' for el in doc_root.iter()
    )
    if media_entries or has_drawing:
      findings.append(
          Finding(
              'WARNING',
              'DOCX-EMBEDDED-MEDIA',
              'Embedded media (word/media/*) or <w:drawing> detected in '
              'word/document.xml; file figures separately as drawings.pdf.',
          )
      )

  return tuple(findings)


def _ref_strip_inline(text: str) -> str:
  """Removes inline markup with regular expressions (fidelity model).

  This restates the rules of _parse_inline_spans without sharing its code.
  """
  atoms: list[str] = []

  def _stash(match: re.Match[str]) -> str:
    groups = (match.group(1), match.group(3), match.group(4), match.group(5))
    atoms.append(next(group for group in groups if group is not None))
    return chr(_REF_ATOM_BASE + len(atoms) - 1)

  def _unwrap(match: re.Match[str]) -> str:
    for group in (1, 3, 5, 7, 8):
      if match.group(group) is not None:
        return _REF_SPAN_RE.sub(_unwrap, match.group(group))
    return '\n'

  work = _REF_SPAN_RE.sub(_unwrap, _REF_ATOM_RE.sub(_stash, text))
  out: list[str] = []
  for ch in work:
    number = ord(ch) - _REF_ATOM_BASE
    out.append(atoms[number] if 0 <= number < len(atoms) else ch)
  return ''.join(out)


def _fidelity_heading(text: str) -> str:
  """Normalizes heading text the same way for the source and the DOCX."""
  key = re.sub(r'\s+', ' ', text).strip().rstrip(':').strip().upper()
  return _CANONICAL_HEADING_MAP.get(key, key)


class _FidelityModel:
  """Independent line model of the text each filing part must contain.

  Only the section policy (_Sectioner), the comment pre-pass, and the list of
  diagram languages are shared with the exporter. Fences, lists, tables, and
  inline markup are modeled here with separate code, so a defect in the block
  or inline parsers shows up as a difference between this model and the text
  of the DOCX. _FIDELITY_BREAK marks a block boundary (blank line, heading,
  list item, table cell, listing line) that the DOCX must also have.
  """

  def __init__(self, amendment: bool = False) -> None:
    spec: list[str] = []
    self.parts: dict[str, list[str]] = {
        'spec': spec,
        'claims': spec if amendment else [],
        'abstract': spec if amendment else [],
        'drawings': [],
    }
    self._sectioner = _Sectioner(amendment)
    self._chunk: list[str] = []
    self._fence = ''
    self._diagram = False
    self._table = False
    self._skip = False
    self._prev = 'blank'

  def run(self, markdown_text: str) -> dict[str, list[str]]:
    """Feeds the whole draft and returns the text tokens of every part."""
    lines = _strip_comments(_sanitize_text(markdown_text)[0]).split('\n')
    for idx, raw in enumerate(lines):
      self._line(raw, lines[idx + 1] if idx + 1 < len(lines) else '')
    self._close()
    return self.parts

  def _out(self) -> list[str]:
    """Returns the token list of the active part."""
    return self.parts[self._sectioner.bucket]

  def _close(self) -> None:
    """Ends the open inline scope and records a block boundary."""
    if self._chunk:
      lines = [_REF_HARD_BREAK_RE.sub('', ln.rstrip()) for ln in self._chunk]
      self._out().append(_ref_strip_inline('\n'.join(lines)))
      self._chunk = []
    self._out().append(_FIDELITY_BREAK)
    self._prev = 'blank'
    self._table = False

  def _line(self, raw: str, below: str) -> None:
    """Models one source line; below is the line after it."""
    stripped = raw.strip()
    if self._fence_line(raw, stripped):
      return
    heading = _REF_HEADING_RE.match(raw)
    bucket = self._sectioner.bucket
    if heading:
      self._heading(len(heading.group(1)), heading.group(2).strip())
    elif self._skip:
      self._skip = False
    elif bucket == 'drawings':
      return
    elif not stripped or stripped == _PAGE_BREAK_SENTINEL:
      self._close()
    elif _HRULE_RE.match(raw):
      self._close()
    elif stripped.startswith('>'):
      self._quote(stripped[1:])
    elif bucket == 'claims':
      self._chunk.append(_REF_BULLET_RE.sub('', raw))
    else:
      self._prose(raw, below)

  def _fence_line(self, raw: str, stripped: str) -> bool:
    """Tracks ``` and ~~~ fences; returns True when raw belongs to one."""
    if self._fence:
      mark = self._fence[0]
      if stripped.startswith(self._fence) and not stripped.strip(mark):
        self._fence = ''
        self._out().append(_FIDELITY_BREAK)
      elif not self._diagram:
        self._out().extend([raw, _FIDELITY_BREAK])
      return True
    mark = stripped[:3]
    indent = raw[: len(raw) - len(raw.lstrip())]
    if mark not in ('```', '~~~') or len(indent) > 3 or indent.strip(' '):
      return False
    info = stripped.lstrip(mark[0])
    if mark == '```' and '`' in info:
      return False
    self._close()
    self._fence = stripped[: len(stripped) - len(info)]
    self._diagram = _is_diagram_info(info)
    return True

  def _heading(self, level: int, text: str) -> None:
    """Models a heading line: title text, heading key, or nothing."""
    self._close()
    role, shown = self._sectioner.classify(level, _ref_strip_inline(text))
    if role == 'title':
      self._out().append(shown)
    elif role in ('section', 'sub'):
      key = _fidelity_heading(shown)
      if key != 'TITLE OF THE INVENTION':
        self._out().append(key)
    self._out().append(_FIDELITY_BREAK)

  def _quote(self, body: str) -> None:
    """Models a blockquote line: a dropped cover note or kept text."""
    self._table = False
    sectioner = self._sectioner
    dropped = not sectioner.body_seen or sectioner.bucket == 'claims'
    if dropped or not body.strip():
      self._close()
    else:
      self._chunk.append(body)
      self._prev = 'list' if self._prev == 'list' else 'para'

  def _prose(self, raw: str, below: str) -> None:
    """Models a prose line: table row, list item, or wrapped text."""
    if self._table and '|' in raw:
      self._row(raw)
      return
    self._table = False
    if '|' in raw and '|' in below and _TABLE_DELIM_RE.match(below):
      self._skip = True
      self._row(raw)
      return
    bullet = _REF_BULLET_RE.match(raw)
    number = _REF_ORDERED_RE.match(raw)
    if bullet:
      self._close()
      self._chunk.append(_BULLET_MARK + ' ' + raw[bullet.end() :])
      self._prev = 'list'
    elif number and (self._prev != 'para' or int(number.group(1)) == 1):
      self._close()
      self._chunk.append(raw)
      self._prev = 'list'
    else:
      self._chunk.append(raw)
      self._prev = 'list' if self._prev == 'list' else 'para'

  def _row(self, raw: str) -> None:
    """Models a table row: every cell is a block of its own."""
    self._close()
    for cell in _TABLE_PIPE_RE.split(raw):
      self._out().extend([_ref_strip_inline(cell.strip()), _FIDELITY_BREAK])
    self._table = True


def _docx_fidelity_tokens(doc_root: ET.Element) -> list[str]:
  """Returns the paragraph texts of a document part with block boundaries.

  Headings (paragraphs kept with the next one) are normalized like source
  headings, and the generated TITLE OF THE INVENTION heading is skipped.
  """
  tokens: list[str] = []
  for para in doc_root.iter(_w_tag('p')):
    pieces: list[str] = []
    for elem in para.iter():
      name = _local_name(elem.tag)
      if name == 't' and elem.text:
        pieces.append(elem.text)
      elif name in ('tab', 'br', 'cr'):
        pieces.append(' ')
    text = ''.join(pieces)
    p_pr = para.find(_w_tag('pPr'))
    if p_pr is not None and p_pr.find(_w_tag('keepNext')) is not None:
      text = _fidelity_heading(text)
      if text == 'TITLE OF THE INVENTION':
        continue
    tokens.extend([text, _FIDELITY_BREAK])
  return tokens


def _squash(tokens: Sequence[str]) -> tuple[str, list[int], str]:
  """Prepares fidelity tokens for comparison.

  Returns:
    The compact text (no whitespace, repeated block boundaries merged, none
    at either end), the position of each compact character in the readable
    text, and the readable text (single spaces).
  """
  readable = re.sub(r'\s+', ' ', ' '.join(tokens))
  compact: list[str] = []
  index: list[int] = []
  for pos, ch in enumerate(readable):
    if ch == ' ':
      continue
    if ch == _FIDELITY_BREAK and (not compact or compact[-1] == ch):
      continue
    compact.append(ch)
    index.append(pos)
  while compact and compact[-1] == _FIDELITY_BREAK:
    compact.pop()
    index.pop()
  return ''.join(compact), index, readable


def _first_difference(source: str, docx: str) -> tuple[int, int] | None:
  """Finds the first mismatch between compact source and DOCX text.

  A block boundary in the source must also be one in the DOCX; additional
  DOCX boundaries are ignored.

  Returns:
    None when the texts agree, else the positions in source and docx.
  """
  i = j = 0
  while i < len(source) and j < len(docx):
    if source[i] == docx[j]:
      i += 1
      j += 1
    elif docx[j] == _FIDELITY_BREAK:
      j += 1
    else:
      return i, j
  while j < len(docx) and docx[j] == _FIDELITY_BREAK:
    j += 1
  if i == len(source) and j == len(docx):
    return None
  return i, j


def _fidelity_snippet(readable: str, index: Sequence[int], pos: int) -> str:
  """Quotes up to 60 readable characters from compact position pos."""
  if pos >= len(index):
    return '(end of text)'
  snippet = readable[index[pos] : index[pos] + 60]
  return '"' + snippet.replace(_FIDELITY_BREAK, '/').strip() + '"'


def check_content_fidelity(
    markdown_text: str,
    docx_path: pathlib.Path,
    part: str = 'all',
    amendment: bool = False,
) -> Sequence[Finding]:
  """Checks that a written DOCX holds exactly the text of its source.

  The source is reduced to plain text by _FidelityModel and compared with the
  text of word/document.xml. Whitespace is ignored. Text that the exporter
  adds on purpose (TITLE OF THE INVENTION, canonical heading names, the bullet
  of a list item) or removes on purpose (comments, cover-note blockquotes,
  link targets, the DRAWINGS section) is accounted for on both sides.

  Args:
    markdown_text: Text of the source draft.
    docx_path: DOCX file written from it.
    part: 'all' for the combined file, or 'spec', 'claims', or 'abstract'.
    amendment: The file was exported as an amendment document.

  Returns:
    An empty tuple, or one ERROR finding that quotes up to 60 characters at
    the first difference.
  """
  model = _FidelityModel(amendment).run(markdown_text)
  names = ('spec', 'claims', 'abstract') if part == 'all' else (part,)
  if amendment:
    names = ('spec',)
  expected: list[str] = []
  for name in names:
    expected.extend(model[name] + [_FIDELITY_BREAK])
  with zipfile.ZipFile(docx_path, 'r') as zf:
    root = ET.fromstring(zf.read('word/document.xml'))
  source, source_index, source_text = _squash(expected)
  docx, docx_index, docx_text = _squash(_docx_fidelity_tokens(root))
  diff = _first_difference(source, docx)
  if diff is None:
    return ()
  wanted = _fidelity_snippet(source_text, source_index, diff[0])
  got = _fidelity_snippet(docx_text, docx_index, diff[1])
  return (
      Finding(
          'ERROR',
          'DOCX-CONTENT-FIDELITY',
          'The DOCX text differs from the source Markdown: the source has '
          f'{wanted} where the DOCX has {got} ("/" marks a paragraph, list '
          'item, or table cell boundary).',
      ),
  )


def _format_results(
    results: Sequence[tuple[pathlib.Path, Sequence[Finding]]],
    validate_only: bool,
    as_json: bool,
) -> str:
  """Formats single-file or multi-file validation results as text or JSON."""
  if as_json:
    if validate_only and len(results) == 1:
      path, findings = results[0]
      errors = sum(1 for f in findings if f.severity == 'ERROR')
      warnings = sum(1 for f in findings if f.severity == 'WARNING')
      payload: Mapping[str, object] = {
          'file': str(path),
          'error_count': errors,
          'warning_count': warnings,
          'findings': [dataclasses.asdict(f) for f in findings],
      }
      return json.dumps(payload, indent=2)

    file_entries = []
    total_errors = 0
    total_warnings = 0
    for path, findings in results:
      errors = sum(1 for f in findings if f.severity == 'ERROR')
      warnings = sum(1 for f in findings if f.severity == 'WARNING')
      total_errors += errors
      total_warnings += warnings
      file_entries.append({
          'file': str(path),
          'error_count': errors,
          'warning_count': warnings,
          'findings': [dataclasses.asdict(f) for f in findings],
      })
    return json.dumps(
        {
            'error_count': total_errors,
            'warning_count': total_warnings,
            'files': file_entries,
        },
        indent=2,
    )

  lines: list[str] = []
  for path, findings in results:
    errors = sum(1 for f in findings if f.severity == 'ERROR')
    warnings = sum(1 for f in findings if f.severity == 'WARNING')
    lines.append(
        f'export_uspto_docx: {path.name} -> {errors} ERROR, {warnings} WARNING'
    )
    for finding in findings:
      lines.append(f'  [{finding.severity}] {finding.code}: {finding.message}')
  return '\n'.join(lines)


def _build_parser() -> argparse.ArgumentParser:
  """Builds the command-line argument parser."""
  parser = argparse.ArgumentParser(
      description=(
          'Export Stage 2 Markdown patent drafts to clean USPTO Patent Center '
          'DOCX files or validate existing DOCX archives offline.'
      )
  )
  parser.add_argument(
      'input',
      type=pathlib.Path,
      help='Input Stage 2 Markdown file (or target .docx with --validate-only)',
  )
  parser.add_argument(
      '-o',
      '--output',
      type=pathlib.Path,
      default=None,
      help='Output combined Patent Center .docx file path (Mode A).',
  )
  parser.add_argument(
      '--separate-dir',
      type=pathlib.Path,
      default=None,
      help=(
          'Directory to also write separate specification.docx, claims.docx, '
          'and abstract.docx files.'
      ),
  )
  parser.add_argument(
      '--page-size',
      choices=('letter', 'a4'),
      default='letter',
      help='Page size for generated DOCX files (default: letter).',
  )
  parser.add_argument(
      '--template',
      type=pathlib.Path,
      default=_DEFAULT_TEMPLATE_PATH,
      help='Path to the base USPTO initial filing .docx template.',
  )
  parser.add_argument(
      '--validate-only',
      action='store_true',
      help='Validate an existing .docx file without Markdown conversion.',
  )
  parser.add_argument(
      '--json',
      action='store_true',
      help='Emit machine-readable JSON validation output.',
  )
  parser.add_argument(
      '--strict',
      action='store_true',
      help='Exit 1 on WARNING findings in addition to ERROR findings.',
  )
  kind = parser.add_mutually_exclusive_group()
  kind.add_argument(
      '--provisional',
      action='store_true',
      help=(
          'Provisional application: CLAIMS and ABSTRACT are optional and '
          'are omitted when the draft has none. Without this flag a missing '
          'claim set or abstract is an ERROR.'
      ),
  )
  kind.add_argument(
      '--amendment',
      action='store_true',
      help=(
          'Claims listing or office-action reply: <u>text</u> is underlined, '
          '~~text~~ is struck through, [[text]] stays literal, sections keep '
          'their source order, and the 37 CFR 1.77(b) sections are not '
          'required. Not combinable with --separate-dir.'
      ),
  )
  return parser


def _one_line(err: BaseException) -> str:
  """Returns the message of err on a single line."""
  return ' '.join(str(err).split()) or type(err).__name__


def main(argv: Sequence[str] | None = None) -> int:
  """CLI entry point."""
  args = _build_parser().parse_args(argv)
  bad_file = (OSError, ET.ParseError, zipfile.BadZipFile, KeyError)

  if args.validate_only:
    try:
      findings = validate_docx(
          args.input, require_heading=not args.amendment
      )
    except bad_file as err:
      print(f'Error reading {args.input}: {_one_line(err)}', file=sys.stderr)
      return 2
    results = [(args.input, findings)]
  else:
    if args.output is None and args.separate_dir is None:
      print(
          'Error: specify -o/--output and/or --separate-dir in export mode.',
          file=sys.stderr,
      )
      return 2
    options = ExportOptions(
        page_size=args.page_size,
        template_path=args.template,
        provisional=args.provisional,
        amendment=args.amendment,
    )
    try:
      results = export_and_validate(
          args.input, args.output, args.separate_dir, options
      )
    except bad_file as err:
      print(f'Error during DOCX export: {_one_line(err)}', file=sys.stderr)
      return 2

  print(
      _format_results(
          results, validate_only=args.validate_only, as_json=args.json
      )
  )
  total_errors = sum(
      1 for _, f_list in results for f in f_list if f.severity == 'ERROR'
  )
  total_warnings = sum(
      1 for _, f_list in results for f in f_list if f.severity == 'WARNING'
  )
  if total_errors > 0 or (args.strict and total_warnings > 0):
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
