#!/usr/bin/env -S python3 -P -B
"""Unit tests for portfolio_lint.py.

Every rule in the catalog has one mutant of a clean fixture that violates
only that rule; test_every_rule_has_a_mutant_that_fires fails when a rule is
added without one.

Run from any working directory:
  <path>/portfolio_lint_test.py -v
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import contextlib
import dataclasses
import datetime
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import portfolio_lint  # pylint: disable=wrong-import-position

_TODAY = datetime.date(2026, 11, 27)
_BRIEF_NAME = 'zero_copy_invention_brief.md'

_PORTFOLIO = """\
> Technical draft, not a legal opinion.

# Invention portfolio: Example Storage Engine

## Scope and firewall

* **Mode:** Mode A (Mining)
* **Search scope:** Corporate (no proactive patent search)
* **Sources in scope:** `src/storage/` at commit `def5678`
* **Bar-date alerts:** None observed.
* **Outcome:** 1 candidate recommended for an IDF.

## Coverage and calibration

* **Read in full:** `src/storage/compact.rs`, `src/storage/wal.rs`.
* **Sampled through the lead sheet only:** `src/storage/index/`.
* **Not inspected:** `src/net/`.
* **Positive control:** Known filed invention in `wal.rs` surfaced as lead 2.
* **Negative control:** Config flag rename killed at Gate 1.
* **Red-team:** Fresh-context reviewer.

## Ranked candidates

1. **Zero-Copy Log Compaction** (`zero_copy_invention_brief.md`)
   * **Verdict:** Pursue IDF
   * **Origin:** Mode A (mined)
   * **Scores (1-5):** Novelty `4`, Detectability `4`, Commercial tie `4`,
     Readiness `5`

2. **Internal Cache Prefetch Heuristic**
   * **Verdict:** Trade Secret
   * **Origin:** Mode A (mined)

## Killed or deferred candidates

* **Config Flag Rename** — **Verdict:** Drop — **Reason:** Routine change.

## Open exploration gaps

* Network replication subsystem not yet inspected.
"""

_BRIEF = """\
> Technical draft, not a legal opinion.

# Invention brief: Zero-Copy Atomic Log Compaction

## Summary and routing

* **Verdict:** Pursue IDF
* **Origin mode:** Mode A (Mining)
* **Problem class:** Crash-consistent log compaction on flash.
* **Single-actor framing:** Storage controller executing compaction.
* **Detectability:** On-disk segment header format and write timing
  [inferred: from the layout in compact.rs].
* **Public-disclosure status:** Unpublished [reported: repo owner].
* **First sale, offer, or public use:** None yet
  `{INVENTOR_CONFIRM: first ship date}` [assumed].

## Problem and constraint collision

* **Technical context:** Flash-backed append-only log storage.
* **Constraint collision:** Crash atomicity against write endurance under
  power loss.
* **Measurable failure:** Double-writing segments consumes 2x erase cycles
  [verified: src/storage/compact.rs@a1b2c3d].

## Disqualifying baselines

* **Baseline 1 (write-ahead journaling):** Doubles flash writes per
  compaction [verified: src/storage/wal.rs@a1b2c3d].

## Core mechanism and structural delta

* **Structural move:** Task unification (CRC trailer doubles as the commit
  pointer).
* **How it works:**
  1. Write compacted records into an unlinked erase block.
  2. Atomically flip the trailer commitment bit.

## Evidence pointers

* `src/storage/compact.rs` lines 40-88 at commit `a1b2c3d` (2026-09-12).

## Human inventors and conception log

* **Attributed human inventor(s):** Alex Rivera
  `{INVENTOR_CONFIRM: co-authors}`.
* **Conception record (90 FR 54636):**
  * Authored and committed in `a1b2c3d` after rejecting the WAL baseline.

## Hostile triage scorecard

* **Kill criteria (written before the red-team):** A journaling scheme that
  already commits through the data trailer.
* **Red-team result:** Survived; run by a fresh-context reviewer.
* **Novelty (`4`):** WAL baseline teaches away from inline commit.
* **Detectability (`4`):** On-disk format inspection.
* **Commercial tie (`4`):** Ships in the embedded storage stack.
* **Readiness (`5`):** Implemented and tested.
* **Section 101 anchor:** Cuts flash erase cycles through the format.
* **Uniqueness check:** Corporate scope (internal and non-patent baselines).

## Design-arounds and adjacent views

* **Competitor design-arounds:** Separate metadata page instead of a trailer.

## Open questions for `writing-patents`

* `[Open: partial-page power loss on NAND against NOR flash]`
"""


def _swap(text: str, old: str, new: str) -> str:
  """Replaces the single occurrence of old, failing if it is not unique."""
  if text.count(old) != 1:
    raise AssertionError(f'expected exactly one {old!r} in the fixture')
  return text.replace(old, new)


def _swapper(old: str, new: str) -> Callable[[str], str]:
  """Returns a mutation that replaces the single occurrence of old."""
  return lambda text: _swap(text, old, new)


def _second_candidate(text: str) -> str:
  """Adds a stronger Pursue IDF candidate below the first one."""
  weak = _swap(
      text,
      'Novelty `4`, Detectability `4`, Commercial tie `4`,\n'
      '     Readiness `5`',
      'Novelty `3`, Detectability `3`, Commercial tie `3`,\n'
      '     Readiness `3`',
  )
  return _swap(
      weak,
      '2. **Internal Cache Prefetch Heuristic**\n'
      '   * **Verdict:** Trade Secret\n',
      '2. **Trailer Commit Variant** (`zero_copy_invention_brief.md`)\n'
      '   * **Verdict:** Pursue IDF\n'
      '   * **Scores (1-5):** Novelty `5`, Detectability `5`,\n'
      '     Commercial tie `5`, Readiness `5`\n',
  )


@dataclasses.dataclass(frozen=True)
class _Mutant:
  """One fixture mutation that must make exactly one rule fire.

  Attributes:
    code: Rule code that the mutation must trigger.
    mode: 'brief' or 'portfolio'.
    mutate: Function from the clean fixture to the mutated text.
    options: Extra keyword arguments for lint_document.
    files: Other files in the directory; None for the clean brief.
  """

  code: str
  mode: str
  mutate: Callable[[str], str]
  options: Mapping[str, object] = dataclasses.field(default_factory=dict)
  files: Mapping[str, str] | None = None


_FIRST_USE = (
    '* **First sale, offer, or public use:** None yet\n'
    '  `{INVENTOR_CONFIRM: first ship date}` [assumed].\n'
)
_KILL_CRITERIA = (
    '* **Kill criteria (written before the red-team):** A journaling scheme '
    'that\n  already commits through the data trailer.\n'
)
_CONTROLS = (
    '* **Positive control:** Known filed invention in `wal.rs` surfaced as '
    'lead 2.\n* **Negative control:** Config flag rename killed at Gate 1.\n'
)
_RANKED = _PORTFOLIO[
    _PORTFOLIO.index('1. **Zero-Copy'):_PORTFOLIO.index('## Killed')
]

_SET_NOTATION_LINE = '\nThe latch stores the tuple {slot, parity} per epoch.\n'

_MUTANTS: Sequence[_Mutant] = (
    _Mutant('DISC-TODO', 'brief', lambda t: t + '\nTODO add a variant.\n'),
    _Mutant('DISC-DUMMY-META', 'brief', _swapper('Alex Rivera', 'John Doe')),
    _Mutant('DISC-UNFILLED', 'brief', _swapper(
        'Zero-Copy Atomic Log Compaction', '{Descriptive Technical Title}'
    )),
    _Mutant('DISC-FILL-SLOTS', 'brief', lambda t: t),
    _Mutant('DISC-MISSING-SEC', 'brief', _swapper(
        '## Evidence pointers', '## Pointers'
    )),
    _Mutant('DISC-MISSING-FIELD', 'brief', _swapper(
        '* **Problem class:** Crash-consistent log compaction on flash.\n', ''
    )),
    _Mutant('DISC-RANKED-FORMAT', 'portfolio', _swapper(
        '1. **Zero-Copy Log Compaction**', '* **Zero-Copy Log Compaction**'
    )),
    _Mutant('DISC-THIRD-PARTY-PATENT', 'brief', lambda t: (
        t + '\nA competitor patent we saw covers the trailer.\n'
    )),
    _Mutant('DISC-SCOPE-MISMATCH', 'portfolio', _swapper(
        'Corporate (no proactive patent search)',
        'Corporate, known baselines only',
    )),
    _Mutant('DISC-SCORE-MISMATCH', 'portfolio', _swapper(
        'Novelty `4`, Detectability `4`, Commercial tie `4`,',
        'Novelty `5`, Detectability `4`, Commercial tie `4`,',
    )),
    _Mutant('DISC-BRIEF-LENGTH', 'brief', lambda t: t + 'filler word ' * 400),
    _Mutant('DISC-CORP-FIREWALL', 'brief', lambda t: t + '\nUS20210123456A1\n'),
    _Mutant(
        'DISC-PROACTIVE-SEARCH', 'brief',
        _swapper(
            '[verified: src/storage/wal.rs@a1b2c3d]',
            '[verified: fetched https://example.org/journal-spec]',
        ),
        options={'known_baselines_only': True},
    ),
    _Mutant('DISC-INVALID-VERDICT', 'brief', _swapper(
        'Verdict:** Pursue IDF', 'Verdict:** Maybe Later'
    )),
    _Mutant('DISC-NO-CANDIDATES', 'portfolio', _swapper(_RANKED, 'None.\n\n')),
    _Mutant('DISC-EMPTY-KILL-LOG', 'portfolio', _swapper(
        '* **Config Flag Rename** — **Verdict:** Drop — **Reason:** Routine '
        'change.',
        'None.',
    )),
    _Mutant('DISC-NO-CALIBRATION', 'portfolio', _swapper(_CONTROLS, '')),
    _Mutant(
        'DISC-RANK-ORDER', 'portfolio', _second_candidate,
        files={_BRIEF_NAME: _BRIEF.replace('(`4`)', '').replace('(`5`)', '')},
    ),
    _Mutant('DISC-SCORE-MISSING', 'brief', _swapper(
        '**Readiness (`5`):**', '**Readiness:**'
    )),
    _Mutant('DISC-GATE-SCORE', 'brief', _swapper(
        '**Novelty (`4`):**', '**Novelty (`2`):**'
    )),
    _Mutant('DISC-NO-KILL-CRITERIA', 'brief', _swapper(_KILL_CRITERIA, '')),
    _Mutant('DISC-NO-DETECTABILITY', 'brief', _swapper(
        'On-disk segment header format and write timing\n'
        '  [inferred: from the layout in compact.rs].',
        'Internal heuristic only [assumed].',
    )),
    _Mutant('DISC-BRIEF-MISSING', 'portfolio', lambda t: t, files={}),
    _Mutant(
        'DISC-VERDICT-MISMATCH', 'portfolio', lambda t: t,
        files={_BRIEF_NAME: _swap(
            _BRIEF, 'Verdict:** Pursue IDF', 'Verdict:** Trade Secret'
        )},
    ),
    _Mutant('DISC-NO-HUMAN-CONCEPTION', 'brief', _swapper(
        'Authored and committed in `a1b2c3d` after rejecting the WAL '
        'baseline.',
        'The agent proposed the mechanism and the user approved it.',
    )),
    _Mutant('DISC-MISSING-BAR-DATE', 'brief', _swapper(_FIRST_USE, '')),
    _Mutant('DISC-BAR-RISK', 'brief', _swapper(
        'Unpublished [reported: repo owner]',
        'Public since 2025-01-15 [reported: repo owner]',
    )),
    _Mutant('DISC-TRADE-SECRET-PUBLIC', 'brief', lambda t: _swap(
        _swap(t, 'Verdict:** Pursue IDF', 'Verdict:** Trade Secret'),
        'Unpublished [reported: repo owner]',
        'Public since 2026-10-01 in an open-source repo [reported: owner]',
    )),
    _Mutant('DISC-NO-EVIDENCE', 'brief', _swapper(
        '`src/storage/compact.rs` lines 40-88 at commit `a1b2c3d` '
        '(2026-09-12).',
        'Discussed on 20260912 in a meeting.',
    )),
    _Mutant('DISC-EVIDENCE-UNPINNED', 'brief', _swapper(
        ' at commit `a1b2c3d` (2026-09-12).', '.'
    )),
    _Mutant('DISC-UNLABELED-PREMISE', 'brief', _swapper(
        ' [verified: src/storage/wal.rs@a1b2c3d]', ''
    )),
    _Mutant('DISC-NO-VERIFIED', 'brief', lambda t: t.replace(
        '[verified:', '[inferred:'
    )),
    _Mutant('DISC-PREMISE-COUNT', 'brief', lambda t: t),
    _Mutant('DISC-LEGAL-OPINION', 'brief', lambda t: (
        t + '\nThis mechanism is patentable.\n'
    )),
    _Mutant('DISC-SOL-AS-PROB', 'brief', _swapper(
        'Double-writing segments consumes 2x erase cycles',
        'The lack of a dedicated compactor wastes erase cycles',
    )),
)


class _LintTestCase(unittest.TestCase):
  """Base class that lints a text inside a temporary directory."""

  def lint(
      self,
      text: str,
      mode: str,
      files: Mapping[str, str] | None = None,
      **options: object,
  ) -> list[portfolio_lint.Finding]:
    """Lints text with the clean brief (or files) next to it."""
    present = {_BRIEF_NAME: _BRIEF} if files is None else files
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      for name, content in present.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
      path = root / 'doc.md'
      path.write_text(text, encoding='utf-8')
      options.setdefault('today', _TODAY)
      resolved, findings = portfolio_lint.lint_document(
          path, mode=mode, **options
      )
    self.assertEqual(resolved, mode)
    return list(findings)

  def noisy(self, findings: Sequence[portfolio_lint.Finding]) -> set[str]:
    """Returns the codes of the BLOCKING and CHECK findings."""
    return {f.code for f in findings if f.severity != 'INFO'}


class RuleCoverageTest(_LintTestCase):

  def test_clean_portfolio_and_brief_pass(self):
    self.assertEqual(self.noisy(self.lint(_PORTFOLIO, 'portfolio')), set())
    brief = self.lint(_BRIEF, 'brief')
    self.assertEqual(self.noisy(brief), set())
    counts = [f.message for f in brief if f.code == 'DISC-PREMISE-COUNT']
    self.assertEqual(
        counts, ['Premises: 2 verified, 1 reported, 1 inferred, 1 assumed.']
    )

  def test_every_rule_has_a_mutant_that_fires(self):
    fixtures = {'brief': _BRIEF, 'portfolio': _PORTFOLIO}
    for mutant in _MUTANTS:
      with self.subTest(code=mutant.code):
        text = mutant.mutate(fixtures[mutant.mode])
        findings = self.lint(
            text, mutant.mode, files=mutant.files, **dict(mutant.options)
        )
        self.assertIn(mutant.code, {f.code for f in findings})
        severity = portfolio_lint._RULES[mutant.code].severity
        if severity != 'INFO':
          self.assertEqual(self.noisy(findings), {mutant.code})
    self.assertEqual(
        {mutant.code for mutant in _MUTANTS}, set(portfolio_lint._RULES)
    )


class OutcomeTest(_LintTestCase):

  def test_portfolio_with_no_candidate_is_valid(self):
    empty = _swap(_PORTFOLIO, _RANKED, 'None.\n\n')
    findings = self.lint(empty, 'portfolio', files={})
    self.assertEqual(self.noisy(findings), set())
    self.assertIn('DISC-NO-CANDIDATES', {f.code for f in findings})

  def test_set_notation_in_braces_is_not_an_unfilled_slot(self):
    findings = self.lint(_BRIEF + _SET_NOTATION_LINE, 'brief')
    self.assertNotIn('DISC-UNFILLED', {f.code for f in findings})
    slot = self.lint(_BRIEF + '\nSee {mechanism} for details.\n', 'brief')
    self.assertIn('DISC-UNFILLED', {f.code for f in slot})

  def test_inline_kill_log_verdict_is_validated(self):
    bad = _swap(_PORTFOLIO, '**Verdict:** Drop', '**Verdict:** Shelve')
    self.assertEqual(
        self.noisy(self.lint(bad, 'portfolio')), {'DISC-INVALID-VERDICT'}
    )

  def test_defer_is_a_verdict_only_in_the_kill_log(self):
    deferred = _swap(_PORTFOLIO, '**Verdict:** Drop', '**Verdict:** Defer')
    self.assertEqual(self.noisy(self.lint(deferred, 'portfolio')), set())
    ranked = _swap(
        _PORTFOLIO,
        '   * **Verdict:** Trade Secret',
        '   * **Verdict:** Defer',
    )
    self.assertEqual(
        self.noisy(self.lint(ranked, 'portfolio')), {'DISC-INVALID-VERDICT'}
    )
    brief = _swap(_BRIEF, 'Verdict:** Pursue IDF', 'Verdict:** Defer')
    self.assertIn(
        'DISC-INVALID-VERDICT',
        {f.code for f in self.lint(brief, 'brief')},
    )

  def test_ranked_entry_without_verdict_is_blocking(self):
    bad = _swap(_PORTFOLIO, '   * **Verdict:** Trade Secret\n', '')
    self.assertEqual(
        self.noisy(self.lint(bad, 'portfolio')), {'DISC-INVALID-VERDICT'}
    )

  def test_drop_is_rejected_in_ranked_candidates(self):
    bad = _swap(
        _PORTFOLIO,
        '   * **Verdict:** Trade Secret',
        '   * **Verdict:** Drop',
    )
    self.assertEqual(
        self.noisy(self.lint(bad, 'portfolio')), {'DISC-INVALID-VERDICT'}
    )

  def test_verdict_annotations_are_accepted(self):
    for value in (
        'Pursue IDF (urgent)', 'Pursue IDF, urgent', 'Pursue IDF. Urgent.',
        'Pursue IDF: urgent', 'Pursue IDF [inferred: grace period running]',
    ):
      with self.subTest(value=value):
        brief = _swap(_BRIEF, 'Verdict:** Pursue IDF', f'Verdict:** {value}')
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())
    kill = _swap(
        _PORTFOLIO,
        '**Verdict:** Drop — **Reason:** Routine change.',
        '**Verdict:** Drop. **Reason:** Routine change.',
    )
    self.assertEqual(self.noisy(self.lint(kill, 'portfolio')), set())

  def test_heading_entries_are_checked_and_bullets_are_blocking(self):
    headed = _swap(
        _swap(
            _PORTFOLIO, '1. **Zero-Copy Log Compaction**',
            '### 1. Zero-Copy Log Compaction',
        ),
        '2. **Internal Cache Prefetch Heuristic**',
        '### 2. Internal Cache Prefetch Heuristic',
    )
    self.assertEqual(self.noisy(self.lint(headed, 'portfolio')), set())
    self.assertEqual(
        self.noisy(self.lint(headed, 'portfolio', files={})),
        {'DISC-BRIEF-MISSING'},
    )
    bullets = _swap(
        _PORTFOLIO, '1. **Zero-Copy Log Compaction**',
        '* **Zero-Copy Log Compaction**',
    ).replace('2. **Internal Cache', '* **Internal Cache')
    self.assertEqual(
        self.noisy(self.lint(bullets, 'portfolio', files={})),
        {'DISC-RANKED-FORMAT'},
    )

  def test_scope_and_coverage_fields_are_required(self):
    no_scope = _swap(
        _PORTFOLIO,
        '* **Sources in scope:** `src/storage/` at commit `def5678`\n', '',
    )
    no_read = _swap(_PORTFOLIO, '* **Not inspected:** `src/net/`.\n', '')
    for text in (no_scope, no_read):
      self.assertEqual(
          self.noisy(self.lint(text, 'portfolio')), {'DISC-MISSING-FIELD'}
      )
    skipped = _swap(
        _PORTFOLIO, 'Config flag rename killed at Gate 1.', 'skipped'
    )
    self.assertEqual(
        self.noisy(self.lint(skipped, 'portfolio')), {'DISC-NO-CALIBRATION'}
    )
    not_run = _swap(
        _PORTFOLIO, 'Config flag rename killed at Gate 1.', 'not run'
    )
    self.assertEqual(self.noisy(self.lint(not_run, 'portfolio')), set())

  def test_search_scope_line_must_match_the_flag(self):
    self.assertEqual(
        self.noisy(self.lint(_PORTFOLIO, 'portfolio', independent=True)),
        {'DISC-SCOPE-MISMATCH'},
    )
    kbo = _swap(
        _PORTFOLIO, 'Corporate (no proactive patent search)',
        'Corporate, known baselines only',
    )
    self.assertEqual(
        self.noisy(self.lint(kbo, 'portfolio', known_baselines_only=True)),
        set(),
    )
    fetched = kbo + '\n* Baseline read [verified: fetched RFC 9000].\n'
    self.assertEqual(
        self.noisy(
            self.lint(fetched, 'portfolio', known_baselines_only=True)
        ),
        {'DISC-PROACTIVE-SEARCH'},
    )
    independent = _swap(
        _PORTFOLIO, 'Corporate (no proactive patent search)', 'Independent'
    )
    self.assertEqual(
        self.noisy(self.lint(independent, 'portfolio', independent=True)),
        set(),
    )

  def test_brief_in_subdirectory_and_unrelated_md_in_body(self):
    sub_portfolio = _swap(
        _PORTFOLIO,
        '1. **Zero-Copy Log Compaction** (`zero_copy_invention_brief.md`)\n'
        '   * **Verdict:** Pursue IDF',
        '1. **Zero-Copy Log Compaction** (`briefs/zero_copy_brief.md`)\n'
        '   * **Verdict:** Pursue IDF\n'
        '   * **Core contradiction:** Replaces `old_design.md` buffering.',
    )
    findings = self.lint(
        sub_portfolio,
        'portfolio',
        files={'briefs/zero_copy_brief.md': _BRIEF},
    )
    self.assertEqual(self.noisy(findings), set())

    brief_on_body_line = _swap(
        _PORTFOLIO,
        '1. **Zero-Copy Log Compaction** (`zero_copy_invention_brief.md`)\n'
        '   * **Verdict:** Pursue IDF',
        '1. **Zero-Copy Log Compaction**\n'
        '   * **Verdict:** Pursue IDF\n'
        '   * **Core contradiction:** Replaces `old_design.md` buffering.\n'
        '   * **Brief:** `briefs/zero_copy_brief.md`',
    )
    findings_body = self.lint(
        brief_on_body_line,
        'portfolio',
        files={'briefs/zero_copy_brief.md': _BRIEF},
    )
    self.assertEqual(self.noisy(findings_body), set())


class FirewallTest(_LintTestCase):

  def test_patent_citation_forms_are_caught(self):
    for cite in (
        'US20210123456A1', 'us20210123456a1', 'US 2021/0123456 A1',
        'US11234567B2', 'patents.google.com/patent/US11234567B2',
        'EP3456789A1', 'WO2021123456A1', 'PCT/US2021/012345',
        'U.S. Pat. No. 9,876,543', 'CN112345678A', 'JP2020123456A',
        'A search on Google Patents found a close match.',
        'Searched Google Patents with no hits.',
        'Espacenet returned none.',
        'See worldwide.espacenet.com for the family.',
        'Checked lens.org for similar claims.',
        'Ran a query in USPTO Public Search.',
        'US 9876543', 'EP 3 456 789 B1', 'EP 3456789', 'JP2020-123456A',
        'JP 2019-123456 A', 'KR 10-2021-0012345', 'DE 10 2019 123 456 A1',
        'US Patent Publication 2021/0123456',
        'U.S. Pat. Appl. Pub. No. 2020/0123456',
        'United States Patent 9,123,456',
        'U.S. Application No. 17/123,456', 'U.S. Ser. No. 17/123,456',
        'USRE45678', 'US D912,345', "the '543 patent",
        'a Google patent (9,876,543)', 'patent number 9123456',
        'Granted as patent CN12345678 last year.',
        'A Derwent query was run.', 'PatSnap shows two families.',
    ):
      with self.subTest(cite=cite):
        findings = self.lint(_BRIEF + f'\n{cite}\n', 'brief')
        self.assertEqual(self.noisy(findings), {'DISC-CORP-FIREWALL'})
        allowed = self.lint(_BRIEF + f'\n{cite}\n', 'brief', independent=True)
        self.assertEqual(self.noisy(allowed), set())

  def test_plain_text_is_not_a_citation(self):
    for text in (
        'No search of Google Patents was run.',
        'Patent search is deferred to patent counsel.',
        'The US 2026 budget covers 123456 units.',
        'Register EP0 holds 4096 bytes.',
        'Commit de123456 fixed the race.',
        'Commit ca987654a updated the parser.',
        'commit CA1234567', 'part number AU1234567', 'JP1234567 board',
        'CN12345678 connector', 'DE0123456789 is the ISIN.',
        'FR 2024/12345 invoice', 'RFC 9000 and ISO 26262 and CVE-2024-12345',
        'No third-party patent is cited or described here.',
        'Patent search left to counsel.',
    ):
      with self.subTest(text=text):
        findings = self.lint(_BRIEF + f'\n{text}\n', 'brief')
        self.assertEqual(self.noisy(findings), set())

  def test_external_source_is_reported_under_known_baselines_only(self):
    for label in (
        '[verified: RFC 9000 § 5]', '[verified: datasheet read online]',
    ):
      with self.subTest(label=label):
        brief = _swap(_BRIEF, '[verified: src/storage/wal.rs@a1b2c3d]', label)
        findings = self.lint(brief, 'brief', known_baselines_only=True)
        self.assertEqual(self.noisy(findings), {'DISC-PROACTIVE-SEARCH'})
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())

  def test_fetched_source_is_allowed_in_the_default_scope(self):
    fetched = _swap(
        _BRIEF,
        '[verified: src/storage/wal.rs@a1b2c3d]',
        '[verified: fetched https://example.org/journal-spec]',
    )
    self.assertEqual(self.noisy(self.lint(fetched, 'brief')), set())

  def test_local_web_or_search_paths_allowed_under_known_baselines_only(self):
    for local_ref in (
        '[verified: src/web/router.rs@a1b2c3d]',
        '[verified: pkg/search/index.go@a1b2c3d]',
    ):
      with self.subTest(local_ref=local_ref):
        brief = _swap(
            _BRIEF,
            '[verified: src/storage/wal.rs@a1b2c3d]',
            local_ref,
        )
        findings = self.lint(brief, 'brief', known_baselines_only=True)
        self.assertEqual(self.noisy(findings), set())


class ConceptionTest(_LintTestCase):

  _RECORD = (
      'Authored and committed in `a1b2c3d` after rejecting the WAL baseline.'
  )

  def test_ai_conception_wording_is_blocking(self):
    for text in (
        'The agent proposed the mechanism and the user approved it.',
        'Mechanism suggested by coding agent during the workshop.',
        'Generated by the model from the spec.',
        'Proposed by a large language model during design review.',
        'Generated by the coding assistant from the diff.',
        'The assistant identified the solution; inventor to be named.',
        'Conceived solely by AI without human workshop input.',
        "The mechanism was the assistant's idea; A. Rivera approved it.",
        'The AI model proposed the trailer reuse.',
    ):
      with self.subTest(text=text):
        findings = self.lint(_swap(_BRIEF, self._RECORD, text), 'brief')
        self.assertEqual(self.noisy(findings), {'DISC-NO-HUMAN-CONCEPTION'})

  def test_human_decisions_in_a_workshop_log_pass(self):
    for text in (
        'The agent mapped the contradiction; the inventor chose the trailer '
        'as the commit pointer.',
        'The threat model identified the replay risk; the author added the '
        'counter.',
        'The memory model identified the reordering hazard; the author added '
        'a fence.',
        'The consistency model suggested a stronger barrier; the author '
        'revised it.',
        'No AI system proposed any element of the mechanism.',
        'The mechanism was not generated by AI; A. Rivera conceived it.',
        'A. Rivera rejected the layout suggested by the assistant and chose '
        'the header reuse.',
        'The power model identified the erase as dominant; A. Rivera then '
        'proposed the reuse.',
        'The monitoring agent generated the trace A. Rivera used.',
    ):
      with self.subTest(text=text):
        findings = self.lint(_swap(_BRIEF, self._RECORD, text), 'brief')
        self.assertEqual(self.noisy(findings), set())

  def test_missing_inventor_or_record_is_blocking(self):
    no_name = _swap(
        _BRIEF,
        'Alex Rivera\n  `{INVENTOR_CONFIRM: co-authors}`.', '',
    )
    no_record = _swap(_BRIEF, f'  * {self._RECORD}\n', '')
    metadata_after_empty = _swap(
        _BRIEF,
        f'  * {self._RECORD}\n',
        '* **Notes:** Additional review pending.\n',
    )
    empty_sub_bullet = _swap(_BRIEF, f'  * {self._RECORD}\n', '  *\n')
    for text in (no_name, no_record, metadata_after_empty, empty_sub_bullet):
      findings = self.lint(text, 'brief')
      self.assertEqual(self.noisy(findings), {'DISC-NO-HUMAN-CONCEPTION'})


class DateTest(_LintTestCase):

  def test_bar_risk_counts_from_today(self):
    dated = _swap(
        _BRIEF, 'None yet\n  `{INVENTOR_CONFIRM: first ship date}`',
        'Shipped 2026-01-10',
    )
    recent = self.lint(dated, 'brief', today=datetime.date(2026, 11, 27))
    self.assertEqual(self.noisy(recent), set())
    late = self.lint(dated, 'brief', today=datetime.date(2027, 3, 1))
    self.assertEqual(self.noisy(late), {'DISC-BAR-RISK'})
    message = [f.message for f in late if f.code == 'DISC-BAR-RISK'][0]
    self.assertIn('First sale, offer, or public use', message)
    self.assertIn('2026-01-10', message)

  def test_bar_risk_reads_month_names_and_skips_non_events(self):
    old_month = _swap(
        _BRIEF, 'Unpublished [reported: repo owner]',
        'Public since November 2024 [reported: repo owner]',
    )
    self.assertEqual(
        self.noisy(self.lint(old_month, 'brief')), {'DISC-BAR-RISK'}
    )
    for status in (
        'Unpublished; internal doc dated 2024-01-01 [reported: repo owner]',
        'Not public; private repo created 2023-05-05 [reported: owner]',
    ):
      with self.subTest(status=status):
        brief = _swap(_BRIEF, 'Unpublished [reported: repo owner]', status)
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())
    no_sale = _swap(
        _BRIEF, 'None yet\n  `{INVENTOR_CONFIRM: first ship date}`',
        'None; prototype built 2024-02-02',
    )
    self.assertEqual(self.noisy(self.lint(no_sale, 'brief')), set())

  def test_date_inside_premise_label_does_not_trigger_bar_risk(self):
    audited = _swap(
        _BRIEF,
        'Unpublished [reported: repo owner]',
        'Unpublished [verified: audit 2024-06-01]',
    )
    self.assertEqual(self.noisy(self.lint(audited, 'brief')), set())

  def test_empty_bar_date_value_is_blocking(self):
    empty_sale = _swap(
        _BRIEF,
        'None yet\n  `{INVENTOR_CONFIRM: first ship date}` [assumed].',
        '',
    )
    self.assertEqual(
        self.noisy(self.lint(empty_sale, 'brief')), {'DISC-MISSING-BAR-DATE'}
    )

  def test_public_status_negation_and_published_date(self):
    ts_brief = _swap(_BRIEF, 'Verdict:** Pursue IDF', 'Verdict:** Trade Secret')
    for private_status in (
        'Not publicly available [reported: repo owner]',
        'Not open-sourced [reported: repo owner]',
    ):
      with self.subTest(private_status=private_status):
        brief = _swap(
            ts_brief, 'Unpublished [reported: repo owner]', private_status
        )
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())
    for public_status in (
        'Published 2026-10-01 [reported: repo owner]',
        'On GitHub since 2026-10-01 [reported: repo owner]',
    ):
      with self.subTest(public_status=public_status):
        pub_brief = _swap(
            ts_brief, 'Unpublished [reported: repo owner]', public_status
        )
        self.assertEqual(
            self.noisy(self.lint(pub_brief, 'brief')),
            {'DISC-TRADE-SECRET-PUBLIC'},
        )


class GroundingAndFormatTest(_LintTestCase):

  def test_quoted_source_comments_are_not_unresolved_tokens(self):
    for line in (
        '* The fence follows the `// TODO(b/123): remove workaround` comment '
        'at line 44, commit a1b2c3d.',
        '* Comment "XXX do not reorder" at latch.c:52.',
    ):
      with self.subTest(line=line):
        brief = _swap(
            _BRIEF, '## Human inventors', f'{line}\n\n## Human inventors'
        )
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())
    self.assertEqual(
        self.noisy(self.lint(_BRIEF + '\nFIXME before delivery.\n', 'brief')),
        {'DISC-TODO'},
    )

  def test_legal_opinion_guard_and_hedged_forms(self):
    for text in (
        'Counsel decides whether the mechanism is patentable.',
        'This brief does not claim the candidate is patentable.',
    ):
      with self.subTest(text=text):
        findings = self.lint(_BRIEF + f'\n{text}\n', 'brief')
        self.assertEqual(self.noisy(findings), set())
    for text in (
        'The candidate is likely patentable.',
        'The claims are novel and should be granted.',
    ):
      with self.subTest(text=text):
        findings = self.lint(_BRIEF + f'\n{text}\n', 'brief')
        self.assertEqual(self.noisy(findings), {'DISC-LEGAL-OPINION'})

  def test_shipped_dump_is_a_detectability_channel(self):
    brief = _swap(
        _BRIEF,
        'On-disk segment header format and write timing\n'
        '  [inferred: from the layout in compact.rs].',
        'Visible in a flash dump of a shipped device [assumed].',
    )
    self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())

  def test_missing_resource_is_not_a_solution_as_problem(self):
    brief = _swap(
        _BRIEF, 'Double-writing segments consumes 2x erase cycles',
        'The lack of a wear budget forces double writes',
    )
    self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())

  def test_no_verified_fires_even_with_zero_premise_labels(self):
    no_labels = portfolio_lint._LABEL_RE.sub('', _BRIEF)
    codes = self.noisy(self.lint(no_labels, 'brief'))
    self.assertIn('DISC-UNLABELED-PREMISE', codes)
    self.assertIn('DISC-NO-VERIFIED', codes)

  def test_bold_colon_and_wrapped_scores_are_parsed(self):
    reformatted = _swap(
        _BRIEF,
        '* **Novelty (`4`):** WAL baseline teaches away from inline commit.\n'
        '* **Detectability (`4`):** On-disk format inspection.\n'
        '* **Commercial tie (`4`):** Ships in the embedded storage stack.\n'
        '* **Readiness (`5`):** Implemented and tested.',
        '* **Novelty:** `4` — WAL baseline teaches away from inline commit.\n'
        '* **Detectability:**\n  `4` — On-disk format inspection.\n'
        '* **Commercial tie:** `4` — Ships in the embedded storage stack.\n'
        '* **Readiness**: `5` — Implemented and tested.',
    )
    self.assertEqual(self.noisy(self.lint(reformatted, 'brief')), set())

  def test_inline_code_braces_and_fenced_fill_slots(self):
    with_route = _swap(
        _BRIEF,
        'On-disk segment header format',
        'HTTP route `/v1/keys/{key_id}` and on-disk segment header format',
    )
    self.assertEqual(self.noisy(self.lint(with_route, 'brief')), set())

    base_slots = [
        f.message for f in self.lint(_BRIEF, 'brief')
        if f.code == 'DISC-FILL-SLOTS'
    ]
    with_fenced_slot = (
        _BRIEF + '\n```\n{INVENTOR_CONFIRM: inside fence}\n```\n'
    )
    fenced_slots = [
        f.message for f in self.lint(with_fenced_slot, 'brief')
        if f.code == 'DISC-FILL-SLOTS'
    ]
    self.assertEqual(base_slots, fenced_slots)

  def test_evidence_pr_mr_extensions_and_immutable_rfc(self):
    for pointer in (
        '`src/ui/panel.tsx` lines 10-40 in PR #123.',
        '`src/net/proto.capnp` in MR !456.',
        '`src/gpu/pass.wgsl` in https://github.com/org/repo/pull/789.',
        '`src/hw/alu.vhdl` in https://gitlab.com/org/repo/-/merge_requests/12.',
        'RFC 9000 § 5.1.',
    ):
      with self.subTest(pointer=pointer):
        brief = _swap(
            _BRIEF,
            '`src/storage/compact.rs` lines 40-88 at commit `a1b2c3d` '
            '(2026-09-12).',
            pointer,
        )
        self.assertEqual(self.noisy(self.lint(brief, 'brief')), set())


class CliTest(unittest.TestCase):

  def test_list_rules_and_exit_codes(self):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      status = portfolio_lint.main(['--list-rules', '--json'])
    self.assertEqual(status, 0)
    codes = {rule['code'] for rule in json.loads(out.getvalue())}
    self.assertEqual(codes, set(portfolio_lint._RULES))
    with tempfile.TemporaryDirectory() as tmp_dir:
      path = pathlib.Path(tmp_dir) / 'brief.md'
      path.write_text(_BRIEF + '\nUS11234567B2\n', encoding='utf-8')
      with contextlib.redirect_stdout(io.StringIO()):
        blocked = portfolio_lint.main([str(path), '--mode', 'brief'])
        allowed = portfolio_lint.main(
            [str(path), '--mode', 'brief', '--independent', '--strict']
        )
      self.assertEqual((blocked, allowed), (1, 0))
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
      self.assertEqual(portfolio_lint.main(['/nonexistent/brief.md']), 2)

  def test_non_utf8_input_exits_2_and_bad_brief_is_a_finding(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      bad = root / 'bad_invention_brief.md'
      bad.write_bytes(_BRIEF.encode('utf-8') + b'\xff\xfe\n')
      err = io.StringIO()
      with contextlib.redirect_stderr(err):
        status = portfolio_lint.main([str(bad), '--mode', 'brief'])
      self.assertEqual(status, 2)
      self.assertIn('Error reading', err.getvalue())
      (root / _BRIEF_NAME).write_bytes(b'\xff\xfe')
      portfolio = root / 'p_invention_portfolio.md'
      portfolio.write_text(_PORTFOLIO, encoding='utf-8')
      _, findings = portfolio_lint.lint_document(
          portfolio, mode='portfolio', today=_TODAY
      )
      self.assertIn('DISC-BRIEF-MISSING', {f.code for f in findings})

  def test_mutually_exclusive_scope_flags_rejected(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      path = pathlib.Path(tmp_dir) / 'brief.md'
      path.write_text(_BRIEF, encoding='utf-8')
      with self.assertRaises(ValueError):
        portfolio_lint.lint_document(
            path, mode='brief', independent=True, known_baselines_only=True
        )
      with contextlib.redirect_stderr(io.StringIO()):
        with self.assertRaises(SystemExit) as ctx:
          portfolio_lint.main(
              [str(path), '--independent', '--known-baselines-only']
          )
        self.assertEqual(ctx.exception.code, 2)

  def test_brief_oserror_reports_brief_path(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      portfolio_path = root / 'portfolio.md'
      brief_path = root / _BRIEF_NAME
      portfolio_path.write_text(_PORTFOLIO, encoding='utf-8')
      brief_path.write_text(_BRIEF, encoding='utf-8')
      brief_path.chmod(0o000)
      try:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
          status = portfolio_lint.main(
              [str(portfolio_path), '--mode', 'portfolio']
          )
      finally:
        brief_path.chmod(0o644)
      if status == 2:
        self.assertIn(_BRIEF_NAME, err.getvalue())


if __name__ == '__main__':
  unittest.main()
