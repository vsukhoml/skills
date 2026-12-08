#!/usr/bin/env -S python3 -P -B
"""Unit and end-to-end tests for patent_docket.py.

Run from any working directory:
  <path>/patent_docket_test.py -v
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import io
import json
import os
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
# Keep the skill directory free of __pycache__ when the tests run.
sys.dont_write_bytecode = True

import patent_docket  # pylint: disable=wrong-import-position

_SCRIPT = pathlib.Path(__file__).resolve().parent / 'patent_docket.py'
_TODAY = datetime.date(2026, 11, 27)
_ITEM_KEYS = {
    'date', 'weekday', 'adjusted_date', 'adjusted_weekday', 'event',
    'basis', 'extendable', 'status', 'note', 'business_day_rule',
}
_TOP_KEYS = {
    'notice', 'today', 'earliest_priority_date', 'inputs', 'items',
    'warnings',
}


def _d(text: str) -> datetime.date:
  """Parses an ISO date for test brevity."""
  return datetime.date.fromisoformat(text)


def _docket(**kwargs) -> dict:
  """Builds a docket with a fixed `today` and ISO-string date arguments."""
  parsed = {
      key: _d(value) if key != 'office_action_kind' else value
      for key, value in kwargs.items()
  }
  parsed.setdefault('today', _TODAY)
  return patent_docket.build_docket(**parsed)


def _dates(docket: dict, fragment: str) -> list[str]:
  """Returns the dates of the items whose event contains `fragment`."""
  return [
      item['date'] for item in docket['items'] if fragment in item['event']
  ]


def _one(docket: dict, fragment: str) -> dict:
  """Returns the single item whose event contains `fragment`."""
  found = [item for item in docket['items'] if fragment in item['event']]
  if len(found) != 1:
    raise AssertionError(f'{fragment!r} matched {len(found)} items')
  return found[0]


def _run_main(argv: list[str]) -> tuple[int, str, str]:
  """Runs main() in process and returns (exit code, stdout, stderr)."""
  out, err = io.StringIO(), io.StringIO()
  with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    try:
      code = patent_docket.main(argv)
    except SystemExit as exit_error:
      code = exit_error.code
  return code, out.getvalue(), err.getvalue()


class AddMonthsTest(unittest.TestCase):

  def test_clamps_to_end_of_february(self):
    self.assertEqual(
        patent_docket.add_months(_d('2027-01-31'), 1), _d('2027-02-28')
    )

  def test_clamps_to_leap_day(self):
    self.assertEqual(
        patent_docket.add_months(_d('2028-01-31'), 1), _d('2028-02-29')
    )

  def test_mpep_example_november_30_plus_three(self):
    self.assertEqual(
        patent_docket.add_months(_d('2026-11-30'), 3), _d('2027-02-28')
    )
    self.assertEqual(
        patent_docket.add_months(_d('2027-11-30'), 3), _d('2028-02-29')
    )

  def test_mpep_example_february_28_is_not_end_of_month_sticky(self):
    self.assertEqual(
        patent_docket.add_months(_d('2027-02-28'), 3), _d('2027-05-28')
    )

  def test_clamps_to_thirty_day_month(self):
    self.assertEqual(
        patent_docket.add_months(_d('2027-01-31'), 3), _d('2027-04-30')
    )
    self.assertEqual(
        patent_docket.add_months(_d('2027-05-31'), 1), _d('2027-06-30')
    )

  def test_crosses_year_boundary(self):
    self.assertEqual(
        patent_docket.add_months(_d('2026-11-15'), 2), _d('2027-01-15')
    )
    self.assertEqual(
        patent_docket.add_months(_d('2026-12-31'), 14), _d('2028-02-29')
    )
    self.assertEqual(
        patent_docket.add_months(_d('2026-06-10'), 30), _d('2028-12-10')
    )

  def test_zero_months_is_identity(self):
    self.assertEqual(
        patent_docket.add_months(_d('2028-02-29'), 0), _d('2028-02-29')
    )

  def test_leap_day_plus_twelve_months(self):
    self.assertEqual(
        patent_docket.add_months(_d('2028-02-29'), 12), _d('2029-02-28')
    )

  def test_add_years_from_leap_day(self):
    self.assertEqual(
        patent_docket.add_years(_d('2028-02-29'), 1), _d('2029-02-28')
    )
    self.assertEqual(
        patent_docket.add_years(_d('2028-02-29'), 4), _d('2032-02-29')
    )

  def test_century_non_leap_year(self):
    self.assertEqual(
        patent_docket.add_months(_d('2100-01-31'), 1), _d('2100-02-28')
    )


class ParseDateTest(unittest.TestCase):

  def test_valid_date(self):
    self.assertEqual(patent_docket.parse_date('2026-01-05'), _d('2026-01-05'))

  def test_rejects_malformed_or_impossible_dates(self):
    for text in (
        '2026-1-5', '20260105', '01/05/2026', '2026-02-30', '2027-02-29',
        '2026-13-01', '', 'today', '2026-01-05T00:00',
    ):
      with self.subTest(text=text):
        with self.assertRaises(argparse.ArgumentTypeError):
          patent_docket.parse_date(text)


class ClassifyTest(unittest.TestCase):

  def test_boundaries(self):
    cases = (
        ('2026-11-26', patent_docket.STATUS_PAST),
        ('2026-11-27', patent_docket.STATUS_SOON),
        ('2026-12-27', patent_docket.STATUS_SOON),
        ('2026-12-28', patent_docket.STATUS_FUTURE),
        ('2020-01-01', patent_docket.STATUS_PAST),
    )
    for text, expected in cases:
      with self.subTest(date=text):
        self.assertEqual(patent_docket.classify(_d(text), _TODAY), expected)

  def test_status_strings(self):
    self.assertEqual(patent_docket.STATUS_PAST, 'past')
    self.assertEqual(patent_docket.STATUS_SOON, 'due within 30 days')
    self.assertEqual(patent_docket.STATUS_FUTURE, 'future')

  def test_items_carry_status_for_today(self):
    docket = _docket(provisional='2025-12-10', today='2026-11-27')
    self.assertEqual(
        _one(docket, 'File the non-provisional (or')['status'],
        patent_docket.STATUS_SOON,
    )
    self.assertEqual(
        _one(docket, 'Six months after')['status'],
        patent_docket.STATUS_PAST,
    )
    self.assertEqual(
        _one(docket, 'petition to restore')['status'],
        patent_docket.STATUS_FUTURE,
    )


class ProvisionalTest(unittest.TestCase):

  def test_provisional_only(self):
    docket = _docket(provisional='2026-01-15')
    self.assertEqual(docket['earliest_priority_date'], '2026-01-15')
    self.assertEqual(
        _dates(docket, 'File the non-provisional (or'), ['2027-01-15']
    )
    self.assertEqual(_dates(docket, 'petition to restore'), ['2027-03-15'])
    self.assertEqual(
        _dates(docket, 'File the PCT application or'), ['2027-01-15']
    )
    self.assertEqual(
        _dates(docket, 'request to restore the right'), ['2027-03-15']
    )
    self.assertEqual(_dates(docket, 'Six months after'), ['2026-07-15'])
    self.assertEqual(
        _dates(docket, 'Foreign/PCT filing review'), ['2026-10-15']
    )
    self.assertEqual(len(docket['items']), 6)
    self.assertEqual(docket['warnings'], [])

  def test_basis_citations(self):
    docket = _docket(provisional='2026-01-15')
    self.assertEqual(
        _one(docket, 'File the non-provisional (or')['basis'],
        '35 U.S.C. 119(e)(1); 37 CFR 1.78(a)(1)(i)',
    )
    self.assertIn(
        '37 CFR 1.78(b)', _one(docket, 'petition to restore')['basis']
    )
    self.assertIn(
        'Paris Convention Art. 4C',
        _one(docket, 'File the PCT application or')['basis'],
    )
    self.assertIn(
        'PCT Rule 26bis.3',
        _one(docket, 'request to restore the right')['basis'],
    )
    self.assertIn('37 CFR 5.11', _one(docket, 'Six months after')['basis'])

  def test_restoration_counts_from_clamped_twelve_month_date(self):
    docket = _docket(provisional='2028-02-29')
    self.assertEqual(
        _dates(docket, 'File the non-provisional (or'), ['2029-02-28']
    )
    self.assertEqual(_dates(docket, 'petition to restore'), ['2029-04-28'])

  def test_restoration_clamps_at_end_of_february(self):
    docket = _docket(provisional='2026-12-31')
    self.assertEqual(_dates(docket, 'petition to restore'), ['2028-02-29'])

  def test_provisional_deadlines_are_not_extendable(self):
    docket = _docket(provisional='2026-01-15')
    self.assertFalse(any(item['extendable'] for item in docket['items']))


class NonprovisionalTest(unittest.TestCase):

  def test_nonprovisional_only(self):
    docket = _docket(nonprovisional='2026-03-31')
    self.assertEqual(docket['earliest_priority_date'], '2026-03-31')
    self.assertEqual(_dates(docket, 'Information Disclosure'), ['2026-06-30'])
    self.assertEqual(_dates(docket, 'US publication'), ['2027-09-30'])
    self.assertEqual(_dates(docket, 'Application Data Sheet'), [])
    self.assertEqual(_dates(docket, 'Six months after'), ['2026-09-30'])
    self.assertEqual(
        _dates(docket, 'File the PCT application or'), ['2027-03-31']
    )
    self.assertEqual(_dates(docket, 'File the non-provisional (or'), [])

  def test_benefit_window_sixteen_month_branch(self):
    docket = _docket(provisional='2026-01-15', nonprovisional='2027-01-15')
    item = _one(docket, 'Application Data Sheet')
    self.assertEqual(item['date'], '2027-05-15')
    self.assertEqual(item['basis'], '37 CFR 1.78(a)(4)')
    self.assertIn('37 CFR 1.78(c)', item['note'])
    self.assertEqual(_dates(docket, 'US publication'), ['2027-07-15'])

  def test_benefit_window_both_branches_agree_at_twelve_months(self):
    docket = _docket(provisional='2026-01-31', nonprovisional='2027-01-31')
    self.assertEqual(_dates(docket, 'Application Data Sheet'), ['2027-05-31'])

  def test_benefit_window_four_month_branch(self):
    docket = _docket(
        provisional='2026-01-15', nonprovisional='2027-03-10',
    )
    self.assertEqual(_dates(docket, 'Application Data Sheet'), ['2027-07-10'])
    self.assertEqual(len(docket['warnings']), 1)
    self.assertIn('restoration petition', docket['warnings'][0])

  def test_warning_when_past_restoration_window(self):
    docket = _docket(provisional='2026-01-15', nonprovisional='2027-03-16')
    self.assertEqual(len(docket['warnings']), 1)
    self.assertIn('after the 2-month restoration', docket['warnings'][0])

  def test_no_warning_on_last_day(self):
    docket = _docket(provisional='2026-01-15', nonprovisional='2027-01-15')
    self.assertEqual(docket['warnings'], [])

  def test_explicit_earlier_priority_adds_second_claim_item(self):
    docket = _docket(
        earliest_priority='2025-11-01', provisional='2026-01-15',
        nonprovisional='2026-10-30',
    )
    self.assertEqual(docket['earliest_priority_date'], '2025-11-01')
    self.assertEqual(
        _dates(docket, 'benefit claim to the provisional'), ['2027-05-15']
    )
    item = _one(docket, 'claim to the earliest priority application')
    self.assertEqual(item['date'], '2027-03-01')
    self.assertIn('37 CFR 1.55(d)(1)', item['basis'])
    self.assertEqual(_dates(docket, 'US publication'), ['2027-05-01'])
    self.assertEqual(
        _dates(docket, 'File the PCT application or'), ['2026-11-01']
    )

  def test_priority_without_provisional(self):
    docket = _docket(
        earliest_priority='2026-01-10', nonprovisional='2027-01-08',
    )
    self.assertEqual(
        _dates(docket, 'claim to the earliest priority'), ['2027-05-10']
    )
    self.assertEqual(_dates(docket, 'benefit claim to the provisional'), [])

  def test_priority_date_only(self):
    docket = _docket(earliest_priority='2026-05-31')
    self.assertEqual(
        _dates(docket, 'Foreign/PCT filing review'), ['2027-02-28']
    )
    self.assertEqual(
        _dates(docket, 'File the PCT application or'), ['2027-05-31']
    )
    self.assertEqual(
        _dates(docket, 'request to restore the right'), ['2027-07-31']
    )
    self.assertEqual(len(docket['items']), 3)


class PctTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.docket = _docket(provisional='2026-01-15', pct='2027-01-15')

  def test_month_series_from_priority(self):
    expected = {
        'Priority document must reach': '2027-05-15',
        'Article 19 claim amendments': '2027-05-15',
        'International publication': '2027-07-15',
        'file the Chapter II demand by this date': '2027-08-15',
        'Supplementary International Search': '2027-11-15',
        'International preliminary examination report': '2028-05-15',
        'National-phase entry': '2028-07-15',
    }
    for fragment, date in expected.items():
      with self.subTest(event=fragment):
        self.assertEqual(_dates(self.docket, fragment), [date])

  def test_items_counted_from_pct_filing_date(self):
    self.assertEqual(
        _dates(self.docket, 'Pay the transmittal'), ['2027-02-15']
    )
    self.assertEqual(
        _dates(self.docket, 'non-publication request was filed'),
        ['2027-03-01'],
    )
    self.assertEqual(
        _dates(self.docket, 'International Search Report and written'),
        ['2027-04-15'],
    )
    self.assertEqual(
        _dates(self.docket, 'correct or add a priority claim'),
        ['2027-05-15'],
    )

  def test_basis_citations(self):
    cases = {
        'Pay the transmittal': '37 CFR 1.431(c)',
        'non-publication request was filed': '37 CFR 1.213(c)',
        'Priority document must reach': 'PCT Rule 17.1',
        'Article 19 claim amendments': 'PCT Rule 46.1',
        'correct or add a priority claim': 'PCT Rule 26bis.1(a)',
        'International publication': 'PCT Art. 21(2)(a)',
        'file the Chapter II demand by this date': 'PCT Art. 39(1)(a)',
        'Supplementary International Search': 'PCT Rules 45bis.1(a)',
        'International preliminary examination report': 'PCT Rule 69.2',
        'National-phase entry': '37 CFR 1.495',
    }
    for fragment, cite in cases.items():
      with self.subTest(event=fragment):
        self.assertIn(cite, _one(self.docket, fragment)['basis'])

  def test_national_phase_note_says_per_office(self):
    note = _one(self.docket, 'National-phase entry')['note']
    self.assertIn('Per-office', note)
    self.assertIn('national chapters', note)

  def test_pct_as_first_filing(self):
    docket = _docket(pct='2026-03-31')
    self.assertEqual(docket['earliest_priority_date'], '2026-03-31')
    self.assertEqual(
        _dates(docket, 'International Search Report and written'),
        ['2026-12-31'],
    )
    self.assertEqual(
        _dates(docket, 'correct or add a priority claim'), ['2027-07-31']
    )
    self.assertEqual(_dates(docket, 'National-phase entry'), ['2028-09-30'])
    self.assertEqual(_dates(docket, 'Six months after'), [])
    self.assertEqual(
        _dates(docket, 'non-publication request was filed'), ['2026-05-15']
    )

  def test_priority_claim_correction_four_month_branch(self):
    docket = _docket(provisional='2026-01-15', pct='2027-03-10')
    self.assertEqual(
        _dates(docket, 'correct or add a priority claim'), ['2027-07-10']
    )
    self.assertIn('needs restoration', docket['warnings'][0])

  def test_warning_when_pct_past_restoration_window(self):
    docket = _docket(provisional='2026-01-15', pct='2027-04-01')
    self.assertIn('after the 2-month restoration', docket['warnings'][0])

  def test_pct_with_nonprovisional_and_provisional(self):
    docket = _docket(
        provisional='2026-01-15', nonprovisional='2027-01-14',
        pct='2027-01-15',
    )
    self.assertEqual(_dates(docket, 'National-phase entry'), ['2028-07-15'])
    self.assertEqual(_dates(docket, 'Application Data Sheet'), ['2027-05-15'])
    self.assertEqual(len(docket['items']), 20)


class OfficeActionTest(unittest.TestCase):

  def _action(self, kind: str, date: str = '2026-11-30') -> dict:
    return _docket(office_action=date, office_action_kind=kind)

  def test_non_final(self):
    docket = self._action('non-final')
    reply = _one(docket, 'Reply to the non-final')
    self.assertEqual(reply['date'], '2027-02-28')
    self.assertTrue(reply['extendable'])
    self.assertIn('MPEP 710.02(b)', reply['basis'])
    maximum = _one(docket, 'Statutory maximum')
    self.assertEqual(maximum['date'], '2027-05-30')
    self.assertFalse(maximum['extendable'])
    self.assertIn('35 U.S.C. 133', maximum['basis'])
    self.assertEqual(len(docket['items']), 2)
    self.assertIsNone(docket['earliest_priority_date'])

  def test_final(self):
    docket = self._action('final', '2026-08-31')
    self.assertEqual(
        _dates(docket, 'Target for a complete first reply'), ['2026-10-31']
    )
    reply = _one(docket, 'Reply period after the final')
    self.assertEqual(reply['date'], '2026-11-30')
    self.assertTrue(reply['extendable'])
    self.assertIn('does not stop the clock', reply['note'])
    self.assertEqual(_dates(docket, 'Statutory maximum'), ['2027-02-28'])
    self.assertIn(
        'MPEP 706.07(f)',
        _one(docket, 'Target for a complete first reply')['basis'],
    )

  def test_restriction(self):
    docket = self._action('restriction', '2026-12-31')
    reply = _one(docket, 'restriction or election')
    self.assertEqual(reply['date'], '2027-02-28')
    self.assertTrue(reply['extendable'])
    self.assertEqual(_dates(docket, 'Statutory maximum'), ['2027-06-30'])

  def test_missing_parts(self):
    docket = self._action('missing-parts', '2026-07-31')
    reply = _one(docket, 'Reply to the Notice to File Missing Parts')
    self.assertEqual(reply['date'], '2026-09-30')
    self.assertTrue(reply['extendable'])
    self.assertIn('37 CFR 1.53(f)(1)', reply['basis'])
    last = _one(docket, 'Last day to reply to the Notice')
    self.assertEqual(last['date'], '2027-02-28')
    self.assertFalse(last['extendable'])
    self.assertIn('1.136(a)(1)', last['basis'])
    self.assertEqual(_dates(docket, 'Statutory maximum'), [])

  def test_allowance(self):
    docket = self._action('allowance', '2026-11-30')
    self.assertEqual(len(docket['items']), 1)
    fee = docket['items'][0]
    self.assertEqual(fee['date'], '2027-02-28')
    self.assertFalse(fee['extendable'])
    self.assertEqual(fee['basis'], '35 U.S.C. 151(a); 37 CFR 1.311(a)')

  def test_every_kind_is_handled(self):
    for kind in patent_docket.OFFICE_ACTION_KINDS:
      with self.subTest(kind=kind):
        self.assertTrue(
            patent_docket.office_action_items(_d('2026-05-05'), kind)
        )

  def test_unknown_kind_raises(self):
    with self.assertRaises(patent_docket.DocketError):
      patent_docket.office_action_items(_d('2026-05-05'), 'advisory')


class DisclosureAndGrantTest(unittest.TestCase):

  def test_disclosure_only(self):
    docket = _docket(first_public_disclosure='2028-02-29')
    self.assertEqual(len(docket['items']), 1)
    item = docket['items'][0]
    self.assertEqual(item['date'], '2029-02-28')
    self.assertIn('35 U.S.C. 102(b)(1)', item['basis'])
    self.assertIn('MPEP 2153.01(a)', item['business_day_rule'])
    self.assertFalse(item['extendable'])

  def test_disclosure_before_filing_warns_about_foreign_rights(self):
    docket = _docket(
        first_public_disclosure='2026-01-10', provisional='2026-06-01',
    )
    self.assertEqual(len(docket['warnings']), 1)
    self.assertIn('no grace period', docket['warnings'][0])

  def test_filing_after_grace_period_warns(self):
    docket = _docket(
        first_public_disclosure='2026-01-10', nonprovisional='2027-01-12',
    )
    self.assertEqual(len(docket['warnings']), 2)
    self.assertIn('US grace', docket['warnings'][0])

  def test_disclosure_after_filing_has_no_warning(self):
    docket = _docket(
        first_public_disclosure='2026-07-01', provisional='2026-06-01',
    )
    self.assertEqual(docket['warnings'], [])

  def test_grant_maintenance_fees(self):
    docket = _docket(grant='2028-02-29')
    self.assertEqual(
        [item['date'] for item in docket['items']],
        [
            '2031-08-29', '2032-02-29', '2035-08-29', '2036-02-29',
            '2039-08-29', '2040-02-29',
        ],
    )
    first = docket['items'][0]
    self.assertIn('first maintenance fee', first['event'])
    self.assertIn('2031-02-28', first['event'])
    self.assertTrue(first['extendable'])
    self.assertIn('37 CFR 1.362(d)', first['basis'])
    grace = docket['items'][1]
    self.assertFalse(grace['extendable'])
    self.assertIn('37 CFR 1.362(e)', grace['basis'])
    self.assertIn('37 CFR 1.362(f)', grace['business_day_rule'])
    self.assertIn('third maintenance fee', docket['items'][5]['event'])


class DocketShapeTest(unittest.TestCase):

  def _full(self) -> dict:
    return _docket(
        provisional='2026-01-15', nonprovisional='2027-01-14',
        pct='2027-01-15', office_action='2027-09-30',
        office_action_kind='final', first_public_disclosure='2026-02-01',
        grant='2029-03-06',
    )

  def test_items_are_sorted_by_date(self):
    dates = [item['date'] for item in self._full()['items']]
    self.assertEqual(dates, sorted(dates))
    self.assertEqual(len(dates), 30)

  def test_sorting_is_stable_for_equal_dates(self):
    docket = _docket(provisional='2026-01-15')
    same_day = [
        item['event'] for item in docket['items']
        if item['date'] == '2027-01-15'
    ]
    self.assertEqual(len(same_day), 2)
    self.assertIn('File the non-provisional', same_day[0])
    self.assertIn('File the PCT application', same_day[1])

  def test_every_item_has_all_fields_and_business_day_rule(self):
    for item in self._full()['items']:
      with self.subTest(event=item['event']):
        self.assertEqual(set(item), _ITEM_KEYS)
        self.assertIsInstance(item['extendable'], bool)
        self.assertTrue(item['basis'])
        self.assertIn('next business day', item['business_day_rule'])
        self.assertIn('omputed here', item['business_day_rule'])
        self.assertRegex(
            item['business_day_rule'],
            r'35 U\.S\.C\. |37 CFR |PCT Rule|Paris Convention',
        )
        self.assertIn(
            item['status'],
            (
                patent_docket.STATUS_PAST, patent_docket.STATUS_SOON,
                patent_docket.STATUS_FUTURE,
            ),
        )

  def test_no_fee_amounts_anywhere(self):
    text = json.dumps(self._full())
    self.assertNotIn('$', text)
    self.assertNotRegex(text, r'(?i)\b(USD|EUR|CHF)\b')

  def test_top_level_shape(self):
    docket = self._full()
    self.assertEqual(set(docket), _TOP_KEYS)
    self.assertEqual(docket['notice'], patent_docket.NOTICE)
    self.assertEqual(docket['today'], '2026-11-27')
    self.assertEqual(docket['inputs']['office_action_kind'], 'final')
    self.assertEqual(docket['inputs']['grant_date'], '2029-03-06')
    self.assertIsNone(docket['inputs']['earliest_priority_date'])
    json.dumps(docket)


class BadInputTest(unittest.TestCase):

  def test_no_dates(self):
    with self.assertRaises(patent_docket.DocketError):
      patent_docket.build_docket(today=_TODAY)

  def test_action_date_without_kind(self):
    with self.assertRaises(patent_docket.DocketError):
      _docket(office_action='2026-05-05')

  def test_kind_without_action_date(self):
    with self.assertRaises(patent_docket.DocketError):
      patent_docket.build_docket(today=_TODAY, office_action_kind='final')

  def test_priority_later_than_filing(self):
    with self.assertRaises(patent_docket.DocketError):
      _docket(earliest_priority='2026-02-01', provisional='2026-01-15')
    with self.assertRaises(patent_docket.DocketError):
      _docket(earliest_priority='2027-02-01', pct='2027-01-15')

  def test_nonprovisional_before_provisional(self):
    with self.assertRaises(patent_docket.DocketError):
      _docket(provisional='2026-01-15', nonprovisional='2026-01-14')

  def test_grant_before_nonprovisional(self):
    with self.assertRaises(patent_docket.DocketError):
      _docket(nonprovisional='2026-01-15', grant='2026-01-14')

  def test_grant_before_provisional_or_priority(self):
    with self.assertRaises(patent_docket.DocketError):
      _docket(provisional='2026-01-15', grant='2026-01-14')
    with self.assertRaises(patent_docket.DocketError):
      _docket(earliest_priority='2026-01-15', grant='2026-01-14')


class MainTest(unittest.TestCase):

  def test_text_output_starts_with_planning_notice(self):
    code, out, err = _run_main(
        ['--provisional-date', '2026-01-15', '--today', '2026-11-27']
    )
    self.assertEqual(code, 0)
    self.assertEqual(err, '')
    lines = out.splitlines()
    self.assertTrue(lines[0].startswith('PLANNING AID ONLY: verify'))
    self.assertIn('2027-01-15  [future]  File the non-provisional', out)
    self.assertIn('2026-07-15  [past]  Six months after', out)
    self.assertIn('Basis: 35 U.S.C. 119(e)(1)', out)
    self.assertIn('Extendable: no', out)
    self.assertEqual(out.count('Weekend or holiday:'), 6)

  def test_text_output_lines_fit_eighty_columns(self):
    code, out, _ = _run_main([
        '--provisional-date', '2026-01-15', '--nonprovisional-date',
        '2027-03-10', '--pct-date', '2027-01-15', '--office-action-date',
        '2027-09-30', '--office-action-kind', 'missing-parts',
        '--first-public-disclosure-date', '2025-12-01', '--grant-date',
        '2029-03-06', '--today', '2027-01-01',
    ])
    self.assertEqual(code, 0)
    self.assertIn('WARNING:', out)
    self.assertIn('[due within 30 days]', out)
    self.assertFalse([line for line in out.splitlines() if len(line) > 80])

  def test_json_output_shape(self):
    code, out, _ = _run_main([
        '--nonprovisional-date', '2026-03-31', '--office-action-date',
        '2026-11-30', '--office-action-kind', 'allowance', '--today',
        '2026-11-27', '--json',
    ])
    self.assertEqual(code, 0)
    parsed = json.loads(out)
    self.assertEqual(set(parsed), _TOP_KEYS)
    self.assertEqual(parsed['today'], '2026-11-27')
    self.assertEqual(parsed['inputs']['nonprovisional_date'], '2026-03-31')
    self.assertIsNone(parsed['inputs']['pct_date'])
    self.assertEqual(len(parsed['items']), 7)
    for item in parsed['items']:
      self.assertEqual(set(item), _ITEM_KEYS)
    dates = [item['date'] for item in parsed['items']]
    self.assertEqual(dates, sorted(dates))

  def test_default_today_is_system_date(self):
    code, out, _ = _run_main(['--grant-date', '2020-01-01', '--json'])
    self.assertEqual(code, 0)
    self.assertEqual(
        json.loads(out)['today'], datetime.date.today().isoformat()
    )

  def test_bad_input_exits_two(self):
    cases = (
        [],
        ['--provisional-date', '2026-02-30'],
        ['--provisional-date', '01/15/2026'],
        ['--today', 'tomorrow', '--provisional-date', '2026-01-15'],
        ['--office-action-date', '2026-05-05'],
        ['--office-action-kind', 'final'],
        ['--office-action-date', '2026-05-05', '--office-action-kind',
         'advisory'],
        ['--earliest-priority-date', '2026-02-01', '--provisional-date',
         '2026-01-15'],
        ['--provisional-date', '2026-01-15', '--nonprovisional-date',
         '2025-12-31'],
        ['--no-such-flag'],
    )
    for argv in cases:
      with self.subTest(argv=argv):
        code, out, err = _run_main(argv)
        self.assertEqual(code, 2)
        self.assertEqual(out, '')
        self.assertIn('error:', err)

  def test_subprocess_exit_codes(self):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    good = subprocess.run(
        [sys.executable, '-P', '-B', str(_SCRIPT), '--pct-date', '2026-03-31',
         '--today', '2026-11-27'],
        capture_output=True, text=True, check=False, env=env,
    )
    self.assertEqual(good.returncode, 0)
    self.assertTrue(good.stdout.startswith('PLANNING AID ONLY'))
    bad = subprocess.run(
        [sys.executable, '-P', '-B', str(_SCRIPT), '--pct-date', '2026-3-31'],
        capture_output=True, text=True, check=False, env=env,
    )
    self.assertEqual(bad.returncode, 2)
    self.assertEqual(bad.stdout, '')
    self.assertIn('expected YYYY-MM-DD', bad.stderr)


class BusinessDayTest(unittest.TestCase):

  def test_federal_holidays_fixed_floating_and_observed(self):
    holidays = patent_docket.federal_holidays(2026)
    for iso in (
        '2026-01-01', '2026-01-19', '2026-02-16', '2026-05-25',
        '2026-06-19', '2026-07-03', '2026-09-07', '2026-10-12',
        '2026-11-11', '2026-11-26', '2026-12-25',
    ):
      with self.subTest(day=iso):
        self.assertIn(_d(iso), holidays)
    self.assertNotIn(_d('2026-07-04'), holidays)
    self.assertEqual(len(holidays), 11)

  def test_new_year_on_saturday_is_observed_the_previous_friday(self):
    self.assertIn(_d('2021-12-31'), patent_docket.federal_holidays(2021))
    self.assertNotIn(_d('2022-01-01'), patent_docket.federal_holidays(2022))

  def test_inauguration_day(self):
    self.assertIn(_d('2033-01-20'), patent_docket.federal_holidays(2033))
    self.assertIn(_d('2025-01-20'), patent_docket.federal_holidays(2025))
    self.assertNotIn(_d('2026-01-20'), patent_docket.federal_holidays(2026))

  def test_juneteenth_starts_in_2021(self):
    self.assertNotIn(_d('2020-06-19'), patent_docket.federal_holidays(2020))

  def test_next_business_day(self):
    roll = patent_docket.next_business_day
    us, weekend, none = (
        patent_docket.ROLL_KIND_US, patent_docket.ROLL_KIND_WEEKEND,
        patent_docket.ROLL_KIND_NONE,
    )
    self.assertEqual(roll(_d('2026-11-28'), us), _d('2026-11-30'))
    self.assertEqual(roll(_d('2026-11-27'), us), _d('2026-11-27'))
    # Friday 3 July 2026 is the observed Independence Day.
    self.assertEqual(roll(_d('2026-07-03'), us), _d('2026-07-06'))
    self.assertEqual(roll(_d('2026-07-03'), weekend), _d('2026-07-03'))
    self.assertEqual(roll(_d('2026-11-26'), us), _d('2026-11-27'))
    self.assertEqual(roll(_d('2026-11-28'), none), _d('2026-11-28'))

  def test_weekend_deadline_is_not_past_on_the_next_monday(self):
    docket = _docket(provisional='2025-11-28', today='2026-11-30')
    item = _one(docket, 'File the non-provisional')
    self.assertEqual(item['date'], '2026-11-28')
    self.assertEqual(item['weekday'], 'Saturday')
    self.assertEqual(item['adjusted_date'], '2026-11-30')
    self.assertEqual(item['adjusted_weekday'], 'Monday')
    self.assertEqual(item['status'], patent_docket.STATUS_SOON)
    later = _docket(provisional='2025-11-28', today='2026-12-01')
    self.assertEqual(
        _one(later, 'File the non-provisional')['status'],
        patent_docket.STATUS_PAST,
    )

  def test_pct_items_roll_weekends_only(self):
    # 3 July 2027 is a Saturday; Monday 5 July is the observed US holiday.
    docket = _docket(pct='2027-06-03', today='2027-06-03')
    item = _one(docket, 'Pay the transmittal')
    self.assertEqual(item['date'], '2027-07-03')
    self.assertEqual(item['adjusted_date'], '2027-07-05')

  def test_milestones_are_not_rolled(self):
    docket = _docket(provisional='2025-11-28', today='2026-11-30')
    item = _one(docket, 'Six months after')
    self.assertEqual(item['adjusted_date'], item['date'])
    review = _one(docket, 'Foreign/PCT filing review')
    self.assertEqual(review['date'], '2026-08-28')
    self.assertEqual(review['adjusted_date'], review['date'])

  def test_text_output_prints_the_adjusted_date(self):
    code, out, _ = _run_main(
        ['--provisional-date', '2025-11-28', '--today', '2026-11-30']
    )
    self.assertEqual(code, 0)
    self.assertIn('2026-11-28  [due within 30 days]  File the non-prov', out)
    self.assertIn('Next business day: 2026-11-28 is a Saturday', out)
    self.assertIn('2026-11-30 (Monday)', out)

  def test_no_restoration_warning_when_filed_on_the_rolled_day(self):
    docket = _docket(provisional='2025-11-28', nonprovisional='2026-11-30')
    self.assertEqual(docket['warnings'], [])
    late = _docket(provisional='2025-11-28', nonprovisional='2026-12-01')
    self.assertIn('restoration petition', late['warnings'][0])


class ConsistencyWarningTest(unittest.TestCase):

  def test_nonprovisional_more_than_twelve_months_after_priority(self):
    docket = _docket(
        nonprovisional='2026-03-02', earliest_priority='2025-01-15',
    )
    self.assertEqual(len(docket['warnings']), 1)
    self.assertIn('more than 12 months after', docket['warnings'][0])
    timely = _docket(
        nonprovisional='2026-01-15', earliest_priority='2025-01-15',
    )
    self.assertEqual(timely['warnings'], [])

  def test_office_action_before_filing(self):
    docket = _docket(
        nonprovisional='2026-03-02', office_action='2026-01-05',
        office_action_kind='non-final',
    )
    self.assertIn('precedes every filing date', docket['warnings'][0])

  def test_provisional_after_today(self):
    docket = _docket(provisional='2027-01-15')
    self.assertIn('after today (2026-11-27)', docket['warnings'][0])


if __name__ == '__main__':
  unittest.main()
