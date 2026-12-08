#!/usr/bin/env -S python3 -P -B
"""Formal 37 CFR 1.84 drawings PDF builder and Patent Center PDF validator.

Supports two workflows using only the Python standard library and local
Graphviz, TeX Live, Ghostscript, and Poppler tools (found through PATH):

1. Mode A (Build formal 37 CFR 1.84 drawings.pdf):
   Extracts ```mermaid and ```dot diagram blocks from a Stage 2 USPTO Markdown
   draft (preferring the # DRAWINGS section when present) or reads .dot files
   directly. Mermaid flowcharts become monochrome Graphviz DOT, Mermaid
   sequence diagrams become LaTeX line art, and author DOT is forced to black
   lines on white. Each figure is placed on a Letter or A4 portrait sheet with
   37 CFR 1.84(g) margins, 1/N sheet numbering (37 CFR 1.84(t)), and a FIG. X
   label, then flattened to PDF 1.4 with embedded fonts. The single view of
   a one-figure application carries no label (37 CFR 1.84(u)(1)) unless
   --keep-single-fig-label is given. Color, fill, and class styling in the
   source is removed with a WARNING. Before a figure is declared too large,
   tighter box spacing, a turned rank direction, and wrapped labels are
   tried, each reported as a WARNING.

   The build refuses to pass wrong output. It reports an ERROR when a diagram
   line cannot be parsed, when label text would print below 0.32 cm
   (37 CFR 1.84(p)(3)), when color or gray reaches the sheet, when a label in
   the source is missing from the PDF text, and when figure labels are
   duplicated or disagree with BRIEF DESCRIPTION OF THE DRAWINGS. With an
   ERROR the PDF is saved as <output>.rejected.pdf and the output path is
   left untouched.

2. Mode B (Offline Patent Center PDF validator):
   Runs `pdfinfo`, `pdffonts`, and `pdfimages -list` (via testable pure-string
   parser functions) to verify PDF version 1.1-1.6, zero encryption, portrait
   Letter or A4 page size, 100% embedded fonts, >= 300 DPI raster images, and
   (with --drawings) black-and-white line art by Ghostscript ink coverage.

Exit codes:
  0  Success with zero ERROR findings (and zero WARNING findings if --strict).
  1  At least one ERROR (or WARNING under --strict) or a failed render tool.
  2  Input file, missing tool, or CLI argument error.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import html
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unicodedata

_VALIDATE_TOOLS = ('pdfinfo', 'pdffonts', 'pdfimages')
_BUILD_TOOLS = ('dot', 'pdflatex', 'gs', 'pdftotext') + _VALIDATE_TOOLS
_TOOL_TIMEOUT_S = 120

_LETTER_PT = (612.0, 792.0)
_A4_PT = (595.0, 842.0)
_PAGE_TOLERANCE_PT = 3.0
_MIN_IMAGE_DPI = 300.0
_MIN_PDF_VERSION = (1, 1)
_MAX_PDF_VERSION = (1, 6)

# Sheet geometry shared by the LaTeX sheet template and the scale computation.
_SHEET_BP = {'letter': (612.0, 792.0), 'a4': (595.276, 841.89)}
_MARGIN_TOP_CM = 2.6
_MARGIN_LEFT_CM = 2.6
_MARGIN_RIGHT_CM = 1.6
_MARGIN_BOTTOM_CM = 1.2
# Share of the text height a figure may fill. The rest holds the sheet
# number, the FIG. label, and the space between them (about 45 bp of 684).
_FIG_HEIGHT_FRACTION = 0.88
# Tighter Graphviz spacing, tried before a figure is declared too large.
_COMPACT_NOTE = 'spacing between boxes reduced'
_COMPACT_GRAPH_ATTRS = 'nodesep=0.2, ranksep=0.25'
_COMPACT_NODE_ATTRS = 'margin="0.08,0.04", height=0.4'
_STYLE_STRIPPED_NOTE = (
    'color, fill, or class styling in the source was removed; the figure '
    'prints black lines on white (37 CFR 1.84(a)(1), (m))'
)
_MERMAID_STYLE_STMT_RE = re.compile(r'^(?:classDef|class|style|linkStyle)\b')
_DOT_STYLE_ATTR_RE = re.compile(
    r'(?i)\b(?:(?:bg|fill|pen|font)?color|colorscheme)\s*=\s*'
    r'"?(?!black\b|white\b|transparent\b|none\b|"?\s*[,;\]])'
    r'|\bstyle\s*=\s*"?[^"\],;]*\b(?:filled|radial|striped|wedged)\b'
)

# 37 CFR 1.84(p)(3): numbers, letters, and reference characters must measure
# at least 0.32 cm (1/8 inch) in height.
_MIN_CHAR_HEIGHT_CM = 0.32
# Capital-height assumption: labels print in a Helvetica clone (Arial from
# Graphviz, Nimbus Sans from pdflatex). Capital letters and digits of these
# faces are at least 0.716 em high (Arial 1467/2048; Helvetica 0.718). At the
# 13 pt base size a capital is 13 * 0.716 = 9.31 pt = 0.328 cm, so a figure
# that fits the sheet without scaling passes, and 12 pt (0.303 cm) would not.
_CAP_HEIGHT_EM = 0.716
_BASE_FONT_PT = 13
_WRAP_COLUMNS = 22
_NARROW_WRAP_COLUMNS = 10

_NON_MONO_COLORS = frozenset({'rgb', 'gray', 'cmyk', 'icc', 'index'})
_VALID_DIRECTIONS = frozenset({'TB', 'TD', 'BT', 'LR', 'RL'})

_FENCE_OPEN_RE = re.compile(
    r'^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_-]*)(?:[ \t]+[^\n]*)?$'
)
_MD_HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
_DRAWINGS_HEADING_RE = re.compile(r'(?i)^drawings\b')
_BRIEF_DESC_RE = re.compile(
    r'(?i)^\W*brief\s+description\s+of\s+(?:the\s+)?'
    r'(?:several\s+views\s+of\s+the\s+)?(?:drawings?|figures?)'
)
_DETAIL_DESC_RE = re.compile(r'(?i)^\W*detailed\s+description\b')
_HTML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
_FENCE_BLOCK_RE = re.compile(
    r'^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?\n[ \t]*\1[ \t]*$',
    re.MULTILINE | re.DOTALL,
)
_SHEET_NUM_RE = re.compile(r'\b\d+\s*/\s*\d+\b')
_REFNUM_TOKEN_RE = re.compile(
    r'(?<![#=0-9A-Za-z])\b([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b'
)
_REFNUM_PAIR_RE = re.compile(
    r'\b([A-Za-z][A-Za-z0-9\-]+)(?:\s*\([^)\n]{1,20}\))?\s+'
    r'([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b'
)
_REFNUM_CONT_RE = re.compile(
    r'^(?:\s*(?:,|and|&|-|\u2013|to|through)\s*(?:and\s+)?)'
    r'([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b',
    re.IGNORECASE,
)
_PAREN_REFNUM_RE = re.compile(r'(?<![0-9A-Za-z])\(([1-9]\d{2}[A-Za-z]?)\)')
_MAX_FIG_RANGE = 200
_PRECEDING_WORD_RE = re.compile(r'([A-Za-z][A-Za-z0-9\-]*)[ \t]+$')
_FOLLOWING_WORD_RE = re.compile(r'^[ \t]+([A-Za-z]+)\b')
_NON_REFNUM_PREFIX_WORDS = frozenset({
    'and', 'or', 'of', 'in', 'to', 'at', 'on', 'from', 'with', 'by', 'for',
    'as', 'than', 'between', 'through', 'under', 'over', 'into', 'about',
    'around', 'approximately', 'roughly', 'nearly', 'least', 'most', 'above',
    'below', 'exceeds', 'equals', 'fig', 'figs', 'figure', 'figures',
    'section', 'sections', 'rule', 'rules', 'cfr', 'usc', 'mpep', 'epc',
    'pct', 'claim', 'claims', 'page', 'pages', 'line', 'lines', 'table',
    'tables', 'paragraph', 'paragraphs', 'example', 'examples', 'version',
    'ver', 'rev', 'return', 'exit',
    'rfc', 'iso', 'iec', 'ieee', 'ansi', 'ietf', 'nist', 'fips', 'tcg',
    'aes', 'sha', 'rsa', 'des', 'ecdsa', 'hmac', 'hkdf', 'http', 'https',
    'grpc', 'smtp', 'usb', 'is', 'are', 'was', 'were', 'be', 'has', 'have',
    'had', 'takes', 'uses', 'runs', 'holds', 'stores', 'reaches', 'after',
    'before', 'within', 'during', 'every', 'each', 'per', 'plus', 'minus',
    'times', 'size', 'length', 'width', 'height', 'depth', 'count', 'rate',
    'limit', 'max', 'min', 'maximum', 'minimum', 'threshold', 'latency',
    'delay', 'period', 'interval', 'timeout', 'offset', 'stride', 'capacity',
    'bandwidth', 'frequency', 'voltage', 'current', 'power', 'energy',
    'temperature', 'weight', 'score', 'factor', 'ratio', 'scale', 'index',
    'level', 'priority', 'number', 'total', 'sum', 'average', 'mean',
    'median', 'range', 'span', 'window', 'batch', 'chunk', 'modulus',
    'exponent', 'degree', 'order', 'dimension', 'rank', 'round', 'rounds',
})
_QUANTITY_UNIT_WORDS = frozenset({
    'bit', 'bits', 'byte', 'bytes', 'kb', 'kib', 'mb', 'mib', 'gb', 'gib',
    'tb', 'tib', 'hz', 'khz', 'mhz', 'ghz', 'ms', 'us', 'ns', 'ps', 'sec',
    'secs', 'second', 'seconds', 'min', 'mins', 'minute', 'minutes', 'hour',
    'hours', 'day', 'days', 'cycle', 'cycles', 'mv', 'kv', 'volt', 'volts',
    'ma', 'ua', 'amp', 'amps', 'mw', 'uw', 'watt', 'watts', 'ohm', 'ohms',
    'db', 'dbm', 'cm', 'mm', 'um', 'nm', 'km', 'inch', 'inches', 'ft', 'pt',
    'pts', 'px', 'dpi', 'ppi', 'percent', 'ppm', 'ppb', 'deg', 'degrees',
    'times', 'entries', 'lanes', 'channels', 'packets', 'samples',
    'iterations', 'retries', 'attempts', 'years', 'months', 'weeks',
})
_STANDARD_PREFIX_WORDS = frozenset({
    'aes', 'sha', 'rsa', 'des', 'ecdsa', 'hmac', 'hkdf', 'http', 'https',
    'fips', 'nist', 'iso', 'iec', 'ieee', 'ansi', 'ietf', 'rfc', 'tcg',
    'usb', 'cfr', 'usc', 'mpep',
})
_FIG_LABEL_RE = re.compile(r'(?i)\bFIG(?:URE)?\.?\s*(\d+[A-Za-z]?)\b')
_FIG_REF_RE = re.compile(
    r'(?i)\bFIG(?:URE)?(S?)\.?\s*(\d+[A-Za-z]?\b'
    r'(?:\s*(?:,|and|&|-|\u2013|to|through)\s*(?:and\s+)?\d+[A-Za-z]?\b)*)'
)
_FIG_REF_TOKEN_RE = re.compile(r'(?i)\d+[A-Za-z]?|-|\u2013|\bto\b|\bthrough\b')
_COMMENT_LINE_RE = re.compile(r'^\s*(?:%%|//|#|/\*+|\*+)\s*(.*?)\s*(?:\*/)?$')
_MERMAID_INIT_RE = re.compile(r'%%\{.*?\}%%', re.DOTALL)
_MERMAID_FLOW_HEADER_RE = re.compile(
    r'^(?:flowchart|graph)(?:\s+([A-Za-z]{2}))?\b(.*)$'
)
_MERMAID_SEQ_HEADER_RE = re.compile(r'^sequenceDiagram\b')
_MERMAID_SUBGRAPH_BRACKET_RE = re.compile(
    r'^subgraph\s+([A-Za-z0-9_.-]+)\s*\[(.+)\]\s*$'
)
_MERMAID_SUBGRAPH_PLAIN_RE = re.compile(r'^subgraph(?:\s+(.+?))?\s*$')
_MERMAID_SKIP_STMT_RE = re.compile(
    r'^(?:classDef|class|style|linkStyle|click|direction)\b'
)
_MERMAID_ENTITY_RE = re.compile(r'#(\w+);')
_BR_RE = re.compile(r'(?i)<br\s*/?>')

# Mermaid flowchart node shapes: (opener, closer, DOT shape, DOT style,
# peripheries). Longer delimiters come first so `[(x)]` is not read as `[x]`.
_FLOW_SHAPES = (
    ('(((', ')))', 'doublecircle', '', 1),
    ('((', '))', 'circle', '', 1),
    ('([', '])', 'box', 'rounded', 1),
    ('[[', ']]', 'box', '', 2),
    ('[(', ')]', 'cylinder', '', 1),
    ('[/', '/]', 'parallelogram', '', 1),
    ('[\\', '\\]', 'parallelogram', '', 1),
    ('[/', '\\]', 'trapezium', '', 1),
    ('[\\', '/]', 'invtrapezium', '', 1),
    ('{{', '}}', 'hexagon', '', 1),
    ('[', ']', 'box', '', 1),
    ('(', ')', 'box', 'rounded', 1),
    ('{', '}', 'diamond', '', 1),
)
_FLOW_ID_RE = re.compile(r'\w+(?:-\w+)*')
_FLOW_CLASS_RE = re.compile(r'\s*:::\s*[\w-]+')
_EDGE_BARE_RE = re.compile(
    r'(<)?(-{2,}|={2,}|-\.+-|~{3,})(>|[xo](?=\s|\|))?'
)
_EDGE_TEXT_RES = (
    (re.compile(r'(<)?--(?![-.>])\s*(.+?)\s*(-{2,})(>|[xo](?=\s))?'), 'solid'),
    (re.compile(r'(<)?==(?![=>])\s*(.+?)\s*(={2,})(>|[xo](?=\s))?'), 'bold'),
    (
        re.compile(r'(<)?-\.(?![.-])\s*(.+?)\s*(\.+-)(>|[xo](?=\s))?'),
        'dashed',
    ),
)
_EDGE_PIPE_RE = re.compile(r'\s*\|([^|]*)\|')

_SEQ_PARTICIPANT_RE = re.compile(
    r'^(?:participant|actor)\s+(.+?)(?:\s+as\s+(.+?))?\s*$'
)
_SEQ_MSG_RE = re.compile(
    r'^(.+?)\s*(<<-->>|<<->>|-->>|->>|--x|-x|--\)|-\)|-->|->)\s*[+-]?\s*'
    r'([^:]+?)\s*:\s*(.*)$'
)
_SEQ_NOTE_RE = re.compile(
    r'(?i)^note\s+(left\s+of|right\s+of|over)\s+([^:]+?)\s*:\s*(.*)$'
)
_SEQ_OPEN_RE = re.compile(r'^(alt|opt|loop|par|critical|break)\b\s*(.*)$')
_SEQ_ELSE_RE = re.compile(r'^(else|and|option)\b\s*(.*)$')
_SEQ_UNDRAWN_RE = re.compile(r'^(autonumber|activate|deactivate)\b')

# Independent label scan used by the PDF text check (see
# expected_label_lines). These patterns must not be shared with the diagram
# translators above: the check exists to catch a translator that drops text.
_SCAN_SEQ_ARROW_RE = re.compile(
    r'<<-->>|<<->>|-->>|->>|--x|-x|--\)|-\)|-->|->'
)
_SCAN_SEQ_PART_RE = re.compile(
    r'^(?:participant|actor)\s+(.+?)(?:\s+as\s+(.+))?$'
)
_SCAN_SEQ_BLOCK_RE = re.compile(
    r'^(?:alt|else|opt|loop|par|and|critical|option|break)\s+(.+)$'
)
_SCAN_FLOW_HEADER_RE = re.compile(r'^(?:flowchart|graph)\b\s*[A-Za-z]{0,2}\b')
_SCAN_SKIP_RE = re.compile(
    r'^(?:classDef|class|style|linkStyle|click|direction)\b'
)
_SCAN_BRACKET_RE = re.compile(
    r'(\w+(?:-\w+)*)?\s*([\[({]+)([^\[\](){}]*)([\])}]+)'
)
_SCAN_EDGE_TEXT_RE = re.compile(
    r'(?<![-=.<])(?:--|==|-\.)(?![-=.>])\s*(?![xo]\s)([^|]+?)\s*'
    r'(?:-{2,}|={2,}|\.+-)'
)
_SCAN_OPERATOR_RE = re.compile(
    r'<?(?:-{2,}|={2,}|-\.+-|~{3,})(?:>|[xo](?=\s|$))?'
)
_SCAN_DOT_RE = re.compile(
    r'(?is)\b(?:x|head|tail)?label\s*=\s*'
    r'(?:"((?:[^"\\]|\\.)*)"|([^\s,;\]\["<>{}]+))'
    r'|"(?:[^"\\]|\\.)*"|/\*.*?\*/|//[^\n]*'
)
_SCAN_DOT_SPLIT_RE = re.compile(r'\\[nlrNGETHL]|[{}|]|<[^>]*>')

_DOT_GRAPH_OPEN_RE = re.compile(
    r'(?i)\b((?:strict\s+)?(?:di)?graph(?:\s+(?:"[^"]*"|[A-Za-z0-9_]+))?\s*\{)'
)
# One DOT token: `key = value` (key optionally quoted), a quoted string, or
# a comment. Scanning token by token keeps text inside labels untouched.
_DOT_TOKEN_RE = re.compile(
    r'("?)\b([A-Za-z_]+)\1(\s*=\s*)("(?:[^"\\]|\\.)*"|[^\s,;\[\]<>"{}=/]+)'
    r'|"(?:[^"\\]|\\.)*"|/\*.*?\*/|//[^\n]*',
    re.DOTALL,
)
_DOT_RANKDIR_RE = re.compile(r'(?i)\b(rankdir\s*=\s*)"?(TB|TD|BT|LR|RL)"?')
_BANNED_DOT_STYLES = frozenset({'radial', 'striped', 'wedged'})
_CLEAR_DOT_COLORS = frozenset({'transparent', 'none'})

_PDFINFO_KV_RE = re.compile(r'^([A-Za-z0-9 _-]+?):\s*(.*?)\s*$')
_PDFINFO_VER_RE = re.compile(r'^(\d+)\.(\d+)$')
_PDFINFO_SIZE_RE = re.compile(
    r'(?i)^Page(?:\s+\d+)?\s+size:\s*([0-9]+(?:\.[0-9]+)?)\s*x\s*'
    r'([0-9]+(?:\.[0-9]+)?)\s*pts\b'
)
_PDFFONTS_ROW_RE = re.compile(
    r'^(.*?)\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+'
    r'(?:\d+\s+\d+|\[\S+\]|\S+)\s*$'
)
_INKCOV_ROW_RE = re.compile(
    r'^\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+CMYK\b'
)

# Helvetica advance widths (1/1000 em) for ASCII 32-126, used to size the
# boxes and column gaps of sequence diagrams before LaTeX sets the text.
_HELVETICA_WIDTHS = (
    '278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 '
    '556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 '
    '1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 '
    '667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 '
    '333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 '
    '556 556 333 500 278 556 500 722 500 500 500 334 260 334 584'
)
_AFM_WIDTH = dict(
    zip(map(chr, range(32, 127)), map(int, _HELVETICA_WIDTHS.split()))
)
_SEQ_LINE_BP = 1.2 * _BASE_FONT_PT

# Typographic variants folded before PDF text is compared with the source.
_FOLD_TABLE = str.maketrans({
    '\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"',
    '\u2013': '-', '\u2014': '-', '\u2212': '-', '\u00ad': '',
})


class MissingToolError(RuntimeError):
  """Raised when a required external program is not found on PATH."""


class DiagramError(ValueError):
  """Raised when a diagram source cannot be drawn without losing content."""

  def __init__(self, problems: Sequence[str]) -> None:
    super().__init__('; '.join(problems))
    self.problems = tuple(problems)


@dataclasses.dataclass(frozen=True)
class FigureBlock:
  """Single extracted diagram specification for one formal drawing sheet."""

  label: str
  kind: str
  source: str


@dataclasses.dataclass(frozen=True)
class PdfFinding:
  """Single validation finding emitted by the Patent Center PDF checker."""

  severity: str
  code: str
  message: str


@dataclasses.dataclass(frozen=True)
class PdfValidationReport:
  """Aggregated validation results for a PDF file."""

  path: str
  pages: int
  pdf_version: str
  encrypted: str
  findings: tuple[PdfFinding, ...]
  output_written: bool = True
  rejected_path: str = ''


@dataclasses.dataclass(frozen=True)
class _NodeSpec:
  """Normalized Mermaid flowchart node specification."""

  node_id: str
  label: str
  shape: str
  style: str = ''
  peripheries: int = 1


@dataclasses.dataclass(frozen=True)
class _EdgeSpec:
  """Normalized Mermaid flowchart edge specification."""

  src: str
  dst: str
  direction: str
  style: str
  label: str
  head: str = ''


@dataclasses.dataclass
class _FlowGraph:
  """Parsed Mermaid flowchart: nodes, subgraph clusters, and edges."""

  rankdir: str = 'TB'
  nodes: dict[str, _NodeSpec] = dataclasses.field(default_factory=dict)
  home: dict[str, int] = dataclasses.field(default_factory=dict)
  # Cluster id -> (parent cluster id or 0, DOT cluster name, label).
  clusters: dict[int, tuple[int, str, str]] = dataclasses.field(
      default_factory=dict
  )
  cluster_ids: dict[str, int] = dataclasses.field(default_factory=dict)
  edges: list[_EdgeSpec] = dataclasses.field(default_factory=list)
  warnings: list[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True)
class _SeqEvent:
  """One row of a sequence diagram: msg, note, open, else, or end."""

  kind: str
  text: str = ''
  cols: tuple[int, int] = (0, 0)
  dashed: bool = False
  # msg: fill, both, none, cross, open; note: over, left, right;
  # open and else: the Mermaid keyword.
  head: str = ''


@dataclasses.dataclass(frozen=True)
class _Drawing:
  """Renderable figure: layout variants as (change note, source) pairs."""

  engine: str
  variants: tuple[tuple[str, str], ...]
  warnings: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class _Rendered:
  """One rendered figure PDF and the scale it gets on the sheet."""

  pdf_name: str
  scale: float
  font_pt: float
  char_cm: float
  note: str


def _require_tools(names: Sequence[str]) -> None:
  """Raises MissingToolError naming every program in `names` not on PATH."""
  missing = [name for name in names if shutil.which(name) is None]
  if missing:
    raise MissingToolError(
        'required program(s) not found on PATH: ' + ', '.join(missing)
    )


def _run_tool(
    name: str,
    args: Sequence[str],
    *,
    cwd: str | None = None,
) -> subprocess.CompletedProcess[str]:
  """Runs external program `name`, resolved through PATH, capturing output."""
  path = shutil.which(name)
  if path is None:
    raise MissingToolError(f'required program(s) not found on PATH: {name}')
  return subprocess.run(
      [path, *args],
      check=True,
      capture_output=True,
      encoding='utf-8',
      errors='replace',
      cwd=cwd,
      timeout=_TOOL_TIMEOUT_S,
  )


def _unquote(text: str) -> str:
  """Strips a matching outer pair of single or double quotes if present."""
  cleaned = text.strip()
  if len(cleaned) >= 2 and cleaned[0] == cleaned[-1]:
    if cleaned[0] in {'"', "'"}:
      return cleaned[1:-1].strip()
  return cleaned


def _dot_quote(text: str) -> str:
  """Formats text as a safely escaped Graphviz DOT double-quoted string."""
  normalized = re.sub(r'(?i)<br\s*/?>', r'\\n', text)
  out: list[str] = []
  idx = 0
  while idx < len(normalized):
    ch = normalized[idx]
    if ch == '\\' and idx + 1 < len(normalized) and normalized[idx + 1] == 'n':
      out.append('\\n')
      idx += 2
      continue
    if ch == '\\':
      out.append('\\\\')
    elif ch == '"':
      out.append('\\"')
    elif ch == '\n':
      out.append('\\n')
    else:
      out.append(ch)
    idx += 1
  return '"' + ''.join(out) + '"'


def _latex_escape(text: str) -> str:
  """Escapes special LaTeX characters in plain label text."""
  replacements = {
      '\\': r'\textbackslash{}',
      '&': r'\&',
      '%': r'\%',
      '$': r'\$',
      '#': r'\#',
      '_': r'\_',
      '{': r'\{',
      '}': r'\}',
      '~': r'\textasciitilde{}',
      '^': r'\textasciicircum{}',
  }
  return ''.join(replacements.get(ch, ch) for ch in text)


def _mermaid_label(raw: str) -> str:
  """Normalizes label text: outer quotes, <br>, and entity codes."""
  text = _BR_RE.sub('\n', _unquote(raw)).replace('\\n', '\n')

  def entity(match: re.Match[str]) -> str:
    name = match.group(1)
    code = f'&#{name};' if name.isdigit() else f'&{name};'
    decoded = html.unescape(code)
    return match.group(0) if decoded == code else decoded

  text = html.unescape(_MERMAID_ENTITY_RE.sub(entity, text))
  return '\n'.join(line.strip() for line in text.split('\n'))


def _wrap_label(label: str, columns: int) -> str:
  """Wraps each label line at `columns` characters; 0 leaves it as is."""
  if columns <= 0:
    return label
  wrapped: list[str] = []
  for line in label.split('\n'):
    parts = textwrap.wrap(
        line, columns, break_long_words=False, break_on_hyphens=False
    )
    wrapped.extend(parts or [''])
  return '\n'.join(wrapped)


def _squeeze(text: str) -> str:
  """Normalizes text for comparison: NFKC, plain quotes, no whitespace."""
  folded = unicodedata.normalize('NFKC', text).translate(_FOLD_TABLE)
  return ''.join(folded.split())


def _text_width(line: str) -> float:
  """Estimates the printed width of `line` in bp at the base font size."""
  units = sum(_AFM_WIDTH.get(ch, 667) for ch in line)
  return units * _BASE_FONT_PT / 1000.0 * 1.04


def _block_size(text: str) -> tuple[float, float]:
  """Estimates the (width, height) in bp of a multi-line label."""
  lines = text.split('\n')
  return max(_text_width(ln) for ln in lines), len(lines) * _SEQ_LINE_BP


def _extract_leading_fig_label(source: str) -> str | None:
  """Extracts a FIG. label from leading comment lines inside a diagram block."""
  for line in source.splitlines():
    stripped = line.strip()
    if not stripped:
      continue
    comment_match = _COMMENT_LINE_RE.match(stripped)
    if not comment_match:
      break
    fig_match = _FIG_LABEL_RE.search(comment_match.group(1))
    if fig_match:
      return f'FIG. {fig_match.group(1).upper()}'
  return None


def _slice_drawings_region(markdown_text: str) -> Sequence[str]:
  """Returns lines in `# DRAWINGS` if it contains diagrams, else all lines."""
  all_lines = markdown_text.splitlines()
  in_fence = False
  fence_marker = ''
  drawings_start: int | None = None
  drawings_level = 0
  drawings_end = len(all_lines)

  for idx, line in enumerate(all_lines):
    fence_match = _FENCE_OPEN_RE.match(line)
    if fence_match:
      marker = fence_match.group(1)
      if not in_fence:
        in_fence = True
        fence_marker = marker[0] * len(marker)
      elif line.strip().startswith(fence_marker) and not fence_match.group(2):
        in_fence = False
      continue
    if in_fence:
      continue
    heading_match = _MD_HEADING_RE.match(line)
    if not heading_match:
      continue
    level = len(heading_match.group(1))
    title = heading_match.group(2).strip()
    if drawings_start is None and _DRAWINGS_HEADING_RE.match(title):
      drawings_start = idx + 1
      drawings_level = level
    elif drawings_start is not None and level <= drawings_level:
      drawings_end = idx
      break

  if drawings_start is None:
    return all_lines
  sliced = all_lines[drawings_start:drawings_end]
  has_diagram = any(
      _FENCE_OPEN_RE.match(ln)
      and _FENCE_OPEN_RE.match(ln).group(2).lower()  # type: ignore[union-attr]
      in {'mermaid', 'dot', 'graphviz'}
      for ln in sliced
  )
  return sliced if has_diagram else all_lines


def extract_figures_from_markdown(markdown_text: str) -> list[FigureBlock]:
  """Extracts ordered Mermaid and DOT figure blocks from Markdown text.

  Prefers blocks under `# DRAWINGS` when present and non-empty; otherwise scans
  the entire Markdown document. Figure labels (`FIG. 1`, `FIG. 1A`, ...) are
  inferred from leading block comments or preceding headings/captions, falling
  back to sequential `FIG. {n}`.

  Args:
    markdown_text: Stage 2 Markdown content.

  Returns:
    Ordered list of extracted FigureBlock instances.
  """
  lines = _slice_drawings_region(markdown_text)
  figures: list[FigureBlock] = []
  pending_context: list[str] = []
  in_fence = False
  fence_char = ''
  fence_len = 0
  fence_lang = ''
  fence_lines: list[str] = []

  for line in lines:
    if not in_fence:
      open_match = _FENCE_OPEN_RE.match(line)
      if open_match:
        marker = open_match.group(1)
        in_fence = True
        fence_char = marker[0]
        fence_len = len(marker)
        fence_lang = open_match.group(2).lower()
        fence_lines = []
      else:
        pending_context.append(line)
      continue

    stripped = line.strip()
    if (
        stripped.startswith(fence_char * fence_len)
        and stripped.strip(fence_char) == ''
    ):
      if fence_lang in {'mermaid', 'dot', 'graphviz'}:
        body = '\n'.join(fence_lines).strip()
        if body:
          label = _extract_leading_fig_label(body)
          if label is None:
            for ctx_line in reversed(pending_context):
              ctx_stripped = ctx_line.strip()
              if (
                  ctx_stripped.startswith('#')
                  or ctx_stripped.startswith('**')
                  or ctx_stripped.startswith('<!--')
              ):
                fig_match = _FIG_LABEL_RE.search(ctx_stripped)
                if fig_match:
                  label = f'FIG. {fig_match.group(1).upper()}'
                  break
          if label is None:
            label = f'FIG. {len(figures) + 1}'
          kind = 'mermaid' if fence_lang == 'mermaid' else 'dot'
          figures.append(FigureBlock(label=label, kind=kind, source=body))
          pending_context = []
      in_fence = False
      fence_lang = ''
      fence_lines = []
    else:
      fence_lines.append(line)

  return figures


def _expand_fig_refs(plural: str, body: str) -> list[str]:
  """Expands the text after FIG./FIGS. (`1A, 2 and 4-6`) into labels."""
  tokens = [tok.upper() for tok in _FIG_REF_TOKEN_RE.findall(body)]
  if not plural:
    tokens = tokens[:1]
  names: list[str] = []
  for idx, tok in enumerate(tokens):
    if tok[0].isdigit():
      names.append(tok)
      continue
    if not names or idx + 1 >= len(tokens):
      continue
    first, last = names[-1], tokens[idx + 1]
    if first.isdigit() and last.isdigit():
      lo, hi = int(first), int(last)
      if 0 < hi - lo <= _MAX_FIG_RANGE:
        names.extend(str(num) for num in range(lo + 1, hi))
    elif first[:-1] == last[:-1] and first[:-1].isdigit():
      names.extend(
          first[:-1] + chr(code)
          for code in range(ord(first[-1]) + 1, ord(last[-1]))
      )
  return [f'FIG. {name}' for name in names]


def described_figure_labels(markdown_text: str) -> list[str] | None:
  """Lists the FIG. labels named in BRIEF DESCRIPTION OF THE DRAWINGS.

  Args:
    markdown_text: Stage 2 Markdown content.

  Returns:
    Labels in order of first mention, or None when the text has no such
    section (for example a drawings-only file).
  """
  section: list[str] = []
  level = 0
  in_fence = False
  fence_char = ''
  fence_len = 0
  for line in _HTML_COMMENT_RE.sub('', markdown_text).splitlines():
    if not in_fence:
      open_match = _FENCE_OPEN_RE.match(line)
      if open_match:
        marker = open_match.group(1)
        if marker[0] != '`' or '`' not in line[open_match.end(1):]:
          in_fence = True
          fence_char = marker[0]
          fence_len = len(marker)
          continue
    else:
      stripped = line.strip()
      if (
          stripped.startswith(fence_char * fence_len)
          and stripped.strip(fence_char) == ''
      ):
        in_fence = False
      continue
    heading = _MD_HEADING_RE.match(line)
    if heading and level and len(heading.group(1)) <= level:
      break
    if heading and not level and _BRIEF_DESC_RE.match(heading.group(2)):
      level = len(heading.group(1))
    elif level:
      section.append(line)
  if not level:
    return None
  labels: list[str] = []
  for match in _FIG_REF_RE.finditer('\n'.join(section)):
    for label in _expand_fig_refs(match.group(1), match.group(2)):
      if label not in labels:
        labels.append(label)
  return labels


def _label_sort_key(label: str) -> tuple[int, str]:
  """Returns (number, letter) of a `FIG. 3A` style label for ordering."""
  match = re.search(r'(\d+)([A-Za-z]?)', label)
  if not match:
    return (0, label)
  return (int(match.group(1)), match.group(2).upper())


def check_figure_labels(
    drawn: Sequence[str],
    described: Sequence[str] | None,
) -> list[PdfFinding]:
  """Cross-checks figure labels against each other and the description.

  Args:
    drawn: Labels of the diagram blocks, in sheet order.
    described: Labels named in BRIEF DESCRIPTION OF THE DRAWINGS, or None
      when the input has no such section.

  Returns:
    ERROR findings for duplicate labels and for a figure that is drawn but
    not described or described but not drawn; WARNING findings when labels
    are not ascending or skip a number.
  """
  findings: list[PdfFinding] = []
  for label in sorted(set(drawn), key=_label_sort_key):
    if list(drawn).count(label) > 1:
      findings.append(PdfFinding(
          'ERROR', 'FIG-LABEL-DUPLICATE',
          f'{label} labels {list(drawn).count(label)} diagram blocks; give '
          'every block its own FIG. heading.',
      ))
  keys = [_label_sort_key(label) for label in drawn]
  if keys != sorted(keys):
    findings.append(PdfFinding(
        'WARNING', 'FIG-LABEL-ORDER',
        'Figure labels are not in ascending order: ' + ', '.join(drawn) + '.',
    ))
  numbers = sorted({key[0] for key in keys})
  if numbers != list(range(1, len(numbers) + 1)):
    findings.append(PdfFinding(
        'WARNING', 'FIG-LABEL-GAP',
        'Figure numbers are not consecutive from 1 (37 CFR 1.84(u)(1)): '
        + ', '.join(drawn) + '.',
    ))
  if described is None:
    return findings
  for label in dict.fromkeys(drawn):
    if label not in described:
      findings.append(PdfFinding(
          'ERROR', 'FIG-NOT-DESCRIBED',
          f'{label} is drawn but BRIEF DESCRIPTION OF THE DRAWINGS does not '
          'describe it.',
      ))
  for label in described:
    if label not in drawn:
      findings.append(PdfFinding(
          'ERROR', 'FIG-NOT-DRAWN',
          f'{label} is described in BRIEF DESCRIPTION OF THE DRAWINGS but no '
          'diagram block draws it.',
      ))
  return findings


def _is_quantity_followed(text: str, end: int) -> bool:
  """Reports whether a measurement/count unit word follows text[:end]."""
  after = _FOLLOWING_WORD_RE.match(text[end:])
  return bool(after and after.group(1).lower() in _QUANTITY_UNIT_WORDS)


def _numeral_sort_key(numeral: str) -> tuple[int, str]:
  """Sorts reference numerals numerically, then by trailing letter."""
  match = re.match(r'^(\d+)([A-Za-z]*)$', numeral)
  if not match:
    return (0, numeral)
  return (int(match.group(1)), match.group(2).lower())


def described_reference_numerals(
    markdown_text: str,
) -> tuple[set[str], set[str]] | None:
  """Extracts reference numerals from DETAILED DESCRIPTION of a Markdown spec.

  Args:
    markdown_text: Stage 2 Markdown content.

  Returns:
    `(spec_refnums, all_described_tokens)` when a DETAILED DESCRIPTION heading
    exists, or None when the input has no DETAILED DESCRIPTION section (for
    example a drawings-only file).
  """
  section: list[str] = []
  level = 0
  in_fence = False
  fence_marker = ''
  for line in markdown_text.splitlines():
    fence_match = _FENCE_OPEN_RE.match(line)
    if fence_match:
      marker = fence_match.group(1)
      if not in_fence:
        in_fence = True
        fence_marker = marker[0] * len(marker)
      elif line.strip().startswith(fence_marker) and not fence_match.group(2):
        in_fence = False
      continue
    if in_fence:
      continue
    heading = _MD_HEADING_RE.match(line)
    if heading and level and len(heading.group(1)) <= level:
      break
    if heading and not level and _DETAIL_DESC_RE.match(heading.group(2)):
      level = len(heading.group(1))
    elif level:
      section.append(line)
  if not level:
    return None
  prose = _HTML_COMMENT_RE.sub(' ', '\n'.join(section))
  prose = _FENCE_BLOCK_RE.sub(' ', prose)
  spec_refnums: set[str] = {
      m.group(1) for m in _PAREN_REFNUM_RE.finditer(prose)
  }
  for match in _REFNUM_PAIR_RE.finditer(prose):
    noun = match.group(1).lower()
    if (
        noun in _NON_REFNUM_PREFIX_WORDS
        or (noun.endswith('s') and noun[:-1] in _NON_REFNUM_PREFIX_WORDS)
        or _is_quantity_followed(prose, match.end())
    ):
      continue
    spec_refnums.add(match.group(2))
    pos = match.end()
    while True:
      cont = _REFNUM_CONT_RE.match(prose[pos:])
      if not cont or _is_quantity_followed(prose, pos + cont.end()):
        break
      spec_refnums.add(cont.group(1))
      pos += cont.end()
  all_tokens = {m.group(1) for m in _REFNUM_TOKEN_RE.finditer(prose)}
  return spec_refnums, all_tokens


def rendered_sheet_numerals(page_texts: Sequence[str]) -> dict[str, list[int]]:
  """Extracts rendered reference numerals from `pdftotext` page outputs.

  Strips sheet numbers (`1/3`) and view labels (`FIG. 1A`) and ignores
  quantities, decimals, percentages, hyphenated widths, and standard codes.

  Args:
    page_texts: Extracted text of each PDF sheet in order.

  Returns:
    Mapping from reference numeral to sorted list of 1-based sheet numbers.
  """
  found: dict[str, list[int]] = {}
  for sheet_num, raw_page in enumerate(page_texts, start=1):
    cleaned = _SHEET_NUM_RE.sub(' ', raw_page)
    cleaned = _FIG_REF_RE.sub(' ', cleaned)
    cleaned = _FIG_LABEL_RE.sub(' ', cleaned)
    for match in _REFNUM_TOKEN_RE.finditer(cleaned):
      if _is_quantity_followed(cleaned, match.end()):
        continue
      before = _PRECEDING_WORD_RE.search(cleaned[:match.start()])
      if before and before.group(1).lower() in _STANDARD_PREFIX_WORDS:
        continue
      sheets = found.setdefault(match.group(1), [])
      if sheet_num not in sheets:
        sheets.append(sheet_num)
  return found


def check_spec_numerals(
    page_texts: Sequence[str],
    spec_refnums: set[str],
    all_described: set[str],
) -> list[PdfFinding]:
  """Cross-checks DETAILED DESCRIPTION numerals against rendered PDF sheets.

  Enforces 37 CFR 1.84(p)(5): reference characters not mentioned in the
  description shall not appear in the drawings, and reference characters
  mentioned in the description must appear in the drawings.

  Args:
    page_texts: Extracted text of each rendered PDF sheet.
    spec_refnums: Reference numerals introduced in DETAILED DESCRIPTION.
    all_described: All 3-digit numeral tokens appearing in DETAILED DESCRIPTION.

  Returns:
    WARNING findings (`FIG-NUMERAL-UNDESCRIBED` and `FIG-NUMERAL-UNSHOWN`).
  """
  rendered = rendered_sheet_numerals(page_texts)
  findings: list[PdfFinding] = []
  undescribed = sorted(
      set(rendered) - all_described, key=_numeral_sort_key
  )
  if undescribed:
    details = ', '.join(
        f'{num} (sheet {"/".join(str(s) for s in rendered[num])})'
        for num in undescribed[:8]
    )
    findings.append(PdfFinding(
        'WARNING', 'FIG-NUMERAL-UNDESCRIBED',
        f'Rendered figure numeral(s) not mentioned in DETAILED DESCRIPTION '
        f'(37 CFR 1.84(p)(5)): {details}.',
    ))
  unshown = sorted(spec_refnums - set(rendered), key=_numeral_sort_key)
  if unshown:
    sample = ', '.join(unshown[:8])
    findings.append(PdfFinding(
        'WARNING', 'FIG-NUMERAL-UNSHOWN',
        f'DETAILED DESCRIPTION reference numeral(s) not printed on any '
        f'rendered drawing sheet (37 CFR 1.84(p)(5)): {sample}.',
    ))
  return findings


def _split_statements(text: str) -> list[str]:
  """Splits Mermaid body into statements on newlines and top-level `;`."""
  statements: list[str] = []
  for raw_line in text.splitlines():
    stripped = raw_line.strip()
    if not stripped or stripped.startswith('%%'):
      continue
    buf: list[str] = []
    depth = 0
    in_quotes = False
    for ch in stripped:
      if ch == '"':
        in_quotes = not in_quotes
        buf.append(ch)
      elif not in_quotes and ch in '[({':
        depth += 1
        buf.append(ch)
      elif not in_quotes and ch in '])}':
        depth = max(0, depth - 1)
        buf.append(ch)
      elif not in_quotes and depth == 0 and ch == ';':
        part = ''.join(buf).strip()
        if part:
          statements.append(part)
        buf = []
      else:
        buf.append(ch)
    tail = ''.join(buf).strip()
    if tail:
      statements.append(tail)
  return statements


def _skip_spaces(stmt: str, pos: int) -> int:
  """Returns the index of the first non-blank character at or after pos."""
  while pos < len(stmt) and stmt[pos] in ' \t':
    pos += 1
  return pos


def _scan_shape(
    stmt: str,
    pos: int,
) -> tuple[int, str, tuple[str, str, int]] | None:
  """Parses a bracketed Mermaid node shape at `stmt[pos:]`.

  Args:
    stmt: One flowchart statement.
    pos: Index of the opening bracket.

  Returns:
    (end index, raw label, (DOT shape, DOT style, peripheries)), or None
    when no supported shape with a label starts at pos.
  """
  for opener, closer, shape, style, peripheries in _FLOW_SHAPES:
    if not stmt.startswith(opener, pos):
      continue
    start = _skip_spaces(stmt, pos + len(opener))
    if stmt.startswith('"', start):
      quote_end = stmt.find('"', start + 1)
      after = _skip_spaces(stmt, quote_end + 1)
      if quote_end > start and stmt.startswith(closer, after):
        label = stmt[start + 1:quote_end]
        return after + len(closer), label, (shape, style, peripheries)
      continue
    end = stmt.find(closer, start)
    label = stmt[start:end] if end >= 0 else ''
    if label.strip() and '"' not in label:
      return end + len(closer), label, (shape, style, peripheries)
  return None


def _scan_node(stmt: str, pos: int) -> tuple[int, _NodeSpec, bool]:
  """Parses `id`, an optional shape with label, and `:::class`.

  Args:
    stmt: One flowchart statement.
    pos: Index where the node token starts.

  Returns:
    (end index, node, True when the token carried its own shape and label).

  Raises:
    ValueError: If no identifier or an unsupported shape starts at pos.
  """
  match = _FLOW_ID_RE.match(stmt, pos)
  if not match:
    raise ValueError(f'expected a node id at column {pos + 1}')
  node_id = match.group(0)
  end = match.end()
  spec = _NodeSpec(node_id=node_id, label=node_id, shape='box')
  explicit = False
  if end < len(stmt) and stmt[end] in '[({>@':
    shaped = _scan_shape(stmt, end)
    if shaped is None:
      raise ValueError(f'unsupported node shape at column {end + 1}')
    end, raw_label, (shape, style, peripheries) = shaped
    if raw_label.strip().startswith('`'):
      raise ValueError('Markdown-string labels are not supported')
    label = _mermaid_label(raw_label)
    spec = _NodeSpec(node_id, label, shape, style, peripheries)
    explicit = True
  class_match = _FLOW_CLASS_RE.match(stmt, end)
  if class_match:
    end = class_match.end()
  return end, spec, explicit


def _edge_ends(left: str | None, marker: str | None) -> tuple[str, str]:
  """Maps Mermaid link end markers to (DOT dir, DOT arrowhead)."""
  if marker == '>':
    return ('both' if left else 'forward'), ''
  if marker == 'x':
    return 'forward', 'tee'
  if marker == 'o':
    return 'forward', 'dot'
  return 'none', ''


def _scan_edge(stmt: str, pos: int) -> tuple[int, tuple[str, str, str, str]]:
  """Parses a Mermaid link operator at `stmt[pos:]`.

  Args:
    stmt: One flowchart statement.
    pos: Index where the link starts.

  Returns:
    (end index, (DOT dir, DOT style, raw label, DOT arrowhead)).

  Raises:
    ValueError: If no supported link operator starts at pos.
  """
  bare = _EDGE_BARE_RE.match(stmt, pos)
  if bare:
    left, body, marker = bare.groups()
    style = {'-': 'solid', '=': 'bold', '~': 'invis'}[body[0]]
    if '.' in body:
      style = 'dashed'
    valid = bool(marker) or len(body) >= 3 or '.' in body
    if (left and marker != '>') or (body[0] == '~' and (left or marker)):
      valid = False
    if valid:
      end, label = bare.end(), ''
      pipe = _EDGE_PIPE_RE.match(stmt, end)
      if pipe:
        end, label = pipe.end(), pipe.group(1)
      direction, head = _edge_ends(left, marker)
      return end, (direction, style, label, head)
  for pattern, style in _EDGE_TEXT_RES:
    match = pattern.match(stmt, pos)
    if not match:
      continue
    left, label, closing, marker = match.groups()
    if (left and marker != '>') or (
        not marker and len(closing) < 3 and style != 'dashed'
    ):
      continue
    direction, head = _edge_ends(left, marker)
    return match.end(), (direction, style, label, head)
  raise ValueError(f'expected a link such as --> at column {pos + 1}')


def _parse_flow_chain(
    stmt: str,
) -> tuple[list[list[tuple[_NodeSpec, bool]]], list[tuple[str, str, str, str]]]:
  """Parses `a & b --> c` into node groups and the links between them.

  Args:
    stmt: One flowchart statement.

  Returns:
    (node groups, links); links[i] joins groups[i] to groups[i + 1].

  Raises:
    ValueError: If any part of the statement is not a node or a link.
  """
  groups: list[list[tuple[_NodeSpec, bool]]] = []
  links: list[tuple[str, str, str, str]] = []
  pos = 0
  while True:
    group: list[tuple[_NodeSpec, bool]] = []
    while True:
      pos, spec, explicit = _scan_node(stmt, _skip_spaces(stmt, pos))
      group.append((spec, explicit))
      pos = _skip_spaces(stmt, pos)
      if not stmt.startswith('&', pos):
        break
      pos += 1
    groups.append(group)
    if pos >= len(stmt):
      return groups, links
    pos, link = _scan_edge(stmt, pos)
    links.append(link)


def _flow_open_subgraph(
    graph: _FlowGraph,
    stmt: str,
    stack: list[int],
) -> bool:
  """Opens a cluster for a `subgraph` statement; False for other lines."""
  bracket = _MERMAID_SUBGRAPH_BRACKET_RE.match(stmt)
  plain = _MERMAID_SUBGRAPH_PLAIN_RE.match(stmt)
  if not bracket and not plain:
    return False
  cid = len(graph.clusters) + 1
  if bracket:
    sub_id = bracket.group(1)
    label = _mermaid_label(bracket.group(2))
  else:
    assert plain is not None
    title = (plain.group(1) or '').strip()
    label = _mermaid_label(title)
    sub_id = title if _FLOW_ID_RE.fullmatch(title) else f'g_{cid}'
  safe_id = re.sub(r'\W', '_', sub_id)
  parent = stack[-1] if stack else 0
  graph.clusters[cid] = (parent, f'cluster_{cid}_{safe_id}', label)
  graph.cluster_ids[sub_id] = cid
  stack.append(cid)
  return True


def _flow_add_chain(graph: _FlowGraph, stmt: str, cluster: int) -> None:
  """Adds the nodes and links of one statement to `graph`.

  Args:
    graph: Flowchart under construction.
    stmt: One node or link statement.
    cluster: Id of the enclosing subgraph cluster, or 0 at top level.

  Raises:
    ValueError: If the statement cannot be parsed.
  """
  groups, links = _parse_flow_chain(stmt)
  for group in groups:
    for spec, explicit in group:
      if explicit or spec.node_id not in graph.nodes:
        graph.nodes[spec.node_id] = spec
      graph.home.setdefault(spec.node_id, cluster)
  for idx, (direction, style, label, head) in enumerate(links):
    if head == 'tee':
      graph.warnings.append(
          'a `--x` link end is drawn as a bar; Graphviz has no cross '
          'arrowhead'
      )
    for left, _ in groups[idx]:
      for right, _ in groups[idx + 1]:
        graph.edges.append(_EdgeSpec(
            left.node_id, right.node_id, direction, style,
            _mermaid_label(label), head,
        ))


def _cluster_anchor(graph: _FlowGraph, cid: int) -> str | None:
  """Returns the first node inside cluster `cid`, searching nested ones."""
  for node_id in graph.nodes:
    home = graph.home.get(node_id, 0)
    while home:
      if home == cid:
        return node_id
      home = graph.clusters[home][0]
  return None


def _flow_bind_clusters(graph: _FlowGraph) -> list[str]:
  """Turns nodes named like a subgraph into cluster endpoints.

  Args:
    graph: Parsed flowchart; nodes whose id is a subgraph id are removed.

  Returns:
    Problems for links that end on a subgraph with no node inside.
  """
  for sub_id in graph.cluster_ids:
    graph.nodes.pop(sub_id, None)
  problems: list[str] = []
  for edge in graph.edges:
    for end_id in (edge.src, edge.dst):
      cid = graph.cluster_ids.get(end_id)
      if cid is not None and _cluster_anchor(graph, cid) is None:
        problems.append(
            f'subgraph `{end_id}` has no node to attach a link to'
        )
  return list(dict.fromkeys(problems))


def _parse_flowchart(cleaned_source: str) -> _FlowGraph:
  """Parses a Mermaid flowchart or graph block.

  Args:
    cleaned_source: Mermaid source without `%%{init}%%` directives.

  Returns:
    The parsed flowchart.

  Raises:
    DiagramError: Listing every statement that cannot be drawn.
  """
  statements = _split_statements(cleaned_source)
  header = _MERMAID_FLOW_HEADER_RE.match(statements[0]) if statements else None
  if not header:
    raise DiagramError(['empty Mermaid flowchart block'])
  graph = _FlowGraph()
  problems: list[str] = []
  raw_dir = (header.group(1) or 'TB').upper()
  if raw_dir in _VALID_DIRECTIONS:
    graph.rankdir = 'TB' if raw_dir == 'TD' else raw_dir
  else:
    problems.append(f'unknown flowchart direction `{raw_dir}`')
  remainder = header.group(2).strip()
  stack: list[int] = []
  for stmt in ([remainder] if remainder else []) + statements[1:]:
    if _MERMAID_SKIP_STMT_RE.match(stmt):
      if _MERMAID_STYLE_STMT_RE.match(stmt) or ':::' in stmt:
        graph.warnings.append(_STYLE_STRIPPED_NOTE)
      continue
    if ':::' in stmt:
      graph.warnings.append(_STYLE_STRIPPED_NOTE)
    if stmt == 'end':
      if stack:
        stack.pop()
      else:
        problems.append('`end` without a matching `subgraph`')
      continue
    if _flow_open_subgraph(graph, stmt, stack):
      continue
    try:
      _flow_add_chain(graph, stmt, stack[-1] if stack else 0)
    except ValueError as err:
      problems.append(f'cannot parse flowchart line `{stmt}` ({err})')
  if stack:
    problems.append('a `subgraph` is not closed with `end`')
  problems.extend(_flow_bind_clusters(graph))
  if problems:
    raise DiagramError(problems)
  return graph


def _mono_defaults() -> list[str]:
  """Returns DOT default statements that force black lines on white."""
  font = f'fontname="Helvetica", fontsize={_BASE_FONT_PT}, penwidth=1.2'
  return [
      '  graph [bgcolor="white", color="black", fontcolor="black", '
      f'fillcolor="white", {font}];',
      '  node [color="black", fontcolor="black", fillcolor="white", '
      f'{font}];',
      f'  edge [color="black", fontcolor="black", {font}];',
  ]


def _format_node_dot(spec: _NodeSpec, indent: str, wrap: int = 0) -> str:
  """Formats a _NodeSpec as a monochrome Graphviz DOT node declaration."""
  attrs = [
      f'label={_dot_quote(_wrap_label(spec.label, wrap))}',
      f'shape="{spec.shape}"',
  ]
  if spec.style:
    attrs.append(f'style="{spec.style},filled"')
  else:
    attrs.append('style="filled"')
  if spec.peripheries > 1:
    attrs.append(f'peripheries={spec.peripheries}')
  attr_str = ', '.join(attrs)
  return f'{indent}{_dot_quote(spec.node_id)} [{attr_str}];'


def _format_edge_dot(graph: _FlowGraph, edge: _EdgeSpec, wrap: int) -> str:
  """Formats one link as DOT, anchoring subgraph endpoints on a node."""
  attrs = [f'dir="{edge.direction}"', f'style="{edge.style}"']
  if edge.label:
    attrs.append(f'label={_dot_quote(_wrap_label(edge.label, wrap))}')
  if edge.head:
    attrs.append(f'arrowhead="{edge.head}"')
  ends: list[str] = []
  for end_id, key in ((edge.src, 'ltail'), (edge.dst, 'lhead')):
    cid = graph.cluster_ids.get(end_id)
    if cid is not None:
      attrs.append(f'{key}="{graph.clusters[cid][1]}"')
      end_id = _cluster_anchor(graph, cid) or end_id
    ends.append(_dot_quote(end_id))
  return f'  {ends[0]} -> {ends[1]} [{", ".join(attrs)}];'


def _flow_to_dot(
    graph: _FlowGraph, rankdir: str, wrap: int, compact: bool = False
) -> str:
  """Emits monochrome DOT for a parsed flowchart.

  Args:
    graph: Parsed flowchart.
    rankdir: Graphviz rank direction to lay the figure out in.
    wrap: Column at which labels are wrapped, or 0 to keep them as written.
    compact: Use tighter spacing between and inside the boxes.

  Returns:
    Graphviz DOT source.
  """
  spacing = _COMPACT_GRAPH_ATTRS if compact else 'nodesep=0.3, ranksep=0.45'
  out = [
      'digraph PatentFigure {',
      f'  graph [rankdir="{rankdir}", {spacing}, compound=true];',
      *_mono_defaults(),
  ]
  if compact:
    out.append(f'  node [{_COMPACT_NODE_ATTRS}];')
  children: dict[int, list[int]] = {}
  for cid, (parent, _, _) in graph.clusters.items():
    children.setdefault(parent, []).append(cid)

  def emit(cid: int, depth: int) -> None:
    indent = '  ' * depth
    if cid:
      _, name, label = graph.clusters[cid]
      out.append(f'{indent}subgraph {name} {{')
      out.append(f'{indent}  style="dashed";')
      out.append(f'{indent}  label={_dot_quote(_wrap_label(label, wrap))};')
    for node_id, spec in graph.nodes.items():
      if graph.home.get(node_id, 0) == cid:
        out.append(_format_node_dot(spec, indent + '  ', wrap))
    for child in children.get(cid, []):
      emit(child, depth + 1)
    if cid:
      out.append(f'{indent}}}')

  emit(0, 0)
  for edge in graph.edges:
    out.append(_format_edge_dot(graph, edge, wrap))
  # Graphviz puts boxes that have no link in one rank and orders them
  # arbitrarily, which scrambles a memory or record layout. Invisible links
  # keep them in source order along the rank direction.
  linked = {end for edge in graph.edges for end in (edge.src, edge.dst)}
  unlinked = [node_id for node_id in graph.nodes if node_id not in linked]
  for first, second in zip(unlinked, unlinked[1:]):
    out.append(
        f'  {_dot_quote(first)} -> {_dot_quote(second)} [style="invis"];'
    )
  out.append('}')
  return '\n'.join(out)


def _flowchart_drawing(cleaned_source: str) -> _Drawing:
  """Translates a Mermaid flowchart into DOT layout variants.

  The first variant is the figure as written. The others turn the rank
  direction and wrap long labels; the renderer uses one only when the
  figure as written would print its text below the legal height.

  Args:
    cleaned_source: Mermaid source without `%%{init}%%` directives.

  Returns:
    The drawing with its layout variants and translation warnings.

  Raises:
    DiagramError: If any statement cannot be drawn.
  """
  graph = _parse_flowchart(cleaned_source)
  other = 'LR' if graph.rankdir in {'TB', 'BT'} else 'TB'
  turned = f'rank direction changed from {graph.rankdir} to {other}'
  wrapped = f'labels wrapped at {_WRAP_COLUMNS} characters'
  narrow = f'labels wrapped at {_NARROW_WRAP_COLUMNS} characters'
  compact = _COMPACT_NOTE
  variants = (
      ('', _flow_to_dot(graph, graph.rankdir, 0)),
      (compact, _flow_to_dot(graph, graph.rankdir, 0, compact=True)),
      (turned, _flow_to_dot(graph, other, 0)),
      (wrapped, _flow_to_dot(graph, graph.rankdir, _WRAP_COLUMNS)),
      (f'{wrapped} and {turned}', _flow_to_dot(graph, other, _WRAP_COLUMNS)),
      (
          f'{wrapped} and {compact}',
          _flow_to_dot(graph, graph.rankdir, _WRAP_COLUMNS, compact=True),
      ),
      (
          f'{wrapped}, {turned}, and {compact}',
          _flow_to_dot(graph, other, _WRAP_COLUMNS, compact=True),
      ),
      # A block diagram with a wide fan-out needs narrower boxes.
      (narrow, _flow_to_dot(graph, graph.rankdir, _NARROW_WRAP_COLUMNS)),
      (
          f'{narrow} and {compact}',
          _flow_to_dot(graph, graph.rankdir, _NARROW_WRAP_COLUMNS, compact=True),
      ),
      (f'{narrow} and {turned}', _flow_to_dot(graph, other, _NARROW_WRAP_COLUMNS)),
      (
          f'{narrow}, {turned}, and {compact}',
          _flow_to_dot(graph, other, _NARROW_WRAP_COLUMNS, compact=True),
      ),
  )
  return _Drawing('dot', variants, tuple(dict.fromkeys(graph.warnings)))


def _seq_event(line: str, declare) -> tuple[_SeqEvent | None, str]:
  """Classifies one sequenceDiagram line.

  Args:
    line: One statement without leading or trailing blanks.
    declare: Callable (name, alias) -> column index that registers a
      participant on first use.

  Returns:
    (event, warning). The event is None for lines that draw nothing by
    themselves; the warning is '' unless the line is a directive that this
    builder does not draw.

  Raises:
    ValueError: If the line is not a supported statement.
  """
  part = _SEQ_PARTICIPANT_RE.match(line)
  if part:
    declare(part.group(1), part.group(2))
    return None, ''
  note = _SEQ_NOTE_RE.match(line)
  if note:
    cols = [declare(name, None) for name in note.group(2).split(',')]
    place = note.group(1).split()[0].lower()
    text = _mermaid_label(note.group(3))
    return _SeqEvent('note', text, (min(cols), max(cols)), head=place), ''
  for pattern, kind in ((_SEQ_OPEN_RE, 'open'), (_SEQ_ELSE_RE, 'else')):
    block = pattern.match(line)
    if block:
      text = _mermaid_label(block.group(2))
      return _SeqEvent(kind, text, head=block.group(1)), ''
  if re.match(r'^rect\b', line):
    return _SeqEvent('open', head='rect'), ''
  if line == 'end':
    return _SeqEvent('end'), ''
  undrawn = _SEQ_UNDRAWN_RE.match(line)
  if undrawn:
    return None, f'`{undrawn.group(1)}` is not drawn'
  msg = _SEQ_MSG_RE.match(line)
  if not msg:
    raise ValueError('not a participant, message, note, or block line')
  src, arrow, dst, text = msg.groups()
  head = 'none'
  if arrow.endswith('>>'):
    head = 'both' if arrow.startswith('<<') else 'fill'
  elif arrow.endswith('x'):
    head = 'cross'
  elif arrow.endswith(')'):
    head = 'open'
  cols = (declare(src, None), declare(dst, None))
  return _SeqEvent('msg', _mermaid_label(text), cols, '--' in arrow, head), ''


def _seq_unprintable(texts: Sequence[str]) -> list[str]:
  """Lists labels with characters the LaTeX sequence renderer cannot set."""
  problems: list[str] = []
  for text in texts:
    for ch in text:
      latin = '\u00c0' <= ch <= '\u00ff' and ch not in '\u00d7\u00f7'
      if ch == '\n' or ' ' <= ch <= '~' or latin:
        continue
      problems.append(
          f'character U+{ord(ch):04X} in `{text}` cannot be drawn in a '
          'sequenceDiagram; spell it out in ASCII'
      )
      break
  return problems


def _parse_sequence(
    cleaned_source: str,
) -> tuple[list[str], list[_SeqEvent], list[str]]:
  """Parses a Mermaid sequenceDiagram block.

  Args:
    cleaned_source: Mermaid source without `%%{init}%%` directives.

  Returns:
    (participant labels by column, events in order, warnings).

  Raises:
    DiagramError: Listing every line that cannot be drawn.
  """
  ids: dict[str, int] = {}
  labels: list[str] = []
  events: list[_SeqEvent] = []
  warnings: list[str] = []
  problems: list[str] = []

  def declare(name: str, alias: str | None) -> int:
    key = name.strip()
    if key not in ids:
      ids[key] = len(labels)
      labels.append(_mermaid_label(alias or key))
    return ids[key]

  lines = [ln.strip().rstrip(';').strip() for ln in cleaned_source.splitlines()]
  lines = [ln for ln in lines if ln and not ln.startswith('%%')]
  depth = 0
  for line in lines[1:]:
    try:
      event, warning = _seq_event(line, declare)
    except ValueError as err:
      problems.append(f'cannot parse sequenceDiagram line `{line}` ({err})')
      continue
    if warning:
      warnings.append(f'{warning} (line `{line}`)')
    if event is None:
      continue
    depth += {'open': 1, 'end': -1}.get(event.kind, 0)
    if depth < 0 or (event.kind == 'else' and depth == 0):
      problems.append(f'`{line}` is outside an alt, opt, or loop block')
      depth = max(depth, 0)
      continue
    events.append(event)
  if depth:
    problems.append('a block is not closed with `end`')
  if not labels:
    problems.append('sequenceDiagram defines no participants')
  problems.extend(_seq_unprintable(labels + [ev.text for ev in events]))
  if problems:
    raise DiagramError(problems)
  return labels, events, warnings


def _seq_column_x(
    labels: Sequence[str],
    events: Sequence[_SeqEvent],
) -> list[float]:
  """Computes lifeline x positions wide enough for every label."""
  count = len(labels)
  gaps = [70.0] * (count - 1)

  def need(first: int, last: int, width: float) -> None:
    if first < 0 or last >= count or first >= last:
      return
    lack = width - sum(gaps[first:last])
    for idx in range(first, last):
      gaps[idx] += max(lack, 0.0) / (last - first)

  widths = [_block_size(label)[0] + 20 for label in labels]
  for idx in range(count - 1):
    need(idx, idx + 1, (widths[idx] + widths[idx + 1]) / 2 + 16)
  for event in events:
    width = _block_size(event.text)[0]
    low, high = min(event.cols), max(event.cols)
    if event.kind == 'msg' and low == high:
      need(low, low + 1, width + 46)
    elif event.kind == 'msg':
      need(low, high, width + 28)
    elif event.kind == 'note' and event.head == 'right':
      need(low, low + 1, width + 38)
    elif event.kind == 'note' and event.head == 'left':
      need(low - 1, low, width + 38)
    elif event.kind == 'note' and low == high:
      need(low - 1, low, width / 2 + 22)
      need(low, low + 1, width / 2 + 22)
    elif event.kind == 'note':
      need(low, high, width - 14)
  positions = [0.0]
  for gap in gaps:
    positions.append(positions[-1] + gap)
  return positions


def _tex_rows(text: str) -> str:
  """Escapes a multi-line label as LaTeX tabular rows without ligatures."""
  rows: list[str] = []
  for line in text.split('\n'):
    cells: list[str] = []
    for ch in line:
      cells.append(_latex_escape(ch))
      if ch in "-,<>'`!?":
        cells.append('{}')
    rows.append('{}' + ''.join(cells))
  return r'\\'.join(rows)


class _SeqCanvas:
  """Collects PDF line art and LaTeX text for one sequence diagram."""

  def __init__(self) -> None:
    self.strokes: list[str] = []
    self.boxes: list[str] = []
    self.texts: list[str] = []
    self.bounds = [0.0, 0.0, 0.0, 0.0]

  def grow(self, x0: float, y0: float, x1: float, y1: float) -> None:
    """Extends the drawing bounds to cover the given rectangle."""
    bounds = self.bounds
    bounds[0], bounds[1] = min(bounds[0], x0, x1), min(bounds[1], y0, y1)
    bounds[2], bounds[3] = max(bounds[2], x0, x1), max(bounds[3], y0, y1)

  def line(
      self, x0: float, y0: float, x1: float, y1: float, dashed: bool = False
  ) -> None:
    """Draws a straight solid or dashed line."""
    dash = '[4 3] 0 d' if dashed else '[] 0 d'
    self.strokes.append(f'{dash} {x0:.1f} {y0:.1f} m {x1:.1f} {y1:.1f} l S')
    self.grow(x0, y0, x1, y1)

  def head(self, x: float, y: float, direction: int, kind: str) -> None:
    """Draws an arrow end at (x, y) pointing right (+1) or left (-1)."""
    back = x - 9 * direction
    if kind in {'fill', 'both'}:
      self.strokes.append(
          f'{x:.1f} {y:.1f} m {back:.1f} {y + 3.5:.1f} l '
          f'{back:.1f} {y - 3.5:.1f} l f'
      )
    elif kind == 'open':
      self.strokes.append(
          f'[] 0 d {back:.1f} {y + 4:.1f} m {x:.1f} {y:.1f} l '
          f'{back:.1f} {y - 4:.1f} l S'
      )
    elif kind == 'cross':
      mid = x - 6 * direction
      for rise in (4, -4):
        self.strokes.append(
            f'[] 0 d {mid - 4:.1f} {y - rise:.1f} m '
            f'{mid + 4:.1f} {y + rise:.1f} l S'
        )

  def box(
      self,
      left: float,
      bottom: float,
      width: float,
      height: float,
      dashed: bool = False,
  ) -> None:
    """Draws a white-filled box, or a dashed frame without fill."""
    rect = f'{left:.1f} {bottom:.1f} {width:.1f} {height:.1f} re'
    if dashed:
      self.strokes.append(f'[4 3] 0 d {rect} S')
    else:
      self.boxes.append(f'{rect} B')
    self.grow(left, bottom, left + width, bottom + height)

  def text(
      self, x: float, y: float, anchor: str, label: str, mask: bool = True
  ) -> None:
    """Places a label at (x, y); anchor is `c`, `b`, `l`, or `tl`."""
    width, height = _block_size(label)
    left = x if 'l' in anchor else x - width / 2
    low = y - height / 2
    if 'b' in anchor:
      low = y
    elif 't' in anchor:
      low = y - height
    self.grow(left - 2, low - 2, left + width + 4, low + height + 4)
    macro = r'\M' if mask else r'\T'
    align = 'l' if 'l' in anchor else 'c'
    self.texts.append(
        rf'\put({x:.1f},{y:.1f}){{\makebox(0,0)[{anchor}]{{{macro}[{align}]'
        rf'{{{_tex_rows(label)}}}}}}}%'
    )


def _seq_draw_msg(
    canvas: _SeqCanvas,
    xs: Sequence[float],
    event: _SeqEvent,
    y: float,
) -> float:
  """Draws one message with its label beside the arrow; returns new y."""
  _, height = _block_size(event.text)
  src, dst = xs[event.cols[0]], xs[event.cols[1]]
  if src == dst:
    top = y - 10
    low = top - max(height, 22.0)
    right = src + 26
    canvas.line(src, top, right, top, event.dashed)
    canvas.line(right, top, right, low, event.dashed)
    canvas.line(right, low, src, low, event.dashed)
    canvas.head(src, low, -1, event.head)
    canvas.text(right + 6, (top + low) / 2, 'l', event.text)
    return low - 12
  line_y = y - height - 14
  direction = 1 if dst > src else -1
  canvas.line(src, line_y, dst, line_y, event.dashed)
  canvas.head(dst, line_y, direction, event.head)
  if event.head == 'both':
    canvas.head(src, line_y, -direction, 'fill')
  canvas.text((src + dst) / 2, line_y + 3, 'b', event.text)
  return line_y - 12


def _seq_draw_note(
    canvas: _SeqCanvas,
    xs: Sequence[float],
    event: _SeqEvent,
    y: float,
) -> float:
  """Draws one note box left of, right of, or over lifelines."""
  width, height = _block_size(event.text)
  box_w, box_h = width + 14, height + 8
  low, high = xs[event.cols[0]], xs[event.cols[1]]
  if event.head == 'right':
    left = high + 10
  elif event.head == 'left':
    left = low - 10 - box_w
  else:
    box_w = max(box_w, high - low + 30)
    left = (low + high - box_w) / 2
  top = y - 10
  canvas.box(left, top - box_h, box_w, box_h)
  canvas.text(left + box_w / 2, top - box_h / 2, 'c', event.text, mask=False)
  return top - box_h - 6


def _seq_draw_frames(
    canvas: _SeqCanvas,
    frames: Sequence[tuple[float, float, int, list[tuple[float, str]]]],
) -> None:
  """Draws alt, opt, and loop frames around everything placed so far."""
  left, _, right, _ = canvas.bounds
  deepest = max((depth for _, _, depth, _ in frames), default=0)
  for top, bottom, depth, titles in frames:
    if not titles:
      continue
    inset = 8 + 7 * (deepest - depth)
    x0, x1 = left - inset, right + inset
    canvas.box(x0, bottom, x1 - x0, top - bottom, dashed=True)
    for idx, (line_y, title) in enumerate(titles):
      if idx:
        canvas.line(x0, line_y, x1, line_y, dashed=True)
      canvas.text(x0 + 5, line_y - 3, 'tl', title)


def _layout_sequence(
    labels: Sequence[str],
    events: Sequence[_SeqEvent],
) -> _SeqCanvas:
  """Places participants, messages, notes, and frames on a canvas."""
  xs = _seq_column_x(labels, events)
  canvas = _SeqCanvas()
  head_h = max(_block_size(label)[1] for label in labels) + 12
  y = -head_h / 2
  open_frames: list[tuple[float, list[tuple[float, str]]]] = []
  frames: list[tuple[float, float, int, list[tuple[float, str]]]] = []
  for event in events:
    if event.kind == 'msg':
      y = _seq_draw_msg(canvas, xs, event, y)
    elif event.kind == 'note':
      y = _seq_draw_note(canvas, xs, event, y)
    elif event.kind == 'end':
      top, titles = open_frames.pop()
      frames.append((top, y - 6, len(open_frames), titles))
      y -= 14
    else:
      line_y = y - 8
      if event.kind == 'open':
        open_frames.append((line_y, []))
      if event.head != 'rect':
        title = f'{event.head}: {event.text}' if event.text else event.head
        open_frames[-1][1].append((line_y, title))
        y = line_y - _block_size(title)[1] - 8
  bottom = y - 14
  for x, label in zip(xs, labels):
    width = _block_size(label)[0] + 20
    canvas.line(x, -head_h / 2, x, bottom, dashed=True)
    canvas.box(x - width / 2, -head_h / 2, width, head_h)
    canvas.text(x, 0, 'c', label, mask=False)
  _seq_draw_frames(canvas, frames)
  return canvas


def _seq_canvas_tex(canvas: _SeqCanvas) -> str:
  """Wraps a sequence diagram canvas in a standalone LaTeX document."""
  x0, y0 = canvas.bounds[0] - 6, canvas.bounds[1] - 6
  width = canvas.bounds[2] + 6 - x0
  height = canvas.bounds[3] + 6 - y0
  art = '\n'.join(
      ['q 1.2 w 0 G 0 g', *canvas.strokes, '[] 0 d 1 g', *canvas.boxes, 'Q']
  )
  font = rf'\fontsize{{{_BASE_FONT_PT}}}{{{_SEQ_LINE_BP:.1f}}}\selectfont'
  lines = [
      r'\documentclass{article}',
      r'\usepackage[T1]{fontenc}',
      r'\usepackage[utf8]{inputenc}',
      rf'\usepackage[paperwidth={width:.1f}bp,paperheight={height:.1f}bp,'
      r'margin=0bp]{geometry}',
      r'\usepackage{helvet}',
      r'\usepackage{color}',
      r'\renewcommand{\familydefault}{\sfdefault}',
      r'\pagestyle{empty}',
      r'\setlength{\parindent}{0pt}',
      r'\setlength{\topskip}{0pt}',
      r'\setlength{\unitlength}{1bp}',
      r'\setlength{\fboxsep}{1.5bp}',
      r'\newcommand{\T}[2][c]{{' + font
      + r'\begin{tabular}{@{}#1@{}}#2\end{tabular}}}',
      r'\newcommand{\M}[2][c]{\colorbox{white}{\T[#1]{#2}}}',
      r'\begin{document}%',
      rf'\begin{{picture}}({width:.1f},{height:.1f})({x0:.1f},{y0:.1f})%',
      rf'\put(0,0){{\pdfliteral{{{art}}}}}%',
      *canvas.texts,
      r'\end{picture}%',
      r'\end{document}',
  ]
  return '\n'.join(lines) + '\n'


def _sequence_drawing(cleaned_source: str) -> _Drawing:
  """Translates a Mermaid sequenceDiagram into LaTeX line art.

  Args:
    cleaned_source: Mermaid source without `%%{init}%%` directives.

  Returns:
    A drawing with one LaTeX variant and the translation warnings.

  Raises:
    DiagramError: If any line cannot be drawn.
  """
  labels, events, warnings = _parse_sequence(cleaned_source)
  tex = _seq_canvas_tex(_layout_sequence(labels, events))
  return _Drawing('tex', (('', tex),), tuple(warnings))


def _mermaid_drawing(mermaid_source: str) -> _Drawing:
  """Translates a Mermaid block into a renderable drawing.

  Args:
    mermaid_source: Raw Mermaid code inside a fenced block.

  Returns:
    DOT layout variants for a flowchart, or LaTeX for a sequenceDiagram.

  Raises:
    DiagramError: If the diagram type or any line is not supported.
  """
  cleaned = _MERMAID_INIT_RE.sub('', mermaid_source).strip()
  for line in cleaned.splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith('%%'):
      continue
    if _MERMAID_SEQ_HEADER_RE.match(stripped):
      return _sequence_drawing(cleaned)
    if _MERMAID_FLOW_HEADER_RE.match(stripped):
      return _flowchart_drawing(cleaned)
    if stripped == '---':
      raise DiagramError(
          ['Mermaid frontmatter (a `---` block) is not drawn; remove it']
      )
    raise DiagramError([
        f'unsupported Mermaid diagram type `{stripped.split()[0]}`; use '
        'flowchart, graph, sequenceDiagram, or a dot block'
    ])
  raise DiagramError(['empty Mermaid block'])


def mermaid_to_dot(mermaid_source: str) -> str:
  """Translates a Mermaid flowchart into monochrome Graphviz DOT.

  Args:
    mermaid_source: Raw Mermaid code inside a fenced block.

  Returns:
    Monochrome 37 CFR 1.84 compliant Graphviz DOT source, laid out as
    written.

  Raises:
    DiagramError: (a ValueError) if the diagram type is unsupported or any
      line cannot be parsed.
    ValueError: For a sequenceDiagram, which is drawn with LaTeX, not DOT.
  """
  drawing = _mermaid_drawing(mermaid_source)
  if drawing.engine != 'dot':
    raise ValueError('a sequenceDiagram is drawn with LaTeX, not DOT.')
  return drawing.variants[0][1]


def _mono_token(match: re.Match[str]) -> str:
  """Rewrites one DOT token so every color attribute is black or white."""
  key = match.group(2)
  if key is None:
    return match.group(0)
  name = key.lower()
  raw = _unquote(match.group(4))
  if name == 'style':
    parts = [part.strip() for part in raw.split(',')]
    value = ','.join(
        part for part in parts
        if part and part.lower() not in _BANNED_DOT_STYLES
    )
  elif name == 'colorscheme':
    value = ''
  elif name in {'bgcolor', 'fillcolor'}:
    value = 'white'
  elif name.endswith('color'):
    value = 'transparent' if raw.lower() in _CLEAR_DOT_COLORS else 'black'
  else:
    return match.group(0)
  quote = match.group(1)
  return f'{quote}{key}{quote}{match.group(3)}"{value}"'


def sanitize_dot_monochrome(dot_source: str) -> str:
  """Enforces 37 CFR 1.84 black-and-white styling on DOT source.

  Every color-bearing attribute, wherever it appears (graph, subgraph, node,
  and edge statements, `[...]` lists, bare `key=value;` statements, and
  HTML-like labels), is rewritten: `bgcolor` and `fillcolor` become white;
  `color`, `pencolor`, `fontcolor`, and any other `*color` become black
  (`transparent` is kept); `colorscheme` is cleared; gradient styles
  (`radial`, `striped`, `wedged`) are removed. Text inside quoted strings
  and comments is left alone. Black-on-white defaults with a 13 pt Helvetica
  font are injected after the opening brace.

  Args:
    dot_source: Raw Graphviz DOT source text.

  Returns:
    Monochrome-enforced Graphviz DOT source text.
  """
  cleaned = _DOT_TOKEN_RE.sub(_mono_token, dot_source)
  defaults = '\n' + '\n'.join(_mono_defaults()) + '\n'
  return _DOT_GRAPH_OPEN_RE.sub(
      lambda match: match.group(1) + defaults, cleaned, count=1
  )


def _turn_rankdir(dot_source: str) -> tuple[str, str]:
  """Returns (change note, DOT) with the rank direction turned 90 degrees."""
  found = _DOT_RANKDIR_RE.search(dot_source)
  current = found.group(2).upper() if found else 'TB'
  current = 'TB' if current == 'TD' else current
  other = 'LR' if current in {'TB', 'BT'} else 'TB'
  note = f'rank direction changed from {current} to {other}'
  if found:
    return note, _DOT_RANKDIR_RE.sub(
        lambda match: f'{match.group(1)}"{other}"', dot_source
    )
  return note, _DOT_GRAPH_OPEN_RE.sub(
      lambda match: f'{match.group(1)}\n  rankdir="{other}";',
      dot_source,
      count=1,
  )


def _figure_drawing(fig: FigureBlock) -> _Drawing:
  """Turns a figure block into a renderable drawing (raises DiagramError)."""
  if fig.kind == 'mermaid':
    return _mermaid_drawing(fig.source)
  clean = sanitize_dot_monochrome(fig.source)
  note, turned = _turn_rankdir(clean)
  compact = _DOT_GRAPH_OPEN_RE.sub(
      lambda match: (
          f'{match.group(1)}\n  graph [{_COMPACT_GRAPH_ATTRS}];\n'
          f'  node [{_COMPACT_NODE_ATTRS}];'
      ),
      clean,
      count=1,
  )
  bare = re.sub(r'"(?:[^"\\]|\\.)*"|/\*.*?\*/|//[^\n]*', '""', fig.source,
                flags=re.DOTALL)
  warnings = (_STYLE_STRIPPED_NOTE,) if _DOT_STYLE_ATTR_RE.search(bare) else ()
  return _Drawing(
      'dot', (('', clean), (_COMPACT_NOTE, compact), (note, turned)), warnings
  )


def _scan_sequence_labels(lines: Sequence[str]) -> list[str]:
  """Collects the label text of sequenceDiagram lines with plain scans."""
  labels: list[str] = []
  declared: set[str] = set()
  used: list[str] = []
  for raw in lines:
    line = raw.rstrip(';').strip()
    part = _SCAN_SEQ_PART_RE.match(line)
    block = _SCAN_SEQ_BLOCK_RE.match(line)
    if part:
      declared.add(part.group(1).strip())
      labels.append(part.group(2) or part.group(1))
    elif block:
      labels.append(block.group(1))
    elif ':' in line:
      head, _, text = line.partition(':')
      labels.append(text)
      if not head.lower().startswith('note'):
        names = _SCAN_SEQ_ARROW_RE.split(head, maxsplit=1)
        used.extend(name.strip(' +-') for name in names)
  labels.extend(name for name in used if name and name not in declared)
  return labels


def _scan_flow_line(
    line: str,
    labels: list[str],
    labeled_ids: set[str],
    bare: list[str],
) -> None:
  """Collects the label text of one flowchart line with plain scans."""
  labels.extend(match.group(1) for match in re.finditer(r'"([^"]*)"', line))
  work = _SCAN_FLOW_HEADER_RE.sub('', re.sub(r'"[^"]*"', '\x00', line))
  sub = re.match(r'subgraph\b\s*(.*)$', work)
  if sub and '[' not in sub.group(1):
    if sub.group(1).strip('\x00 '):
      labels.append(sub.group(1))
    return
  work = sub.group(1) if sub else work
  for match in re.finditer(r'\|([^|]*)\|', work):
    labels.append(match.group(1))
  work = re.sub(r'\|[^|]*\|', ' ', work)
  while True:
    match = _SCAN_BRACKET_RE.search(work)
    if not match:
      break
    if match.group(1):
      labeled_ids.add(match.group(1))
    labels.extend(match.group(3).strip().strip('/\\').split('\x01'))
    work = work[:match.start()] + ' \x01 ' + work[match.end():]
  for match in _SCAN_EDGE_TEXT_RE.finditer(work):
    if '\x01' not in match.group(1):
      labels.append(match.group(1))
  work = _SCAN_EDGE_TEXT_RE.sub(' ', re.sub(r':::\s*[\w-]+', ' ', work))
  bare.extend(re.findall(r'\w+', _SCAN_OPERATOR_RE.sub(' ', work)))


def _scan_flow_labels(lines: Sequence[str]) -> list[str]:
  """Collects labels and unlabeled node ids from flowchart lines."""
  labels: list[str] = []
  labeled_ids: set[str] = set()
  bare: list[str] = []
  for line in lines:
    if line == 'end' or _SCAN_SKIP_RE.match(line):
      continue
    _scan_flow_line(line, labels, labeled_ids, bare)
  labels.extend(name for name in bare if name not in labeled_ids)
  return [label for label in labels if label.strip('\x00 ')]


def _scan_dot_labels(source: str) -> list[str]:
  """Collects label, xlabel, headlabel, and taillabel text from DOT."""
  labels: list[str] = []
  for match in _SCAN_DOT_RE.finditer(source):
    quoted, plain = match.group(1), match.group(2)
    if plain is not None:
      labels.append(plain)
    elif quoted is not None:
      for part in _SCAN_DOT_SPLIT_RE.split(quoted):
        labels.append(part.replace('\\"', '"').replace('\\\\', '\\'))
  return labels


def expected_label_lines(fig: FigureBlock) -> list[str]:
  """Lists the label lines that the figure source says must be printed.

  The scan reads the raw source with its own patterns and shares only the
  label normalization with the diagram translators, so it still reports a
  label when a translator drops or mangles the line that carries it.

  Args:
    fig: Extracted figure block.

  Returns:
    Normalized label lines (node, subgraph, participant, message, note,
    block, and edge labels) in source order, without duplicates.
  """
  if fig.kind == 'dot':
    raw_labels = _scan_dot_labels(fig.source)
  else:
    cleaned = _MERMAID_INIT_RE.sub('', fig.source)
    lines = [ln.strip() for ln in cleaned.splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith('%%')]
    if lines and lines[0].startswith('sequenceDiagram'):
      raw_labels = _scan_sequence_labels(lines[1:])
    elif lines and _SCAN_FLOW_HEADER_RE.match(lines[0]):
      raw_labels = _scan_flow_labels(lines)
    else:
      raw_labels = []
  expected: list[str] = []
  for raw in raw_labels:
    for line in _mermaid_label(raw).split('\n'):
      if line.strip() and line.strip() not in expected:
        expected.append(line.strip())
  return expected


def _text_area_bp(page_size: str) -> tuple[float, float]:
  """Returns the (width, height) in bp that a figure may fill on a sheet."""
  width, height = _SHEET_BP['a4' if page_size == 'a4' else 'letter']
  per_cm = 72 / 2.54
  text_w = width - (_MARGIN_LEFT_CM + _MARGIN_RIGHT_CM) * per_cm
  text_h = height - (_MARGIN_TOP_CM + _MARGIN_BOTTOM_CM) * per_cm
  return text_w - 1.0, text_h * _FIG_HEIGHT_FRACTION - 1.0


def _build_sheets_tex(
    figure_pdfs: Sequence[str],
    labels: Sequence[str],
    page_size: str,
    omit_single_fig_label: bool,
    scales: Sequence[float] | None = None,
) -> str:
  """Builds the LaTeX document assembling formal 37 CFR 1.84 drawing sheets.

  Args:
    figure_pdfs: File names of the rendered figures, one per sheet.
    labels: `FIG. N` label of each figure.
    page_size: `'letter'` or `'a4'`.
    omit_single_fig_label: Omit the label when there is a single sheet.
    scales: Scale factor (at most 1) applied to each figure; when omitted
      the figure is only limited by the sheet's usable area.

  Returns:
    LaTeX source.
  """
  paper_opt = 'a4paper' if page_size == 'a4' else 'letterpaper'
  total = len(figure_pdfs)
  lines = [
      r'\documentclass[12pt]{article}',
      (
          rf'\usepackage[{paper_opt},portrait,top={_MARGIN_TOP_CM}cm,'
          rf'left={_MARGIN_LEFT_CM}cm,right={_MARGIN_RIGHT_CM}cm,'
          rf'bottom={_MARGIN_BOTTOM_CM}cm]{{geometry}}'
      ),
      r'\usepackage{graphicx}',
      r'\usepackage[export]{adjustbox}',
      r'\usepackage{helvet}',
      r'\renewcommand{\familydefault}{\sfdefault}',
      r'\pagestyle{empty}',
      r'\setlength{\parindent}{0pt}',
      r'\begin{document}',
  ]
  for idx, (pdf_name, label) in enumerate(zip(figure_pdfs, labels), start=1):
    scale = f'scale={scales[idx - 1]:.4f},' if scales else ''
    lines.append(r'\begin{center}')
    lines.append(rf'{{\fontsize{{14}}{{17}}\selectfont {idx}/{total}\par}}')
    lines.append(r'\vfill')
    lines.append(
        rf'\includegraphics[{scale}max width=\textwidth,'
        rf'max height={_FIG_HEIGHT_FRACTION:.2f}\textheight,'
        rf'keepaspectratio]{{{pdf_name}}}\par'
    )
    if not (total == 1 and omit_single_fig_label):
      escaped_label = _latex_escape(label)
      lines.append(r'\vspace{0.4cm}')
      lines.append(
          rf'{{\fontsize{{14}}{{17}}\selectfont\textbf{{{escaped_label}}}\par}}'
      )
    lines.append(r'\vfill')
    lines.append(r'\end{center}')
    if idx < total:
      lines.append(r'\newpage')
  lines.append(r'\end{document}')
  return '\n'.join(lines) + '\n'


def parse_pdfinfo_metadata(stdout: str) -> Mapping[str, str]:
  """Extracts key-value metadata lines from `pdfinfo` stdout."""
  metadata: dict[str, str] = {}
  for line in stdout.splitlines():
    match = _PDFINFO_KV_RE.match(line)
    if match:
      metadata[match.group(1).strip()] = match.group(2).strip()
  return metadata


def _matches_page_target(
    width: float,
    height: float,
    target: tuple[float, float],
) -> bool:
  """Returns True if `(width, height)` matches `target` within tolerance."""
  return (
      abs(width - target[0]) <= _PAGE_TOLERANCE_PT
      and abs(height - target[1]) <= _PAGE_TOLERANCE_PT
  )


def check_pdfinfo(stdout: str) -> list[PdfFinding]:
  """Validates `pdfinfo` stdout against USPTO Patent Center PDF guidelines.

  Checks encryption (`PDF-ENCRYPTED`), PDF version 1.1-1.6 (`PDF-VERSION`), and
  portrait US Letter or A4 page dimensions (`PDF-PAGE-SIZE`).

  Args:
    stdout: Captured text output from `pdfinfo`.

  Returns:
    List of PdfFinding items.
  """
  findings: list[PdfFinding] = []
  meta = parse_pdfinfo_metadata(stdout)

  encrypted = meta.get('Encrypted', '').strip()
  if not encrypted or encrypted.lower() != 'no':
    findings.append(
        PdfFinding(
            severity='ERROR',
            code='PDF-ENCRYPTED',
            message=(
                f'PDF encryption must be "no" (found "{encrypted or "unset"}").'
            ),
        )
    )

  version_raw = meta.get('PDF version', '').strip()
  ver_match = _PDFINFO_VER_RE.match(version_raw)
  if not ver_match:
    findings.append(
        PdfFinding(
            severity='ERROR',
            code='PDF-VERSION',
            message=f'Unrecognized or missing PDF version "{version_raw}".',
        )
    )
  else:
    ver_tuple = (int(ver_match.group(1)), int(ver_match.group(2)))
    if ver_tuple < _MIN_PDF_VERSION or ver_tuple > _MAX_PDF_VERSION:
      findings.append(
          PdfFinding(
              severity='ERROR',
              code='PDF-VERSION',
              message=(
                  f'PDF version {version_raw} is outside Patent Center '
                  'allowed range 1.1-1.6.'
              ),
          )
      )

  size_matches = [
      _PDFINFO_SIZE_RE.match(line.strip()) for line in stdout.splitlines()
  ]
  valid_sizes = [m for m in size_matches if m is not None]
  if not valid_sizes:
    findings.append(
        PdfFinding(
            severity='ERROR',
            code='PDF-PAGE-SIZE',
            message='Missing Page size entry in pdfinfo output.',
        )
    )
  else:
    for size_match in valid_sizes:
      width = float(size_match.group(1))
      height = float(size_match.group(2))
      is_portrait = width <= height
      is_letter = _matches_page_target(width, height, _LETTER_PT)
      is_a4 = _matches_page_target(width, height, _A4_PT)
      if not is_portrait or not (is_letter or is_a4):
        findings.append(
            PdfFinding(
                severity='ERROR',
                code='PDF-PAGE-SIZE',
                message=(
                    f'Page size {width:g} x {height:g} pts must be portrait '
                    'Letter (612 x 792 pts) or A4 (595 x 842 pts).'
                ),
            )
        )
        break

  return findings


def check_pdffonts(stdout: str) -> list[PdfFinding]:
  """Validates `pdffonts` stdout to ensure every font is embedded.

  Args:
    stdout: Captured text output from `pdffonts`.

  Returns:
    List of PdfFinding items (`PDF-FONT-UNEMBEDDED` on any `emb == 'no'`).
  """
  findings: list[PdfFinding] = []
  for raw_line in stdout.splitlines():
    stripped = raw_line.strip()
    if not stripped or stripped.startswith('name') or set(stripped) <= {'-'}:
      continue
    row_match = _PDFFONTS_ROW_RE.match(raw_line)
    if not row_match:
      continue
    prefix = row_match.group(1).strip()
    font_name = prefix.split()[0] if prefix else '<unnamed>'
    emb = row_match.group(2).lower()
    if emb == 'no':
      findings.append(
          PdfFinding(
              severity='ERROR',
              code='PDF-FONT-UNEMBEDDED',
              message=f'Font "{font_name}" is not embedded (emb=no).',
          )
      )
  return findings


def check_pdfimages(
    stdout: str,
    drawings: bool = False,
) -> list[PdfFinding]:
  """Validates `pdfimages -list` stdout for DPI and monochrome line art.

  Args:
    stdout: Captured text output from `pdfimages -list`.
    drawings: When True, warns (`PDF-IMAGE-COLOR`) on color or multi-bit
      grayscale images in formal drawings PDFs.

  Returns:
    List of PdfFinding items.
  """
  findings: list[PdfFinding] = []
  has_ratio: bool | None = None
  for raw_line in stdout.splitlines():
    stripped = raw_line.strip()
    if not stripped or set(stripped) <= {'-'}:
      continue
    if stripped.startswith('page'):
      header_cols = stripped.lower().split()
      has_ratio = 'ratio' in header_cols
      continue
    tokens = stripped.split()
    if len(tokens) < 14:
      continue
    page_num = tokens[0]
    img_num = tokens[1]
    color = tokens[5].lower()
    row_has_ratio = (
        has_ratio
        if has_ratio is not None
        else (tokens[-1].endswith('%') or len(tokens) >= 16)
    )
    x_idx, y_idx = (-4, -3) if row_has_ratio else (-3, -2)
    try:
      bpc = int(tokens[7])
      x_ppi = float(tokens[x_idx])
      y_ppi = float(tokens[y_idx])
    except (ValueError, IndexError):
      continue

    if x_ppi < _MIN_IMAGE_DPI or y_ppi < _MIN_IMAGE_DPI:
      findings.append(
          PdfFinding(
              severity='ERROR',
              code='PDF-IMAGE-DPI',
              message=(
                  f'Image {img_num} on page {page_num} has {x_ppi:g}x{y_ppi:g} '
                  'DPI (Patent Center requires >= 300 DPI).'
              ),
          )
      )
    is_non_mono = color in _NON_MONO_COLORS and not (
        color == 'gray' and bpc == 1
    )
    if drawings and is_non_mono:
      findings.append(
          PdfFinding(
              severity='WARNING',
              code='PDF-IMAGE-COLOR',
              message=(
                  f'Image {img_num} on page {page_num} uses color="{color}" '
                  f'(bpc={bpc}); 37 CFR 1.84 drawings require monochrome '
                  '1-bit black-and-white line art unless a petition is granted.'
              ),
          )
      )
  return findings


def check_inkcov(stdout: str, *, built: bool = False) -> list[PdfFinding]:
  """Checks Ghostscript `inkcov` output for black-and-white pages.

  `gs -sDEVICE=inkcov` prints, per page, the share of pixels that carry
  cyan, magenta, yellow, and black ink. Ghostscript reports pure black as
  equal C, M, Y, and K coverage, so the four numbers of a black-and-white
  page are equal (or C, M, and Y are all zero). Unequal C, M, and Y means
  color. Equal C, M, and Y that differ from K means gray shading, or colors
  whose coverage happens to balance.

  Args:
    stdout: Captured text output from `gs -q -o - -sDEVICE=inkcov`.
    built: True for a PDF this script built from vector line art, where
      gray can only be shading; then `PDF-GRAY` is an ERROR, not a WARNING.

  Returns:
    `PDF-COLOR` (ERROR) and `PDF-GRAY` findings, one per offending page.
  """
  findings: list[PdfFinding] = []
  page = 0
  for line in stdout.splitlines():
    row = _INKCOV_ROW_RE.match(line)
    if not row:
      continue
    page += 1
    cyan, magenta, yellow, black = (float(value) for value in row.groups())
    spread = max(cyan, magenta, yellow) - min(cyan, magenta, yellow)
    if spread > 1.5e-5:
      findings.append(PdfFinding(
          'ERROR', 'PDF-COLOR',
          f'Page {page} carries color (C {cyan:.5f}, M {magenta:.5f}, '
          f'Y {yellow:.5f} ink coverage); 37 CFR 1.84(a)(1) drawings are '
          'black lines on white.',
      ))
    elif cyan > 1.5e-5 and abs(cyan - black) > 1.5e-5:
      findings.append(PdfFinding(
          'ERROR' if built else 'WARNING', 'PDF-GRAY',
          f'Page {page} carries gray shading or color that is not pure '
          f'black (C=M=Y {cyan:.5f}, K {black:.5f} ink coverage); '
          '37 CFR 1.84(a)(1) drawings are black lines on white.',
      ))
  return findings


def _pdf_page_texts(pdf_path: pathlib.Path) -> list[str]:
  """Returns the text of each PDF page in content-stream order."""
  out = _run_tool(
      'pdftotext', ['-raw', '-enc', 'UTF-8', str(pdf_path), '-']
  ).stdout
  pages = out.split('\f')
  return pages[:-1] if pages and not pages[-1].strip() else pages


def check_sheet_text(
    page_texts: Sequence[str],
    figures: Sequence[FigureBlock],
    *,
    show_labels: bool = True,
) -> list[PdfFinding]:
  """Checks that every sheet prints its number, label, and source labels.

  Args:
    page_texts: Extracted text of each PDF page, in order.
    figures: The figure drawn on each sheet, in order.
    show_labels: False when the single FIG. label was omitted on purpose.

  Returns:
    ERROR findings: `PDF-PAGE-COUNT` when sheets and figures differ in
    number, `PDF-SHEET-NUMBER` and `PDF-FIG-LABEL` for a missing `n/N` or
    `FIG. N`, and `FIG-TEXT-MISSING` for each label line of the source
    (see expected_label_lines) that is not in the sheet's text.
  """
  total = len(figures)
  if len(page_texts) != total:
    return [PdfFinding(
        'ERROR', 'PDF-PAGE-COUNT',
        f'The PDF has {len(page_texts)} pages for {total} figures; each '
        'figure must fill exactly one sheet.',
    )]
  findings: list[PdfFinding] = []
  for idx, (fig, page_text) in enumerate(zip(figures, page_texts), start=1):
    printed = _squeeze(page_text)
    if f'{idx}/{total}' not in printed:
      findings.append(PdfFinding(
          'ERROR', 'PDF-SHEET-NUMBER',
          f'Sheet {idx} does not print its number {idx}/{total} '
          '(37 CFR 1.84(t)).',
      ))
    if show_labels and _squeeze(fig.label) not in printed:
      findings.append(PdfFinding(
          'ERROR', 'PDF-FIG-LABEL',
          f'Sheet {idx} does not print its view label {fig.label}.',
      ))
    for line in expected_label_lines(fig):
      if _squeeze(line) not in printed:
        findings.append(PdfFinding(
            'ERROR', 'FIG-TEXT-MISSING',
            f'{fig.label}: label text "{line}" from the diagram source is '
            f'not printed on sheet {idx}.',
        ))
  return findings


def validate_pdf(
    pdf_path: pathlib.Path,
    *,
    drawings: bool = False,
    built: bool = False,
    spec_path: pathlib.Path | None = None,
) -> PdfValidationReport:
  """Runs Poppler and Ghostscript inspection tools on `pdf_path`.

  Args:
    pdf_path: Path to the PDF file on disk.
    drawings: True when validating a formal 37 CFR 1.84 drawings PDF; adds
      the raster color check and the Ghostscript ink coverage check.
    built: True when this script built the PDF (see check_inkcov).
    spec_path: Optional Stage 2 Markdown specification whose DETAILED
      DESCRIPTION numerals are cross-checked against rendered PDF sheets
      (37 CFR 1.84(p)(5)).

  Returns:
    Populated PdfValidationReport.
  """
  info_out = _run_tool(
      'pdfinfo', ['-f', '1', '-l', '9999', str(pdf_path)]
  ).stdout
  fonts_out = _run_tool('pdffonts', [str(pdf_path)]).stdout
  images_out = _run_tool('pdfimages', ['-list', str(pdf_path)]).stdout

  meta = parse_pdfinfo_metadata(info_out)
  pages_str = meta.get('Pages', '0')
  pages = int(pages_str) if pages_str.isdigit() else 0
  findings: list[PdfFinding] = []
  findings.extend(check_pdfinfo(info_out))
  findings.extend(check_pdffonts(fonts_out))
  findings.extend(check_pdfimages(images_out, drawings=drawings))
  if drawings:
    ink_out = _run_tool(
        'gs', ['-q', '-o', '-', '-sDEVICE=inkcov', str(pdf_path)]
    ).stdout
    findings.extend(check_inkcov(ink_out, built=built))
  if spec_path is not None:
    spec_nums = described_reference_numerals(
        spec_path.read_text(encoding='utf-8-sig')
    )
    if spec_nums is None:
      raise ValueError(
          f'--spec file has no DETAILED DESCRIPTION section: {spec_path}'
      )
    findings.extend(
        check_spec_numerals(_pdf_page_texts(pdf_path), *spec_nums)
    )
  return PdfValidationReport(
      path=str(pdf_path),
      pages=pages,
      pdf_version=meta.get('PDF version', ''),
      encrypted=meta.get('Encrypted', ''),
      findings=tuple(findings),
  )


def load_figures_from_inputs(
    input_paths: Sequence[pathlib.Path],
) -> list[FigureBlock]:
  """Loads FigureBlock entries from Markdown or `.dot` input files."""
  figures: list[FigureBlock] = []
  for path in input_paths:
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() in {'.dot', '.gv'}:
      label = _extract_leading_fig_label(text) or f'FIG. {len(figures) + 1}'
      figures.append(FigureBlock(label=label, kind='dot', source=text))
    else:
      figures.extend(extract_figures_from_markdown(text))
  return figures


def _described_labels(
    input_paths: Sequence[pathlib.Path],
    spec_path: pathlib.Path | None = None,
) -> list[str] | None:
  """Collects described FIG. labels from spec_path or Markdown inputs."""
  sources = [spec_path] if spec_path is not None else list(input_paths)
  described: list[str] | None = None
  for path in sources:
    if path.suffix.lower() in {'.dot', '.gv'}:
      continue
    labels = described_figure_labels(path.read_text(encoding='utf-8-sig'))
    if labels is not None:
      described = list(dict.fromkeys((described or []) + labels))
  return described


def _described_spec_numerals(
    input_paths: Sequence[pathlib.Path],
    spec_path: pathlib.Path | None = None,
) -> tuple[set[str], set[str]] | None:
  """Collects DETAILED DESCRIPTION numerals from spec_path or Markdown input."""
  if spec_path is not None:
    res = described_reference_numerals(
        spec_path.read_text(encoding='utf-8-sig')
    )
    if res is None:
      raise ValueError(
          f'--spec file has no DETAILED DESCRIPTION section: {spec_path}'
      )
    return res
  spec_refnums: set[str] = set()
  all_described: set[str] = set()
  found_any = False
  for path in input_paths:
    if path.suffix.lower() in {'.dot', '.gv'}:
      continue
    res = described_reference_numerals(path.read_text(encoding='utf-8-sig'))
    if res is not None:
      found_any = True
      spec_refnums.update(res[0])
      all_described.update(res[1])
  return (spec_refnums, all_described) if found_any else None


def _label_font_sizes(node: object) -> list[float]:
  """Collects the font size of every text run in `dot -Tjson` output."""
  sizes: list[float] = []
  if isinstance(node, list):
    for item in node:
      sizes.extend(_label_font_sizes(item))
  elif isinstance(node, dict):
    for key, value in node.items():
      if not (key.endswith('draw_') and isinstance(value, list)):
        sizes.extend(_label_font_sizes(value))
        continue
      size = 14.0
      for op in value:
        if not isinstance(op, dict):
          continue
        if op.get('op') == 'F':
          size = float(op.get('size', size))
        elif op.get('op') == 'T' and str(op.get('text', '')).strip():
          sizes.append(size)
  return sizes


def _pdf_page_size(pdf_path: pathlib.Path) -> tuple[float, float]:
  """Returns the (width, height) in bp of the first page of a PDF."""
  info = _run_tool('pdfinfo', [str(pdf_path)]).stdout
  for line in info.splitlines():
    match = _PDFINFO_SIZE_RE.match(line.strip())
    if match:
      return float(match.group(1)), float(match.group(2))
  raise ValueError(f'pdfinfo reports no page size for {pdf_path.name}')


def _render_variant(
    engine: str,
    source: str,
    stem: str,
    tmp_path: pathlib.Path,
) -> tuple[float, float, float]:
  """Renders one layout variant to `<stem>.pdf` in `tmp_path`.

  Args:
    engine: `'dot'` for Graphviz DOT or `'tex'` for LaTeX line art.
    source: DOT or LaTeX source.
    stem: Output file name without suffix.
    tmp_path: Working directory.

  Returns:
    (width bp, height bp, smallest label font size in pt) of the figure.

  Raises:
    subprocess.CalledProcessError: If the render tool fails.
  """
  pdf_file = tmp_path / f'{stem}.pdf'
  if engine == 'tex':
    (tmp_path / f'{stem}.tex').write_text(source, encoding='utf-8')
    _run_tool(
        'pdflatex',
        ['-interaction=nonstopmode', '-halt-on-error', f'{stem}.tex'],
        cwd=str(tmp_path),
    )
    font_pt = float(_BASE_FONT_PT)
  else:
    dot_file = tmp_path / f'{stem}.dot'
    json_file = tmp_path / f'{stem}.json'
    dot_file.write_text(source, encoding='utf-8')
    _run_tool('dot', [
        '-Tpdf', '-o', str(pdf_file), '-Tjson', '-o', str(json_file),
        str(dot_file),
    ])
    layout = json.loads(json_file.read_text(encoding='utf-8'))
    font_pt = min(_label_font_sizes(layout), default=float(_BASE_FONT_PT))
  width, height = _pdf_page_size(pdf_file)
  return width, height, font_pt


def _fit_figure(
    drawing: _Drawing,
    stem: str,
    tmp_path: pathlib.Path,
    area: tuple[float, float],
) -> _Rendered:
  """Renders layout variants until the label text prints at legal height.

  Args:
    drawing: Figure with its layout variants, the one as written first.
    stem: File name stem for the rendered files.
    tmp_path: Working directory.
    area: (width, height) in bp that the figure may fill on the sheet.

  Returns:
    The first variant whose capital letters print at least 0.32 cm high
    (37 CFR 1.84(p)(3)); if none does, the figure as written.

  Raises:
    subprocess.CalledProcessError: If the render tool fails.
  """
  as_written: _Rendered | None = None
  tried: set[str] = set()
  for idx, (note, source) in enumerate(drawing.variants):
    if source in tried:
      continue
    tried.add(source)
    name = f'{stem}_v{idx}'
    width, height, font_pt = _render_variant(
        drawing.engine, source, name, tmp_path
    )
    scale = min(1.0, area[0] / width, area[1] / height)
    scale = math.floor(scale * 10000) / 10000
    char_cm = font_pt * scale * _CAP_HEIGHT_EM * 2.54 / 72
    item = _Rendered(f'{name}.pdf', scale, font_pt, char_cm, note)
    if char_cm >= _MIN_CHAR_HEIGHT_CM:
      return item
    as_written = as_written or item
  assert as_written is not None
  return as_written


def _scale_findings(label: str, item: _Rendered) -> list[PdfFinding]:
  """Reports text below 0.32 cm and layouts changed to avoid it."""
  if item.char_cm < _MIN_CHAR_HEIGHT_CM:
    return [PdfFinding(
        'ERROR', 'FIG-TEXT-HEIGHT',
        f'{label}: label text ({item.font_pt:g} pt, figure scaled to '
        f'{item.scale:.0%} to fit the sheet) would print {item.char_cm:.3f} '
        f'cm high; 37 CFR 1.84(p)(3) requires at least '
        f'{_MIN_CHAR_HEIGHT_CM} cm, also after the tighter, turned, and '
        'wrapped layouts were tried. A Letter sheet holds about eleven '
        'one-line boxes down a column and about three boxes of 20-character '
        'labels side by side (five when each label line has at most 10 '
        'characters). To fix it: shorten the labels, break a label with '
        '<br/>, put fewer boxes side by side, or split the figure into '
        f'several figures; keep any DOT fontsize at {_BASE_FONT_PT} or '
        'more.',
    )]
  if item.note:
    return [PdfFinding(
        'WARNING', 'FIG-LAYOUT-CHANGED',
        f'{label}: {item.note} so that label text prints at least '
        f'{_MIN_CHAR_HEIGHT_CM} cm high; check the sheet, or change the '
        'source to match.',
    )]
  return []


def _tool_failure(err: subprocess.CalledProcessError) -> str:
  """Summarizes the output of a failed render tool in one line."""
  stdout = err.stdout or ''
  text = (err.stderr or '').strip() or stdout.strip()
  lines = [ln for ln in stdout.splitlines() if ln.startswith('!')]
  lines = lines or [ln.strip() for ln in text.splitlines() if ln.strip()]
  return ' '.join(lines[:2])[:300] if lines else str(err)


def _render_figures(
    figures: Sequence[FigureBlock],
    drawings: Sequence[_Drawing],
    tmp_path: pathlib.Path,
    page_size: str,
    findings: list[PdfFinding],
) -> list[_Rendered] | None:
  """Renders every figure and appends its findings.

  Args:
    figures: Figure blocks in sheet order.
    drawings: Renderable form of each figure.
    tmp_path: Working directory.
    page_size: `'letter'` or `'a4'`.
    findings: List that receives WARNING and ERROR findings.

  Returns:
    One rendered figure per sheet, or None when a figure failed to render.
  """
  area = _text_area_bp(page_size)
  rendered: list[_Rendered] = []
  for idx, (fig, drawing) in enumerate(zip(figures, drawings), start=1):
    for warning in drawing.warnings:
      findings.append(
          PdfFinding('WARNING', 'FIG-NOT-EXACT', f'{fig.label}: {warning}.')
      )
    try:
      item = _fit_figure(drawing, f'fig_{idx}', tmp_path, area)
    except subprocess.CalledProcessError as err:
      tool = 'pdflatex' if drawing.engine == 'tex' else 'dot'
      findings.append(PdfFinding(
          'ERROR', 'FIG-RENDER',
          f'{fig.label}: {tool} cannot render the figure: '
          f'{_tool_failure(err)}',
      ))
      continue
    rendered.append(item)
    findings.extend(_scale_findings(fig.label, item))
  return rendered if len(rendered) == len(figures) else None


def _assemble_sheets(
    tmp_path: pathlib.Path,
    rendered: Sequence[_Rendered],
    labels: Sequence[str],
    page_size: str,
    omit_single_fig_label: bool,
) -> pathlib.Path:
  """Lays the figures out on sheets and flattens them to PDF 1.4."""
  tex_source = _build_sheets_tex(
      [item.pdf_name for item in rendered],
      labels,
      page_size=page_size,
      omit_single_fig_label=omit_single_fig_label,
      scales=[item.scale for item in rendered],
  )
  (tmp_path / 'sheets.tex').write_text(tex_source, encoding='utf-8')
  _run_tool(
      'pdflatex',
      ['-interaction=nonstopmode', '-halt-on-error', 'sheets.tex'],
      cwd=str(tmp_path),
  )
  flat_pdf = tmp_path / 'drawings_pdf14.pdf'
  _run_tool('gs', [
      '-sDEVICE=pdfwrite',
      '-dCompatibilityLevel=1.4',
      '-dNOPAUSE',
      '-dBATCH',
      '-dQUIET',
      '-dEmbedAllFonts=true',
      '-dSubsetFonts=true',
      f'-sOutputFile={flat_pdf}',
      str(tmp_path / 'sheets.pdf'),
  ])
  return flat_pdf


def _deliver(
    built_pdf: pathlib.Path,
    output_path: pathlib.Path,
    report: PdfValidationReport,
    findings: Sequence[PdfFinding],
) -> PdfValidationReport:
  """Moves the built PDF into place, or aside when it has an ERROR.

  The PDF is first copied next to the output and then renamed, so the
  output path never holds a partial file. With an ERROR finding the output
  path is left untouched and the PDF is kept as `<stem>.rejected.pdf` for
  inspection.

  Args:
    built_pdf: Finished PDF in the working directory.
    output_path: Path requested with `-o`.
    report: Validation report of `built_pdf`.
    findings: All findings of the build, including those in `report`.

  Returns:
    The report for `output_path` with all findings.
  """
  rejected = output_path.with_name(output_path.stem + '.rejected.pdf')
  failed = any(finding.severity == 'ERROR' for finding in findings)
  output_path.parent.mkdir(parents=True, exist_ok=True)
  staging = output_path.with_name(f'.{output_path.name}.{os.getpid()}.tmp')
  shutil.copyfile(built_pdf, staging)
  os.replace(staging, rejected if failed else output_path)
  if not failed:
    rejected.unlink(missing_ok=True)
  return dataclasses.replace(
      report,
      path=str(output_path),
      findings=tuple(findings),
      output_written=not failed,
      rejected_path=str(rejected) if failed else '',
  )


def build_drawings_pdf(
    input_paths: Sequence[pathlib.Path],
    output_path: pathlib.Path,
    *,
    page_size: str = 'letter',
    omit_single_fig_label: bool = True,
    spec_path: pathlib.Path | None = None,
) -> PdfValidationReport:
  """Builds and validates a formal 37 CFR 1.84 `drawings.pdf` file.

  Args:
    input_paths: Sequence of Stage 2 `.md` or `.dot` input files.
    output_path: Destination PDF path. It is written only when the build
      has no ERROR finding.
    page_size: `'letter'` (default) or `'a4'`.
    omit_single_fig_label: Leave the view of a one-figure application
      unlabeled, as 37 CFR 1.84(u)(1) requires (default). False prints
      `FIG. 1` on the single sheet.
    spec_path: Optional Stage 2 Markdown specification for 37 CFR 1.84(p)(5)
      reference-numeral cross-checking (inferred from `.md` inputs when None).

  Returns:
    PdfValidationReport with the PDF checks and the figure checks. When
    `output_written` is False, `rejected_path` names the PDF kept for
    inspection, or is empty when no PDF could be built.

  Raises:
    ValueError: If no diagram blocks are found or `--spec` lacks a description.
    MissingToolError: If a required external program is not on PATH.
    subprocess.CalledProcessError: If `pdflatex` or `gs` fails on the sheets.
  """
  _require_tools(_BUILD_TOOLS)
  figures = load_figures_from_inputs(input_paths)
  if not figures:
    raise ValueError(
        'No ```mermaid or ```dot diagram blocks found in input file(s).'
    )
  spec_nums = _described_spec_numerals(input_paths, spec_path)
  labels = [fig.label for fig in figures]
  described = _described_labels(input_paths, spec_path)
  single = len(figures) == 1
  if single and omit_single_fig_label and not described:
    # 'The figure is a block diagram ...' names no FIG. label to compare.
    findings = check_figure_labels(labels, None)
  else:
    findings = check_figure_labels(labels, described)
  if single and omit_single_fig_label and described:
    findings.append(PdfFinding(
        'WARNING', 'FIG-SINGLE-LABEL',
        f'The application has one figure, so the sheet carries no '
        f'"{labels[0]}" label (37 CFR 1.84(u)(1)), but the description '
        f'names {", ".join(described)}. Refer to "the figure" in the '
        'description, or pass --keep-single-fig-label to print the label.',
    ))
  elif single and not omit_single_fig_label:
    findings.append(PdfFinding(
        'WARNING', 'FIG-SINGLE-LABEL',
        f'The single sheet is labeled "{labels[0]}" on request; a single '
        'view must not be numbered and "FIG." must not appear (37 CFR '
        '1.84(u)(1)).',
    ))
  drawings: list[_Drawing] = []
  for fig in figures:
    try:
      drawings.append(_figure_drawing(fig))
    except DiagramError as err:
      findings.extend(
          PdfFinding('ERROR', 'FIG-SYNTAX', f'{fig.label}: {problem}.')
          for problem in err.problems
      )
  unbuilt = PdfValidationReport(str(output_path), 0, '', '', (), False)
  if len(drawings) < len(figures):
    return dataclasses.replace(unbuilt, findings=tuple(findings))

  with tempfile.TemporaryDirectory() as tmp_dir:
    tmp_path = pathlib.Path(tmp_dir)
    rendered = _render_figures(
        figures, drawings, tmp_path, page_size, findings
    )
    if rendered is None:
      return dataclasses.replace(unbuilt, findings=tuple(findings))
    built_pdf = _assemble_sheets(
        tmp_path, rendered, labels, page_size, omit_single_fig_label
    )
    report = validate_pdf(built_pdf, drawings=True, built=True)
    findings.extend(report.findings)
    show_labels = not (len(figures) == 1 and omit_single_fig_label)
    page_texts = _pdf_page_texts(built_pdf)
    findings.extend(check_sheet_text(
        page_texts, figures, show_labels=show_labels
    ))
    if spec_nums is not None:
      findings.extend(check_spec_numerals(page_texts, *spec_nums))
    return _deliver(built_pdf, output_path, report, findings)


def _format_report(report: PdfValidationReport, *, as_json: bool) -> str:
  """Formats a PdfValidationReport as plain text or indented JSON."""
  errors = sum(1 for f in report.findings if f.severity == 'ERROR')
  warnings = sum(1 for f in report.findings if f.severity == 'WARNING')
  if as_json:
    payload = {
        'path': report.path,
        'pages': report.pages,
        'pdf_version': report.pdf_version,
        'encrypted': report.encrypted,
        'output_written': report.output_written,
        'rejected_path': report.rejected_path,
        'error_count': errors,
        'warning_count': warnings,
        'findings': [dataclasses.asdict(f) for f in report.findings],
    }
    return json.dumps(payload, indent=2)

  header = (
      f'build_drawings_pdf: {pathlib.Path(report.path).name} '
      f'(pages={report.pages}, pdf={report.pdf_version}) -> '
      f'{errors} ERROR, {warnings} WARNING'
  )
  lines = [header]
  for finding in report.findings:
    lines.append(f'  [{finding.severity}] {finding.code}: {finding.message}')
  if not report.output_written:
    if report.rejected_path:
      detail = f'the rejected PDF is kept as {report.rejected_path}'
    else:
      detail = 'no PDF was built'
    lines.append(f'  Output NOT written: {report.path} ({detail}).')
  return '\n'.join(lines)


def _build_parser() -> argparse.ArgumentParser:
  """Constructs the command-line argument parser."""
  parser = argparse.ArgumentParser(
      description=(
          'Build formal 37 CFR 1.84 drawings.pdf from Stage 2 Markdown / DOT '
          'or validate existing PDFs for USPTO Patent Center upload.'
      )
  )
  parser.add_argument(
      'inputs',
      nargs='+',
      type=pathlib.Path,
      help='Input .md/.dot file(s) to render, or PDF file for --validate-only.',
  )
  parser.add_argument(
      '-o',
      '--output',
      type=pathlib.Path,
      default=pathlib.Path('drawings.pdf'),
      help=(
          'Output drawings PDF path in build mode (default: drawings.pdf). '
          'Written only when the build has no ERROR; otherwise the PDF is '
          'kept as <name>.rejected.pdf.'
      ),
  )
  parser.add_argument(
      '--page-size',
      choices=('letter', 'a4'),
      default='letter',
      help='Sheet size in build mode: letter (default) or a4.',
  )
  parser.add_argument(
      '--keep-single-fig-label',
      action='store_true',
      help=(
          'Print the FIG. 1 label on the sheet of a one-figure application. '
          'By default a single view carries no label (37 CFR 1.84(u)(1)).'
      ),
  )
  parser.add_argument(
      '--omit-single-fig-label',
      action='store_true',
      help='Deprecated: this is the default. Accepted and ignored.',
  )
  parser.add_argument(
      '--validate-only',
      action='store_true',
      help='Validate an existing PDF file without building drawings.',
  )
  parser.add_argument(
      '--drawings',
      action='store_true',
      help=(
          'In --validate-only, also check for color and gray: raster images '
          'and Ghostscript ink coverage of every page.'
      ),
  )
  parser.add_argument(
      '--spec',
      type=pathlib.Path,
      default=None,
      help=(
          'Stage 2 Markdown specification for 37 CFR 1.84(p)(5) reference-'
          'numeral cross-checking against rendered PDF sheets (inferred from '
          'Markdown inputs in build mode; optional in --validate-only or .dot '
          'build mode).'
      ),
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
  return parser


def _argument_error(args: argparse.Namespace) -> str:
  """Returns a message for unusable CLI arguments, or '' when they are fine."""
  for input_path in args.inputs:
    if not input_path.is_file():
      return f'input file not found: {input_path}'
  if args.spec is not None and not args.spec.is_file():
    return f'--spec file not found: {args.spec}'
  if args.validate_only:
    if len(args.inputs) != 1:
      return '--validate-only accepts exactly one PDF file.'
    return ''
  target = args.output.resolve()
  for input_path in args.inputs:
    if input_path.resolve() == target:
      return f'output {args.output} would overwrite the input file.'
  return ''


def main(argv: Sequence[str] | None = None) -> int:
  """CLI entry point."""
  args = _build_parser().parse_args(argv)
  problem = _argument_error(args)
  if problem:
    print(f'Error: {problem}', file=sys.stderr)
    return 2

  try:
    if args.validate_only:
      tools = (
          _VALIDATE_TOOLS
          + (('gs',) if args.drawings else ())
          + (('pdftotext',) if args.spec is not None else ())
      )
      _require_tools(tools)
      report = validate_pdf(
          args.inputs[0], drawings=args.drawings, spec_path=args.spec
      )
    else:
      report = build_drawings_pdf(
          args.inputs,
          args.output,
          page_size=args.page_size,
          omit_single_fig_label=not args.keep_single_fig_label,
          spec_path=args.spec,
      )
  except (MissingToolError, OSError, ValueError) as err:
    print(f'Error: {err}', file=sys.stderr)
    return 2
  except subprocess.CalledProcessError as err:
    print(
        f'Render/validation tool failed: {_tool_failure(err)}',
        file=sys.stderr,
    )
    return 1
  except subprocess.TimeoutExpired as err:
    print(f'Render/validation tool timed out: {err}', file=sys.stderr)
    return 1

  print(_format_report(report, as_json=args.json))
  has_error = any(f.severity == 'ERROR' for f in report.findings)
  has_warning = any(f.severity == 'WARNING' for f in report.findings)
  if has_error or (args.strict and has_warning):
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
