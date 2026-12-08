#!/usr/bin/env -S python3 -P -B
"""Linter for invention portfolios and 1-page Invention Briefs.

Validates the two outputs of the discovering-inventions skill:
  {project}_invention_portfolio.md   (--mode portfolio)
  {slug}_invention_brief.md          (--mode brief)

The checks are lexical. They confirm that a document has the required
sections, fields, premise labels, scores, and dates, and that it holds no
patent citation outside the allowed search scope. They cannot confirm that a
claim in the document is true, that a named person conceived the idea, or
that a candidate is novel.

A portfolio with no ranked candidate is valid: finding nothing is a normal
result of a mining pass.

Uses only the Python standard library.
Exit codes:
  0  No BLOCKING finding (and no CHECK finding under --strict).
  1  At least one BLOCKING finding (or CHECK finding under --strict).
  2  Input file or CLI argument error.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import datetime
import json
import pathlib
import re
import sys

_MODES = ('auto', 'portfolio', 'brief')
_BRIEF_MAX_WORDS = 750
_BAR_DAYS = 365
_MIN_ROUTING_SCORE = 3
_SCORE_NAMES = ('Novelty', 'Detectability', 'Commercial', 'Readiness')
_RANKED_VERDICTS = frozenset({
    'pursue idf', 'trade secret', 'defensive publication',
})
_VALID_VERDICTS = _RANKED_VERDICTS | {'drop'}
_KILL_LOG_VERDICTS = _VALID_VERDICTS | {'defer'}
_LABELS = ('verified', 'reported', 'inferred', 'assumed')

_HEADING_RE = re.compile(r'^(#{1,4})\s+(.+?)\s*$', re.MULTILINE)
_FENCE_RE = re.compile(r'```.*?```', re.DOTALL)
_HTML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
_INLINE_CODE_RE = re.compile(r'`[^`\n]+`')
_BULLET_RE = re.compile(r'^\s*(?:[*-]|\d+\.)\s+')
_ENTRY_START_RE = re.compile(r'(?m)^(?:#{3,4}\s+)?\d+\.\s+')
_QUOTED_RE = re.compile(r'"[^"\n]*"|“[^”\n]*”')
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*")
_FILL_SLOT_RE = re.compile(
    r'\{(?:APPLICANT_FILL|INVENTOR_CONFIRM):[^}]+\}|\[Open:[^\]]+\]'
)
_UNFILLED_RE = re.compile(
    r'\{(?!(?:APPLICANT_FILL|INVENTOR_CONFIRM):)'
    # A comma-separated list of bare identifiers is set or tuple notation.
    r'(?![A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)+\})'
    r'[A-Za-z][^{}\n;=]*\}'
)
_TODO_RE = re.compile(r'\b(?:TBD|TODO|FIXME|XXX)\b')
_DUMMY_META_RE = re.compile(
    r'(?i)\b(?:john\s+doe|jane\s+doe|jane\s+smith|acme\s+corp|'
    r'12/345,?678|63/000,?000|9,?999,?999|docket\s*(?:no\.?|#)?\s*000)\b'
)
_LEGAL_OPINION_RE = re.compile(
    r'(?i)\b(?:'
    r'(?:is|are)\s+(?:clearly\s+|likely\s+|probably\s+)?patentable|'
    r'(?:likely|probably)\s+(?:patentable|allowable)|'
    r'(?:will|should)\s+(?:be\s+(?:granted|allowed|allowable|patentable)|'
    r'obtain\s+a\s+patent)|'
    r'does\s+not\s+infringe|'
    r'guaranteed\s+patentability)\b'
)
# A statement that leaves the conclusion to counsel is not an opinion.
_OPINION_GUARD_RE = re.compile(
    r'(?i)\b(?:not|never|no|whether|if|cannot|decides?)\b[^.;\n]{0,80}$'
)
_SOL_AS_PROB_RE = re.compile(
    r'(?i)\b(?:(?:lack|absence)\s+of\s+(?:a|an|the|our)\s+'
    r'(?:dedicated|proposed|new|custom|special)|have\s+no\s+dedicated|'
    r'does\s+not\s+have\s+our)\b'
)

# Patent citations: 'U.S. Pat. No. 9,876,543', 'US 2021/0123456 A1',
# 'US20210123456A1', 'EP3456789A1', 'EP 3 456 789 B1', 'WO2021123456A1',
# 'PCT/US2021/012345', 'JP2020-123456A', 'KR 10-2021-0012345',
# 'U.S. Ser. No. 17/123,456', 'USRE45678', "the '543 patent".
# A bare country code and digits (a part number, a commit hash) is a
# citation only with a kind code, or next to the word 'patent'.
_CC = r'(?:US|EP|WO|CN|JP|KR|DE|GB|FR|CA|AU|TW)'
_CC_NON_HEX = r'(?:US|EP|WO|CN|JP|KR|GB|FR|AU|TW)'
_KIND = r'(?:[A-CUY]\d?)'
_US = r'(?:U\.?S\.?|United\s+States)'
_PATENT_CITE_RE = re.compile(
    r'(?i:\b' + _US + r'\s*Pat(?:ent)?\.?\s*(?:No\.?\s*)?\d[\d,]{5,}\b)|'
    r'(?i:\b' + _US + r'\s*Pat(?:ent)?\.?\s*(?:App(?:l(?:ication)?)?\.?\s*)?'
    r'(?:Pub(?:l(?:ication)?)?\.?\s*)?(?:No\.?\s*)?\d{4}/\d{6,7}\b)|'
    r'(?i:\b(?:App(?:l(?:ication)?)?\.?|Ser(?:ial)?\.?)\s*'
    r'(?:Ser(?:ial)?\.?\s*)?No\.?\s*\d{2}/\d{3},?\d{3}\b)|'
    r'(?i:\bPCT/[A-Z]{2}\d{4}/\d{5,6}\b)|'
    r'(?i:\b(?:US|WO)\s?\d{4}/\d{5,7}(?:\s?' + _KIND + r')?\b)|'
    r'(?i:\b' + _CC + r'\s?\d{1,2},\d{3},\d{3}(?:\s?' + _KIND + r')?\b)|'
    r'\b' + _CC + r'\d{6,13}' + _KIND + r'\b|'
    r'(?i:\b' + _CC_NON_HEX + r'\d{6,13}' + _KIND + r'\b)|'
    r'(?i:\b' + _CC + r'\s\d{6,13}\s?' + _KIND + r'\b)|'
    r'\b(?:US|EP)\s\d{7,8}\b|'
    r'\bEP\s?\d(?:\s\d{3}){2}(?:\s?' + _KIND + r')?\b|'
    r'\bJP\s?\d{4}-\d{6}(?:\s?' + _KIND + r')?\b|'
    r'\bKR\s?10-\d{4}-\d{7}\b|'
    r'\bDE\s?10\s\d{4}\s\d{3}\s\d{3}(?:\s?' + _KIND + r')?\b|'
    r'\bUS\s?(?:RE|PP|D)\s?\d{2,3},?\d{3}\b|'
    r"(?i:['’]\d{3}\s+patent\b)|"
    r'(?i:\bpatent\s*(?:no\.?|number)\s*\d[\d,]{5,}\b)|'
    r'(?i:\bpatent\s*\(\s*\d{1,2},\d{3},\d{3}\s*\))'
)
_PATENT_WORD_RE = re.compile(r'(?i)\bpatent|\bpat\.')
_CC_NUMBER_RE = re.compile(r'\b' + _CC + r'\s?\d{6,13}\b')
_PATENT_TOOL_RE = re.compile(
    r'(?i)\b(?:patents\.google\.com|ppubs\.uspto\.gov|patft\.uspto\.gov|'
    r'worldwide\.espacenet\.com|espacenet|patentscope|google\s+patents|'
    r'lens\.org|uspto\s+public\s+search|derwent|patsnap)\b'
)
_PRECEDING_NEGATION_RE = re.compile(
    r'(?i)\b(?:no|not|never|without|deferred)\b[^.\n;]{0,40}$'
)
_THIRD_PARTY_PATENT_RE = re.compile(
    r"(?i)\b(?:competitor|rival|vendor|third[- ]party|their)(?:'s|s')?\s+"
    r'(?:[a-z-]+\s+){0,2}patents?\b|'
    r'\bpatents?\s+(?:held|owned|filed|assigned)\s+(?:by|to)\b'
)

_VERDICT_RE = re.compile(
    r'(?im)(?:^\s*(?:[*-]|\d+\.)\s+verdict\s*:|^\s*verdict\s*:|'
    r'\*\*verdict:?\*\*:?)[ \t]*(.*)$'
)
_VERDICT_CUT_RE = re.compile(r'\s+-\s+|[—–(;|,:\[]|\.(?=\s|$)')
_LABEL_RE = re.compile(
    r'(?i)\[(verified|reported|inferred|assumed)\b([^\]]*)\]'
)
_FETCHED_RE = re.compile(
    r'(?i)https?://|\bfetched\b|\bweb\s+search\b|\bsearched\b|'
    r'\bdownloaded\b|\bonline\b|\bwebsite\b|\brfc\s*\d+|\barxiv\b|'
    r'\bwikipedia\b|\bdoi\b'
)

# 'agent' and 'model' are also plain technical nouns ('the power model',
# 'the monitoring agent'), so they count as an AI actor only when the word
# before them is a determiner or an AI modifier.
_AI_ACTOR = (
    r'(?:ai|llm|agent|assistant|chatbot|agy|antigravity|gemini|claude|'
    r'copilot|gpt|model)'
)
_AI_AMBIGUOUS = frozenset({'agent', 'model'})
_AI_DETERMINERS = frozenset({
    '', 'the', 'a', 'an', 'this', 'that', 'our', 'its', 'by', 'and', 'then',
})
_AI_MODIFIER = (
    r'(?:coding|ai|ml|llm|language|large\s+language|generative|foundation|'
    r'automated|autonomous|software|virtual|reasoning|chat)'
)
_AI_VERB = (
    r'(?:proposed|suggested|identified|invented|conceived|generated|'
    r'devised|designed|originated|produced|came\s+up\s+with)'
)
_AI_INVENTOR_RE = re.compile(
    r'(?i)\b(?:(?P<pre>[a-z-]+\s+)?(?P<actor>' + _AI_ACTOR
    + r')\s+(?:system\s+|tool\s+)?' + _AI_VERB
    + r'|' + _AI_VERB
    + r'\s+(?:solely\s+|entirely\s+|autonomously\s+)?by\s+'
    r'(?:the\s+|an?\s+)?(?:' + _AI_MODIFIER + r'\s+){0,2}'
    + _AI_ACTOR
    + r'|' + _AI_ACTOR + r"['’]s\s+(?:own\s+)?"
    r'(?:idea|proposal|suggestion|invention|design|concept)'
    r'|autonomous(?:ly)?\s+invented|ai\s+sole\s+inventor|'
    r'no\s+human\s+(?:inventor|conception|input))\b'
)
_AI_MODIFIER_RE = re.compile(r'(?i)^' + _AI_MODIFIER + r'$')
# 'No AI system proposed ...' and 'rejected the layout suggested by the
# assistant' record a human decision, not AI conception.
_AI_GUARD_RE = re.compile(
    r'(?i)\b(?:no|not|never|without|rejected|declined|discarded|overrode|'
    r'overruled)\b[^.;]{0,60}$'
)

_PATH_RE = re.compile(
    r'[A-Za-z0-9_./-]+\.(?:c|cc|cpp|cxx|h|hh|hpp|rs|go|py|java|kt|kts|'
    r'ts|tsx|js|jsx|cs|swift|md|rst|adoc|proto|fbs|capnp|thrift|sv|v|vhdl|'
    r'txt|pdf|sql|sh|bzl|toml|json|yaml|yml|s|asm|ld|dts|dtsi|mlir|wgsl|'
    r'glsl)\b'
)
_HASH_RE = re.compile(
    r'\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{7,40}\b'
)
_CHANGE_REF_RE = re.compile(
    r'(?i)(?:\bpr\s*#?\d+\b|\bmr\s*!?\d+\b|\bpull/\d+\b|'
    r'\bmerge_requests/\d+\b|\bcl/\d+\b|\bcl\s+\d{5,}\b|\bcrrev\.com/\S+)'
)
_RFC_RE = re.compile(r'(?i)\brfc\s*\d+\b')
_SECTION_REF_RE = re.compile(r'(?i)§\s*\d|\bsection\s+\d|\brfc\s*\d+')
_DATE_RE = re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')
_MONTHS = (
    'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct',
    'nov', 'dec',
)
_MONTH_DATE_RE = re.compile(
    r'(?i)\b(' + '|'.join(_MONTHS) + r')[a-z]*\.?\s+(?:\d{1,2},?\s+)?'
    r'(\d{4})\b'
)
_NO_EVENT_RE = re.compile(r'(?i)^\W*(?:none|no\b|not\b|never\b|n/a)')
_VERSION_RE = re.compile(r'(?i)\b(?:v|version|rev(?:ision)?)\.?\s*\d')
_PUBLIC_RE = re.compile(
    r'(?i)\b(?:public\s+since|publicly\s+available|open[- ]sourced?|'
    r'published\s+(?:on|in|since|\d{4}-\d{2}-\d{2})|'
    r'public\s+(?:repo(?:sitory)?|mirror|release)|released\s+publicly|'
    r'on\s+(?:github|gitlab|pypi|npm|crates\.io))\b'
)
_PUBLIC_NEGATION_RE = re.compile(
    r'(?i)\b(?:not|never|no|neither|nor|private|internal)\b[^.\n;,]{0,30}$'
)
_DETECT_CHANNEL_RE = re.compile(
    r'(?i)\b(?:wire|bus|packet|network|traffic|protocol|handshake|api|'
    r'binary|disassembl\w*|firmware|timing|power|em\b|cache|side[- ]channel|'
    r'teardown|format|header|standard|conformance|probe|trace|pin|signal|'
    r'interface|telemetry|public\s+output|on[- ]disk|memory\s+map|'
    r'flash|dump|shipped|image|ui|error\s+responses?|logs?|output)\b'
)
_SKIPPED_VALUE_RE = re.compile(r'(?i)^\W*(?:skipped|n/?a|-+|tbd)?\W*$')
_SCOPE_FIELDS = (
    ('Mode', r'Mode'),
    ('Search scope', r'Search\s+scope'),
    ('Sources in scope', r'Sources\s+in\s+scope'),
    ('Outcome', r'Outcome'),
)
_COVERAGE_FIELDS = (
    ('Read in full', r'Read\s+in\s+full'),
    ('Not inspected', r'Not\s+inspected'),
    ('Red-team', r'Red[- ]team'),
)

_PORTFOLIO_SECTIONS = (
    ('scope', 'scope and firewall', re.compile(r'(?i)^scope\s+and\s+fire')),
    ('coverage', 'coverage and calibration', re.compile(
        r'(?i)^coverage\s+and\s+calibration\b'
    )),
    ('ranked', 'ranked candidates', re.compile(r'(?i)^ranked\s+candidates')),
    ('killed', 'killed or deferred candidates', re.compile(
        r'(?i)^killed\s+or\s+deferred\s+candidates\b'
    )),
    ('gaps', 'open exploration gaps', re.compile(
        r'(?i)^open\s+exploration\s+gaps\b'
    )),
)
_BRIEF_SECTIONS = (
    ('summary', 'summary and routing', re.compile(
        r'(?i)^summary\s+and\s+routing\b'
    )),
    ('problem', 'problem and constraint collision', re.compile(
        r'(?i)^problem\s+and\s+constraint\s+collision\b'
    )),
    ('baselines', 'disqualifying baselines', re.compile(
        r'(?i)^disqualifying\s+baselines\b'
    )),
    ('mechanism', 'core mechanism and structural delta', re.compile(
        r'(?i)^core\s+mechanism\s+and\s+structural\s+delta\b'
    )),
    ('evidence', 'evidence pointers', re.compile(r'(?i)^evidence\s+pointers')),
    ('inventors', 'human inventors and conception log', re.compile(
        r'(?i)^human\s+inventors\s+and\s+conception\s+log\b'
    )),
    ('scorecard', 'hostile triage scorecard', re.compile(
        r'(?i)^hostile\s+triage\s+scorecard\b'
    )),
    ('arounds', 'design-arounds and adjacent views', re.compile(
        r'(?i)^design[- ]arounds\s+and\s+adjacent\s+views\b'
    )),
    ('open', 'open questions for patent drafting', re.compile(
        r'(?i)^open\s+questions\b'
    )),
)
_SUMMARY_FIELDS = (
    ('Origin mode', r'Origin\s+mode'),
    ('Problem class', r'Problem\s+class'),
    ('Single-actor framing', r'Single[- ]actor'),
    ('Detectability', r'Detectability'),
)
_BAR_FIELDS = (
    ('Public-disclosure status', r'Public[- ]disclosure\s+status'),
    ('First sale, offer, or public use', r'First\s+sale'),
)


@dataclasses.dataclass(frozen=True, slots=True)
class Finding:
  """Single deterministic validation finding.

  Attributes:
    severity: 'BLOCKING', 'CHECK', or 'INFO'.
    code: Short stable rule code (e.g., 'DISC-CORP-FIREWALL').
    message: Actionable explanation and fix hint.
    line: 1-based line number in the input file, or None.
  """

  severity: str
  code: str
  message: str
  line: int | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class _Section:
  """Heading section: title, text up to the next heading, heading line."""

  title: str
  body: str
  line: int


@dataclasses.dataclass(frozen=True, slots=True)
class _Rule:
  """Rule catalog metadata."""

  severity: str
  topic: str
  description: str


@dataclasses.dataclass(frozen=True, slots=True)
class _Options:
  """Lint options.

  Attributes:
    independent: True to allow patent citations (independent scope).
    known_baselines_only: True when no proactive external search of any
      kind is allowed; a premise verified by a fetched source is reported.
    today: Date that the statutory-bar check counts back from.
    briefs_dir: Directory that holds the briefs a portfolio names.
  """

  independent: bool = False
  known_baselines_only: bool = False
  today: datetime.date = dataclasses.field(
      default_factory=datetime.date.today
  )
  briefs_dir: pathlib.Path = dataclasses.field(
      default_factory=pathlib.Path.cwd
  )


@dataclasses.dataclass(frozen=True, slots=True)
class _Brief:
  """Parsed brief shared by the per-section checks."""

  clean: str
  sections: Mapping[str, _Section]
  summary: Sequence[tuple[int, str]]
  verdict: str
  is_mode_a: bool
  options: _Options


_RULES: Mapping[str, _Rule] = {
    'DISC-TODO': _Rule(
        'BLOCKING', 'format',
        'Unresolved TBD, TODO, FIXME, or XXX token outside inline code and '
        'double quotes.',
    ),
    'DISC-DUMMY-META': _Rule(
        'BLOCKING', 'format', 'Fabricated name, docket ID, or patent number.'
    ),
    'DISC-UNFILLED': _Rule(
        'CHECK', 'format', 'Template placeholder in braces left unfilled.'
    ),
    'DISC-FILL-SLOTS': _Rule(
        'INFO', 'format',
        'Count of INVENTOR_CONFIRM, APPLICANT_FILL, and Open slots.',
    ),
    'DISC-MISSING-SEC': _Rule(
        'BLOCKING', 'format', 'Required portfolio or brief section missing.'
    ),
    'DISC-MISSING-FIELD': _Rule(
        'CHECK', 'format',
        'Required field missing: brief Summary and routing, or portfolio '
        'Scope and firewall or Coverage and calibration.',
    ),
    'DISC-RANKED-FORMAT': _Rule(
        'BLOCKING', 'format',
        'Ranked candidates has more Verdict lines than numbered entries.',
    ),
    'DISC-BRIEF-LENGTH': _Rule(
        'CHECK', 'format', 'Brief is longer than one page (750 words).'
    ),
    'DISC-CORP-FIREWALL': _Rule(
        'BLOCKING', 'firewall',
        'Patent citation or patent search tool without --independent.',
    ),
    'DISC-PROACTIVE-SEARCH': _Rule(
        'BLOCKING', 'firewall',
        'Fetched source cited under --known-baselines-only.',
    ),
    'DISC-THIRD-PARTY-PATENT': _Rule(
        'CHECK', 'firewall',
        'Describes a third-party patent without --independent.',
    ),
    'DISC-SCOPE-MISMATCH': _Rule(
        'CHECK', 'firewall',
        'Search scope line of the portfolio disagrees with the lint flag.',
    ),
    'DISC-INVALID-VERDICT': _Rule(
        'BLOCKING', 'triage', 'Missing or unrecognized routing verdict.'
    ),
    'DISC-NO-CANDIDATES': _Rule(
        'INFO', 'triage',
        'Portfolio ranks no candidate; a valid outcome of a mining pass.',
    ),
    'DISC-EMPTY-KILL-LOG': _Rule(
        'CHECK', 'triage', 'No killed or deferred lead is listed.'
    ),
    'DISC-NO-CALIBRATION': _Rule(
        'CHECK', 'triage',
        'Portfolio lacks a filled Positive control or Negative control line.',
    ),
    'DISC-RANK-ORDER': _Rule(
        'CHECK', 'triage', 'Pursue IDF candidates are not in rank order.'
    ),
    'DISC-SCORE-MISSING': _Rule(
        'CHECK', 'triage', 'Pursue IDF candidate lacks one of four scores.'
    ),
    'DISC-GATE-SCORE': _Rule(
        'CHECK', 'triage',
        'Pursue IDF candidate scores below 3 on Novelty or Detectability.',
    ),
    'DISC-NO-KILL-CRITERIA': _Rule(
        'CHECK', 'triage',
        'Scorecard lacks kill criteria or the red-team result.',
    ),
    'DISC-NO-DETECTABILITY': _Rule(
        'CHECK', 'triage',
        'Pursue IDF brief names no external detectability channel.',
    ),
    'DISC-BRIEF-MISSING': _Rule(
        'BLOCKING', 'consistency',
        'Pursue IDF portfolio entry has no brief file.',
    ),
    'DISC-VERDICT-MISMATCH': _Rule(
        'BLOCKING', 'consistency',
        'Brief verdict differs from its portfolio entry.',
    ),
    'DISC-SCORE-MISMATCH': _Rule(
        'CHECK', 'consistency',
        'Brief scores differ from its portfolio entry.',
    ),
    'DISC-NO-HUMAN-CONCEPTION': _Rule(
        'BLOCKING', 'inventorship',
        'No human inventor or conception record, or conception attributed '
        'to an AI system (90 FR 54636).',
    ),
    'DISC-MISSING-BAR-DATE': _Rule(
        'BLOCKING', 'dates',
        'Public-disclosure or first-sale line missing.',
    ),
    'DISC-BAR-RISK': _Rule(
        'CHECK', 'dates',
        'Pursue IDF brief with a disclosure or sale over 12 months old.',
    ),
    'DISC-TRADE-SECRET-PUBLIC': _Rule(
        'CHECK', 'dates', 'Trade Secret verdict on a public mechanism.'
    ),
    'DISC-NO-EVIDENCE': _Rule(
        'CHECK', 'grounding',
        'Mode A brief has no file, commit, PR/MR, or section pointer.',
    ),
    'DISC-EVIDENCE-UNPINNED': _Rule(
        'CHECK', 'grounding',
        'Evidence pointer has no commit, PR/MR, version, or date.',
    ),
    'DISC-UNLABELED-PREMISE': _Rule(
        'CHECK', 'grounding',
        'Load-bearing claim lacks a verified, reported, inferred, or '
        'assumed label.',
    ),
    'DISC-NO-VERIFIED': _Rule(
        'CHECK', 'grounding', 'Pursue IDF brief has no verified premise.'
    ),
    'DISC-PREMISE-COUNT': _Rule(
        'INFO', 'grounding', 'Count of premise labels by kind.'
    ),
    'DISC-LEGAL-OPINION': _Rule(
        'CHECK', 'boundary',
        'States a patentability or non-infringement conclusion.',
    ),
    'DISC-SOL-AS-PROB': _Rule(
        'CHECK', 'substance',
        'Problem framed as the absence of the proposed solution.',
    ),
}


def _finding(code: str, message: str, line: int | None = None) -> Finding:
  """Constructs a Finding using the catalog severity of code."""
  return Finding(_RULES[code].severity, code, message, line)


def _keep_newlines(match: re.Match[str]) -> str:
  """Replaces a match with its line breaks, so line numbers stay valid."""
  return '\n' * match.group(0).count('\n')


def _clean(text: str) -> str:
  """Blanks HTML comments and fenced code blocks, keeping line numbers."""
  out = _HTML_COMMENT_RE.sub(_keep_newlines, text)
  return _FENCE_RE.sub(_keep_newlines, out)


def _line_of(text: str, offset: int) -> int:
  """Returns the 1-based line number of a character offset in text."""
  return text.count('\n', 0, offset) + 1


def _parse_sections(clean_text: str) -> tuple[_Section, ...]:
  """Splits cleaned Markdown into heading sections."""
  matches = list(_HEADING_RE.finditer(clean_text))
  sections: list[_Section] = []
  for idx, match in enumerate(matches):
    end = (
        matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)
    )
    sections.append(_Section(
        title=match.group(2).strip(),
        body=clean_text[match.end():end],
        line=_line_of(clean_text, match.start()),
    ))
  return tuple(sections)


def _collect_sections(
    sections: Sequence[_Section],
    required: Sequence[tuple[str, str, re.Pattern[str]]],
    kind: str,
) -> tuple[dict[str, _Section], list[Finding]]:
  """Maps required section keys to sections and reports missing ones."""
  found: dict[str, _Section] = {}
  findings: list[Finding] = []
  for key, label, pattern in required:
    section = next((s for s in sections if pattern.search(s.title)), None)
    if section is None:
      findings.append(_finding(
          'DISC-MISSING-SEC', f"Missing required {kind} section '{label}'."
      ))
    else:
      found[key] = section
  return found, findings


def _items(section: _Section | None) -> list[tuple[int, str]]:
  """Lists (line, text) of each list item; wrapped lines are joined."""
  items: list[tuple[int, str]] = []
  if section is None:
    return items
  open_item = False
  for offset, raw in enumerate(section.body.split('\n')):
    if _BULLET_RE.match(raw):
      text = _BULLET_RE.sub('', raw).strip()
      items.append((section.line + offset, text))
      open_item = True
    elif raw.strip() and open_item:
      line, text = items[-1]
      items[-1] = (line, f'{text} {raw.strip()}')
    else:
      open_item = False
  return items


def _field(
    items: Sequence[tuple[int, str]],
    name_pattern: str,
) -> tuple[int, str] | None:
  """Returns (line, value) of the item '**Name:** value', or None."""
  pattern = re.compile(
      r'(?is)^\*{0,2}\s*' + name_pattern + r'[^:]*:\*{0,2}\s*(.*)$'
  )
  for line, text in items:
    match = pattern.match(text)
    if match:
      return line, match.group(1).strip()
  return None


def _normalize_verdict(raw: str) -> str:
  """Reduces 'Drop — **Reason:** ...' or '**Pursue IDF**' to its value."""
  cleaned = _VERDICT_CUT_RE.split(raw.strip(), maxsplit=1)[0]
  cleaned = cleaned.strip().strip('*`.').strip()
  return ' '.join(cleaned.lower().split())


def _scores(text: str) -> dict[str, int]:
  """Reads the four 1-5 scores written as Name `N`, Name (`N`), or **Name:** `N`."""
  found: dict[str, int] = {}
  for name in _SCORE_NAMES:
    match = re.search(
        r'(?i)\b' + name + r'(?:\s+tie)?[\s:*()]{0,10}`([1-5])`', text
    )
    if match:
      found[name] = int(match.group(1))
  return found


def _check_common(clean_text: str) -> list[Finding]:
  """Runs the placeholder, metadata, and legal-boundary checks."""
  findings: list[Finding] = []
  bare = _FILL_SLOT_RE.sub(_keep_newlines, clean_text)
  bare_no_code = _INLINE_CODE_RE.sub(_keep_newlines, bare)
  bare_no_quote = _QUOTED_RE.sub('', bare_no_code)
  checks = (
      ('DISC-TODO', _TODO_RE, bare_no_quote, None,
       'Unresolved placeholder token (%s); replace it with a fact or an '
       'explicit {INVENTOR_CONFIRM: ...} or [Open: ...] marker. Put a '
       'quoted source comment in backticks or double quotes.'),
      ('DISC-DUMMY-META', _DUMMY_META_RE, bare, None,
       'Fabricated or dummy metadata (%s); never invent names, docket IDs, '
       'or patent numbers.'),
      ('DISC-LEGAL-OPINION', _LEGAL_OPINION_RE, bare, _OPINION_GUARD_RE,
       "Legal-opinion phrasing ('%s'); state the candidate's strength, "
       'deltas, and risks instead of a patentability conclusion.'),
      ('DISC-UNFILLED', _UNFILLED_RE, bare_no_code, None,
       'Text in braces (%s) looks like an unfilled template placeholder; '
       'put literal braces in backticks.'),
  )
  for code, pattern, haystack, guard, template in checks:
    hit = next(
        (m for m in pattern.finditer(haystack)
         if guard is None or not guard.search(haystack[:m.start()])),
        None,
    )
    if hit:
      findings.append(_finding(
          code, template % hit.group(0), _line_of(haystack, hit.start())
      ))
  fills = list(_FILL_SLOT_RE.finditer(clean_text))
  if fills:
    findings.append(_finding(
        'DISC-FILL-SLOTS',
        f'{len(fills)} explicit fill, confirm, or open slot(s) left for the '
        'inventor.',
        _line_of(clean_text, fills[0].start()),
    ))
  return findings


def _check_firewall(clean_text: str) -> list[Finding]:
  """Reports a patent citation or a patent search tool in the text."""
  hit = _PATENT_CITE_RE.search(clean_text)
  if hit:
    return [_finding(
        'DISC-CORP-FIREWALL',
        f'Patent citation ({hit.group(0)}) is outside the Corporate search '
        'scope; pass --independent only for a self-filing or '
        'counsel-directed search.',
        _line_of(clean_text, hit.start()),
    )]
  for offset, line in enumerate(clean_text.split('\n'), start=1):
    number = _CC_NUMBER_RE.search(line)
    if number and _PATENT_WORD_RE.search(line):
      return [_finding(
          'DISC-CORP-FIREWALL',
          f'Patent citation ({number.group(0)}) is outside the Corporate '
          'search scope; pass --independent only for a self-filing or '
          'counsel-directed search.',
          offset,
      )]
    for tool in _PATENT_TOOL_RE.finditer(line):
      if not _PRECEDING_NEGATION_RE.search(line[:tool.start()]):
        return [_finding(
            'DISC-CORP-FIREWALL',
            f'Patent search tool ({tool.group(0)}) is named without '
            '--independent; the Corporate scope runs no patent search.',
            offset,
        )]
  for match in _THIRD_PARTY_PATENT_RE.finditer(clean_text):
    before = clean_text[:match.start()].rsplit('\n', 1)[-1]
    if not _PRECEDING_NEGATION_RE.search(before):
      return [_finding(
          'DISC-THIRD-PARTY-PATENT',
          f"Text describes a third-party patent ('{match.group(0)}'); the "
          'Corporate scope holds no citation or description of one. Remove '
          'it and leave the question to counsel.',
          _line_of(clean_text, match.start()),
      )]
  return []


def _check_verdict_values(
    clean_text: str,
    kill_log: range | None = None,
    ranked: range | None = None,
) -> list[Finding]:
  """Reports each verdict whose value is not allowed where it stands.

  Args:
    clean_text: Markdown without code fences and comments.
    kill_log: Lines of the kill log, where Drop and Defer are valid.
    ranked: Lines of Ranked candidates, where only Pursue IDF, Trade Secret,
      and Defensive Publication are valid.

  Returns:
    One finding for each verdict that is not allowed on its line.
  """
  findings: list[Finding] = []
  for match in _VERDICT_RE.finditer(clean_text):
    line = _line_of(clean_text, match.start())
    if ranked is not None and line in ranked:
      allowed = _RANKED_VERDICTS
    elif kill_log is not None and line in kill_log:
      allowed = _KILL_LOG_VERDICTS
    else:
      allowed = _VALID_VERDICTS
    if _normalize_verdict(match.group(1)) not in allowed:
      findings.append(_finding(
          'DISC-INVALID-VERDICT',
          f"Unrecognized or misplaced verdict '{match.group(1).strip()}'; "
          'use Pursue IDF, Trade Secret, or Defensive Publication in Ranked '
          'candidates. Drop and Defer belong under Killed or deferred '
          'candidates.',
          line,
      ))
  return findings


def _old_dates(value: str, today: datetime.date) -> list[str]:
  """Lists the YYYY-MM-DD dates in value (outside premise labels) > 12 months old."""
  stripped = _LABEL_RE.sub('', value)
  found: list[tuple[str, tuple[int, int, int]]] = [
      (m.group(0), (int(m.group(1)), int(m.group(2)), int(m.group(3))))
      for m in _DATE_RE.finditer(stripped)
  ]
  # 'November 2024' counts from the first day of the month.
  found.extend(
      (m.group(0),
       (int(m.group(2)), _MONTHS.index(m.group(1).lower()) + 1, 1))
      for m in _MONTH_DATE_RE.finditer(stripped)
  )
  old: list[str] = []
  for text, parts in found:
    try:
      when = datetime.date(*parts)
    except ValueError:
      continue
    if (today - when).days > _BAR_DAYS:
      old.append(text)
  return old


def _is_public_status(value: str) -> bool:
  """Returns True when a Public-disclosure status indicates publication."""
  stripped = _LABEL_RE.sub('', value)
  for match in _PUBLIC_RE.finditer(stripped):
    if not _PUBLIC_NEGATION_RE.search(stripped[:match.start()]):
      return True
  return False


def _is_fetched_detail(detail: str) -> bool:
  """Returns True when a [verified: ...] detail names a fetched/web source."""
  stripped = _PATH_RE.sub('', detail)
  return bool(_FETCHED_RE.search(stripped))


def _check_summary(brief: _Brief) -> list[Finding]:
  """Checks the Summary and routing fields, dates, and detectability."""
  section = brief.sections.get('summary')
  if section is None:
    return []
  findings: list[Finding] = []
  values = {
      name: _field(brief.summary, pattern)
      for name, pattern in _SUMMARY_FIELDS + _BAR_FIELDS
  }
  missing = [
      name for name, _ in _SUMMARY_FIELDS
      if (val := values[name]) is None or not val[1].strip(' .')
  ]
  if missing:
    findings.append(_finding(
        'DISC-MISSING-FIELD',
        'Summary and routing lacks: ' + ', '.join(missing) + '.',
        section.line,
    ))
  for name, _ in _BAR_FIELDS:
    bar_val = values[name]
    if bar_val is None or not bar_val[1].strip(' .'):
      findings.append(_finding(
          'DISC-MISSING-BAR-DATE',
          f"Summary and routing lacks the '{name}' line; a sale, an offer "
          'for sale, or a public disclosure more than 12 months before '
          'filing can bar a US patent, even when the sale kept the '
          'mechanism confidential (MPEP 2152.02(d)).',
          section.line,
      ))
  findings.extend(_check_routing_dates(brief, values))
  return findings


def _check_routing_dates(
    brief: _Brief,
    values: Mapping[str, tuple[int, str] | None],
) -> list[Finding]:
  """Checks that the verdict fits the detectability and the dates."""
  findings: list[Finding] = []
  public = values['Public-disclosure status']
  if brief.verdict == 'trade secret' and public and _is_public_status(
      public[1]
  ):
    findings.append(_finding(
        'DISC-TRADE-SECRET-PUBLIC',
        'Verdict is Trade Secret but the mechanism is already public; a '
        'published mechanism cannot be kept as a trade secret.',
        public[0],
    ))
  if brief.verdict != 'pursue idf':
    return findings
  detect = values['Detectability']
  if detect and not _DETECT_CHANNEL_RE.search(detect[1]):
    findings.append(_finding(
        'DISC-NO-DETECTABILITY',
        'Pursue IDF brief names no external detectability channel (wire, '
        'bus, API, shipped binary or image, dump, timing, format, UI or '
        'error output, or standard).',
        detect[0],
    ))
  for name, _ in _BAR_FIELDS:
    found = values[name]
    if found is None:
      continue
    # A date on an 'Unpublished' or 'None' line is not a disclosure or sale.
    if name == 'Public-disclosure status':
      if not _is_public_status(found[1]):
        continue
    elif _NO_EVENT_RE.search(_LABEL_RE.sub('', found[1])):
      continue
    old = _old_dates(found[1], brief.options.today)
    if old:
      findings.append(_finding(
          'DISC-BAR-RISK',
          f"'{name}' gives {old[0]}, more than 12 months ago: statutory "
          'bar risk under 35 U.S.C. 102(a)(1) and (b)(1). Counsel decides '
          'whether any filing is still possible.',
          found[0],
      ))
  return findings


def _check_problem(brief: _Brief) -> list[Finding]:
  """Flags a problem framed as the absence of the proposed solution."""
  section = brief.sections.get('problem')
  if section is None or not _SOL_AS_PROB_RE.search(section.body):
    return []
  return [_finding(
      'DISC-SOL-AS-PROB',
      'Problem section is framed as the absence of the proposed solution; '
      'state the measurable failure of the conventional approach.',
      section.line,
  )]


def _has_conception_record(section: _Section) -> bool:
  """Returns True when the section contains a non-empty Conception record."""
  header_re = re.compile(
      r'^(?P<indent>[ \t]*)(?:[*-]|\d+\.)\s+\*{0,2}\s*Conception\s+record'
      r'[^:]*:\*{0,2}\s*(?P<value>.*)$',
      re.IGNORECASE,
  )
  bullet_re = re.compile(r'^\s*(?:[*-]|\d+\.)(?:\s+|$)')
  lines = section.body.split('\n')
  for idx, raw in enumerate(lines):
    match = header_re.match(raw)
    if not match:
      continue
    if match.group('value').strip(' .'):
      return True
    base_indent = len(match.group('indent').expandtabs(2))
    for sub in lines[idx + 1:]:
      if not sub.strip():
        continue
      sub_indent = len(sub[:len(sub) - len(sub.lstrip(' \t'))].expandtabs(2))
      if bullet_re.match(sub):
        if sub_indent <= base_indent:
          break
        content = bullet_re.sub('', sub).strip(' .')
        if content:
          return True
      elif sub_indent > base_indent and sub.strip(' .'):
        return True
      else:
        break
  return False


def _attributes_to_ai(text: str) -> bool:
  """Returns True when the text gives the conception to an AI system."""
  for match in _AI_INVENTOR_RE.finditer(text):
    actor = (match.group('actor') or '').lower()
    pre = (match.group('pre') or '').strip().lower()
    if actor in _AI_AMBIGUOUS and pre not in _AI_DETERMINERS and not (
        _AI_MODIFIER_RE.match(pre)
    ):
      continue
    start = match.start('actor') if actor else match.start()
    if _AI_GUARD_RE.search(text[:start]):
      continue
    return True
  return False


def _check_conception(brief: _Brief) -> list[Finding]:
  """Checks the human inventor attribution and the conception record."""
  section = brief.sections.get('inventors')
  if section is None:
    return []
  items = _items(section)
  problems: list[str] = []
  if _attributes_to_ai(section.body):
    problems.append('attributes conception to an AI system')
  attributed = _field(items, r'Attributed\s+human\s+inventor')
  if attributed is None or not attributed[1].strip(' .'):
    problems.append(
        'names no human inventor and no {INVENTOR_CONFIRM: ...} marker'
    )
  if not _has_conception_record(section):
    problems.append('has no conception record entry')
  if not problems:
    return []
  return [_finding(
      'DISC-NO-HUMAN-CONCEPTION',
      'Human inventors and conception log ' + '; '.join(problems)
      + '. Only natural persons can be inventors (90 FR 54636): name the '
      'authors (Mode A) or record each decision the human made (Mode B).',
      section.line,
  )]


def _check_evidence(brief: _Brief) -> list[Finding]:
  """Checks that a Mode A brief points at pinned source locations."""
  section = brief.sections.get('evidence')
  if section is None or not brief.is_mode_a:
    return []
  body = section.body
  has_path = bool(_PATH_RE.search(body))
  located = has_path or bool(_SECTION_REF_RE.search(body))
  pinned = bool(
      _HASH_RE.search(body) or _CHANGE_REF_RE.search(body)
      or _DATE_RE.search(body) or _VERSION_RE.search(body)
      or (_RFC_RE.search(body) and not has_path)
  )
  if not located and not _HASH_RE.search(body) and not _CHANGE_REF_RE.search(
      body
  ):
    return [_finding(
        'DISC-NO-EVIDENCE',
        'Mode A brief has no evidence pointer (file path, commit hash, '
        'PR/MR/CL, or specification section).',
        section.line,
    )]
  if located and not pinned:
    return [_finding(
        'DISC-EVIDENCE-UNPINNED',
        'Evidence pointer names a file or section without a commit, PR/MR, '
        'version, or date; the source moves on, so pin what was read.',
        section.line,
    )]
  return []


def _unlabeled_premises(brief: _Brief) -> list[str]:
  """Names the load-bearing claims that carry no premise label."""
  unlabeled: list[str] = []
  for name, pattern in (_SUMMARY_FIELDS[3],) + _BAR_FIELDS:
    found = _field(brief.summary, pattern)
    if found and found[1].strip(' .') and not _LABEL_RE.search(found[1]):
      unlabeled.append(name)
  failure = _field(
      _items(brief.sections.get('problem')), r'Measurable\s+failure'
  )
  if failure and failure[1].strip(' .') and not _LABEL_RE.search(failure[1]):
    unlabeled.append('Measurable failure')
  for line, text in _items(brief.sections.get('baselines')):
    if not _LABEL_RE.search(text):
      unlabeled.append(f'baseline at line {line}')
  return unlabeled


def _check_premises(brief: _Brief) -> list[Finding]:
  """Checks the premise labels on the load-bearing claims."""
  findings: list[Finding] = []
  unlabeled = _unlabeled_premises(brief)
  if unlabeled:
    findings.append(_finding(
        'DISC-UNLABELED-PREMISE',
        'No [verified], [reported], [inferred], or [assumed] label on: '
        + ', '.join(unlabeled) + '.',
    ))
  labels = _LABEL_RE.findall(brief.clean)
  kinds = [kind.lower() for kind, _ in labels]
  if labels:
    counts = ', '.join(f'{kinds.count(name)} {name}' for name in _LABELS)
    findings.append(_finding('DISC-PREMISE-COUNT', f'Premises: {counts}.'))
  if brief.verdict == 'pursue idf' and 'verified' not in kinds:
    findings.append(_finding(
        'DISC-NO-VERIFIED',
        'Pursue IDF brief rests on no verified premise; read the source '
        'for at least the measurable failure or one baseline.',
    ))
  if brief.options.known_baselines_only:
    findings.extend(_check_proactive_search(brief.clean))
  return findings


def _check_proactive_search(clean_text: str) -> list[Finding]:
  """Reports a premise verified from a fetched or external source."""
  fetched = [
      detail.strip(' :') for kind, detail in _LABEL_RE.findall(clean_text)
      if kind.lower() == 'verified' and _is_fetched_detail(detail)
  ]
  if not fetched:
    return []
  return [_finding(
      'DISC-PROACTIVE-SEARCH',
      f"Premise verified from a fetched source ('{fetched[0]}') under "
      '--known-baselines-only, which allows no proactive external search. '
      'Cite a local path or commit, or relabel it [reported: who].',
  )]


def _score_findings(
    who: str,
    scores: Mapping[str, int],
    line: int | None,
) -> list[Finding]:
  """Checks that all four scores exist and clear the routing gate."""
  missing = [name for name in _SCORE_NAMES if name not in scores]
  if missing:
    return [_finding(
        'DISC-SCORE-MISSING',
        f'{who} lacks a 1-5 score written as Name `N` for: '
        + ', '.join(missing) + '.',
        line,
    )]
  low = [
      f'{name} {scores[name]}' for name in ('Novelty', 'Detectability')
      if scores[name] < _MIN_ROUTING_SCORE
  ]
  if low:
    return [_finding(
        'DISC-GATE-SCORE',
        f'{who} is Pursue IDF with ' + ' and '.join(low) + '; a score below '
        f'{_MIN_ROUTING_SCORE} on Novelty or Detectability routes to Trade '
        'Secret, Defensive Publication, or Drop.',
        line,
    )]
  return []


def _check_scorecard(brief: _Brief) -> list[Finding]:
  """Checks the kill criteria, the red-team result, and the scores."""
  section = brief.sections.get('scorecard')
  if section is None:
    return []
  findings: list[Finding] = []
  body = section.body
  if not re.search(r'(?i)kill\s+criteria', body) or not re.search(
      r'(?i)red[- ]team', body
  ):
    findings.append(_finding(
        'DISC-NO-KILL-CRITERIA',
        "Scorecard lacks 'Kill criteria' or 'Red-team result'; write what "
        'would kill the candidate before the red-team runs, then record '
        'who ran it and the result.',
        section.line,
    ))
  if brief.verdict == 'pursue idf':
    findings.extend(
        _score_findings('Scorecard', _scores(body), section.line)
    )
  return findings


def _check_length(clean_text: str) -> list[Finding]:
  """Flags a brief that is longer than one page."""
  count = len(_WORD_RE.findall(clean_text))
  if count <= _BRIEF_MAX_WORDS:
    return []
  return [_finding(
      'DISC-BRIEF-LENGTH',
      f'Brief has {count} words (limit {_BRIEF_MAX_WORDS}); a brief is one '
      'page, and detail belongs in the disclosure that follows it.',
  )]


def _lint_brief(
    clean_text: str,
    options: _Options,
) -> list[Finding]:
  """Validates a 1-page Invention Brief."""
  findings = _check_common(clean_text)
  if not options.independent:
    findings.extend(_check_firewall(clean_text))
  sections, missing = _collect_sections(
      _parse_sections(clean_text), _BRIEF_SECTIONS, 'brief'
  )
  findings.extend(missing)
  findings.extend(_check_verdict_values(clean_text))
  summary = _items(sections.get('summary'))
  verdict = _field(summary, r'Verdict')
  if verdict is None:
    findings.append(_finding(
        'DISC-INVALID-VERDICT',
        'No Verdict line in Summary and routing; assign Pursue IDF, Trade '
        'Secret, Defensive Publication, or Drop.',
    ))
  origin = _field(summary, r'Origin\s+mode')
  brief = _Brief(
      clean=clean_text,
      sections=sections,
      summary=summary,
      verdict=_normalize_verdict(verdict[1]) if verdict else '',
      is_mode_a=bool(
          origin and re.search(r'(?i)\bmode\s*a\b|\bhybrid\b', origin[1])
      ),
      options=options,
  )
  for check in (
      _check_summary, _check_problem, _check_conception, _check_evidence,
      _check_premises, _check_scorecard,
  ):
    findings.extend(check(brief))
  findings.extend(_check_length(clean_text))
  return findings


def _entries(section: _Section) -> list[tuple[int, str]]:
  """Splits the ranked section into (line, text) of each numbered entry."""
  body = section.body
  starts = [match.start() for match in _ENTRY_START_RE.finditer(body)]
  entries: list[tuple[int, str]] = []
  for idx, start in enumerate(starts):
    end = starts[idx + 1] if idx + 1 < len(starts) else len(body)
    entries.append((section.line + body.count('\n', 0, start), body[start:end]))
  return entries


_MD_REF_RE = re.compile(r'`([A-Za-z0-9_./-]+\.md)`')
_BRIEF_MD_REF_RE = re.compile(r'`([A-Za-z0-9_./-]*brief\.md)`', re.IGNORECASE)
_BRIEF_LINE_RE = re.compile(
    r'(?im)^\s*(?:[*-]|\d+\.)\s+\*{0,2}\s*brief\b[^:]*:\*{0,2}.*?'
    r'`([A-Za-z0-9_./-]+\.md)`'
)


def _find_brief_ref(text: str) -> str | None:
  """Extracts the brief filename from a ranked candidate entry."""
  first_line = text.split('\n', 1)[0]
  for pattern, target in (
      (_MD_REF_RE, first_line),
      (_BRIEF_LINE_RE, text),
      (_BRIEF_MD_REF_RE, text),
      (_MD_REF_RE, text),
  ):
    match = pattern.search(target)
    if match:
      return match.group(1)
  return None


def _brief_findings(
    number: int,
    text: str,
    line: int,
    briefs_dir: pathlib.Path,
) -> list[Finding]:
  """Checks that a Pursue IDF entry has a brief with the same verdict."""
  rel_ref = _find_brief_ref(text)
  if rel_ref is None:
    return [_finding(
        'DISC-BRIEF-MISSING',
        f'Ranked candidate {number} is Pursue IDF but names no brief file.',
        line,
    )]
  base = briefs_dir.resolve()
  path = (base / rel_ref).resolve()
  if not path.is_relative_to(base) or not path.is_file():
    return [_finding(
        'DISC-BRIEF-MISSING',
        f'Ranked candidate {number} names {rel_ref}, which is not in '
        f'{briefs_dir}.',
        line,
    )]
  try:
    brief_text = _clean(path.read_text(encoding='utf-8'))
  except UnicodeDecodeError:
    return [_finding(
        'DISC-BRIEF-MISSING',
        f'Ranked candidate {number} names {rel_ref}, which is not readable '
        'as UTF-8 text.',
        line,
    )]
  verdict = _VERDICT_RE.search(brief_text)
  found = _normalize_verdict(verdict.group(1)) if verdict else 'none'
  if found != 'pursue idf':
    return [_finding(
        'DISC-VERDICT-MISMATCH',
        f"Ranked candidate {number} is Pursue IDF but {rel_ref} says "
        f"'{found}'.",
        line,
    )]
  scorecard = next(
      (s for s in _parse_sections(brief_text)
       if re.search(r'(?i)^hostile\s+triage\s+scorecard\b', s.title)),
      None,
  )
  theirs = _scores(scorecard.body) if scorecard else {}
  differs = [
      f'{name} {mine} here, {theirs[name]} in the brief'
      for name, mine in _scores(text).items()
      if name in theirs and theirs[name] != mine
  ]
  if differs:
    return [_finding(
        'DISC-SCORE-MISMATCH',
        f'Ranked candidate {number} and {rel_ref} disagree: '
        + '; '.join(differs) + '.',
        line,
    )]
  return []


def _check_ranked(
    section: _Section,
    briefs_dir: pathlib.Path,
) -> list[Finding]:
  """Checks each ranked entry: verdict, scores, brief, and rank order."""
  entries = _entries(section)
  if len(_VERDICT_RE.findall(section.body)) > len(entries):
    return [_finding(
        'DISC-RANKED-FORMAT',
        'Ranked candidates has more Verdict lines than numbered entries, so '
        'a candidate was not checked. Write each candidate as a numbered item '
        '(`1. **Title** (`slug_invention_brief.md`)`) or a `### 1. Title` '
        'heading.',
        section.line,
    )]
  if not entries:
    return [_finding(
        'DISC-NO-CANDIDATES',
        'No candidate is ranked. This is a valid outcome; Coverage and '
        'calibration must show what was read for it to mean anything.',
        section.line,
    )]
  findings: list[Finding] = []
  keys: list[tuple[int, int, tuple[int, int, int]]] = []
  for number, (line, text) in enumerate(entries, start=1):
    verdict = _VERDICT_RE.search(text)
    if verdict is None:
      findings.append(_finding(
          'DISC-INVALID-VERDICT',
          f'Ranked candidate {number} has no Verdict line.',
          line,
      ))
      continue
    if _normalize_verdict(verdict.group(1)) != 'pursue idf':
      continue
    scores = _scores(text)
    who = f'Ranked candidate {number}'
    findings.extend(_score_findings(who, scores, line))
    findings.extend(_brief_findings(number, text, line, briefs_dir))
    if len(scores) == len(_SCORE_NAMES):
      key = (min(scores.values()), scores['Novelty'], scores['Readiness'])
      keys.append((number, line, key))
  for (_, _, before), (number, line, after) in zip(keys, keys[1:]):
    if after > before:
      findings.append(_finding(
          'DISC-RANK-ORDER',
          f'Ranked candidate {number} outranks the one above it; order '
          'Pursue IDF candidates by lowest score, then Novelty, then '
          'Readiness.',
          line,
      ))
  return findings


def _lint_portfolio(
    clean_text: str,
    options: _Options,
) -> list[Finding]:
  """Validates a ranked invention portfolio."""
  findings = _check_common(clean_text)
  if not options.independent:
    findings.extend(_check_firewall(clean_text))
  sections, missing = _collect_sections(
      _parse_sections(clean_text), _PORTFOLIO_SECTIONS, 'portfolio'
  )
  findings.extend(missing)
  killed = sections.get('killed')
  kill_log = None
  if killed is not None:
    kill_log = range(
        killed.line, killed.line + killed.body.count('\n') + 1
    )
  ranked_sec = sections.get('ranked')
  if ranked_sec is not None:
    # Candidates written as '### 1. Title' headings split the section;
    # take everything up to the next '#' or '##' heading.
    tail = '\n'.join(clean_text.split('\n')[ranked_sec.line:])
    stop = re.search(r'(?m)^#{1,2}\s', tail)
    ranked_sec = _Section(
        ranked_sec.title,
        '\n' + (tail[:stop.start()] if stop else tail),
        ranked_sec.line,
    )
    sections['ranked'] = ranked_sec
  ranked_range = None
  if ranked_sec is not None:
    ranked_range = range(
        ranked_sec.line, ranked_sec.line + ranked_sec.body.count('\n') + 1
    )
  findings.extend(_check_verdict_values(clean_text, kill_log, ranked_range))
  coverage = sections.get('coverage')
  if coverage is not None:
    controls = [
        _field(_items(coverage), pattern)
        for pattern in (r'Positive\s+control', r'Negative\s+control')
    ]
    if any(c is None or _SKIPPED_VALUE_RE.match(c[1]) for c in controls):
      findings.append(_finding(
          'DISC-NO-CALIBRATION',
          'Coverage and calibration lacks a filled Positive control or '
          'Negative control line; without a known invention that the pass '
          'found, its recall is unmeasured. Write "none available" or "not '
          'run" if there is none.',
          coverage.line,
      ))
  for key, fields in (('scope', _SCOPE_FIELDS), ('coverage', _COVERAGE_FIELDS)):
    section = sections.get(key)
    if section is None:
      continue
    items = _items(section)
    missing_fields = [
        name for name, pattern in fields
        if (val := _field(items, pattern)) is None or not val[1].strip(' .')
    ]
    if missing_fields:
      findings.append(_finding(
          'DISC-MISSING-FIELD',
          f"'{section.title}' lacks: " + ', '.join(missing_fields) + '. A '
          'portfolio means something only when it shows what was read.',
          section.line,
      ))
  findings.extend(_check_scope_line(sections.get('scope'), options))
  if options.known_baselines_only:
    findings.extend(_check_proactive_search(clean_text))
  if 'ranked' in sections:
    findings.extend(_check_ranked(sections['ranked'], options.briefs_dir))
  listed = [
      text for _, text in _items(killed)
      if not re.match(r'(?i)none\b', text)
  ]
  if killed is not None and not listed:
    findings.append(_finding(
        'DISC-EMPTY-KILL-LOG',
        'No killed or deferred lead is listed; a funnel that rejected '
        'nothing has not been shown to reject anything. List the leads '
        'that were read and dropped.',
        killed.line,
    ))
  return findings


def _check_scope_line(
    section: _Section | None,
    options: _Options,
) -> list[Finding]:
  """Compares the declared Search scope with the lint flags."""
  declared = _field(_items(section), r'Search\s+scope') if section else None
  if declared is None:
    return []
  value = declared[1].lower()
  if 'known baselines only' in value:
    scope, flag = 'Corporate, known baselines only', '--known-baselines-only'
    matches = options.known_baselines_only
  elif 'independent' in value:
    scope, flag = 'Independent', '--independent'
    matches = options.independent
  else:
    scope, flag = 'Corporate', 'no scope flag'
    matches = not options.independent and not options.known_baselines_only
  if matches:
    return []
  return [_finding(
      'DISC-SCOPE-MISMATCH',
      f"Search scope line declares '{scope}'; lint the portfolio and its "
      f'briefs with {flag}.',
      declared[0],
  )]


def _detect_mode(clean_text: str) -> str:
  """Detects 'portfolio' or 'brief' from the headings."""
  if re.search(r'(?im)^#\s+invention\s+portfolio\b', clean_text):
    return 'portfolio'
  if re.search(r'(?im)^##\s+ranked\s+candidates\b', clean_text):
    return 'portfolio'
  return 'brief'


def lint_document(
    path: pathlib.Path,
    *,
    mode: str = 'auto',
    independent: bool = False,
    known_baselines_only: bool = False,
    today: datetime.date | None = None,
    briefs_dir: pathlib.Path | None = None,
) -> tuple[str, tuple[Finding, ...]]:
  """Reads and validates a portfolio or a 1-page brief.

  Args:
    path: Path to the Markdown document.
    mode: 'auto', 'portfolio', or 'brief'.
    independent: True to allow patent citations (independent scope).
    known_baselines_only: True to report premises verified from a fetched
      source (the opt-in scope without any proactive external search).
    today: Date for the statutory-bar check; the current date when None.
    briefs_dir: Directory of the briefs that a portfolio names; the
      directory of the portfolio when None.

  Returns:
    Tuple of (resolved mode, findings).
  """
  if independent and known_baselines_only:
    raise ValueError(
        '--independent and --known-baselines-only are mutually exclusive.'
    )
  raw_text = path.read_text(encoding='utf-8')
  clean_text = _clean(raw_text)
  resolved = _detect_mode(clean_text) if mode == 'auto' else mode
  options = _Options(
      independent=independent,
      known_baselines_only=known_baselines_only,
      today=today or datetime.date.today(),
      briefs_dir=briefs_dir or path.resolve().parent,
  )
  if resolved == 'portfolio':
    findings = _lint_portfolio(clean_text, options)
  else:
    findings = _lint_brief(clean_text, options)
  return resolved, tuple(findings)


def _format_output(
    path: pathlib.Path,
    mode: str,
    findings: Sequence[Finding],
    *,
    as_json: bool,
) -> str:
  """Formats the findings as text or JSON."""
  blocking = sum(1 for f in findings if f.severity == 'BLOCKING')
  checks = sum(1 for f in findings if f.severity == 'CHECK')
  if as_json:
    payload = {
        'file': str(path),
        'mode': mode,
        'blocking_count': blocking,
        'check_count': checks,
        'findings': [dataclasses.asdict(f) for f in findings],
    }
    return json.dumps(payload, indent=2)
  lines = [
      f'portfolio_lint ({mode}): {path.name} -> '
      f'{blocking} BLOCKING, {checks} CHECK'
  ]
  for item in findings:
    where = '' if item.line is None else f' L{item.line}'
    lines.append(f'  [{item.severity}] {item.code}{where}: {item.message}')
  return '\n'.join(lines)


def _format_rules(*, as_json: bool) -> str:
  """Formats the rule catalog as text or JSON."""
  if as_json:
    return json.dumps(
        [{'code': code, **dataclasses.asdict(r)} for code, r in _RULES.items()],
        indent=2,
    )
  width = max(len(code) for code in _RULES)
  return '\n'.join(
      f'{code:<{width}}  {rule.severity:<8}  {rule.topic:<12}  '
      f'{rule.description}'
      for code, rule in _RULES.items()
  )


def _build_parser() -> argparse.ArgumentParser:
  """Constructs the CLI argument parser."""
  parser = argparse.ArgumentParser(
      description='Lint invention portfolios and 1-page Invention Briefs.'
  )
  parser.add_argument(
      'file', nargs='?', type=pathlib.Path,
      help='Markdown file to lint (omitted with --list-rules).',
  )
  parser.add_argument(
      '--mode', choices=_MODES, default='auto',
      help='Validation profile: auto, portfolio, or brief (default: auto).',
  )
  scope_group = parser.add_mutually_exclusive_group()
  scope_group.add_argument(
      '--independent', action='store_true',
      help='Allow patent citations (independent or counsel-directed scope).',
  )
  scope_group.add_argument(
      '--known-baselines-only', action='store_true',
      help=(
          'Opt-in scope without any proactive external search: report '
          'premises verified from a fetched source.'
      ),
  )
  parser.add_argument(
      '--today', type=datetime.date.fromisoformat, default=None,
      help='Date for the statutory-bar check, YYYY-MM-DD (default: today).',
  )
  parser.add_argument(
      '--briefs-dir', type=pathlib.Path, default=None,
      help='Directory of the briefs a portfolio names (default: its own).',
  )
  parser.add_argument(
      '--strict', action='store_true',
      help='Exit 1 on CHECK findings in addition to BLOCKING findings.',
  )
  parser.add_argument(
      '--json', action='store_true', help='Emit machine-readable JSON.',
  )
  parser.add_argument(
      '--list-rules', action='store_true',
      help='Print every rule code and exit.',
  )
  return parser


def main(argv: Sequence[str] | None = None) -> int:
  """CLI entry point."""
  parser = _build_parser()
  args = parser.parse_args(argv)
  if args.list_rules:
    print(_format_rules(as_json=args.json))
    return 0
  if args.file is None:
    parser.error('the following arguments are required: file')
  try:
    resolved, findings = lint_document(
        args.file,
        mode=args.mode,
        independent=args.independent,
        known_baselines_only=args.known_baselines_only,
        today=args.today,
        briefs_dir=args.briefs_dir,
    )
  except (OSError, UnicodeDecodeError) as err:
    failed = getattr(err, 'filename', None) or args.file
    print(f'Error reading {failed}: {err}', file=sys.stderr)
    return 2
  print(_format_output(args.file, resolved, findings, as_json=args.json))
  has_blocking = any(f.severity == 'BLOCKING' for f in findings)
  has_check = any(f.severity == 'CHECK' for f in findings)
  if has_blocking or (args.strict and has_check):
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
