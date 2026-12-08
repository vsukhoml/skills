#!/usr/bin/env -S python3 -P -B
"""Deadline docket calculator for a self-filed US patent application.

Computes the dated items a US self-filer dockets from a few known dates: the
provisional and non-provisional filing dates, the earliest priority date, the
PCT filing date, the mailing date of an Office action or notice, the first
public disclosure, and the grant date. Each item carries the event, the
computed date, the legal basis, whether the date is extendable, a note, and
its status relative to today (past, due within 30 days, future).

Every rule and period comes from the primary texts recorded in the skill's
references (35 U.S.C., 37 CFR, MPEP, the PCT and its Regulations, the Paris
Convention). The tool holds no fee amounts.

Month arithmetic follows PCT Rule 80.2 and MPEP 710.01(a): a period in months
ends on the day with the same number, or on the last day of the month when
that month has no such day (31 January plus 1 month is the last day of
February; 28 February plus 3 months is 28 May).

Each item keeps its nominal date and, next to it, the next business day on
which the action may still be taken. For USPTO deadlines the tool rolls
Saturdays, Sundays, and the legal public holidays of 5 U.S.C. 6103 (with
their observed days, and Inauguration Day in the District of Columbia). For
Paris priority and PCT time limits, which depend on the days the receiving
office is closed, it rolls Saturdays and Sundays only. Milestones are not
rolled. One-off closures (an executive-order closing, a snow day, a Patent
Center outage) are NOT modeled; the status is computed on the adjusted date.

The docket is a planning aid. Verify every date against the current rules and
against the dates printed on each office notice.

Uses only the Python standard library.
Exit codes:
  0  Docket printed.
  2  Bad input (malformed date, missing or inconsistent arguments).
"""

from __future__ import annotations

import argparse
import calendar
from collections.abc import Sequence
import dataclasses
import datetime
import json
import re
import sys
import textwrap

NOTICE = (
    'PLANNING AID ONLY: verify every date against the current statute, '
    'rules, and the dates printed on each office notice before relying on '
    'it. Weekends and the fixed Federal holidays are rolled to the next '
    'business day; one-off USPTO closures and the holidays of other offices '
    'are not modeled.'
)

STATUS_PAST = 'past'
STATUS_SOON = 'due within 30 days'
STATUS_FUTURE = 'future'
_SOON_DAYS = 30

OFFICE_ACTION_KINDS = (
    'non-final', 'final', 'restriction', 'missing-parts', 'allowance'
)

_NOT_COMPUTED = (
    ' Computed here for Saturdays, Sundays, and the 5 U.S.C. 6103 holidays; '
    'one-off closures are not modeled.'
)
_WEEKEND_ONLY = (
    ' Only the Saturday and Sunday roll is computed here; the holidays of '
    'the receiving office are not.'
)
ROLL_US = (
    'If this date falls on a Saturday, Sunday, or Federal holiday within '
    'the District of Columbia, the action may be taken on the next business '
    'day (35 U.S.C. 21(b); 37 CFR 1.7(a)).' + _NOT_COMPUTED
)
ROLL_PROVISIONAL = (
    'If this date falls on a Saturday, Sunday, or Federal holiday within '
    'the District of Columbia, the period runs to the next business day '
    '(35 U.S.C. 119(e)(3); 37 CFR 1.7(b)).' + _NOT_COMPUTED
)
ROLL_GRACE = (
    'If this date falls on a Saturday, Sunday, or Federal holiday, the '
    'grace period runs to the next business day (35 U.S.C. 21(b); MPEP '
    '2153.01(a)).' + _NOT_COMPUTED
)
ROLL_PRIORITY = (
    'If this date falls on a weekend or official holiday of the office '
    'where the later application is filed, the period runs to the next '
    'business day, that is, the next day that office is open (Paris '
    'Convention Art. 4C(3); PCT Rules 2.4(b), 80.5).' + _WEEKEND_ONLY
)
ROLL_PCT = (
    'If this date falls on a day when the office that must receive the '
    'document or fee is closed (at the USPTO: a Saturday, Sunday, or US '
    'Federal holiday), the period runs to the next business day, that is, '
    'the next day that office is open (PCT Rule 80.5).' + _WEEKEND_ONLY
)
ROLL_MAINTENANCE = (
    'If this date falls on a Saturday, Sunday, or Federal holiday within '
    'the District of Columbia, the fee may be paid on the next business day '
    '(37 CFR 1.362(f)).' + _NOT_COMPUTED
)

_MILESTONE = 'Milestone, not a deadline.'
_NOT_A_DEADLINE = ('not a deadline', 'not a statutory deadline')
ROLL_KIND_US = 'us'
ROLL_KIND_WEEKEND = 'weekend'
ROLL_KIND_NONE = 'none'
_WEEKEND_ROLLS = (ROLL_PRIORITY, ROLL_PCT)
_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_ORDINALS = ('first', 'second', 'third')
_MAINTENANCE_YEARS = (3, 7, 11)


@dataclasses.dataclass(frozen=True)
class Item:
  """One dated docket entry.

  Attributes:
    date: Computed date, before any weekend or holiday adjustment.
    event: What happens or must be done on or by the date.
    basis: Legal basis citation for the period.
    extendable: Whether the date can be passed by a paid extension, a late
      payment with a surcharge, or a grace period. The note says how.
    note: Short practical remark, possibly empty.
    rollover: The rule that moves a weekend or holiday date to the next
      business day.
  """

  date: datetime.date
  event: str
  basis: str
  extendable: bool
  note: str
  rollover: str

  def roll_kind(self) -> str:
    """Returns which non-business days move this item's date."""
    if any(marker in self.note for marker in _NOT_A_DEADLINE):
      return ROLL_KIND_NONE
    if self.rollover in _WEEKEND_ROLLS:
      return ROLL_KIND_WEEKEND
    return ROLL_KIND_US

  def to_dict(self, today: datetime.date) -> dict[str, object]:
    """Returns the JSON form of the item with its status for `today`.

    `date` is the nominal date. `adjusted_date` is the next business day
    under the item's roll-over rule; the status is computed on it.
    """
    adjusted = next_business_day(self.date, self.roll_kind())
    return {
        'date': self.date.isoformat(),
        'weekday': self.date.strftime('%A'),
        'adjusted_date': adjusted.isoformat(),
        'adjusted_weekday': adjusted.strftime('%A'),
        'event': self.event,
        'basis': self.basis,
        'extendable': self.extendable,
        'status': classify(adjusted, today),
        'note': self.note,
        'business_day_rule': self.rollover,
    }


class DocketError(ValueError):
  """Raised when the given dates are missing or inconsistent."""


def parse_date(text: str) -> datetime.date:
  """Parses a strict `YYYY-MM-DD` date for argparse.

  Args:
    text: The command-line value.

  Returns:
    The parsed date.

  Raises:
    argparse.ArgumentTypeError: If the text is not a real calendar date in
      `YYYY-MM-DD` form.
  """
  if not _DATE_RE.match(text):
    raise argparse.ArgumentTypeError(
        f'invalid date {text!r}: expected YYYY-MM-DD'
    )
  try:
    return datetime.date.fromisoformat(text)
  except ValueError as error:
    raise argparse.ArgumentTypeError(
        f'invalid date {text!r}: {error}'
    ) from error


def add_months(day: datetime.date, months: int) -> datetime.date:
  """Adds calendar months, clamping to the last day of a shorter month.

  Implements PCT Rule 80.2 and MPEP 710.01(a): the period ends on the day
  with the same number, or on the last day of the month if there is none.

  Args:
    day: Start date (the date of the event that starts the period).
    months: Number of months to add; zero or positive.

  Returns:
    The end date of the period.
  """
  index = day.year * 12 + (day.month - 1) + months
  year, month = divmod(index, 12)
  month += 1
  last_day = calendar.monthrange(year, month)[1]
  return datetime.date(year, month, min(day.day, last_day))


def add_years(day: datetime.date, years: int) -> datetime.date:
  """Adds calendar years; 29 February maps to 28 February (PCT Rule 80.1)."""
  return add_months(day, 12 * years)


def _nth_weekday(
    year: int, month: int, weekday: int, nth: int
) -> datetime.date:
  """Returns the nth (1-based) given weekday of a month; -1 is the last."""
  if nth > 0:
    first = datetime.date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + datetime.timedelta(days=offset + 7 * (nth - 1))
  last = datetime.date(year, month, calendar.monthrange(year, month)[1])
  return last - datetime.timedelta(days=(last.weekday() - weekday) % 7)


def federal_holidays(year: int) -> dict[datetime.date, str]:
  """Returns the days the USPTO is closed for a Federal holiday in `year`.

  Covers the legal public holidays of 5 U.S.C. 6103(a) with the observed
  days of 6103(b) (a Saturday holiday is observed on Friday, a Sunday
  holiday on Monday) and Inauguration Day in the District of Columbia
  (6103(c): 20 January after a presidential election, or 21 January when
  the 20th is a Sunday). One-off closures are not included.

  Args:
    year: Calendar year of the observed days to return.

  Returns:
    A mapping from each closed day in `year` to the holiday name.
  """
  found = {}
  for holiday_year in (year, year + 1):
    fixed = [
        (datetime.date(holiday_year, 1, 1), "New Year's Day"),
        (datetime.date(holiday_year, 7, 4), 'Independence Day'),
        (datetime.date(holiday_year, 11, 11), 'Veterans Day'),
        (datetime.date(holiday_year, 12, 25), 'Christmas Day'),
    ]
    if holiday_year >= 2021:
      fixed.append((
          datetime.date(holiday_year, 6, 19),
          'Juneteenth National Independence Day',
      ))
    for day, name in fixed:
      if day.weekday() == 5:
        day -= datetime.timedelta(days=1)
      elif day.weekday() == 6:
        day += datetime.timedelta(days=1)
      found[day] = name
    floating = (
        (1, 0, 3, 'Birthday of Martin Luther King, Jr.'),
        (2, 0, 3, "Washington's Birthday"),
        (5, 0, -1, 'Memorial Day'),
        (9, 0, 1, 'Labor Day'),
        (10, 0, 2, 'Columbus Day'),
        (11, 3, 4, 'Thanksgiving Day'),
    )
    for month, weekday, nth, name in floating:
      found[_nth_weekday(holiday_year, month, weekday, nth)] = name
    if holiday_year % 4 == 1:
      day = datetime.date(holiday_year, 1, 20)
      if day.weekday() == 6:
        day += datetime.timedelta(days=1)
      if day.weekday() < 5:
        found.setdefault(day, 'Inauguration Day')
  return {day: name for day, name in found.items() if day.year == year}


def next_business_day(day: datetime.date, kind: str) -> datetime.date:
  """Returns `day`, or the next business day when `day` is not one.

  Args:
    day: The nominal date.
    kind: ROLL_KIND_US rolls Saturdays, Sundays, and Federal holidays;
      ROLL_KIND_WEEKEND rolls Saturdays and Sundays only; ROLL_KIND_NONE
      returns the date unchanged.

  Returns:
    The first date on or after `day` that is a business day for `kind`.
  """
  if kind == ROLL_KIND_NONE:
    return day
  while day.weekday() >= 5 or (
      kind == ROLL_KIND_US and day in federal_holidays(day.year)
  ):
    day += datetime.timedelta(days=1)
  return day


def classify(day: datetime.date, today: datetime.date) -> str:
  """Returns the status of `day` relative to `today`."""
  if day < today:
    return STATUS_PAST
  if day <= today + datetime.timedelta(days=_SOON_DAYS):
    return STATUS_SOON
  return STATUS_FUTURE


def provisional_items(provisional: datetime.date) -> list[Item]:
  """Items counted from the provisional filing date."""
  twelve = add_months(provisional, 12)
  return [
      Item(
          twelve,
          'File the non-provisional (or the PCT application designating the '
          "US) that claims the provisional's benefit.",
          '35 U.S.C. 119(e)(1); 37 CFR 1.78(a)(1)(i)',
          False,
          'After this date only the 2-month restoration petition remains.',
          ROLL_PROVISIONAL,
      ),
      Item(
          add_months(twelve, 2),
          'Last day to file the non-provisional with a petition to restore '
          "the provisional's benefit (unintentional delay only).",
          '35 U.S.C. 119(e)(1); 37 CFR 1.78(b)',
          False,
          'Counted from the unadjusted 12-month date. A petition fee '
          'applies; see the current USPTO fee schedule.',
          ROLL_US,
      ),
  ]


def priority_items(priority: datetime.date) -> list[Item]:
  """Paris priority items counted from the earliest priority date."""
  twelve = add_months(priority, 12)
  return [
      Item(
          add_months(priority, 9),
          'Foreign/PCT filing review: confirm target territories and choose '
          'direct (Paris) versus PCT filing.',
          'Convention (3 months before Paris Convention Art. 4C(1) deadline)',
          False,
          'Convention; planning milestone, not a statutory deadline.',
          ROLL_PRIORITY,
      ),
      Item(
          twelve,
          'File the PCT application or the direct foreign (Paris '
          'Convention) applications that claim priority.',
          'Paris Convention Art. 4C(1)-(2); PCT Art. 8; PCT Rule 2.4(a)',
          False,
          'Confirm the foreign filing license before any foreign or PCT '
          'filing. Restoration after this date is decided office by office.',
          ROLL_PRIORITY,
      ),
      Item(
          add_months(twelve, 2),
          'Last day to file the PCT application with a request to restore '
          'the right of priority.',
          'PCT Rule 26bis.3(a); 37 CFR 1.452(a)-(b)',
          False,
          'A Receiving Office decision does not bind every designated '
          'Office, and several offices reject restoration.',
          ROLL_PCT,
      ),
  ]


def first_us_filing_items(first_us: datetime.date) -> list[Item]:
  """Items counted from the first US filing (provisional or not)."""
  return [
      Item(
          add_months(first_us, 6),
          'Six months after the first US filing: from this date a foreign '
          'or PCT filing needs no foreign filing license, provided no '
          'secrecy order was issued.',
          '35 U.S.C. 184(a); 37 CFR 5.11(a)(1), 5.11(e)(2)',
          False,
          _MILESTONE + ' Before this date, file abroad or in a Receiving '
          'Office other than the USPTO only with a license (check the '
          'filing receipt, 37 CFR 5.12(a)).',
          ROLL_US,
      ),
  ]


def disclosure_items(disclosure: datetime.date) -> list[Item]:
  """Items counted from the first public disclosure."""
  return [
      Item(
          add_years(disclosure, 1),
          'US grace period ends: the effective filing date of a US '
          "application must fall on or before this date for the inventor's "
          'own public disclosure to be excepted from the prior art.',
          '35 U.S.C. 102(b)(1); MPEP 2153.01(a)',
          False,
          'Most other countries give no grace period: a disclosure made '
          'before the first filing can already bar protection there.',
          ROLL_GRACE,
      ),
  ]


def _benefit_item(
    nonprovisional: datetime.date, earlier: datetime.date, basis: str,
    what: str, late_rule: str,
) -> Item:
  """Builds the 4-month/16-month benefit or priority claim item."""
  return Item(
      max(add_months(nonprovisional, 4), add_months(earlier, 16)),
      f'Last day to present the {what} in the Application Data Sheet '
      '(later of 4 months from the non-provisional filing date and 16 '
      'months from the earlier filing date).',
      basis,
      False,
      'A late claim is waived unless a petition for an unintentionally '
      f'delayed claim is granted ({late_rule}).',
      ROLL_US,
  )


def nonprovisional_items(
    nonprovisional: datetime.date,
    provisional: datetime.date | None,
    priority: datetime.date,
) -> list[Item]:
  """Items counted from the non-provisional filing date."""
  items = []
  if provisional is not None:
    items.append(_benefit_item(
        nonprovisional, provisional, '37 CFR 1.78(a)(4)',
        'benefit claim to the provisional', '37 CFR 1.78(c)',
    ))
  first_given = min(nonprovisional, provisional or nonprovisional)
  if priority < first_given:
    items.append(_benefit_item(
        nonprovisional, priority,
        '37 CFR 1.55(d)(1) (foreign priority); 37 CFR 1.78(a)(4) (earlier '
        'provisional)',
        'claim to the earliest priority application',
        '37 CFR 1.55(e) or 1.78(c)',
    ))
  items.append(Item(
      add_months(nonprovisional, 3),
      'File the Information Disclosure Statement without a fee or a '
      'statement (an IDS filed before the first Office action on the '
      'merits is also timely).',
      '37 CFR 1.97(b)(1), (b)(3), (f)',
      False,
      'No extension under 37 CFR 1.136. A later IDS needs a statement, a '
      'fee, or both (37 CFR 1.97(c)-(d)).',
      ROLL_US,
  ))
  items.append(Item(
      add_months(priority, 18),
      'US publication of the application is expected promptly after this '
      'date, unless a non-publication request was filed.',
      '35 U.S.C. 122(b)(1)(A); 37 CFR 1.211(a)',
      False,
      _MILESTONE,
      ROLL_US,
  ))
  return items


def pct_items(priority: datetime.date, pct: datetime.date) -> list[Item]:
  """International-phase items for a PCT application."""
  return [
      Item(
          add_months(pct, 1),
          'Pay the transmittal, international filing, and search fees to '
          'the Receiving Office.',
          'PCT Rules 14.1(c), 15.3; 37 CFR 1.431(c)',
          True,
          'After this date the Receiving Office invites payment within one '
          'more month with a late payment fee; unpaid, the application is '
          'declared withdrawn (37 CFR 1.431(c)-(d)).',
          ROLL_PCT,
      ),
      Item(
          pct + datetime.timedelta(days=45),
          'If a non-publication request was filed in a US application for '
          'the same invention: notify the USPTO of this PCT (or foreign) '
          'filing, or rescind the request.',
          '35 U.S.C. 122(b)(2)(B)(iii); 37 CFR 1.213(c)',
          False,
          'Failure to notify in time abandons the US application. The '
          'period is 45 calendar days from the PCT or foreign filing date.',
          ROLL_US,
      ),
      Item(
          max(add_months(pct, 3), add_months(priority, 9)),
          'International Search Report and written opinion of the ISA are '
          'due (estimate: later of 9 months from priority and 3 months '
          'from receipt of the search copy, taken here as the PCT filing '
          'date).',
          'PCT Rules 42.1, 43bis.1(a)',
          False,
          _MILESTONE + ' The real date depends on when the ISA receives '
          'the search copy; no reminder is sent if it is late.',
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 16),
          'Priority document must reach the International Bureau or the '
          'Receiving Office (or ask the Receiving Office to prepare and '
          'transmit it).',
          'PCT Rule 17.1(a)-(b); 37 CFR 1.451(b)-(c)',
          False,
          '',
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 16),
          'Article 19 claim amendments: due on this date or 2 months from '
          'transmittal of the International Search Report, whichever is '
          'later.',
          'PCT Art. 19(1); PCT Rule 46.1',
          False,
          'One opportunity only; filed with the International Bureau.',
          ROLL_PCT,
      ),
      Item(
          max(add_months(priority, 16), add_months(pct, 4)),
          'Last day to correct or add a priority claim (later of 16 months '
          'from priority and 4 months from the PCT filing date).',
          'PCT Rule 26bis.1(a)',
          False,
          'If the correction or addition changes the priority date, the '
          '16-month limit is whichever 16-month period from the unadjusted '
          'or adjusted priority date expires first (PCT Rule 26bis.1(a)), '
          'and recompute every date from the new priority date (PCT Rule '
          '26bis.1(c)).',
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 18),
          'International publication is expected promptly after this '
          'date.',
          'PCT Art. 21(2)(a)',
          False,
          _MILESTONE,
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 19),
          'If any target office still applies the 20-month Article 22 '
          'limit: file the Chapter II demand by this date to move entry '
          'there to 30 months.',
          "PCT Art. 39(1)(a); WIPO Applicant's Guide NP 3.001 to 3.003",
          False,
          "Look up each target office in the WIPO PCT Applicant's Guide "
          'national chapters.',
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 22),
          'Last day to request a Supplementary International Search; a '
          'Chapter II demand is due on this date or 3 months from '
          'transmittal of the International Search Report, whichever is '
          'later.',
          'PCT Rules 45bis.1(a), 54bis.1(a)',
          False,
          'Both steps are optional.',
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 28),
          'International preliminary examination report (Chapter II) is '
          'due if a demand was filed; it can issue later.',
          'PCT Rule 69.2',
          False,
          _MILESTONE,
          ROLL_PCT,
      ),
      Item(
          add_months(priority, 30),
          'National-phase entry at each designated Office: 30 months is '
          'the treaty time limit and the US limit; each office sets its '
          'own.',
          'PCT Arts. 22(1), 39(1)(a); 37 CFR 1.495(a)-(b)',
          False,
          'Per-office fact: some offices apply 20 months, others 31 or '
          "more. Look up each office in the WIPO PCT Applicant's Guide "
          'national chapters and docket that date. No office sends a '
          'reminder.',
          ROLL_PCT,
      ),
  ]


def _statutory_maximum(action: datetime.date) -> Item:
  """Builds the 6-month statutory maximum item for an Office action."""
  return Item(
      add_months(action, 6),
      'Statutory maximum for the reply, reached with paid extensions; '
      'the application is abandoned after this date.',
      '35 U.S.C. 133; 37 CFR 1.135(a), 1.136(a)(1)',
      False,
      'Use the dates printed in the action.',
      ROLL_US,
  )


def office_action_items(action: datetime.date, kind: str) -> list[Item]:
  """Reply items counted from the mailing date of an action or notice.

  Args:
    action: Mailing or notification date printed on the action or notice.
    kind: One of OFFICE_ACTION_KINDS.

  Returns:
    The docket items for that kind of action.

  Raises:
    DocketError: If the kind is unknown.
  """
  extension_note = (
      'Extensions are bought month by month by petition and fee (37 CFR '
      '1.136(a)). Use the period printed in the action.'
  )
  if kind == 'non-final':
    return [
        Item(
            add_months(action, 3),
            'Reply to the non-final Office action (3-month shortened '
            'statutory period).',
            '35 U.S.C. 133; 37 CFR 1.134; MPEP 710.02(b)',
            True,
            extension_note,
            ROLL_US,
        ),
        _statutory_maximum(action),
    ]
  if kind == 'final':
    return [
        Item(
            add_months(action, 2),
            'Target for a complete first reply after final: if the reply '
            'is filed by this date and the advisory action is mailed '
            'after the 3-month date, the reply period and any extension '
            'fee run from the advisory action.',
            'MPEP 706.07(f)',
            False,
            'Target, not a deadline.',
            ROLL_US,
        ),
        Item(
            add_months(action, 3),
            'Reply period after the final Office action ends (3-month '
            'shortened statutory period).',
            '35 U.S.C. 133; 37 CFR 1.134; MPEP 706.07(f), 710.02(b)',
            True,
            'An after-final reply does not stop the clock (37 CFR '
            '1.116(c), 1.135(b)): before the period ends, obtain '
            'allowance or file a Notice of Appeal or an RCE. '
            + extension_note,
            ROLL_US,
        ),
        _statutory_maximum(action),
    ]
  if kind == 'restriction':
    return [
        Item(
            add_months(action, 2),
            'Reply to the restriction or election requirement (2-month '
            'shortened statutory period).',
            '35 U.S.C. 133; 37 CFR 1.134; MPEP 710.02(b)',
            True,
            extension_note,
            ROLL_US,
        ),
        _statutory_maximum(action),
    ]
  if kind == 'missing-parts':
    return [
        Item(
            add_months(action, 2),
            'Reply to the Notice to File Missing Parts (the usual period '
            'is 2 months; the notice controls).',
            '37 CFR 1.53(f)(1); MPEP 601.01(a)',
            True,
            extension_note,
            ROLL_US,
        ),
        Item(
            add_months(action, 7),
            'Last day to reply to the Notice to File Missing Parts with '
            'paid extensions (5 months after a 2-month period); the '
            'application is abandoned after this date.',
            '37 CFR 1.53(f)(1), 1.136(a)(1)',
            False,
            'Recompute if the notice sets a period other than 2 months.',
            ROLL_US,
        ),
    ]
  if kind == 'allowance':
    return [
        Item(
            add_months(action, 3),
            'Pay the issue fee and any publication fee after the Notice '
            'of Allowance; the period is not extendable.',
            '35 U.S.C. 151(a); 37 CFR 1.311(a)',
            False,
            "File any missing inventor's oath or declaration no later "
            'than the issue fee payment (37 CFR 1.53(f)(3)(ii)). Unpaid, '
            'the application is abandoned.',
            ROLL_US,
        ),
    ]
  raise DocketError(f'unknown office action kind: {kind}')


def grant_items(grant: datetime.date) -> list[Item]:
  """Maintenance-fee items counted from the patent grant date."""
  items = []
  for ordinal, years in zip(_ORDINALS, _MAINTENANCE_YEARS):
    opens = add_years(grant, years).isoformat()
    items.append(Item(
        add_months(grant, 12 * years + 6),
        f'Last day to pay the {ordinal} maintenance fee without a '
        f'surcharge (the payment window opens on {opens}).',
        '35 U.S.C. 41(b)(1); 37 CFR 1.362(d)',
        True,
        'A 6-month grace period with a surcharge follows.',
        ROLL_MAINTENANCE,
    ))
    items.append(Item(
        add_years(grant, years + 1),
        f'Last day to pay the {ordinal} maintenance fee with the '
        'surcharge; unpaid, the patent expires at the end of this date.',
        '35 U.S.C. 41(b)(2); 37 CFR 1.362(e), (g)',
        False,
        'Utility patents only; the USPTO sends no bill.',
        ROLL_MAINTENANCE,
    ))
  return items


def _check_order(
    earlier: datetime.date | None, later: datetime.date | None, message: str
) -> None:
  """Raises DocketError when both dates exist and are out of order."""
  if earlier is not None and later is not None and later < earlier:
    raise DocketError(message)


def _warnings(
    provisional: datetime.date | None,
    nonprovisional: datetime.date | None,
    priority: datetime.date | None,
    pct: datetime.date | None,
    disclosure: datetime.date | None,
    office_action: datetime.date | None = None,
    today: datetime.date | None = None,
) -> list[str]:
  """Returns non-fatal findings about the given dates.

  Period ends are compared after the weekend and Federal-holiday roll-over
  (weekends only for PCT filings), so a filing on the next business day
  draws no warning.
  """
  found = []
  if provisional is not None and nonprovisional is not None:
    twelve = add_months(provisional, 12)
    if nonprovisional > next_business_day(
        add_months(twelve, 2), ROLL_KIND_US
    ):
      found.append(
          'The non-provisional date is after the 2-month restoration '
          'window that follows the 12-month provisional period (37 CFR '
          '1.78(a)-(b)); check any one-off USPTO closure.'
      )
    elif nonprovisional > next_business_day(twelve, ROLL_KIND_US):
      found.append(
          'The non-provisional date is after the 12-month provisional '
          'period: the benefit needs a restoration petition (37 CFR '
          '1.78(b)) unless a one-off USPTO closure applies.'
      )
  if (
      priority is not None and nonprovisional is not None
      and priority != provisional and priority != nonprovisional
      and nonprovisional > next_business_day(
          add_months(priority, 12), ROLL_KIND_US
      )
  ):
    found.append(
        'The non-provisional date is more than 12 months after the '
        'earliest priority date: a foreign priority or provisional benefit '
        'claim to that date needs restoration within 2 more months (37 CFR '
        '1.55(c), 1.78(b)). Ignore this for a continuing application that '
        'claims benefit under 35 U.S.C. 120.'
    )
  if priority is not None and pct is not None:
    twelve = add_months(priority, 12)
    if pct > next_business_day(add_months(twelve, 2), ROLL_KIND_WEEKEND):
      found.append(
          'The PCT date is after the 2-month restoration window that '
          'follows the 12-month priority period (PCT Rule 26bis.3(a)); '
          'check any holiday of the Receiving Office.'
      )
    elif pct > next_business_day(twelve, ROLL_KIND_WEEKEND):
      found.append(
          'The PCT date is after the 12-month priority period: the '
          'priority right needs restoration (PCT Rule 26bis.3) unless a '
          'holiday of the Receiving Office applies.'
      )
  filings = [d for d in (provisional, nonprovisional, pct) if d is not None]
  if office_action is not None and filings and office_action < min(filings):
    found.append(
        'The Office action date precedes every filing date given: check '
        'the dates.'
    )
  if today is not None and provisional is not None and provisional > today:
    found.append(
        f'The provisional filing date is after today ({today.isoformat()}): '
        'every date counted from it is a projection until the provisional '
        'is filed.'
    )
  if disclosure is not None and priority is not None:
    if priority > next_business_day(add_years(disclosure, 1), ROLL_KIND_US):
      found.append(
          'The earliest filing date is after the end of the US grace '
          'period for the first public disclosure (35 U.S.C. 102(b)(1)); '
          'check any one-off USPTO closure.'
      )
    if disclosure < priority:
      found.append(
          'The first public disclosure precedes the earliest filing date: '
          'most countries outside the US give no grace period, so foreign '
          'rights may already be barred.'
      )
  return found


def build_docket(
    *,
    today: datetime.date,
    provisional: datetime.date | None = None,
    nonprovisional: datetime.date | None = None,
    earliest_priority: datetime.date | None = None,
    pct: datetime.date | None = None,
    office_action: datetime.date | None = None,
    office_action_kind: str | None = None,
    first_public_disclosure: datetime.date | None = None,
    grant: datetime.date | None = None,
) -> dict[str, object]:
  """Builds the sorted docket.

  Args:
    today: Date the statuses are computed against.
    provisional: Provisional filing date.
    nonprovisional: Non-provisional filing date.
    earliest_priority: Earliest claimed filing date. Defaults to the
      earliest of the provisional, non-provisional, and PCT dates.
    pct: PCT international filing date.
    office_action: Mailing date of an Office action or notice.
    office_action_kind: One of OFFICE_ACTION_KINDS.
    first_public_disclosure: Date of the first public disclosure.
    grant: Patent grant date.

  Returns:
    A JSON-ready dict with `notice`, `today`, `earliest_priority_date`,
    `inputs`, `items` (sorted by date), and `warnings`.

  Raises:
    DocketError: If no date is given or the dates are inconsistent.
  """
  if (office_action is None) != (office_action_kind is None):
    raise DocketError(
        '--office-action-date and --office-action-kind must be given '
        'together'
    )
  filings = [d for d in (provisional, nonprovisional, pct) if d is not None]
  others = (office_action, first_public_disclosure, grant)
  if not filings and all(d is None for d in others):
    if earliest_priority is None:
      raise DocketError('give at least one date to build a docket')
  priority = earliest_priority
  if priority is None and filings:
    priority = min(filings)
  for filing in filings:
    _check_order(
        priority, filing,
        'the earliest priority date cannot be later than a filing date'
    )
  _check_order(
      provisional, nonprovisional,
      'the non-provisional date cannot precede the provisional date'
  )
  _check_order(
      nonprovisional, grant,
      'the grant date cannot precede the non-provisional date'
  )
  _check_order(
      provisional, grant,
      'the grant date cannot precede the provisional date'
  )
  _check_order(
      priority, grant,
      'the grant date cannot precede the earliest priority date'
  )

  items: list[Item] = []
  if provisional is not None:
    items.extend(provisional_items(provisional))
  if priority is not None:
    items.extend(priority_items(priority))
  us_filings = [d for d in (provisional, nonprovisional) if d is not None]
  if us_filings:
    items.extend(first_us_filing_items(min(us_filings)))
  if first_public_disclosure is not None:
    items.extend(disclosure_items(first_public_disclosure))
  if nonprovisional is not None:
    items.extend(nonprovisional_items(nonprovisional, provisional, priority))
  if pct is not None:
    items.extend(pct_items(priority, pct))
  if office_action is not None:
    items.extend(office_action_items(office_action, office_action_kind))
  if grant is not None:
    items.extend(grant_items(grant))
  items.sort(key=lambda item: item.date)

  inputs = {
      'provisional_date': provisional,
      'nonprovisional_date': nonprovisional,
      'earliest_priority_date': earliest_priority,
      'pct_date': pct,
      'office_action_date': office_action,
      'office_action_kind': office_action_kind,
      'first_public_disclosure_date': first_public_disclosure,
      'grant_date': grant,
  }
  return {
      'notice': NOTICE,
      'today': today.isoformat(),
      'earliest_priority_date': priority.isoformat() if priority else None,
      'inputs': {
          key: value.isoformat() if isinstance(value, datetime.date)
          else value
          for key, value in inputs.items()
      },
      'items': [item.to_dict(today) for item in items],
      'warnings': _warnings(
          provisional, nonprovisional, priority, pct,
          first_public_disclosure, office_action, today,
      ),
  }


def _wrap(label: str, text: str) -> list[str]:
  """Wraps one labeled field of an item to at most 79 columns."""
  return textwrap.wrap(
      f'{label}: {text}', width=79, initial_indent='  ',
      subsequent_indent='    ',
  )


def render_text(docket: dict[str, object]) -> str:
  """Renders the docket as plain text, notice first."""
  lines = textwrap.wrap(docket['notice'], width=79)
  priority = docket['earliest_priority_date'] or 'not given'
  lines.append(
      f'Today: {docket["today"]}. Earliest priority date: {priority}.'
  )
  for warning in docket['warnings']:
    lines.extend(textwrap.wrap(
        f'WARNING: {warning}', width=79, subsequent_indent='  '
    ))
  if not docket['items']:
    lines.append('No dated items.')
  for item in docket['items']:
    lines.append('')
    lines.extend(textwrap.wrap(
        f'{item["date"]}  [{item["status"]}]  {item["event"]}', width=79,
        subsequent_indent='  ',
    ))
    lines.extend(_wrap('Basis', item['basis']))
    if item['adjusted_date'] != item['date']:
      lines.extend(_wrap(
          'Next business day',
          f'{item["date"]} is a {item["weekday"]}'
          + ('' if item['weekday'] in ('Saturday', 'Sunday')
             else ' Federal holiday')
          + f'; the action may be taken on {item["adjusted_date"]} '
          f'({item["adjusted_weekday"]}). The status uses that date.',
      ))
    lines.extend(_wrap('Extendable', 'yes' if item['extendable'] else 'no'))
    if item['note']:
      lines.extend(_wrap('Note', item['note']))
    lines.extend(_wrap('Weekend or holiday', item['business_day_rule']))
  return '\n'.join(lines) + '\n'


def build_parser() -> argparse.ArgumentParser:
  """Builds the command-line parser."""
  parser = argparse.ArgumentParser(
      description=(
          'Compute a patent deadline docket from known dates. Planning '
          'aid only: verify every date against the current rules.'
      ),
      epilog='All dates are YYYY-MM-DD. Exit code 2 on bad input.',
  )
  dates = (
      ('--provisional-date', 'US provisional filing date'),
      ('--nonprovisional-date', 'US non-provisional filing date'),
      ('--earliest-priority-date',
       'earliest claimed filing date (default: earliest date given)'),
      ('--pct-date', 'PCT international filing date'),
      ('--office-action-date',
       'mailing date of an Office action or notice'),
      ('--first-public-disclosure-date',
       'date of the first public disclosure of the invention'),
      ('--grant-date', 'patent grant date (maintenance fees)'),
  )
  for flag, text in dates:
    parser.add_argument(flag, type=parse_date, metavar='DATE', help=text)
  parser.add_argument(
      '--office-action-kind', choices=OFFICE_ACTION_KINDS,
      help='kind of action; required with --office-action-date',
  )
  parser.add_argument(
      '--today', type=parse_date, metavar='DATE',
      help='date to compute statuses against (default: system date)',
  )
  parser.add_argument(
      '--json', action='store_true', help='print the docket as JSON'
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  """Runs the command-line tool and returns the process exit code."""
  parser = build_parser()
  args = parser.parse_args(argv)
  try:
    docket = build_docket(
        today=args.today or datetime.date.today(),
        provisional=args.provisional_date,
        nonprovisional=args.nonprovisional_date,
        earliest_priority=args.earliest_priority_date,
        pct=args.pct_date,
        office_action=args.office_action_date,
        office_action_kind=args.office_action_kind,
        first_public_disclosure=args.first_public_disclosure_date,
        grant=args.grant_date,
    )
  except DocketError as error:
    parser.error(str(error))
  if args.json:
    print(json.dumps(docket, indent=2))
  else:
    sys.stdout.write(render_text(docket))
  return 0


if __name__ == '__main__':
  sys.exit(main())
