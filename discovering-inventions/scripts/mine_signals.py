#!/usr/bin/env -S python3 -P -B
"""Friction-signal sampler for codebases, specs, and git history.

Scans a local directory or file for places worth reading in an invention
mining pass (Mode A): workarounds, errata mitigations, stated invariants,
concurrency and atomicity patterns, interface and wire-format definitions,
and document sections that reject alternatives or state a proposed change.
With --git it also ranks commits whose messages explain why an approach was
chosen, with the commit author for inventorship tracing.

The output is a lead sheet, not coverage. A lead is a place to read, and an
unflagged file was not judged: the scan matches words, so a mechanism that
its author described without those words is invisible to it. The Coverage
section reports the file cap, the files skipped for size, and the leads per
top-level directory, the files skipped because their type is not scanned
(by extension), and the excluded directories it met, so a reader can see
what the scan did not reach. Hidden files and directories are not counted.

Uses only the Python standard library.
Exit codes:
  0  Completed.
  1  File scan completed and printed, but the git history scan failed.
  2  Invalid CLI argument or unreadable path.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
import dataclasses
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

_GIT_TIMEOUT_S = 60
_MAX_FILE_BYTES = 512 * 1024
_REPEAT_HIT_CAP = 3
_SKIPPED_SHOWN = 8
_DIRS_SHOWN = 12
_TYPES_SHOWN = 10
# Excluded directories that are tool caches, not sources; not reported.
_UNREPORTED_DIRS = frozenset({'__pycache__'})

_DEFAULT_EXCLUDES = frozenset({
    '.git', '.hg', '.jj', '.svn', '__pycache__', '.pytest_cache', '.mypy_cache',
    'node_modules', 'build', 'out', 'dist', 'target', 'bazel-bin', 'bazel-out',
    'bazel-testlogs', 'third_party', 'vendor', '.venv', 'venv',
})

_TEXT_EXTENSIONS = frozenset({
    '.c', '.cc', '.cpp', '.cxx', '.h', '.hh', '.hpp', '.rs', '.go', '.py',
    '.java', '.kt', '.kts', '.ts', '.tsx', '.js', '.jsx', '.cs', '.swift',
    '.m', '.mm', '.s', '.asm', '.v', '.sv', '.vhdl', '.proto', '.fbs', '.capnp',
    '.thrift', '.sql', '.sh', '.bash', '.cmake', '.bzl', '.gn', '.gni',
    '.md', '.rst', '.txt', '.adoc', '.org', '.yaml', '.yml', '.toml', '.json',
    '.ld', '.dts', '.dtsi', '.def', '.td', '.mlir', '.ll', '.wgsl', '.glsl',
})

_DOC_EXTENSIONS = frozenset({'.md', '.rst', '.txt', '.adoc', '.org'})

# Each entry: (category, weight, compiled regex).
_CODE_SIGNALS: tuple[tuple[str, int, re.Pattern[str]], ...] = (
    ('workaround', 4, re.compile(
        r'(?i)\b(?:workaround|work[-_ ]around|errat(?:a|um)|silicon\s+bug|'
        r'hw\s+bug|quirk|hack)\b'
    )),
    ('invariant', 3, re.compile(
        r'(?i)(?:\binvariant\s*:|do\s+not\s+reorder|'
        r'must\s+happen\s+before|ordering\s+requirement|barriers?\s+required)'
    )),
    ('concurrency_atomicity', 3, re.compile(
        r'(?i)\b(?:lock[-_ ]free|wait[-_ ]free|race\s+condition|brownout|'
        r'power[-_ ]loss|crash[-_ ]safe|atomic\s+(?:swap|update|commit)|'
        r'double[-_ ]buffer|memory\s+barrier|fence)\b'
    )),
    ('extreme_constraint', 3, re.compile(
        r'(?i)(?:(?<![A-Za-z0-9])(?:zero[-_ ]copy|zero[-_ ]alloc(?:at\w*)?|'
        r'constant[-_ ]time|side[-_ ]channels?|wear[-_ ]level\w*|'
        r'fault[-_ ]injections?|glitch[-_ ]resist\w*|'
        r'bounded[-_ ]memory)(?![A-Za-z0-9])|'
        r'\b(?:speculative|deterministic\s+fallback)\b)'
    )),
    ('subtle_rationale', 2, re.compile(
        r'(?i)\b(?:subtle|tricky|non[-_ ]obvious|counter[-_ ]intuitive|'
        r'intentionally|instead\s+of\s+the\s+standard|'
        r'to\s+avoid\s+a\s+deadlock)'
    )),
    ('interface_boundary', 2, re.compile(
        r'(?i)(?:__attribute__\s*\(\(\s*packed|#\[repr\((?:C|packed)|'
        r'\b(?:wire\s+format|frame\s+(?:header|format|layout)|opcode|'
        r'magic\s+(?:number|value)|protocol\s+version|handshake|'
        r'state\s+machine|backward[-_ ]compatib\w*)\b)'
    )),
)

_DOC_SIGNALS: tuple[tuple[str, int, re.Pattern[str]], ...] = (
    ('alternatives_rejected', 4, re.compile(
        r'(?i)(?:^#{1,4}\s+.*(?:alternatives?\s+considered|rejected|'
        r'trade[- ]?offs?|why\s+not|non[- ]goals|limitations?)|'
        r'\b(?:rejected\s+because|does\s+not\s+work\s+because|'
        r'conventional\s+approach(?:es)?\s+fail))'
    )),
    ('contradiction_bottleneck', 3, re.compile(
        r'(?i)\b(?:trade[- ]?off|bottleneck|contradiction|'
        r'constraint\s+collision|at\s+the\s+expense\s+of|tension\s+between|'
        r'fundamental\s+limit)\b'
    )),
    ('threat_and_mitigation', 3, re.compile(
        r'(?i)(?:^#{1,4}\s+.*(?:threat\s+model|security\s+model|'
        r'attack\s+model|mitigations?)|\b(?:side[- ]channel|fault\s+injection|'
        r'downgrade\s+attack|replay\s+attack|isolation\s+boundary|'
        r'trust\s+boundary)\b)'
    )),
    ('proposal_delta', 3, re.compile(
        r'(?i)\b(?:we\s+propose|proposes?\s+to|proposed\s+(?:approach|design|'
        r'scheme|mechanism|solution)|state\s+of\s+(?:the\s+)?art|'
        r'unlike\s+(?:existing|conventional|current|prior)|in\s+contrast\s+to|'
        r'(?:eliminat|avoid|remov)\w+\s+the\s+need|novel)\b'
    )),
    ('spec_gap_or_open', 2, re.compile(
        r'(?i)(?:^#{1,4}\s+.*(?:open\s+questions?|unresolved|future\s+work)|'
        r'\b(?:spec\s+gap|underspecified|not\s+covered\s+by\s+the\s+spec)\b)'
    )),
)

_COMMIT_RATIONALE_SIGNALS: tuple[tuple[str, int, re.Pattern[str]], ...] = (
    ('workaround_or_errata', 4, re.compile(
        r'(?i)\b(?:workaround|errat(?:a|um)|quirk|silicon|brownout|'
        r'power[- ]loss|glitch|side[- ]channel|race\s+condition|deadlock)\b'
    )),
    ('tradeoff_or_alternative', 4, re.compile(
        r'(?i)\b(?:instead\s+of|rather\s+than|alternative(?:s|ly)?|'
        r'trade[- ]?off|rejected|previously\s+failed|could\s+not\s+use|'
        r'breaks\s+when|incompatible\s+with)\b'
    )),
    ('structural_shift', 3, re.compile(
        r'(?i)\b(?:zero[- ]copy|lock[- ]free|constant[- ]time|atomic|'
        r'invariant|protocol|wire\s+format|abi|encoding|state\s+machine|'
        r'cacheable|deduplicat\w*|compress\w*|batch(?:ed|ing)?|'
        r'pipelin\w*|speculativ\w*)\b'
    )),
    ('measurable_gain', 2, re.compile(
        r'(?i)\b(?:reduces?\s+(?:latency|memory|ram|sram|flash|wear|overhead|'
        r'size|bandwidth|power)|eliminates?\s+(?:copy|lock|allocation|'
        r'round[- ]?trip)|saves?\s+\d+)\b'
    )),
)

# A commit that mostly touches these files is a build or dependency change;
# its message often says 'workaround' or 'instead of' without a mechanism.
_BUILD_FILE_RE = re.compile(
    r'(?i)(?:^|/)(?:BUILD(?:\.bazel)?|WORKSPACE(?:\.bazel)?|MODULE\.bazel|'
    r'Makefile|CMakeLists\.txt|Cargo\.(?:toml|lock)|go\.(?:mod|sum)|'
    r'package(?:-lock)?\.json|requirements[^/]*\.txt|OWNERS|build\.rs|'
    r'\.bazelversion|\.bazelrc|\.gitignore)$|'
    r'\.(?:bzl|mk|gn|gni|lock|cfg|ini)$'
)

_RECORD_SEP = '\x1e'
_FIELD_SEP = '\x1f'


@dataclasses.dataclass(frozen=True, slots=True)
class SignalHit:
  """One matched cue inside a source or specification file.

  Attributes:
    category: Signal category name.
    line: 1-based line number of the match.
    snippet: Trimmed single-line excerpt around the match.
  """

  category: str
  line: int
  snippet: str


@dataclasses.dataclass(frozen=True, slots=True)
class FileLead:
  """Ranked file-level lead from the word scan.

  Attributes:
    path: Path relative to the scan root (or file name for a file target).
    kind: 'doc' for Markdown and text, 'code' for source and config files.
    score: Weighted score from the distinct categories and the hit counts.
    categories: Sorted distinct matched signal categories.
    hits: Sample matched SignalHit entries (bounded).
  """

  path: str
  kind: str
  score: int
  categories: tuple[str, ...]
  hits: tuple[SignalHit, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class CommitLead:
  """Ranked git commit lead with the commit author.

  Attributes:
    sha: Short commit hash.
    date: ISO committer date (YYYY-MM-DD); it moves on a rebase.
    author_date: ISO author date (YYYY-MM-DD), when the change was written.
    author: Commit author name and email.
    subject: First line of the commit message.
    score: Weighted rationale score.
    categories: Sorted distinct matched rationale categories.
    files: Sample touched file paths (bounded).
  """

  sha: str
  date: str
  author: str
  subject: str
  score: int
  categories: tuple[str, ...]
  files: tuple[str, ...]
  author_date: str = ''


@dataclasses.dataclass(frozen=True, slots=True)
class ScanStats:
  """What the file scan reached and what it did not.

  Attributes:
    files_scanned: Number of text files read.
    leads_total: Number of files with at least one hit, before --top.
    cap_reached: True if --max-files stopped the scan before the end.
    max_files: The --max-files value.
    skipped_large: Relative paths of the text files skipped for size.
    by_top_dir: (top-level directory, files scanned, files with a hit).
    skipped_types: (extension, count) of the files not scanned because the
      extension is not in the scanned set, most frequent first.
    excluded_dirs: Relative paths of the excluded directories that the walk
      met and did not enter (hidden directories and caches are not listed).
  """

  files_scanned: int
  leads_total: int
  cap_reached: bool
  max_files: int
  skipped_large: tuple[str, ...]
  by_top_dir: tuple[tuple[str, int, int], ...]
  skipped_types: tuple[tuple[str, int], ...] = ()
  excluded_dirs: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class ScanReport:
  """Output of one scan.

  Attributes:
    root: Resolved scan root path string.
    stats: Reach of the file scan.
    file_leads: Top-ranked FileLead items.
    commit_leads: Top-ranked CommitLead items (empty without --git).
    git_error: Reason the git history scan failed, or '' when it did not.
    git_scanned: True when --git ran and completed without error.
    git_commits_read: Number of commits the history scan read.
    git_cap_reached: True when --max-commits cut the history short.
    git_earliest_date: Oldest commit date that was read, or ''.
  """

  root: str
  stats: ScanStats
  file_leads: tuple[FileLead, ...]
  commit_leads: tuple[CommitLead, ...] = ()
  git_error: str = ''
  git_scanned: bool = False
  git_commits_read: int = 0
  git_cap_reached: bool = False
  git_earliest_date: str = ''


def _classify(path: pathlib.Path) -> str:
  """Returns 'text', 'large' (over the size cap), 'unsupported', or 'skip'."""
  if path.suffix.lower() not in _TEXT_EXTENSIONS:
    return 'unsupported'
  try:
    size = path.stat().st_size
    if size == 0:
      return 'skip'
    if size > _MAX_FILE_BYTES:
      return 'large'
    with path.open('rb') as handle:
      chunk = handle.read(2048)
  except OSError:
    return 'skip'
  return 'skip' if b'\x00' in chunk else 'text'


def _iter_candidates(
    target: pathlib.Path,
    excludes: frozenset[str],
    excluded_seen: list[str] | None = None,
) -> Iterable[pathlib.Path]:
  """Yields every file under target, in sorted walk order.

  Args:
    target: Directory or file to walk.
    excludes: Directory names that are not entered.
    excluded_seen: When given, receives the relative path of each excluded
      directory that the walk met.
  """
  if target.is_file():
    yield target
    return
  for dirpath, dirnames, filenames in os.walk(target):
    if excluded_seen is not None:
      for name in sorted(dirnames):
        if (
            name in excludes and not name.startswith('.')
            and name not in _UNREPORTED_DIRS
        ):
          rel = (pathlib.Path(dirpath) / name).relative_to(target)
          excluded_seen.append(rel.as_posix())
    dirnames[:] = sorted(
        d for d in dirnames if d not in excludes and not d.startswith('.')
    )
    for name in sorted(filenames):
      if not name.startswith('.'):
        yield pathlib.Path(dirpath) / name


def scan_text(
    text: str,
    rel_path: str,
    *,
    is_doc: bool,
    max_hits: int = 5,
) -> FileLead | None:
  """Scores the text of one file for invention-mining cues.

  Args:
    text: Decoded content of the file.
    rel_path: Display path for the lead.
    is_doc: True for Markdown and text, False for source and config files.
    max_hits: Maximum sample hits kept per file.

  Returns:
    A FileLead when at least one signal matched, or None otherwise.
  """
  # A design doc often quotes the code cues (workaround, invariant, wire
  # format), so a document is scored on both sets.
  patterns = _DOC_SIGNALS + _CODE_SIGNALS if is_doc else _CODE_SIGNALS
  category_counts: dict[str, int] = {}
  first_hits: list[SignalHit] = []
  extra_hits: list[SignalHit] = []
  all_hits: list[SignalHit] = []
  score = 0
  for lineno, raw_line in enumerate(text.splitlines(), start=1):
    stripped = raw_line.strip()
    if not stripped:
      continue
    for category, weight, pattern in patterns:
      if not pattern.search(raw_line):
        continue
      prev = category_counts.get(category, 0)
      category_counts[category] = prev + 1
      if is_doc and len(all_hits) < _DOC_HITS_KEPT:
        all_hits.append(SignalHit(category, lineno, stripped[:110]))
      if prev == 0:
        score += weight * 2
        first_hits.append(SignalHit(category, lineno, stripped[:110]))
      else:
        if prev <= _REPEAT_HIT_CAP:
          score += 1
        if len(extra_hits) < max_hits:
          extra_hits.append(SignalHit(category, lineno, stripped[:110]))
  if not category_counts:
    return None
  if is_doc and len(all_hits) > max_hits:
    # A long document's first hits sit in its introduction; keep samples
    # from across the file so they point into the body.
    hits = tuple(_spread(all_hits, max_hits))
  else:
    hits = tuple((first_hits + extra_hits)[:max_hits])
  return FileLead(
      path=rel_path,
      kind='doc' if is_doc else 'code',
      score=score,
      categories=tuple(sorted(category_counts)),
      hits=hits,
  )


def scan_directory(
    target: pathlib.Path,
    *,
    excludes: frozenset[str] = _DEFAULT_EXCLUDES,
    max_files: int = 2000,
    top: int = 25,
) -> tuple[ScanStats, tuple[FileLead, ...]]:
  """Scans a directory or a single file.

  Args:
    target: Directory or file to scan.
    excludes: Directory names to skip.
    max_files: Largest number of text files to read.
    top: Largest number of leads to return.

  Returns:
    (reach of the scan, top leads by score).
  """
  root = target.resolve()
  leads: list[FileLead] = []
  skipped: list[str] = []
  per_dir: dict[str, list[int]] = {}
  unsupported: dict[str, int] = {}
  excluded_seen: list[str] = []
  scanned = 0
  cap_reached = False
  for file_path in _iter_candidates(root, excludes, excluded_seen):
    rel = (
        file_path.name
        if root.is_file()
        else file_path.relative_to(root).as_posix()
    )
    kind = _classify(file_path)
    if kind == 'large':
      skipped.append(rel)
    elif kind == 'unsupported':
      suffix = file_path.suffix.lower() or '(no extension)'
      unsupported[suffix] = unsupported.get(suffix, 0) + 1
    if kind != 'text':
      continue
    if scanned >= max_files:
      cap_reached = True
      break
    scanned += 1
    top_dir = rel.split('/', 1)[0] if '/' in rel else '.'
    counts = per_dir.setdefault(top_dir, [0, 0])
    counts[0] += 1
    try:
      text = file_path.read_text(encoding='utf-8', errors='replace')
    except OSError:
      continue
    lead = scan_text(
        text, rel, is_doc=file_path.suffix.lower() in _DOC_EXTENSIONS
    )
    if lead is not None:
      counts[1] += 1
      leads.append(lead)
  leads.sort(key=lambda item: (-item.score, item.path))
  stats = ScanStats(
      files_scanned=scanned,
      leads_total=len(leads),
      cap_reached=cap_reached,
      max_files=max_files,
      skipped_large=tuple(skipped),
      by_top_dir=tuple(
          sorted((name, c[0], c[1]) for name, c in per_dir.items())
      ),
      skipped_types=tuple(
          sorted(unsupported.items(), key=lambda row: (-row[1], row[0]))
      ),
      excluded_dirs=tuple(excluded_seen),
  )
  return stats, tuple(leads[:top])


_DOC_HITS_KEPT = 400

# A subject that announces a mechanical change; such a commit is rarely a
# lead even when its message uses a rationale word.
_ROUTINE_SUBJECT_RE = re.compile(
    r'(?i)^(?:renam(?:e|ed|es|ing)|typos?|fix(?:ed|es)?\s+typos?|reformat'
    r'|whitespace|cosmetic|style)\b'
)


def _spread(items: Sequence[SignalHit], count: int) -> list[SignalHit]:
  """Picks up to count items spaced evenly across items."""
  if len(items) <= count:
    return list(items)
  if count == 1:
    return [items[0]]
  step = (len(items) - 1) / (count - 1)
  return [items[round(i * step)] for i in range(count)]


def _commit_lead(record: str) -> CommitLead | None:
  """Scores one formatted git log record; None when it is not a lead."""
  parts = record.split(_FIELD_SEP)
  if len(parts) < 7:
    return None
  sha, date_str, author_date, author, subject, body, files_blob = parts[:7]
  subject = subject.strip()
  if subject.lower().startswith(('merge ', 'revert ', 'roll ', 'bump ')):
    return None
  full_msg = f'{subject}\n{body}'
  categories: set[str] = set()
  score = 0
  for category, weight, pattern in _COMMIT_RATIONALE_SIGNALS:
    if pattern.search(full_msg):
      categories.add(category)
      score += weight * 2
  if not categories:
    return None
  body_words = len(body.split())
  if body_words >= 40:
    score += 3
  elif body_words >= 15:
    score += 1
  files = [ln.strip() for ln in files_blob.splitlines() if ln.strip()]
  if 1 <= len(files) <= 12:
    score += 1
  build = sum(1 for name in files if _BUILD_FILE_RE.search(name))
  if files and build * 2 >= len(files):
    score //= 2
    categories.add('mostly_build_files')
  if _ROUTINE_SUBJECT_RE.search(subject):
    score //= 2
    categories.add('routine_subject')
  return CommitLead(
      sha=sha.strip(),
      date=date_str.strip(),
      author=author.strip(),
      subject=subject[:100],
      score=score,
      categories=tuple(sorted(categories)),
      files=tuple(files[:6]),
      author_date=author_date.strip(),
  )


def parse_git_log(raw_log: str, *, top: int = 20) -> tuple[CommitLead, ...]:
  """Ranks formatted `git log` records by the rationale in their messages.

  Args:
    raw_log: Output of git log with the format that scan_git_history uses
      and --name-only.
    top: Largest number of commits to return.

  Returns:
    Top-scoring CommitLead items. A commit that mostly touches build or
    dependency files has its score halved.
  """
  leads: list[CommitLead] = []
  for record in raw_log.split(_RECORD_SEP):
    lead = _commit_lead(record) if record.strip() else None
    if lead is not None:
      leads.append(lead)
  leads.sort(key=lambda item: (-item.score, item.date, item.sha))
  return tuple(leads[:top])


def scan_git_history(
    repo_path: pathlib.Path,
    *,
    since: str = '',
    max_commits: int = 200,
    subpath: str = '',
    top: int = 20,
    reach: dict[str, object] | None = None,
) -> tuple[CommitLead, ...]:
  """Runs `git log` for repo_path and returns the ranked commit leads.

  The history is limited to repo_path: a directory target sees only the
  commits that touch files under it.

  Args:
    repo_path: Directory or file inside a git work tree.
    since: Optional git --since value.
    max_commits: Largest number of commits to read.
    subpath: Optional path, relative to repo_path, that narrows the history.
    top: Largest number of commits to return.
    reach: Optional dict that receives 'commits_read', 'cap_reached', and
      'earliest_date' (the oldest commit date that was read).

  Raises:
    RuntimeError: If git is not on PATH.
    subprocess.CalledProcessError: If git log fails.
    subprocess.TimeoutExpired: If git log does not finish in time.
  """
  git_bin = shutil.which('git')
  if git_bin is None:
    raise RuntimeError('git executable not found on PATH.')
  is_file = repo_path.is_file()
  cwd = repo_path.parent if is_file else repo_path
  fmt = f'{_RECORD_SEP}%h{_FIELD_SEP}%cs{_FIELD_SEP}%as{_FIELD_SEP}%an <%ae>'
  fmt += f'{_FIELD_SEP}%s{_FIELD_SEP}%b{_FIELD_SEP}'
  cmd = [
      git_bin, '-C', str(cwd), 'log',
      f'--max-count={max_commits}', '--no-merges', '--name-only',
      f'--format={fmt}',
  ]
  if since:
    cmd.append(f'--since={since}')
  cmd.extend(['--', subpath or (repo_path.name if is_file else '.')])
  result = subprocess.run(
      cmd,
      check=True,
      capture_output=True,
      encoding='utf-8',
      errors='replace',
      timeout=_GIT_TIMEOUT_S,
  )
  if reach is not None:
    dates = [
        record.split(_FIELD_SEP)[1].strip()
        for record in result.stdout.split(_RECORD_SEP)
        if record.strip() and record.count(_FIELD_SEP) >= 2
    ]
    reach['commits_read'] = len(dates)
    reach['cap_reached'] = len(dates) >= max_commits
    reach['earliest_date'] = min(dates) if dates else ''
  return parse_git_log(result.stdout, top=top)


def _coverage_lines(stats: ScanStats) -> list[str]:
  """Formats the reach of the file scan as Markdown list lines."""
  cap = (
      f'yes, stopped at {stats.max_files} files; raise --max-files or scan '
      'subdirectories one by one'
      if stats.cap_reached else 'no'
  )
  lines = [
      '## Coverage',
      '',
      '* A lead is a place to read, not a finding. An unflagged file was '
      'not judged.',
      f'* **Files scanned:** {stats.files_scanned}',
      f'* **Files with a hit:** {stats.leads_total}',
      f'* **File cap reached:** {cap}',
      f'* **Skipped for size:** {len(stats.skipped_large)}',
  ]
  for name in stats.skipped_large[:_SKIPPED_SHOWN]:
    lines.append(f'  * `{name}`')
  not_scanned = sum(count for _, count in stats.skipped_types)
  lines.append(
      f'* **Not scanned, file type not supported:** {not_scanned} '
      '(read these by hand: PDF, HTML, notebooks, and build files are common '
      'here)'
  )
  for suffix, count in stats.skipped_types[:_TYPES_SHOWN]:
    lines.append(f'  * `{suffix}`: {count}')
  if len(stats.skipped_types) > _TYPES_SHOWN:
    lines.append(
        f'  * {len(stats.skipped_types) - _TYPES_SHOWN} more file types'
    )
  lines.append(
      f'* **Excluded directories not entered:** {len(stats.excluded_dirs)}'
  )
  for name in stats.excluded_dirs[:_DIRS_SHOWN]:
    lines.append(f'  * `{name}/`')
  if len(stats.excluded_dirs) > _DIRS_SHOWN:
    lines.append(
        f'  * {len(stats.excluded_dirs) - _DIRS_SHOWN} more directories'
    )
  lines.append('* **By top-level directory (scanned / with a hit):**')
  busiest = sorted(stats.by_top_dir, key=lambda row: (-row[1], row[0]))
  for name, scanned, flagged in busiest[:_DIRS_SHOWN]:
    lines.append(f'  * `{name}`: {scanned} / {flagged}')
  if len(busiest) > _DIRS_SHOWN:
    lines.append(f'  * {len(busiest) - _DIRS_SHOWN} more directories')
  return lines


def _lead_lines(report: ScanReport) -> list[str]:
  """Formats the file and commit leads as Markdown list lines."""
  lines = ['## Top file leads', '']
  if not report.file_leads:
    lines.append('* None.')
  for item in report.file_leads:
    cats = ', '.join(item.categories)
    lines.append(f'* `{item.path}` ({item.kind}, score {item.score}; {cats})')
    # A long document's first hits sit in its introduction; spread the
    # samples so they point into the body.
    shown = _spread(item.hits, 3) if item.kind == 'doc' else item.hits[:3]
    for hit in shown:
      lines.append(f'  * L{hit.line} [{hit.category}]: `{hit.snippet}`')
  if report.git_error:
    lines.extend(['', '## Git history', ''])
    lines.append(f'* Not scanned: {report.git_error}')
  elif report.git_scanned or report.commit_leads:
    lines.extend(['', '## Top git rationale commits', ''])
    if report.git_scanned:
      reach = f'* **Commits read:** {report.git_commits_read}'
      if report.git_earliest_date:
        reach += f', back to {report.git_earliest_date}'
      lines.append(reach)
      if report.git_cap_reached:
        lines.append(
            '* **Commit cap reached:** yes; older history was not read. '
            'Raise --max-commits or narrow --since.'
        )
    if not report.commit_leads:
      lines.append('* None.')
  for commit in report.commit_leads:
    cats = ', '.join(commit.categories)
    lines.append(
        f'* `{commit.sha}` ({commit.date}, score {commit.score}; {cats}) '
        f'— {commit.subject}'
    )
    lines.append(
        f'  * Author: {commit.author}; authored '
        f'{commit.author_date or "unknown"}, committed {commit.date}'
    )
    if commit.files:
      lines.append('  * Files: ' + ', '.join(f'`{f}`' for f in commit.files))
  return lines


def format_report(report: ScanReport, *, as_json: bool) -> str:
  """Formats a ScanReport as Markdown lists or JSON."""
  if as_json:
    payload: Mapping[str, object] = {
        'root': report.root,
        'stats': dataclasses.asdict(report.stats),
        'file_leads': [dataclasses.asdict(item) for item in report.file_leads],
        'commit_leads': [
            dataclasses.asdict(item) for item in report.commit_leads
        ],
        'git_error': report.git_error,
        'git_commits_read': report.git_commits_read,
        'git_cap_reached': report.git_cap_reached,
        'git_earliest_date': report.git_earliest_date,
    }
    return json.dumps(payload, indent=2)
  lines = [
      f'# Friction signal lead sheet: {pathlib.Path(report.root).name}',
      '',
      f'* **Root:** `{report.root}`',
      '',
      *_coverage_lines(report.stats),
      '',
      *_lead_lines(report),
  ]
  return '\n'.join(lines)


def _git_error_text(err: Exception) -> str:
  """Summarizes a failed git history scan in one line."""
  stderr = getattr(err, 'stderr', '') or ''
  first = stderr.strip().splitlines()[0] if stderr.strip() else str(err)
  return first[:200]


def _build_parser() -> argparse.ArgumentParser:
  """Constructs the CLI argument parser."""
  parser = argparse.ArgumentParser(
      description=(
          'Sample a codebase, spec folder, or git history for places worth '
          'reading in an invention mining pass (Mode A lead sheet).'
      )
  )
  parser.add_argument(
      'target', type=pathlib.Path, help='Directory or file to scan.'
  )
  parser.add_argument(
      '--git', action='store_true',
      help='Also rank the git commits that touch the target.',
  )
  parser.add_argument(
      '--since', default='',
      help='Optional git --since filter (e.g., 2026-01-01).',
  )
  parser.add_argument(
      '--max-commits', type=int, default=200,
      help='Maximum git commits to inspect (default: 200).',
  )
  parser.add_argument(
      '--path', default='',
      help='Optional path, relative to the target, that narrows git log.',
  )
  parser.add_argument(
      '--exclude', action='append', default=[],
      help='Extra directory names to skip (repeatable).',
  )
  parser.add_argument(
      '--max-files', type=int, default=2000,
      help='Maximum files to scan (default: 2000).',
  )
  parser.add_argument(
      '--top', type=int, default=25,
      help='Maximum leads to print per section (default: 25).',
  )
  parser.add_argument(
      '--json', action='store_true', help='Emit machine-readable JSON.',
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  """CLI entry point."""
  args = _build_parser().parse_args(argv)
  for flag, value in (
      ('--top', args.top),
      ('--max-commits', args.max_commits),
      ('--max-files', args.max_files),
  ):
    if value < 1:
      print(f'Error: {flag} must be >= 1 (got {value})', file=sys.stderr)
      return 2
  if not args.target.exists():
    print(f'Error: path not found: {args.target}', file=sys.stderr)
    return 2
  stats, file_leads = scan_directory(
      args.target,
      excludes=_DEFAULT_EXCLUDES | frozenset(args.exclude),
      max_files=args.max_files,
      top=args.top,
  )
  commit_leads: tuple[CommitLead, ...] = ()
  git_error = ''
  git_reach: dict[str, object] = {}
  if args.git:
    try:
      commit_leads = scan_git_history(
          args.target,
          since=args.since,
          max_commits=args.max_commits,
          subpath=args.path,
          top=args.top,
          reach=git_reach,
      )
    except (
        RuntimeError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ) as err:
      git_error = _git_error_text(err)
  report = ScanReport(
      root=str(args.target.resolve()),
      stats=stats,
      file_leads=file_leads,
      commit_leads=commit_leads,
      git_error=git_error,
      git_scanned=args.git and not git_error,
      git_commits_read=int(git_reach.get('commits_read', 0)),
      git_cap_reached=bool(git_reach.get('cap_reached', False)),
      git_earliest_date=str(git_reach.get('earliest_date', '')),
  )
  print(format_report(report, as_json=args.json))
  if git_error:
    print(f'Error: git history scan failed: {git_error}', file=sys.stderr)
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
