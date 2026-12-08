#!/usr/bin/env -S python3 -P -B
"""Mechanical checker for the law currency log of the writing-patents skill.

The log records which legal rules the skill relies on, when each was checked
against a primary text, and how. It is split over one or more Markdown files
(`references/law_currency.md` and its further parts); pass them all in one
run. Every top-level bullet under a level-2 heading is an entry, except under
a heading that starts with "How to use". An entry has this shape; field order
is free and a topic or value may wrap onto indented continuation lines:

  * **{Topic}:**
    * State: {the rule as recorded in the skill}
    * Source: {citation and, where known, the domain or URL}
    * Checked: {YYYY-MM-DD | Unknown}
    * Check kind: {Read in full | Read by reader agent | Web search |
      Not verified}
    * Volatile: {Yes | No}
    * Re-check when: {trigger}

Findings (each names its log file):
  ERROR    Malformed topic, top-level bullet that is not an entry, missing,
           empty, duplicate, or unknown field, bad value, a `Checked:` date
           in the future, or a log file without entries.
  WARNING  `Checked: Unknown` or `Check kind: Not verified` (relied on but
           not verified), any other field set to `Unknown`, a volatile entry
           older than --max-age-days (stale), or an entry whose check kind
           disagrees with a section heading that starts with "Not verified".
  INFO     With --references-dir: a citation (`37 CFR 1.xxx`,
           `35 U.S.C. § nnn`, `MPEP § nnnn`, `PCT Rule nn`) used in another
           reference file, or in `SKILL.md` one level up, that no log entry
           names in its topic, `State:`, or `Source:` (cited but not logged).
           The entries of all log files count together, and no log file is
           scanned as a reference. A logged CFR or U.S.C. section or PCT rule
           also covers its paragraphs: `37 CFR 1.84` covers `37 CFR
           1.84(a)(1)`, but `37 CFR 1.17(v)` does not cover `37 CFR 1.17(w)`.
           MPEP sections match exactly: `MPEP § 714` does not cover `MPEP §
           714.02`. A logged range (`MPEP §§ 818-818.02(d)`) covers the
           provisions between its ends.

Exit codes:
  0  No ERROR finding (and no WARNING finding under --strict).
  1  At least one ERROR (or WARNING under --strict).
  2  Unreadable input or CLI argument error.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Sequence
import dataclasses
import datetime
import json
import pathlib
import re
import sys

FIELD_NAMES = (
    'State',
    'Source',
    'Checked',
    'Check kind',
    'Volatile',
    'Re-check when',
)
FREE_TEXT_FIELDS = ('State', 'Source', 'Re-check when')
# Fields whose citations count as logged; a re-check trigger names what to
# watch, not what was read.
CITED_FIELDS = ('State', 'Source')
CHECK_KINDS = (
    'Read in full',
    'Read by reader agent',
    'Web search',
    'Not verified',
)
VOLATILE_VALUES = ('Yes', 'No')
UNKNOWN = 'Unknown'
NOT_VERIFIED = 'Not verified'
DEFAULT_MAX_AGE_DAYS = 183
MAX_RANGE_EXPANSION = 10

_HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*$')
_BULLET_RE = re.compile(r'^(\s*)[*+-]\s+(.*)$')
_FIELD_RE = re.compile(r'^([A-Za-z][A-Za-z -]{0,30}?)\s*:\s*(.*)$')
_FENCE_RE = re.compile(r'^[ \t]*(`{3,}|~{3,})(.*)$')
_TOPIC_RE = re.compile(r'\*\*(.+?)\*\*(.*)', re.DOTALL)
_DATE_RE = re.compile(r'\d{4}-\d{2}-\d{2}')
_FIELD_BY_KEY = {name.casefold(): name for name in FIELD_NAMES}


@dataclasses.dataclass(frozen=True)
class Finding:
  """One checker finding."""

  severity: str  # ERROR, WARNING, or INFO.
  code: str
  file: str  # Name of the log file; '' when not applicable.
  line: int  # 1-based line of the entry or bullet; 0 when not applicable.
  topic: str
  message: str


@dataclasses.dataclass
class Entry:
  """One log entry as parsed, plus the facts the checks derive from it."""

  line: int
  section: str
  file: str = ''
  topic_parts: list[str] = dataclasses.field(default_factory=list)
  field_parts: dict[str, list[str]] = dataclasses.field(default_factory=dict)
  topic: str = ''
  age_days: int | None = None
  unverified: str = ''
  stale: bool = False

  def value(self, name: str) -> str | None:
    """Returns the joined text of a field, or None when it is absent."""
    parts = self.field_parts.get(name)
    return None if parts is None else _join(parts)

  def cited_text(self) -> str:
    """Returns the topic, `State:`, and `Source:` as one string."""
    values = [self.value(name) or '' for name in CITED_FIELDS]
    return ' '.join([_join(self.topic_parts)] + values)


@dataclasses.dataclass(frozen=True)
class Citation:
  """A legal citation split into provision and paragraph tokens."""

  kind: str  # cfr, usc, mpep, or pct.
  tokens: tuple[str, ...]
  # Set on the first end of a range that was not expanded: its last end.
  upto: tuple[str, ...] = ()

  def label(self) -> str:
    """Returns the canonical text, for example `37 CFR 1.84(a)`."""
    return _KINDS[self.kind].label + ''.join(self.tokens)


@dataclasses.dataclass(frozen=True)
class Gap:
  """A provision cited in the skill that no log entry names."""

  citation: str
  forms: tuple[str, ...]
  files: tuple[str, ...]
  mentions: int


@dataclasses.dataclass
class Report:
  """Everything one run of the checker found."""

  paths: list[pathlib.Path]
  today: datetime.date
  max_age_days: int
  entries: list[Entry]
  findings: list[Finding]
  gaps: list[Gap]

  def count(self, severity: str) -> int:
    """Returns the number of findings with the given severity."""
    return sum(1 for f in self.findings if f.severity == severity)


def _join(parts: Sequence[str]) -> str:
  """Joins wrapped lines into one space-separated string."""
  return ' '.join(part.strip() for part in parts if part.strip())


def _clean(value: str) -> str:
  """Strips code-span backticks and a final period from a short value."""
  return value.strip().strip('`').strip().rstrip('.').strip()


def _is_unknown(value: str | None) -> bool:
  """Returns True when a field value is the literal `Unknown`."""
  return value is not None and _clean(value).casefold() == UNKNOWN.casefold()


def _match_choice(value: str, choices: Sequence[str]) -> str | None:
  """Returns the choice equal to the value ignoring case, or None."""
  key = _clean(value).casefold()
  for choice in choices:
    if choice.casefold() == key:
      return choice
  return None


def _parse_date(value: str) -> datetime.date | None:
  """Parses exactly one YYYY-MM-DD date; returns None for anything else."""
  if not _DATE_RE.fullmatch(value):
    return None
  try:
    return datetime.date.fromisoformat(value)
  except ValueError:
    return None


def _split_topic(raw: str) -> tuple[str, str]:
  """Returns the topic text and a problem description (empty when fine)."""
  match = _TOPIC_RE.fullmatch(raw.strip())
  if not match:
    topic = raw.replace('*', '').strip().rstrip(':').strip()
    return topic, 'topic must be bold and closed: `* **Topic:**`'
  topic = match.group(1).strip().rstrip(':').strip()
  rest = match.group(2).strip().lstrip(':').strip()
  if not topic:
    return topic, 'topic is empty'
  if rest:
    return topic, 'text after the bold topic; move it into `State:`'
  return topic, ''


def parse_log(text: str, file: str = '') -> tuple[list[Entry], list[Finding]]:
  """Parses one log file into entries and structural findings.

  Args:
    text: The Markdown text of the log file.
    file: The file name recorded on each entry and finding.

  Returns:
    The entries in file order and the ERROR findings about structure: a
    top-level bullet that is not an entry, an unknown field label, or a
    duplicate field.
  """
  entries: list[Entry] = []
  findings: list[Finding] = []
  section = ''
  in_entries = False
  fence_char = ''
  fence_len = 0
  entry: Entry | None = None
  target: list[str] | None = None
  field_indent: int | None = None

  def error(code: str, line: int, message: str) -> None:
    topic = _split_topic(_join(entry.topic_parts))[0] if entry else ''
    findings.append(Finding('ERROR', code, file, line, topic, message))

  for number, raw in enumerate(text.splitlines(), 1):
    line = raw.rstrip()
    if fence_char:
      stripped = line.strip()
      if (
          stripped.startswith(fence_char * fence_len)
          and not stripped.strip(fence_char)
      ):
        fence_char = ''
        fence_len = 0
      continue
    fence_match = _FENCE_RE.match(line)
    if fence_match:
      marker = fence_match.group(1)
      info = fence_match.group(2)
      if marker[0] != '`' or '`' not in info:
        fence_char = marker[0]
        fence_len = len(marker)
        continue
    heading = _HEADING_RE.match(line)
    if heading:
      entry = target = None
      if len(heading.group(1)) <= 2:
        section = heading.group(2).strip()
        in_entries = len(heading.group(1)) == 2 and not (
            section.casefold().startswith('how to use')
        )
      continue
    if not in_entries or not line.strip():
      continue
    bullet = _BULLET_RE.match(line)
    if bullet and not bullet.group(1):
      body = bullet.group(2)
      field_indent = None
      if body.startswith('**'):
        entry = Entry(number, section, file, topic_parts=[body])
        entries.append(entry)
        target = entry.topic_parts
      else:
        entry = target = None
        error(
            'bullet-not-entry',
            number,
            'top-level bullet is not an entry; start it with `* **Topic:**`',
        )
      continue
    if entry is None:
      continue
    if not bullet:
      if line[0].isspace():
        if target is not None:
          target.append(line)
      else:
        entry = target = None  # Unindented prose ends the entry.
      continue
    indent = len(bullet.group(1).expandtabs(4))
    if field_indent is None:
      field_indent = indent
    if indent > field_indent and target is not None:
      target.append(bullet.group(2))  # A sub-bullet inside a field value.
      continue
    field = _FIELD_RE.match(bullet.group(2))
    label = ' '.join(field.group(1).split()) if field else ''
    name = _FIELD_BY_KEY.get(label.casefold())
    target = None
    if name is None:
      shown = f'`{label}:`' if label else 'a bullet without `Field: value`'
      error(
          'unknown-field',
          number,
          f'unknown field {shown}; allowed: ' + ', '.join(FIELD_NAMES),
      )
    elif name in entry.field_parts:
      error('duplicate-field', number, f'`{name}:` appears more than once')
    else:
      target = entry.field_parts.setdefault(name, [field.group(2) or ''])
  return entries, findings


def check_entry(
    entry: Entry, today: datetime.date, max_age_days: int
) -> list[Finding]:
  """Validates one entry and records its age and verification state.

  Args:
    entry: The entry to check; `topic`, `age_days`, `unverified`, and `stale`
      are filled in.
    today: The date against which age and future dates are computed.
    max_age_days: A volatile entry older than this many days is stale.

  Returns:
    The findings for this entry.
  """
  findings: list[Finding] = []
  entry.topic, problem = _split_topic(_join(entry.topic_parts))

  def add(severity: str, code: str, message: str) -> None:
    findings.append(
        Finding(severity, code, entry.file, entry.line, entry.topic, message)
    )

  if problem:
    add('ERROR', 'bad-topic', problem)
  values: dict[str, str] = {}
  for name in FIELD_NAMES:
    value = entry.value(name)
    if value is None:
      add('ERROR', 'missing-field', f'missing `{name}:` field')
    elif not value:
      add('ERROR', 'empty-field', f'`{name}:` has no value')
    else:
      values[name] = value
  for name in FREE_TEXT_FIELDS:
    if _is_unknown(values.get(name)):
      add('WARNING', 'unknown-value', f'`{name}:` is {UNKNOWN}')

  reasons: list[str] = []
  checked: datetime.date | None = None
  if _is_unknown(values.get('Checked')):
    reasons.append(f'Checked: {UNKNOWN}')
  elif 'Checked' in values:
    checked = _parse_date(_clean(values['Checked']))
    if checked is None:
      add(
          'ERROR',
          'bad-date',
          f'`Checked:` must be one YYYY-MM-DD date or {UNKNOWN}, got '
          f'"{values["Checked"]}"',
      )
    elif checked > today:
      add(
          'ERROR',
          'future-date',
          f'`Checked:` date {checked} is after today ({today})',
      )
      checked = None

  kind: str | None = None
  if _is_unknown(values.get('Check kind')):
    reasons.append(f'Check kind: {UNKNOWN}')
  elif 'Check kind' in values:
    kind = _match_choice(values['Check kind'], CHECK_KINDS)
    if kind is None:
      add(
          'ERROR',
          'bad-check-kind',
          f'`Check kind:` must be one of {", ".join(CHECK_KINDS)}; got '
          f'"{values["Check kind"]}"',
      )
    elif kind == NOT_VERIFIED:
      reasons.append(f'Check kind: {NOT_VERIFIED}')
  if reasons:
    entry.unverified = '; '.join(reasons)
    add(
        'WARNING',
        'not-verified',
        f'relied on but not verified ({entry.unverified})',
    )

  volatile = False
  if _is_unknown(values.get('Volatile')):
    volatile = True  # Unknown volatility is treated as volatile.
    add('WARNING', 'unknown-value', f'`Volatile:` is {UNKNOWN}')
  elif 'Volatile' in values:
    choice = _match_choice(values['Volatile'], VOLATILE_VALUES)
    if choice is None:
      add(
          'ERROR',
          'bad-volatile',
          '`Volatile:` must be Yes or No with no qualifier; got '
          f'"{values["Volatile"]}"',
      )
    volatile = choice == 'Yes'

  if checked is not None:
    entry.age_days = (today - checked).days
    if volatile and entry.age_days > max_age_days:
      entry.stale = True
      add(
          'WARNING',
          'stale',
          f'checked {checked}, {entry.age_days} days old (maximum '
          f'{max_age_days})',
      )

  in_unverified_section = entry.section.casefold().startswith(
      NOT_VERIFIED.casefold()
  )
  if kind is not None and in_unverified_section != (kind == NOT_VERIFIED):
    add(
        'WARNING',
        'section-mismatch',
        f'`Check kind: {kind}` does not match section "{entry.section}"',
    )
  return findings


# Citation scanning.


@dataclasses.dataclass(frozen=True)
class _Kind:
  """How one family of citations is written."""

  label: str
  prefix: re.Pattern[str]
  head: re.Pattern[str]  # The provision number that follows the prefix.
  plural: str  # Prefix group value that announces a list ('' = always).


_KINDS = {
    'cfr': _Kind(
        '37 CFR ',
        re.compile(r'\b37 ?C\.?F\.?R\.? ?(§*) ?(?=\d)'),
        re.compile(r'\d+\.\d+'),
        '',
    ),
    'usc': _Kind(
        '35 U.S.C. § ',
        re.compile(r'\b35 ?U\.?S\.?C\.? ?(§*) ?(?=\d)'),
        re.compile(r'\d+'),
        '§§',
    ),
    'mpep': _Kind(
        'MPEP § ',
        re.compile(r'\bMPEP ?(§*) ?(?=\d)'),
        re.compile(r'\d+'),
        '§§',
    ),
    'pct': _Kind(
        'PCT Rule ',
        re.compile(r'\bPCT Rule(s?) (?=\d)'),
        re.compile(r'\d+(?:bis|ter|quater|quinquies|sexies)?'),
        's',
    ),
}
_TAIL_RE = re.compile(r'\.\d+|\([A-Za-z0-9]{1,4}\)')
_PARENS_RE = re.compile(r', ?((?:\([A-Za-z0-9]{1,4}\))+)')
_RANGE_RE = re.compile(r'[-\u2013\u2014]| (?:to|through) ')
# `(b)-(h)` or `(1) to (4)` after a provision: a range of its paragraphs.
_PAREN_RANGE_RE = re.compile(
    r'(?:[-\u2013\u2014]| (?:to|through) )\(([a-z]|\d{1,2})\)'
)
_LIST_SEP_RE = re.compile(
    r'(?:, ?(?:and|or) |,? (?:and|or|&) |[,;] ?)(?:§+ ?)?'
)
# A number after a list separator is not a citation when one of these follows.
_NOT_AN_ITEM_RE = re.compile(
    r' ?(?:C\.?F\.?R|U\.?S\.?C|%|(?:months?|days?|years?|weeks?|percent|cm|mm'
    r'|inch|inches|pt|points?|dpi|claims?|pages?|sheets?|items?)\b)'
    r'|-\d{2}-\d{2}',
    re.IGNORECASE,
)
_LAST_NUMBER_RE = re.compile(r'^(.*?)(\d+)$', re.DOTALL)
_Item = tuple[tuple[str, ...], int]


def _match_item(kind: str, text: str, pos: int) -> _Item | None:
  """Matches one provision at pos; returns its tokens and the end offset."""
  head = _KINDS[kind].head.match(text, pos)
  if not head:
    return None
  tokens = [head.group(0)]
  end = head.end()
  while True:
    tail = _TAIL_RE.match(text, end)
    # A decimal part belongs to MPEP sections and PCT rules only, and only
    # directly after the number.
    if not tail or (
        tail.group(0).startswith('.')
        and (kind in ('cfr', 'usc') or len(tokens) > 1)
    ):
      break
    tokens.append(tail.group(0))
    end = tail.end()
  return tuple(tokens), end


def _next_item(kind: str, part: str, text: str, pos: int) -> _Item | None:
  """Matches a provision that continues a list or ends a range, or None."""
  item = _match_item(kind, text, pos)
  if item and _NOT_AN_ITEM_RE.match(text, item[1]):
    return None
  # A CFR list stays within one part: `37 CFR 1.84, 2.5 cm` is no list.
  if item and kind == 'cfr' and item[0][0].split('.')[0] != part:
    return None
  return item


def _expand_range(
    first: tuple[str, ...], last: tuple[str, ...]
) -> list[tuple[str, ...]] | None:
  """Expands `184-185` or `20.5-20.8`; returns None for other ranges."""
  if len(first) == len(last) and first[:-1] == last[:-1]:
    low = _LAST_NUMBER_RE.match(first[-1])
    high = _LAST_NUMBER_RE.match(last[-1])
    if low and high and low.group(1) == high.group(1):
      span = int(high.group(2)) - int(low.group(2))
      if 0 < span <= MAX_RANGE_EXPANSION:
        width = len(low.group(2))
        return [
            first[:-1] + (f'{low.group(1)}{number:0{width}d}',)
            for number in range(int(low.group(2)), int(high.group(2)) + 1)
        ]
  return None


def _expand_parens(tokens: tuple[str, ...], last: str) -> list[tuple[str, ...]]:
  """Returns the provisions after `tokens` in a range such as `(b)-(h)`."""
  first = tokens[-1][1:-1]
  names = [last]
  if first.isdigit() and last.isdigit():
    low, high = int(first), int(last)
    if 0 < high - low <= MAX_RANGE_EXPANSION:
      names = [str(number) for number in range(low + 1, high + 1)]
  elif len(first) == 1 and first.islower() and last.islower():
    low, high = ord(first), ord(last)
    if 0 < high - low <= MAX_RANGE_EXPANSION:
      names = [chr(code) for code in range(low + 1, high + 1)]
  return [tokens[:-1] + (f'({name})',) for name in names]


def _sibling(base: tuple[str, ...], parens: str) -> tuple[str, ...]:
  """Resolves `,(e)` after `1.116(b)(3)` to the tokens of `1.116(e)`."""
  added = tuple(_TAIL_RE.findall(parens))
  if re.fullmatch(r'\([a-z]\)', added[0]):
    stem = tuple(t for t in base if not t.startswith('('))
  elif base[-1].startswith('('):
    stem = base[:-1]
  else:
    stem = base
  return stem + added


def _normalize(text: str) -> str:
  """Removes code-span backticks and collapses all whitespace."""
  return ' '.join(text.replace('`', '').replace('\u00a0', ' ').split())


def extract_citations(text: str) -> Iterator[Citation]:
  """Yields each CFR, U.S.C., MPEP, and PCT Rule citation in the text.

  Lists (`37 CFR 1.97, 1.98`, `MPEP §§ 714.12, 714.13`, `PCT Rules 5, 6`),
  short ranges (`§§ 184-185`, `PCT Rules 19.1 to 19.4`), paragraph ranges
  (`1.121(b)-(h)`), and sibling paragraphs (`1.116(b)(3),(e)`) yield one
  citation per provision. A range that cannot be enumerated (`MPEP §§
  818-818.02(d)`) yields its two ends, the first with `upto` set. Citations
  wrapped across lines or split by backticks are joined first.

  Args:
    text: Markdown or plain text.

  Yields:
    One Citation per provision mentioned.
  """
  flat = _normalize(text)
  for kind, spec in _KINDS.items():
    for prefix in spec.prefix.finditer(flat):
      is_list = not spec.plural or prefix.group(1) == spec.plural
      item = _match_item(kind, flat, prefix.end())
      part = item[0][0].split('.')[0] if item else ''
      while item:
        tokens, pos = item
        dash = _RANGE_RE.match(flat, pos)
        last = _next_item(kind, part, flat, dash.end()) if dash else None
        if last:
          expanded = _expand_range(tokens, last[0])
          if expanded:
            for one in expanded:
              yield Citation(kind, one)
          else:
            yield Citation(kind, tokens, upto=last[0])
            yield Citation(kind, last[0])
          tokens, pos = last
        else:
          yield Citation(kind, tokens)
        while True:
          span = _PAREN_RANGE_RE.match(flat, pos)
          if span and tokens[-1].startswith('('):
            for one in _expand_parens(tokens, span.group(1)):
              yield Citation(kind, one)
            tokens = tokens[:-1] + (f'({span.group(1)})',)
            pos = span.end()
            continue
          parens = _PARENS_RE.match(flat, pos)
          if not parens:
            break
          tokens = _sibling(tokens, parens.group(1))
          pos = parens.end()
          yield Citation(kind, tokens)
        separator = _LIST_SEP_RE.match(flat, pos) if is_list else None
        item = separator and _next_item(kind, part, flat, separator.end())


def _sort_key(tokens: Sequence[str]) -> tuple[tuple[int, int, str], ...]:
  """Returns a key that orders provisions the way they are numbered."""
  key = []
  for token in tokens:
    for piece in re.findall(r'\d+|[A-Za-z]+', token):
      key.append((0, int(piece), '') if piece.isdigit() else (1, 0, piece))
  return tuple(key)


class _Logged:
  """The provisions that the log entries name."""

  def __init__(self, entries: Sequence[Entry]):
    self._exact: set[tuple[str, tuple[str, ...]]] = set()
    self._spans: list[tuple[str, tuple, tuple]] = []
    for entry in entries:
      for citation in extract_citations(entry.cited_text()):
        self._exact.add((citation.kind, citation.tokens))
        if citation.upto:
          self._spans.append((
              citation.kind,
              _sort_key(citation.tokens),
              _sort_key(citation.upto),
          ))

  def covers(self, citation: Citation) -> bool:
    """Returns True when a log entry names the provision or contains it."""
    full = len(citation.tokens)
    # An MPEP section is a text of its own, so only the same section counts.
    sizes = [full] if citation.kind == 'mpep' else range(1, full + 1)
    if any((citation.kind, citation.tokens[:n]) in self._exact for n in sizes):
      return True
    key = _sort_key(citation.tokens)
    return any(
        kind == citation.kind and low <= key <= high
        for kind, low, high in self._spans
    )


def _group_tokens(citation: Citation) -> tuple[str, ...]:
  """Returns the tokens of the provision under which a gap is reported."""
  if citation.kind in ('cfr', 'usc'):
    return citation.tokens[:1]
  if citation.kind == 'mpep':
    return citation.tokens
  keep = [citation.tokens[0]]
  for token in citation.tokens[1:]:
    if not token.startswith('.'):
      break
    keep.append(token)
  return tuple(keep)


def _reference_files(
    log_paths: Sequence[pathlib.Path], references_dir: pathlib.Path
) -> list[pathlib.Path]:
  """Lists the Markdown files to scan: the directory and `../SKILL.md`."""
  if not references_dir.is_dir():
    raise NotADirectoryError(f'not a directory: {references_dir}')
  logs = {path.resolve() for path in log_paths}
  files = [
      path
      for path in sorted(references_dir.glob('*.md'))
      if path.resolve() not in logs
  ]
  skill = references_dir.resolve().parent / 'SKILL.md'
  if skill.is_file() and skill not in logs:
    files.append(skill)
  return files


def scan_references(
    log_paths: Sequence[pathlib.Path],
    references_dir: pathlib.Path,
    entries: Sequence[Entry],
) -> list[Gap]:
  """Finds provisions cited in the skill that no log entry names.

  Args:
    log_paths: The log files; none of them is scanned as a reference.
    references_dir: Directory whose `*.md` files are scanned, together with
      `SKILL.md` in its parent directory when that file exists.
    entries: The parsed entries of all log files.

  Returns:
    One Gap per provision, most-mentioned first.

  Raises:
    OSError: The directory or one of its files cannot be read.
  """
  logged = _Logged(entries)
  groups: dict[tuple[str, tuple[str, ...]], dict[str, dict[str, int]]] = {}
  for path in _reference_files(log_paths, references_dir):
    for citation in extract_citations(path.read_text(encoding='utf-8')):
      if logged.covers(citation):
        continue
      key = (citation.kind, _group_tokens(citation))
      forms = groups.setdefault(key, {})
      files = forms.setdefault(citation.label(), {})
      files[path.name] = files.get(path.name, 0) + 1
  gaps = []
  for (kind, tokens), forms in groups.items():
    names = sorted({name for files in forms.values() for name in files})
    gaps.append(
        Gap(
            citation=Citation(kind, tokens).label(),
            forms=tuple(sorted(forms)),
            files=tuple(names),
            mentions=sum(sum(files.values()) for files in forms.values()),
        )
    )
  gaps.sort(key=lambda gap: (-gap.mentions, gap.citation))
  return gaps


def check_logs(
    paths: Sequence[pathlib.Path],
    today: datetime.date,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
    references_dir: pathlib.Path | None = None,
) -> Report:
  """Parses and checks the log files as one log.

  Args:
    paths: The files of the law currency log.
    today: The date against which entry age is computed.
    max_age_days: A volatile entry older than this many days is stale.
    references_dir: When set, also report citations used there (and in
      `SKILL.md` one level up) that no entry of any log file names.

  Returns:
    The report.

  Raises:
    OSError: An input file or directory cannot be read.
    UnicodeDecodeError: An input file is not UTF-8 text.
  """
  entries: list[Entry] = []
  findings: list[Finding] = []
  for path in paths:
    found, problems = parse_log(path.read_text(encoding='utf-8'), path.name)
    findings.extend(problems)
    if not found:
      findings.append(
          Finding(
              'ERROR',
              'no-entries',
              path.name,
              0,
              '',
              'the log file contains no entries',
          )
      )
    for entry in found:
      findings.extend(check_entry(entry, today, max_age_days))
    entries.extend(found)
  gaps: list[Gap] = []
  if references_dir is not None:
    gaps = scan_references(paths, references_dir, entries)
    for gap in gaps:
      findings.append(
          Finding(
              'INFO',
              'cited-not-logged',
              '',
              0,
              '',
              f'{gap.citation} cited but not logged: '
              + ', '.join(gap.files),
          )
      )
  return Report(list(paths), today, max_age_days, entries, findings, gaps)


def check_log(
    path: pathlib.Path,
    today: datetime.date,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
    references_dir: pathlib.Path | None = None,
) -> Report:
  """Checks a log that consists of one file; see check_logs."""
  return check_logs([path], today, max_age_days, references_dir)


def _section_counts(entries: Sequence[Entry]) -> list[tuple[str, str, int]]:
  """Counts entries per file and level-2 section, in input order."""
  counts: dict[tuple[str, str], int] = {}
  for entry in entries:
    key = (entry.file, entry.section)
    counts[key] = counts.get(key, 0) + 1
  return [(file, section, count) for (file, section), count in counts.items()]


def _to_json(report: Report) -> str:
  """Formats the report as JSON."""
  payload = {
      'files': [str(path) for path in report.paths],
      'today': report.today.isoformat(),
      'max_age_days': report.max_age_days,
      'entry_count': len(report.entries),
      'error_count': report.count('ERROR'),
      'warning_count': report.count('WARNING'),
      'info_count': report.count('INFO'),
      'sections': [
          {'file': file, 'section': section, 'entries': count}
          for file, section, count in _section_counts(report.entries)
      ],
      'entries': [
          {
              'file': entry.file,
              'topic': entry.topic,
              'section': entry.section,
              'line': entry.line,
              'fields': {
                  name: entry.value(name)
                  for name in FIELD_NAMES
                  if entry.value(name) is not None
              },
              'age_days': entry.age_days,
              'not_verified': bool(entry.unverified),
              'stale': entry.stale,
          }
          for entry in report.entries
      ],
      'findings': [dataclasses.asdict(f) for f in report.findings],
      'not_verified': [
          {
              'file': e.file,
              'topic': e.topic,
              'line': e.line,
              'reason': e.unverified,
          }
          for e in report.entries
          if e.unverified
      ],
      'stale': [
          {
              'file': e.file,
              'topic': e.topic,
              'line': e.line,
              'checked': _clean(e.value('Checked') or ''),
              'age_days': e.age_days,
          }
          for e in report.entries
          if e.stale
      ],
      'cited_not_logged': [dataclasses.asdict(gap) for gap in report.gaps],
  }
  return json.dumps(payload, indent=2, ensure_ascii=False)


def _to_text(report: Report) -> str:
  """Formats the report as text; the first line is the summary of counts."""
  names = ', '.join(path.name for path in report.paths)
  lines = [
      f'law_currency_check: {names} -> {len(report.entries)} entries, '
      f'{report.count("ERROR")} ERROR, {report.count("WARNING")} WARNING, '
      f'{report.count("INFO")} INFO',
      f'  today {report.today}, maximum age {report.max_age_days} days',
  ]
  for file, section, count in _section_counts(report.entries):
    lines.append(f'  {file}, section "{section}": {count} entries')

  def block(title: str, findings: Sequence[Finding]) -> None:
    if not findings:
      return
    lines.append(f'{title} ({len(findings)}):')
    for f in findings:
      where = f'{f.file}: ' if f.file else ''
      if f.line:
        where = f'{f.file}:{f.line}, "{f.topic}": '
      lines.append(f'  [{f.severity}] {where}{f.code}: {f.message}')

  def pick(severity: str, codes: Sequence[str], keep: bool) -> list[Finding]:
    return [
        f
        for f in report.findings
        if f.severity == severity and (f.code in codes) == keep
    ]

  special = ('not-verified', 'stale')
  block('Errors', pick('ERROR', (), False))
  block('Relied on but not verified', pick('WARNING', special[:1], True))
  block('Stale volatile entries', pick('WARNING', special[1:], True))
  block('Other warnings', pick('WARNING', special, False))
  if report.gaps:
    lines.append(f'Cited but not logged ({len(report.gaps)}):')
    for gap in report.gaps:
      forms = [form for form in gap.forms if form != gap.citation]
      detail = f'; as {", ".join(forms)}' if forms else ''
      lines.append(
          f'  [INFO] {gap.citation} ({gap.mentions} mentions{detail}): '
          + ', '.join(gap.files)
      )
  return '\n'.join(lines)


def format_report(report: Report, as_json: bool = False) -> str:
  """Formats the report as text or JSON."""
  return _to_json(report) if as_json else _to_text(report)


def _date_argument(value: str) -> datetime.date:
  """Parses the --today argument."""
  parsed = _parse_date(value)
  if parsed is None:
    raise argparse.ArgumentTypeError(f'not a YYYY-MM-DD date: {value}')
  return parsed


def _age_argument(value: str) -> int:
  """Parses the --max-age-days argument."""
  try:
    days = int(value)
  except ValueError:
    days = -1
  if days < 0:
    raise argparse.ArgumentTypeError(f'not a non-negative integer: {value}')
  return days


def _build_parser() -> argparse.ArgumentParser:
  """Builds the command-line argument parser."""
  parser = argparse.ArgumentParser(
      description='Check the law currency log of the writing-patents skill.'
  )
  parser.add_argument(
      'log',
      type=pathlib.Path,
      nargs='+',
      help='The log file law_currency.md and any further parts of the log.',
  )
  parser.add_argument(
      '--today',
      type=_date_argument,
      default=None,
      metavar='YYYY-MM-DD',
      help='Date used to compute entry age (default: the current date).',
  )
  parser.add_argument(
      '--max-age-days',
      type=_age_argument,
      default=DEFAULT_MAX_AGE_DAYS,
      metavar='N',
      help='A `Volatile: Yes` entry older than N days is stale (default: '
      f'{DEFAULT_MAX_AGE_DAYS}).',
  )
  parser.add_argument(
      '--references-dir',
      type=pathlib.Path,
      default=None,
      metavar='DIR',
      help='Also scan DIR/*.md and DIR/../SKILL.md for citations that no log '
      'entry names. The log files themselves are not scanned.',
  )
  parser.add_argument(
      '--json',
      action='store_true',
      help='Emit machine-readable JSON output.',
  )
  parser.add_argument(
      '--strict',
      action='store_true',
      help='Exit 1 on WARNING findings in addition to ERROR findings.',
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  """CLI entry point."""
  args = _build_parser().parse_args(argv)
  today = args.today or datetime.date.today()
  try:
    report = check_logs(
        args.log,
        today=today,
        max_age_days=args.max_age_days,
        references_dir=args.references_dir,
    )
  except (OSError, UnicodeDecodeError) as err:
    print(f'Error reading input: {err}', file=sys.stderr)
    return 2

  print(format_report(report, as_json=args.json))
  if report.count('ERROR') or (args.strict and report.count('WARNING')):
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
