#!/usr/bin/env -S python3 -P -B
"""Unit tests for law_currency_check.py.

Run from any working directory:
  <path>/law_currency_check_test.py -v
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
# Keep the skill directory free of __pycache__ when the tests run.
sys.dont_write_bytecode = True

import law_currency_check as lcc  # pylint: disable=wrong-import-position

_TODAY = datetime.date(2026, 11, 27)

_GOOD_LOG = """\
# Law currency log

Three check kinds exist:

* **Read in full:** this definition bullet is not an entry.

## How to use this log

1. Run the checker.

* **Not an entry:** bullets in this section are ignored.

## Checked points

Lead-in prose is allowed here.

* **Track One (`37 CFR 1.102(e)`):**
  * State: Annual cap of `20,000` requests.
  * Source: eCFR `37 CFR 1.102(e)`, `ecfr.gov`
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: `37 CFR 1.102` is amended.
* **Best mode and grace period under `35 U.S.C. § 102` and
  `35 U.S.C. § 112(a)`:**
  * Re-check when: Congress amends Title 35.
  * Volatile: No
  * Check kind: Read by reader agent
  * Checked: `2026-11-26`
  * Source: USPTO AIA examination page,
    `uspto.gov`
  * State: Worldwide prior art counts; best mode
    is still required.

### Web search only

* **Restriction practice (`MPEP § 806.05`):**
  * State: Distinct inventions draw a restriction requirement.
  * Source: Secondary sources.
  * Checked: 2026-11-20
  * Check kind: Web search
  * Volatile: No
  * Re-check when: The MPEP is revised.

## Not verified

* **Maintenance fee years:**
  * State: `filing_package_and_checklists.md` tells the user to calendar
    maintenance fees.
  * Source: None recorded.
  * Checked: Unknown
  * Check kind: Not verified
  * Volatile: Yes
  * Re-check when: Before the docket list is relied on.
"""

_FIELDS = {
    'State': 'The rule as recorded.',
    'Source': 'eCFR `37 CFR 1.102(e)`',
    'Checked': '2026-11-27',
    'Check kind': 'Read in full',
    'Volatile': 'Yes',
    'Re-check when': 'The rule is amended.',
}


def _log(section: str = 'Checked points', **overrides: str | None) -> str:
  """Builds a one-entry log; a None override removes that field."""
  fields = dict(_FIELDS)
  for key, value in overrides.items():
    name = key.replace('_', ' ').replace('Re check', 'Re-check')
    if value is None:
      del fields[name]
    else:
      fields[name] = value
  lines = [f'## {section}', '', '* **Topic:**']
  lines += [f'  * {name}: {value}' for name, value in fields.items()]
  return '\n'.join(lines) + '\n'


def _check(text: str, today: datetime.date = _TODAY, max_age: int = 183):
  """Parses and checks log text; returns (entries, findings)."""
  entries, findings = lcc.parse_log(text)
  for entry in entries:
    findings.extend(lcc.check_entry(entry, today, max_age))
  return entries, findings


def _codes(findings, severity: str | None = None) -> list[str]:
  """Returns the finding codes, optionally for one severity."""
  return [f.code for f in findings if severity in (None, f.severity)]


def _run(*argv: str) -> tuple[int, str, str]:
  """Runs the CLI in process; returns (exit code, stdout, stderr)."""
  out, err = io.StringIO(), io.StringIO()
  with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    try:
      code = lcc.main(list(argv))
    except SystemExit as exit_error:  # argparse rejects bad arguments.
      code = exit_error.code
  return code, out.getvalue(), err.getvalue()


class _TempDirTest(unittest.TestCase):
  """Base class that provides a temporary skill directory layout."""

  def setUp(self):
    super().setUp()
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.root = pathlib.Path(temp.name)
    self.refs = self.root / 'references'
    self.refs.mkdir()
    self.log = self.refs / 'law_currency.md'

  def write_log(self, text: str = _GOOD_LOG) -> str:
    self.log.write_text(text, encoding='utf-8')
    return str(self.log)


class ParseTest(unittest.TestCase):

  def test_well_formed_log_has_no_errors(self):
    entries, findings = _check(_GOOD_LOG)
    self.assertEqual(_codes(findings, 'ERROR'), [])
    self.assertEqual(
        [e.topic for e in entries],
        [
            'Track One (`37 CFR 1.102(e)`)',
            'Best mode and grace period under `35 U.S.C. § 102` and '
            '`35 U.S.C. § 112(a)`',
            'Restriction practice (`MPEP § 806.05`)',
            'Maintenance fee years',
        ],
    )
    self.assertEqual(
        [e.section for e in entries],
        ['Checked points'] * 3 + ['Not verified'],
    )
    self.assertEqual(_codes(findings), ['not-verified'])

  def test_intro_and_how_to_use_bullets_are_not_entries(self):
    entries, _ = lcc.parse_log(_GOOD_LOG)
    topics = ' '.join(''.join(e.topic_parts) for e in entries)
    self.assertNotIn('Read in full:', topics)
    self.assertNotIn('Not an entry', topics)

  def test_field_order_is_free_and_values_may_wrap(self):
    entries, _ = _check(_GOOD_LOG)
    entry = entries[1]
    self.assertEqual(entry.line, 24)
    self.assertEqual(
        entry.value('State'),
        'Worldwide prior art counts; best mode is still required.',
    )
    self.assertEqual(
        entry.value('Source'), 'USPTO AIA examination page, `uspto.gov`'
    )
    self.assertEqual(entry.age_days, 1)

  def test_value_may_start_on_the_next_line(self):
    text = _log(State='\n    The rule,\n    wrapped.')
    entries, findings = _check(text)
    self.assertEqual(_codes(findings), [])
    self.assertEqual(entries[0].value('State'), 'The rule, wrapped.')

  def test_sub_bullets_inside_a_field_are_part_of_its_value(self):
    text = _log(State='Two parts:\n    * first part\n    * second part')
    entries, findings = _check(text)
    self.assertEqual(_codes(findings), [])
    self.assertEqual(
        entries[0].value('State'), 'Two parts: first part second part'
    )

  def test_code_fence_is_skipped(self):
    text = (
        '## Checked points\n\n```\n* **Template:**\n  * State: {x}\n```\n\n'
        + _log().split('\n', 2)[2]
    )
    entries, findings = _check(text)
    self.assertEqual([e.topic for e in entries], ['Topic'])
    self.assertEqual(_codes(findings), [])

  def test_nested_shorter_or_other_char_fence_does_not_close_outer(self):
    text = (
        '## Checked points\n\n'
        '````markdown\n'
        '```\n* **Inner1:**\n```\n'
        '~~~\n* **Inner2:**\n~~~\n'
        '````\n\n'
        + _log().split('\n', 2)[2]
    )
    entries, findings = _check(text)
    self.assertEqual([e.topic for e in entries], ['Topic'])
    self.assertEqual(_codes(findings), [])

  def test_entries_added_later_in_any_section_order_are_parsed(self):
    text = _log('Not verified', Checked='Unknown', Check_kind='Not verified')
    text += '\n' + _log()
    entries, findings = _check(text)
    self.assertEqual(len(entries), 2)
    self.assertEqual(_codes(findings), ['not-verified'])


class MalformedFieldTest(unittest.TestCase):

  def test_each_missing_field_is_an_error(self):
    for name in lcc.FIELD_NAMES:
      with self.subTest(field=name):
        fields = {k: v for k, v in _FIELDS.items() if k != name}
        body = '\n'.join(f'  * {k}: {v}' for k, v in fields.items())
        _, findings = _check(f'## Checked points\n\n* **Topic:**\n{body}\n')
        errors = [f for f in findings if f.severity == 'ERROR']
        self.assertEqual([f.code for f in errors], ['missing-field'])
        self.assertIn(f'`{name}:`', errors[0].message)
        self.assertEqual(errors[0].topic, 'Topic')
        self.assertEqual(errors[0].line, 3)

  def test_empty_field_is_an_error(self):
    _, findings = _check(_log(Source=''))
    self.assertEqual(_codes(findings, 'ERROR'), ['empty-field'])

  def test_old_field_labels_are_errors(self):
    text = _log(State=None, Check_kind=None)
    text += '  * State recorded: The rule.\n  * Kind of check: Read in full\n'
    _, findings = _check(text)
    self.assertEqual(
        sorted(_codes(findings, 'ERROR')),
        ['missing-field', 'missing-field', 'unknown-field', 'unknown-field'],
    )

  def test_nested_bullet_without_label_is_an_error(self):
    _, findings = _check(_log() + '  * `2026-11-27` without a label\n')
    self.assertEqual(_codes(findings, 'ERROR'), ['unknown-field'])

  def test_duplicate_field_is_an_error(self):
    _, findings = _check(_log() + '  * Volatile: No\n')
    self.assertEqual(_codes(findings, 'ERROR'), ['duplicate-field'])

  def test_bad_dates_are_errors(self):
    bad = (
        '`2026-11-26`/`27`',
        '2026-11-26 and 2026-11-27',
        '2026-11',
        '2026-02-30',
        '26 Nov 2026',
        'Read in full (2026-11-26)',
    )
    for value in bad:
      with self.subTest(value=value):
        _, findings = _check(_log(Checked=value))
        self.assertEqual(_codes(findings, 'ERROR'), ['bad-date'])

  def test_bad_check_kind_is_an_error(self):
    for value in ('Skimmed', 'Read in full (`2026-11-26`): eCFR'):
      with self.subTest(value=value):
        _, findings = _check(_log(Check_kind=value))
        self.assertEqual(_codes(findings, 'ERROR'), ['bad-check-kind'])

  def test_each_check_kind_is_accepted(self):
    for value in ('Read in full', 'read by reader agent', 'Web search.'):
      with self.subTest(value=value):
        _, findings = _check(_log(Check_kind=value))
        self.assertEqual(_codes(findings), [])

  def test_volatile_with_qualifier_is_an_error(self):
    _, findings = _check(_log(Volatile='Yes (for office limits)'))
    self.assertEqual(_codes(findings, 'ERROR'), ['bad-volatile'])

  def test_top_level_bullet_that_is_not_an_entry_is_an_error(self):
    text = '## Checked points\n\n* Surcharges at 6 years, *Amgen* (`2023`).\n'
    entries, findings = _check(text)
    self.assertEqual(entries, [])
    self.assertEqual(_codes(findings, 'ERROR'), ['bullet-not-entry'])
    self.assertEqual(findings[0].line, 3)

  def test_text_after_topic_is_an_error(self):
    text = _log().replace('* **Topic:**', '* **Topic:** some state')
    _, findings = _check(text)
    self.assertEqual(_codes(findings, 'ERROR'), ['bad-topic'])

  def test_unclosed_topic_is_an_error(self):
    _, findings = _check(_log().replace('* **Topic:**', '* **Topic:'))
    self.assertEqual(_codes(findings, 'ERROR'), ['bad-topic'])

  def test_log_without_entries_is_an_error(self):
    with tempfile.TemporaryDirectory() as temp:
      path = pathlib.Path(temp) / 'law_currency.md'
      path.write_text('# Log\n\n## Checked points\n\nNone.\n', encoding='utf-8')
      report = lcc.check_log(path, _TODAY)
    self.assertEqual(_codes(report.findings, 'ERROR'), ['no-entries'])


class AgeAndVerificationTest(unittest.TestCase):

  def _checked(self, days_ago: int, **overrides):
    checked = (_TODAY - datetime.timedelta(days=days_ago)).isoformat()
    return _check(_log(Checked=checked, **overrides))

  def test_exactly_maximum_age_is_not_stale(self):
    entries, findings = self._checked(183)
    self.assertEqual(_codes(findings), [])
    self.assertEqual(entries[0].age_days, 183)
    self.assertFalse(entries[0].stale)

  def test_one_day_over_maximum_age_is_stale(self):
    entries, findings = self._checked(184)
    self.assertEqual(_codes(findings, 'WARNING'), ['stale'])
    self.assertIn('184 days old', findings[0].message)
    self.assertTrue(entries[0].stale)

  def test_non_volatile_entry_is_never_stale(self):
    _, findings = self._checked(4000, Volatile='No')
    self.assertEqual(_codes(findings), [])

  def test_maximum_age_is_configurable(self):
    text = _log(Checked='2026-11-17')
    self.assertEqual(_codes(_check(text, max_age=10)[1]), [])
    self.assertEqual(_codes(_check(text, max_age=9)[1]), ['stale'])

  def test_future_date_is_an_error(self):
    entries, findings = _check(_log(Checked='2026-11-28'))
    self.assertEqual(_codes(findings), ['future-date'])
    self.assertEqual(findings[0].severity, 'ERROR')
    self.assertIsNone(entries[0].age_days)

  def test_today_is_not_a_future_date(self):
    entries, findings = _check(_log(Checked='2026-11-27'))
    self.assertEqual(_codes(findings), [])
    self.assertEqual(entries[0].age_days, 0)

  def test_unknown_date_is_a_warning(self):
    entries, findings = _check(_log(Checked='Unknown'))
    self.assertEqual(_codes(findings), ['not-verified'])
    self.assertEqual(findings[0].severity, 'WARNING')
    self.assertIn('relied on but not verified', findings[0].message)
    self.assertEqual(entries[0].unverified, 'Checked: Unknown')

  def test_not_verified_kind_is_a_warning(self):
    text = _log('Not verified', Checked='Unknown', Check_kind='Not verified')
    entries, findings = _check(text)
    self.assertEqual(_codes(findings), ['not-verified'])
    self.assertEqual(
        entries[0].unverified, 'Checked: Unknown; Check kind: Not verified'
    )

  def test_unknown_in_other_fields_is_a_warning(self):
    for name in ('State', 'Source', 'Re_check_when', 'Volatile'):
      with self.subTest(field=name):
        _, findings = _check(_log(**{name: 'Unknown'}))
        self.assertEqual(_codes(findings), ['unknown-value'])
        self.assertEqual(findings[0].severity, 'WARNING')

  def test_unknown_volatility_is_treated_as_volatile(self):
    _, findings = self._checked(184, Volatile='Unknown')
    self.assertEqual(_codes(findings), ['unknown-value', 'stale'])

  def test_check_kind_must_match_not_verified_section(self):
    _, findings = _check(_log('Not verified (model recall)'))
    self.assertEqual(_codes(findings), ['section-mismatch'])
    text = _log(Checked='Unknown', Check_kind='Not verified')
    _, findings = _check(text)
    self.assertEqual(_codes(findings), ['not-verified', 'section-mismatch'])


class ExtractCitationsTest(unittest.TestCase):

  def test_citation_forms(self):
    cases = {
        'see `37 CFR 1.84(a)(1)`.': ['37 CFR 1.84(a)(1)'],
        '`37 CFR 1.97, 1.98,\n  1.17(v)`': [
            '37 CFR 1.97',
            '37 CFR 1.98',
            '37 CFR 1.17(v)',
        ],
        '(`37 CFR\n  1.17(w)`)': ['37 CFR 1.17(w)'],
        '37 CFR 5.11-5.13': ['37 CFR 5.11', '37 CFR 5.12', '37 CFR 5.13'],
        'under 37 CFR 1.52-1.84': ['37 CFR 1.52', '37 CFR 1.84'],
        '`37 CFR 1.116(b)(3),(e)`': ['37 CFR 1.116(b)(3)', '37 CFR 1.116(e)'],
        'margins (37 CFR 1.84(g)), 2.5 cm': ['37 CFR 1.84(g)'],
        'margins of 37 CFR 1.84, 2.5 cm': ['37 CFR 1.84'],
        '35 U.S.C. §§ 184-185': ['35 U.S.C. § 184', '35 U.S.C. § 185'],
        '`35 U.S.C. § 122(b)(2)(B)`': ['35 U.S.C. § 122(b)(2)(B)'],
        '35 U.S.C. § 133, 6 total': ['35 U.S.C. § 133'],
        '35 U.S.C. 101 rejection': ['35 U.S.C. § 101'],
        '35 U.S.C. §§ 41(h), 123; 37 CFR 1.27, 1.29': [
            '37 CFR 1.27',
            '37 CFR 1.29',
            '35 U.S.C. § 41(h)',
            '35 U.S.C. § 123',
        ],
        '35 U.S.C. §§ 102, 103, 6 months later': [
            '35 U.S.C. § 102',
            '35 U.S.C. § 103',
        ],
        'MPEP §§ 714.12-714.13': ['MPEP § 714.12', 'MPEP § 714.13'],
        'MPEP §§ 706.07(f), 714.12 and 714.13.': [
            'MPEP § 706.07(f)',
            'MPEP § 714.12',
            'MPEP § 714.13',
        ],
        '(MPEP § 713). Analytics': ['MPEP § 713'],
        'MPEP § 2106.04(d)(1).': ['MPEP § 2106.04(d)(1)'],
        'PCT Rules 5, 6, 13, 20.5-20.8 (`2026-01-01`)': [
            'PCT Rule 5',
            'PCT Rule 6',
            'PCT Rule 13',
            'PCT Rule 20.5',
            'PCT Rule 20.6',
            'PCT Rule 20.7',
            'PCT Rule 20.8',
        ],
        '`PCT Rule 26bis.3`; `PCT Rule 6.4(a)`': [
            'PCT Rule 26bis.3',
            'PCT Rule 6.4(a)',
        ],
        'Rule 20.8 and Article 123(2) EPC': [],
    }
    for text, expected in cases.items():
      with self.subTest(text=text):
        found = [c.label() for c in lcc.extract_citations(text)]
        self.assertEqual(found, expected)


class ScanReferencesTest(_TempDirTest):

  def setUp(self):
    super().setUp()
    self.write_log()
    (self.refs / 'drafting.md').write_text(
        'Margins follow `37 CFR 1.84(g)` and `37 CFR 1.84(a)(1)`.\n'
        'Track One: `37 CFR 1.102(e)(1)`. Fees: `37 CFR\n  1.17(w)`.\n'
        'Best mode: `35 U.S.C. § 112(a)`. Claims: 35 U.S.C. § 112(b).\n',
        encoding='utf-8',
    )
    (self.refs / 'prosecution.md').write_text(
        'Interview (MPEP § 713). Restriction: MPEP § 806.05(j).\n'
        'Drawings again: 37 CFR 1.84. Unity: PCT Rule 13.1.\n',
        encoding='utf-8',
    )
    (self.refs / 'notes.txt').write_text('37 CFR 9.99\n', encoding='utf-8')
    (self.root / 'SKILL.md').write_text(
        'Audits claims under 35 U.S.C. § 112(b) and `37 CFR 1.84`.\n',
        encoding='utf-8',
    )

  def _gaps(self):
    report = lcc.check_log(self.log, _TODAY, references_dir=self.refs)
    return report, {gap.citation: gap for gap in report.gaps}

  def test_reports_citations_missing_from_the_log(self):
    _, gaps = self._gaps()
    self.assertEqual(
        sorted(gaps),
        [
            '35 U.S.C. § 112',
            '37 CFR 1.17',
            '37 CFR 1.84',
            'MPEP § 713',
            'MPEP § 806.05(j)',
            'PCT Rule 13.1',
        ],
    )

  def test_groups_by_provision_with_forms_files_and_mentions(self):
    _, gaps = self._gaps()
    drawings = gaps['37 CFR 1.84']
    self.assertEqual(
        drawings.forms, ('37 CFR 1.84', '37 CFR 1.84(a)(1)', '37 CFR 1.84(g)')
    )
    self.assertEqual(
        drawings.files, ('SKILL.md', 'drafting.md', 'prosecution.md')
    )
    self.assertEqual(drawings.mentions, 4)

  def test_logged_provision_covers_its_paragraphs_only(self):
    _, gaps = self._gaps()
    # The log names 37 CFR 1.102(e), 35 U.S.C. § 112(a), and MPEP § 806.05.
    # An MPEP subsection is its own text, so MPEP § 806.05(j) stays unlogged.
    self.assertNotIn('37 CFR 1.102', gaps)
    self.assertIn('MPEP § 806.05(j)', gaps)
    self.assertEqual(gaps['35 U.S.C. § 112'].forms, ('35 U.S.C. § 112(b)',))
    self.assertEqual(gaps['35 U.S.C. § 112'].files, ('SKILL.md', 'drafting.md'))

  def test_most_mentioned_gap_comes_first(self):
    report, _ = self._gaps()
    self.assertEqual(report.gaps[0].citation, '37 CFR 1.84')

  def test_gaps_are_info_findings_and_do_not_fail_the_run(self):
    report, gaps = self._gaps()
    self.assertEqual(report.count('INFO'), len(gaps))
    self.assertEqual(report.count('ERROR'), 0)
    code, out, _ = _run(
        str(self.log), '--today', '2026-11-27', '--references-dir',
        str(self.refs),
    )
    self.assertEqual(code, 0)
    self.assertIn('Cited but not logged (6):', out)
    self.assertIn(
        '[INFO] MPEP § 713 (1 mentions): prosecution.md', out
    )

  def test_log_itself_and_non_markdown_files_are_not_scanned(self):
    _, gaps = self._gaps()
    self.assertNotIn('37 CFR 9.99', gaps)
    files = {name for gap in gaps.values() for name in gap.files}
    self.assertNotIn('law_currency.md', files)

  def test_without_references_dir_no_scan_happens(self):
    report = lcc.check_log(self.log, _TODAY)
    self.assertEqual(report.gaps, [])
    self.assertEqual(report.count('INFO'), 0)


class OutputAndExitCodeTest(_TempDirTest):

  def test_text_output_starts_with_summary_of_counts(self):
    code, out, _ = _run(self.write_log(), '--today', '2026-11-27')
    self.assertEqual(code, 0)
    lines = out.splitlines()
    self.assertEqual(
        lines[0],
        'law_currency_check: law_currency.md -> 4 entries, 0 ERROR, '
        '1 WARNING, 0 INFO',
    )
    self.assertIn(
        '  law_currency.md, section "Checked points": 3 entries', lines
    )
    self.assertIn(
        '  law_currency.md, section "Not verified": 1 entries', lines
    )
    self.assertIn('Relied on but not verified (1):', lines)
    self.assertIn('law_currency.md:47, "Maintenance fee years"', out)

  def test_json_shape(self):
    (self.refs / 'other.md').write_text('See MPEP § 713.\n', encoding='utf-8')
    code, out, _ = _run(
        self.write_log(), '--today', '2027-06-01', '--json',
        '--references-dir', str(self.refs),
    )
    self.assertEqual(code, 0)
    data = json.loads(out)
    self.assertEqual(
        sorted(data),
        [
            'cited_not_logged',
            'entries',
            'entry_count',
            'error_count',
            'files',
            'findings',
            'info_count',
            'max_age_days',
            'not_verified',
            'sections',
            'stale',
            'today',
            'warning_count',
        ],
    )
    self.assertEqual(data['today'], '2027-06-01')
    self.assertEqual(data['max_age_days'], 183)
    self.assertEqual(
        (data['entry_count'], data['error_count'], data['warning_count']),
        (4, 0, 2),
    )
    self.assertEqual(data['info_count'], 1)
    self.assertEqual(
        data['sections'],
        [
            {
                'file': 'law_currency.md',
                'section': 'Checked points',
                'entries': 3,
            },
            {
                'file': 'law_currency.md',
                'section': 'Not verified',
                'entries': 1,
            },
        ],
    )
    first = data['entries'][0]
    self.assertEqual(
        sorted(first),
        [
            'age_days',
            'fields',
            'file',
            'line',
            'not_verified',
            'section',
            'stale',
            'topic',
        ],
    )
    self.assertEqual(sorted(first['fields']), sorted(lcc.FIELD_NAMES))
    self.assertEqual(first['age_days'], 186)
    self.assertTrue(first['stale'])
    self.assertEqual(
        data['stale'],
        [
            {
                'file': 'law_currency.md',
                'topic': 'Track One (`37 CFR 1.102(e)`)',
                'line': 17,
                'checked': '2026-11-27',
                'age_days': 186,
            }
        ],
    )
    self.assertEqual(
        data['not_verified'],
        [
            {
                'file': 'law_currency.md',
                'topic': 'Maintenance fee years',
                'line': 47,
                'reason': 'Checked: Unknown; Check kind: Not verified',
            }
        ],
    )
    self.assertEqual(
        data['cited_not_logged'],
        [
            {
                'citation': 'MPEP § 713',
                'forms': ['MPEP § 713'],
                'files': ['other.md'],
                'mentions': 1,
            }
        ],
    )
    self.assertEqual(
        sorted(data['findings'][0]),
        ['code', 'file', 'line', 'message', 'severity', 'topic'],
    )

  def test_exit_0_with_warnings_and_1_under_strict(self):
    path = self.write_log()
    self.assertEqual(_run(path, '--today', '2026-11-27')[0], 0)
    self.assertEqual(_run(path, '--today', '2026-11-27', '--strict')[0], 1)

  def test_exit_0_under_strict_without_warnings(self):
    path = self.write_log(_log())
    self.assertEqual(_run(path, '--today', '2026-11-27', '--strict')[0], 0)

  def test_exit_1_on_error(self):
    path = self.write_log(_log(Checked='`2026-11-26`/`27`'))
    code, out, _ = _run(path, '--today', '2026-11-27')
    self.assertEqual(code, 1)
    self.assertIn('1 ERROR', out.splitlines()[0])
    self.assertIn('[ERROR] law_currency.md:3, "Topic": bad-date', out)

  def test_exit_1_on_future_date(self):
    path = self.write_log(_log())
    self.assertEqual(_run(path, '--today', '2026-11-26')[0], 1)

  def test_stale_entry_fails_only_under_strict(self):
    path = self.write_log(_log())
    # 2026-11-27 plus 183 days is 2027-05-29.
    code, out, _ = _run(path, '--today', '2027-05-29')
    self.assertEqual(code, 0)
    self.assertNotIn('Stale', out)
    code, out, _ = _run(path, '--today', '2027-05-30')
    self.assertEqual(code, 0)
    self.assertIn('Stale volatile entries (1):', out)
    self.assertIn('184 days old (maximum 183)', out)
    self.assertEqual(_run(path, '--today', '2027-05-30', '--strict')[0], 1)
    args = (path, '--today', '2027-05-30', '--max-age-days', '365')
    self.assertEqual(_run(*args, '--strict')[0], 0)

  def test_exit_2_on_unreadable_log(self):
    code, out, err = _run(str(self.refs / 'missing.md'))
    self.assertEqual(code, 2)
    self.assertEqual(out, '')
    self.assertIn('Error reading input', err)

  def test_exit_2_on_missing_references_dir(self):
    args = (self.write_log(), '--references-dir', str(self.root / 'nope'))
    self.assertEqual(_run(*args)[0], 2)

  def test_exit_2_on_bad_arguments(self):
    path = self.write_log()
    self.assertEqual(_run(path, '--today', '27 Nov 2026')[0], 2)
    self.assertEqual(_run(path, '--max-age-days', '-1')[0], 2)
    self.assertEqual(_run()[0], 2)

  def test_today_defaults_to_the_current_date(self):
    path = self.write_log(_log(Checked=datetime.date.today().isoformat()))
    self.assertEqual(_run(path, '--strict')[0], 0)


class MultiFileLogTest(_TempDirTest):
  """Checks merging of a multi-file law currency log."""

  def test_two_log_files_merge_citations_and_skip_both_from_scan(self):
    log1 = self.write_log(_log(Source='`37 CFR 1.102(e)`'))
    log2_path = self.refs / 'law_currency_post_filing.md'
    log2_path.write_text(_log(Source='`37 CFR 1.121`'), encoding='utf-8')
    (self.refs / 'ref.md').write_text(
        'Uses `37 CFR 1.102(e)`, `37 CFR 1.121`, and `37 CFR 1.56`.\n',
        encoding='utf-8',
    )
    code, out, _ = _run(
        log1, str(log2_path), '--today', '2026-11-27',
        '--references-dir', str(self.refs),
    )
    self.assertEqual(code, 0)
    self.assertIn('law_currency.md, law_currency_post_filing.md -> 2 entries',
                  out)
    self.assertIn('37 CFR 1.56', out)
    self.assertNotIn('37 CFR 1.121 (', out)
    self.assertNotIn('law_currency_post_filing.md\n', out)


class ShippedLogTest(unittest.TestCase):
  """Guards the format of the logs that ship with the skill."""

  def test_shipped_logs_have_no_errors(self):
    scripts_dir = pathlib.Path(__file__).resolve().parent
    references = scripts_dir.parent / 'references'
    logs = [
        references / 'law_currency.md',
        references / 'law_currency_post_filing.md',
    ]
    if not all(p.is_file() for p in logs):
      self.skipTest('shipped law currency logs are not next to scripts/')
    # A far-future date keeps this test independent of the day it runs.
    report = lcc.check_logs(
        logs, datetime.date(9999, 12, 31), references_dir=references
    )
    errors = [
        f'{f.file}:{f.line} "{f.topic}": {f.code}: {f.message}'
        for f in report.findings
        if f.severity == 'ERROR'
    ]
    self.assertEqual(errors, [])
    self.assertGreater(len(report.entries), 30)


if __name__ == '__main__':
  unittest.main()
