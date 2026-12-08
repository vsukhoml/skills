#!/usr/bin/env -S python3 -P -B
"""Linter for Invention Disclosures and USPTO Patent Applications.

Validates Stage 1 Invention Disclosures ('Method and Apparatus for Patent
Disclosures') and Stage 2 USPTO Utility Patent Applications against 37 CFR
1.52, 1.71-1.77, 1.83-1.84, MPEP 608 / 2106 / 2173, antecedent basis rules,
patent-profanity traps, prophetic-example tense hygiene, technical-writing
prose/stagecraft rules, and corporate prior-art search guardrails.

Structural checks (section order, numbering, abstract length, claim syntax)
are exact. Claim-content checks (antecedent basis, specification support,
claim class, actors) are heuristics that a human must confirm.

Modes: 'disclosure' and 'working-note' (Stage 1), 'uspto' (non-provisional
application), 'provisional' (provisional application: only a title heading
and a DETAILED DESCRIPTION are required), and 'claims' (claims-only audit).
'auto' picks disclosure, working-note, or uspto; it never picks provisional
or claims. --list-rules prints the rule catalog.

Uses only the Python standard library so it runs on any workstation.
Exit codes:
  0  No BLOCKING findings (and no CHECK findings when --strict is set).
  1  At least one BLOCKING finding (or CHECK finding under --strict).
  2  Input file or CLI argument error.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import json
import pathlib
import re
import sys

_ABSTRACT_MAX_WORDS = 150
_ABSTRACT_MIN_WORDS = 50
_TITLE_MAX_CHARS = 500
_BASIC_MAX_INDEP_CLAIMS = 3
_BASIC_MAX_TOTAL_CLAIMS = 20
_SPEC_AVG_SENTENCE_MAX_WORDS = 35
_DETAILS_MIN_WORDS = 300
_SUPPORT_MAX_TERMS = 4

_MODES = (
    'auto', 'disclosure', 'working-note', 'uspto', 'provisional', 'claims',
)

_HEADING_RE = re.compile(r'^(#{1,4})\s+(.+?)\s*$', re.MULTILINE)
_FENCE_RE = re.compile(r'(`{3,}|~{3,}).*?\1', re.DOTALL)
_MERMAID_BLOCK_RE = re.compile(
    r'(?P<fence>`{3,}|~{3,})mermaid\b(?P<body>.*?)(?P=fence)',
    re.IGNORECASE | re.DOTALL,
)
_DOT_BLOCK_RE = re.compile(
    r'(?P<fence>`{3,}|~{3,})(?:dot|graphviz)\b(?P<body>.*?)(?P=fence)',
    re.IGNORECASE | re.DOTALL,
)
_DIAGRAM_BLOCK_RE = re.compile(
    r'(?P<fence>`{3,}|~{3,})(?:mermaid|dot|graphviz)\b(?P<body>.*?)(?P=fence)',
    re.IGNORECASE | re.DOTALL,
)
_DRAWING_NUMERAL_RE = re.compile(
    r'(?<![#=0-9A-Za-z])\b([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b'
)
_DIAGRAM_COMMENT_RE = re.compile(r'%%[^\n]*|//[^\n]*|/\*.*?\*/', re.DOTALL)
_DOT_NUM_ATTR_RE = re.compile(
    r'\b[A-Za-z_]+\s*=\s*"?\d+(?:\.\d+)?"?'
)
_CSS_NUM_ATTR_RE = re.compile(r':\s*\d+(?:\.\d+)?(?:px|pt|em|%)?\b')
_DIAGRAM_FIG_LABEL_RE = re.compile(r'(?i)\bFIG(?:URE)?S?\.?\s*\d+[A-Za-z]?\b')
_PRECEDING_WORD_RE = re.compile(r'([A-Za-z][A-Za-z0-9\-]*)[ \t]+$')
_FOLLOWING_WORD_RE = re.compile(r'^[ \t]+([A-Za-z]+)\b')
_MERMAID_COLOR_FILL_RE = re.compile(
    r'fill\s*:\s*#(?!(?:fff(?:fff)?|ffffff)\b)[0-9a-fA-F]{3,6}\b'
)
_DOT_COLOR_RE = re.compile(
    r'(?i)\b(?:fill|font)?color\s*=\s*"?(?!'
    r'(?:black|white|none|transparent|#(?:000(?:000)?|fff(?:fff)?))\b)'
    r'[#a-z0-9]+'
)
_MD_IMAGE_RE = re.compile(r'!\[[^\]]*\]\([^)]+\)')
_HTML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
_PARA_NUM_RE = re.compile(
    r'(?:\A|\n[ \t]*\n|\n#[^\n]*\n)[ \t]*\[(\d+)\](?!:)(?=[ \t]+\S)'
    r'|\n[ \t]*\[(\d{4})\](?!:)(?=[ \t]+\S)'
)
_ANY_BRACKET_NUM_RE = re.compile(
    r'(?:\A|\n[ \t]*\n|\n#[^\n]*\n)[ \t]*\[(\d{1,6})\](?!:)(?=[ \t]+\S)'
    r'|\n[ \t]*\[(\d{4})\](?!:)(?=[ \t]+\S)'
)
_PLACEHOLDER_FILL_RE = re.compile(
    r'\{(?:APPLICANT_FILL|INVENTOR_CONFIRM):[^}]+\}|\[Open:[^\]]+\]'
)
_UNRESOLVED_CONFIRM_RE = re.compile(
    r'\{INVENTOR_CONFIRM:[^}]+\}|\[Open:[^\]]+\]'
)
_APPLICANT_FILL_RE = re.compile(r'\{APPLICANT_FILL:[^}]+\}')
# A template slot left in prose: '{mechanism}' or a whole '{instruction ...}'.
# Not a slot: set notation ('{a, b}'), LaTeX arguments ('\frac{a}{b}'), and
# anything inside code spans, fenced blocks, or '$...$' math, which are
# removed before the search.
_TEMPLATE_SLOT_RE = re.compile(r'(?<![\w}^_\\$])\{([^{}\n]{1,400})\}')
_SLOT_SINGLE_TERM_RE = re.compile(
    r'^[A-Za-z][A-Za-z0-9_\-]*(?:\s+[A-Za-z0-9_\-]+){0,2}$'
)
_INLINE_CODE_RE = re.compile(r'`[^`\n]*`')
_INLINE_MATH_RE = re.compile(r'\$\$.*?\$\$|\$[^$\n]+\$', re.DOTALL)
_PAGE_BREAK_CMD_RE = re.compile(
    r'(?m)^[ \t]*\\(?:newpage|pagebreak|clearpage)[ \t]*$'
)
_LEGAL_NOTICE_RE = re.compile(
    r'(?i)\bnot\s+(?:a\s+|an\s+)?(?:legal\s+(?:opinion|advice)|'
    r'(?:patentability|freedom[- ]to[- ]operate)\s+opinion)\b'
)
_UNRESOLVED_TODO_RE = re.compile(r'\b(?:TBD|TODO|FIXME|XXX)\b')
# HTML revision tags that the exporter does not turn into amendment markings.
_FOREIGN_MARK_TAG_RE = re.compile(r'(?i)</?(?:ins|del|s|strike)\b[^>]*>')
_DUMMY_META_RE = re.compile(
    r'(?i)\b(?:john\s+doe|jane\s+doe|'
    r'12/345,?678|63/000,?000|9,?999,?999|docket\s*(?:no\.?|#)?\s*000)\b'
)
# Names that templates often use as samples but that real people and
# companies also carry: reported for a check, never as a blocking finding.
_SAMPLE_NAME_RE = re.compile(
    r'(?i)\b(?:jane\s+smith|john\s+smith|acme\s+corp)\b'
)
_SOLUTION_AS_PROBLEM_RE = re.compile(
    r'(?i)\b(?:lack\s+of\s+a|absence\s+of\s+a|have\s+no\s+dedicated|'
    r'does\s+not\s+have\s+our)\b'
)
_DETECTABILITY_RE = re.compile(
    r'(?i)\b(?:detect\w*|observ\w*|black[- ]box|traffic|protocol|'
    r'binary|teardown|probe|trace|trade\s+secret)\b'
)
_MARKETING_PRAISE_RE = re.compile(
    r'(?i)\b(?:seamless\w*|revolution\w*|cutting[- ]edge|game[- ]changing|'
    r'ultra[- ]fast|world[- ]class|best[- ]in[- ]class|magic\w*)\b'
)
_STAGECRAFT_RE = re.compile(
    r'(?i)\b(?:serves\s+as\s+a|boasts|underscoring|highlighting\s+our|'
    r'pivotal\s+role|delve\s+into|tapestry|not\s+merely\b[^.]{1,40}\bbut)\b'
)
_PAST_TENSE_TEST_RE = re.compile(
    r'(?i)\b(?:(?:experiments?|testing|tests?|trials?|benchmarks?|results?|'
    r'measurements?|simulations?)\s+'
    r'(?:showed|demonstrated|proved|confirmed|revealed|indicated)|'
    r'we\s+(?:measured|observed|found|tested)|'
    r'(?:was|were)\s+(?:measured|observed)\s+(?:to|at|as|in)\b)'
)
_CORP_PATENT_CITE_RE = re.compile(
    r'\b(?:U\.?S\.?\s*Pat(?:ent)?\.?\s*(?:No\.?\s*)?\d[\d,]{5,}|'
    r'U\.?S\.?\s*Pat(?:ent)?\.?\s*App(?:l(?:ication)?)?\.?\s*'
    r'(?:Pub(?:l(?:ication)?)?\.?\s*)?(?:No\.?\s*)?\d{4}/\d{6,7}|'
    r'United\s+States\s+Patent\s+(?:Application\s+)?'
    r'(?:Publication\s+)?(?:No\.?\s*)?\d[\d,/]{5,}\d|'
    r'[Pp]atent\s+(?:[Nn]o\.?|[Nn]umber)\s*\d[\d,]{5,}|'
    r'US\s*\d{4}/\d{6,7}|'
    r'US\s*\d{11}(?:\s*A\d)?|'
    r'US\s*(?:\d{7,8}|\d{1,2},\d{3},\d{3})(?:\s*[AB]\d?)?|'
    r'JP\s?\d{4}-\d{5,6}(?:\s?[AB]\d?)?|'
    r'KR\s?10-\d{4}-\d{7}|'
    r'(?:JP|CN|KR|DE|GB|FR)\s?\d[\d ]{5,14}\d\s?[ABUCT]\d?|'
    r'EP\s*\d(?:\s?\d){5,7}(?:\s*[AB]\d)?|WO\s*\d{4}/\d{5,7})\b'
    r"|(?<!\w)['\u2019]\d{3}\s+patent\b"
)
_PATENT_CHARACTERIZATION_RE = re.compile(
    r'(?i)\b(?:(?:patents?|claims?)\b[^.\n]{0,60}\b'
    r'(?:is|are|would\s+be|may\s+be|appears?\s+to\s+be)\s+'
    r'(?:invalid|unenforceable|infringed|not\s+infringed)|'
    r'(?:infring(?:es?|ed|ing)|invalidat\w+)\b'
    r'[^.\n]{0,60}\bpatents?|'
    r'invalid\s+patents?)\b'
)

_BRACKETED_CLAIM_RE = re.compile(r'^\s*\[(\d+)\]\s+[A-Z]', re.MULTILINE)
_CLAIM_START_RE = re.compile(r'^\s*(\d+)\.\s+(.+)$')
_CLAIMED_IS_RE = re.compile(r'(?i)^what\s+is\s+claimed\s+is\s*:?$')
# Amended claim listing of an office-action reply (37 CFR 1.121(c)): a status
# identifier after the claim number, and markings that show the changes.
_CLAIM_STATUS_RE = re.compile(
    r'(?i)^\(\s*(original|currently\s+amended|previously\s+presented|new|'
    r'cancell?ed|withdrawn(?:\s*[-–—]\s*currently\s+amended)?|not\s+entered)'
    r'\s*\)\s*'
)
_CLAIM_STATUS_RANGE_RE = re.compile(
    r'(?i)^(?:claims?\s+)?(\d+)\.?\s*(?:[-–—]|to|through)\s*(\d+)\.?\s*'
    r'(\(\s*(?:cancell?ed|not\s+entered)\s*\))\s*\.?$'
)
_CLAIM_ADDED_TAG_RE = re.compile(r'(?i)</?u>')
_CLAIM_DELETED_RE = re.compile(r'~~.*?~~|\[\[.*?\]\]')
_CLAIM_BRACKET_DELETION_RE = re.compile(r'\[\[(.*?)\]\]')
_BRACKET_DELETION_MAX_CHARS = 5
# Any other parenthesized label right after the claim number of an amended
# listing: not one of the seven identifiers of 37 CFR 1.121(c).
_CLAIM_BAD_STATUS_RE = re.compile(r'^\(\s*([^()]{1,40}?)\s*\)\s*')
_CLAIM_MARKING_RE = re.compile(r'(?i)</?u>|~~.*?~~|\[\[.*?\]\]')
_NO_TEXT_STATUSES = frozenset({'canceled', 'not entered'})
_AMENDED_STATUSES = frozenset({
    'currently amended', 'withdrawn - currently amended',
})
_DEP_CLAIM_RE = re.compile(
    r'(?i)\b(?:of|according\s+to|in\s+accordance\s+with|'
    r'as\s+(?:claimed\s+|recited\s+|defined\s+)?in)\s+'
    r'(?:(?:any|either)\s+(?:one\s+)?of\s+)?'
    r'claims?\s+(\d+)(?:\s*(?:or|and|,|-|to|through)\s*(?:claims?\s+)?(\d+))?'
)
_DEP_REF_CLAUSE_RE = re.compile(
    r'(?i)\b(?:of|according\s+to|in\s+accordance\s+with|'
    r'as\s+(?:claimed\s+|recited\s+|defined\s+)?in)\s+'
    r'(?:(?:any|either)\s+(?:one\s+)?of\s+)?'
    r'claims?\s+'
    r'(\d+(?:\s*(?:[-–]|to|through)\s*\d+)?'
    r'(?:\s*(?:,\s*(?:or\s+|and\s+)?|\s+(?:or|and)\s+)'
    r'(?:claims?\s+)?\d+(?:\s*(?:[-–]|to|through)\s*\d+)?)*)'
)
_PRECEDING_CLAIM_RE = re.compile(
    r'(?i)\b(?:of|according\s+to|in\s+accordance\s+with|'
    r'as\s+(?:claimed\s+|recited\s+|defined\s+)?in)\s+'
    r'(?:(any(?:\s+one)?\s+of\s+(?:the\s+)?|any\s+)preceding\s+claims?|'
    r'the\s+(?:immediately\s+)?preceding\s+claim)\b'
)
_BODY_TRANSITION_RE = re.compile(
    r'(?i)(?:[:;]|'
    r'\b(?:comprising|comprises|including|includes|consisting|consists|'
    r'having|has|storing|stores|configured\s+to|operable\s+to|adapted\s+to|'
    r'arranged\s+to|perform(?:ing|s)?|carry(?:ing)?\s+out|execut(?:ing|es))\b)'
)
# A claim that opens with one of these can refer to another claim from its
# body ('A medium storing instructions to perform the method of claim 1').
_INDEFINITE_START_RE = re.compile(
    r'(?i)^\s*(?:an?|one\s+or\s+more|at\s+least\s+one)\b'
)
_CLAIM_USE_RE = re.compile(r'(?i)^(?:the\s+|a\s+)?use\s+of\b')
_RANGE_OR_NUM_RE = re.compile(
    r'(\d+)\s*(?:[-–]|to|through)\s*(\d+)|(\d+)', re.IGNORECASE
)
_MULTI_DEP_WORDS_RE = re.compile(
    r'(?i)\b(?:(?:any|either)\s+(?:one\s+)?of\s+claims|'
    r'claims?\s+\d+\s*(?:or|and|-|to|through)\s*(?:claims?\s+)?\d+)\b'
)
_INTERNAL_PERIOD_ABBREV_RE = re.compile(
    r'(?i)\b(?:U\.S\.C\.|U\.S\.|C\.F\.R\.|FIG\.|FIGS\.|No\.|et\s+al\.|v\.|'
    r'e\.g\.|i\.e\.|etc\.)|\d+(?:\.\d+)+'
)
_SENT_ABBREV_RE = re.compile(
    r'(?i)\b(?:FIGS?|U\.S\.C|C\.F\.R|Nos?|e\.g|i\.e|et\s+al)\.'
)
_CRM_RE = re.compile(
    r'(?i)\b(?:computer|machine|processor)[- ]readable\s+'
    r'(?:storage\s+)?medium\b'
)
_NON_TRANSITORY_RE = re.compile(r'(?i)\bnon[- ]transitory\b')

_FORBIDDEN_CLAIM_PHRASES = (
    ('exemplary phrase in claim', re.compile(
        r'(?i)\b(?:(?:for\s+example|such\s+as|or\s+the\s+like|'
        r'including\s+but\s+not\s+limited\s+to)\b|'
        r'(?:e\.g\.|i\.e\.|etc\.)(?!\w))'
    )),
    ('optional qualifier in claim', re.compile(
        r'(?i)\b(?:optionally|preferably|ideally|typically)\b'
    )),
    ('ambiguous and/or in claim', re.compile(r'(?i)\band/or\b')),
)
_CLAIM_OPTIONAL_MODAL_RE = re.compile(r'(?i)\b(?:may|can|might|could)\b')
_CLAIM_OMNIBUS_RE = re.compile(
    r'(?i)\b(?:FIGS?\.\s*\d+[A-Z]?|figures?\s+\d+[A-Z]?|'
    r'as\s+(?:shown|illustrated|depicted|described)\s+in\s+'
    r'(?:the\s+)?(?:drawings?|figures?|specification|description)|'
    r'substantially\s+as\s+(?:shown|described))\b'
)
_CLAIM_JEPSON_RE = re.compile(
    r'(?i)\b(?:wherein\s+the\s+improvement\s+comprises|'
    r'characterized\s+(?:in\s+that|by))\b'
)
_TRADEMARK_RE = re.compile(r'[™®]|\((?:TM|SM|R)\)')
_ABSOLUTE_EFFECT_RE = re.compile(
    r'(?i)\b(?:completely\s+(?:eliminat\w+|prevent\w+)|'
    r'fully\s+(?:eliminat\w+|prevent\w+)|eliminates\s+all|'
    r'100%\s+(?:secure|accurate|reliable)|guarantees\s+zero|'
    r'impossible\s+to\s+(?:forge|bypass|compromise|attack))\b'
)
_BRIEF_GROUPED_FIGS_RE = re.compile(
    r'(?i)\b(?:'
    r'FIGS?\.\s*\d+[A-Z]?\s*(?:[-–]|to|through)\s*(?:FIGS?\.\s*)?\d+[A-Z]?|'
    r'FIGS\.\s*\d+[A-Z]?\s*(?:,\s*|\s+and\s+)\s*(?:FIGS?\.\s*)?\d+[A-Z]?'
    r')\b'
)
_ANY_OR_EITHER_RE = re.compile(r'(?i)\b(?:any|either)\b')
_CUMULATIVE_AND_RE = re.compile(r'(?i)\band\b')
_ALTERNATIVE_OR_RE = re.compile(r'(?i)\bor\b')
# 'about' is a term of degree only before a quantity ('about 5 volts',
# 'about half'); 'information about the controller' is a plain preposition.
# The other words are relative terms in every reading.
_QUANTITY_START = (
    r'(?:\d|\.\d|(?:an?\s+)?(?:one|two|three|four|five|six|seven|eight|nine|'
    r'ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|'
    r'ninety|hundred|thousand|million|dozen|half)\b)'
)
_DEGREE_CLAIM_RE = re.compile(
    r'(?i)\b(?:substantially|approximately|about(?=\s+' + _QUANTITY_START
    + r')|fast|rapidly|optimal|lightweight|minimal|large|small)\b'
)
_MEANS_STEP_112F_RE = re.compile(
    r'(?i)\b(?:(?:means|step)\s+for\s+\w+ing|[a-z]{4,}ing\s+means)\b'
)
_NONCE_UNIT = (
    r'(?<!\bmanagement\s)(?<!\bprocessing\s)(?<!\blogic\s)'
    r'(?<!\bexecution\s)(?<!\bcontrol\s)(?<!\bpoint\s)unit'
)
_BODY_NONCE_112F_RE = re.compile(
    r'(?i)\b(?:'
    r'(?:module|mechanism|' + _NONCE_UNIT + r'|element|device|component|'
    r'member|logic)\s+for\s+\w+ing|'
    r'(?:means|module|mechanism|' + _NONCE_UNIT + r'|element|component|'
    r'member|logic)\s+(?:configured|operable|adapted|arranged)\s+to\s+[a-z]\w*'
    r')\b'
)
_SAID_RE = re.compile(r'(?i)\bsaid\s+([a-z][a-z0-9\-]*)')
_CLAIM_REFNUM_RE = re.compile(r'(?i)\s\(\d{3,4}[a-z]?\)')

_ABSTRACT_FORBIDDEN_RE = re.compile(
    r'(?i)\b(?:means|said|comprising|wherein|present\s+invention|'
    r'this\s+invention)\b'
)
_LIMITING_PHRASE_RE = re.compile(
    r'(?i)\b(?:the\s+present\s+invention|this\s+invention)\b'
)
_OBJECT_STMT_RE = re.compile(
    r'(?i)\bobjects?\s+of\s+the\s+(?:present\s+)?invention\b'
)
# 'routine' is an admission as an adjective ('a routine step', 'routine in
# the art') or after a linking verb ('is routine'). As a noun ('an update
# routine 112', 'the boot routine reads ...') it names a program part.
_ROUTINE_NOUN_FOLLOWERS = (
    r'is|are|was|were|that|which|to|of|on|at|for|from|by|with|then|when|'
    r'while|as|may|can|has|reads?|writes?|runs?|returns?|loads?|selects?|'
    r'stores?|erases?|programs?|checks?|compares?|determines?|computes?|'
    r'calls?|executes?|starts?|ends?|completes?|sets?|clears?'
)
_ROUTINE_ADMISSION = (
    r'routine(?:'
    r'(?=\s+in\s+the\s+art\b)|(?=\s*,?\s+(?:and\s+|or\s+)?conventional\b)|'
    r'(?=\s+(?!(?:' + _ROUTINE_NOUN_FOLLOWERS + r'|in|and|or)\b)[a-z])|'
    r'(?<=\bis routine)|(?<=\bare routine)|(?<=\bwas routine)|'
    r'(?<=\bbe routine)|(?<=\bwere routine)|(?<=\bas routine)|'
    r'(?<=merely routine)|(?<=purely routine)|(?<=entirely routine)|'
    r'(?<=considered routine)|(?<=\bdeemed routine))'
)
_BERKHEIMER_RE = re.compile(
    r'(?i)\b(?:conventional|generic|' + _ROUTINE_ADMISSION
    + r'|well[- ]known|well[- ]understood|commercially\s+available'
    r'|off[- ]the[- ]shelf)\b'
)
_AAPA_RE = re.compile(r'(?i)\bprior\s+art\b')
_NON_ADMISSION_RE = re.compile(
    r'(?i)[^.\n]*\b(?:not|no|nothing|neither|nor)\b[^.\n]*\badmi\w*\b'
    r'[^.\n]*\bprior\s+art\b[^.\n]*'
)
_PROFANITY_CHECK_RE = re.compile(
    r'(?i)\b(?:essential|indispensable|critical|necessary|required|must|'
    r'always(?!-on\b)|never|preferred|preferably)\b'
)
_TITLE_BAD_PREFIX_RE = re.compile(
    r'(?i)^(?:(?:a\s+)?new|(?:an\s+)?improved|novel)\b'
)
_TITLE_SECTION_RE = re.compile(
    r'(?i)^TITLE(?:\s+OF\s+(?:THE\s+)?INVENTION)?\s*:?$'
)
_TITLE_GENERIC_PREFIX_RE = re.compile(
    r'(?i)^(?:an?\s+)?(?:'
    r'systems?\s+and\s+methods?|'
    r'methods?\s+and\s+systems?|'
    r'methods?\s+and\s+apparatus(?:es)?|'
    r'apparatus(?:es)?\s+and\s+methods?'
    r')\s+for\b'
)
_FIG_REF_RE = re.compile(r'(?i)\bFIGS?\.\s*(\d+[A-Z]?)\b')
_FIG_REF_SPAN_RE = re.compile(
    r'(?i)\bFIG(?:URE)?(S?)\.?\s*(\d+[A-Za-z]?\b'
    r'(?:\s*(?:,|and|&|-|\u2013|to|through)\s*(?:and\s+)?\d+[A-Za-z]?\b)*)'
)
_FIG_REF_TOKEN_RE = re.compile(r'(?i)\d+[A-Za-z]?|-|\u2013|\bto\b|\bthrough\b')
_MAX_FIG_RANGE = 200
_REF_NUMERAL_PAIR_RE = re.compile(
    r'\b([A-Za-z][A-Za-z0-9\-]+)(?:\s*\([^)\n]{1,20}\))?\s+'
    r'([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b'
)
_REF_NUMERAL_CONT_RE = re.compile(
    r'^(?:\s*(?:,|and|&|-|\u2013|to|through)\s*(?:and\s+)?)'
    r'([1-9]\d{2}[A-Za-z]?)(?!-[A-Za-z])(?!\.\d)(?!%)\b',
    re.IGNORECASE,
)
_PAREN_REFNUM_RE = re.compile(r'(?<![0-9A-Za-z])\(([1-9]\d{2}[A-Za-z]?)\)')

_INTRO_DET_NP_RE = re.compile(
    r'(?i)(?=\b(?:a|an|one\s+or\s+more|at\s+least\s+one|each|every|another|'
    r'multiple|several|two|three|four|plurality\s+of)\s+'
    r'([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,6}))'
)
_INTRO_ORDINAL_NP_RE = re.compile(
    r'(?i)(?<!\bthe\s)(?<!\bsaid\s)'
    r'(?=\b((?:first|second|third|fourth)\s+[a-z][a-z0-9\-]*'
    r'(?:\s+[a-z][a-z0-9\-]*){0,5}))'
)
_COORD_SECOND_NP_RE = re.compile(
    r'(?i)^([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,2})\s+(?:or|and)\s+'
    r'([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})'
)
_BARE_PLURAL_TRIGGER_RE = re.compile(
    r'(?i)\b(?:[a-z][a-z\-]*ing|with|from|into|of|between|across|over|for|by)'
    r'\s+([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})'
)
_INTRO_ACRO_NP_RE = re.compile(
    r'(?i)\b(?:a|an|one\s+or\s+more|at\s+least\s+one)\s+'
    r'[a-z][a-z0-9\-/]*(?:\s+[a-z][a-z0-9\-/]*){0,4}\s+'
    r'\(([a-z][a-z0-9\-]{1,10})\)\s+'
    r'([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,4})'
)
_BARE_MASS_NP_RE = re.compile(
    r'(?i)(?:^|[:;,])\s*([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})\b'
)
_MASS_NOUN_HEADS = frozenset({
    'circuitry', 'logic', 'firmware', 'software', 'hardware', 'memory',
    'storage', 'code',
})
_THE_NP_RE = re.compile(
    r'(?i)(?=\b(?:the|said)\s+'
    r'([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,6}))'
)
_NEXT_WORD_RE = re.compile(r'\s+([A-Za-z0-9]+)')
_INHERENT_OF_RE = re.compile(
    r'(?i)^([a-z][a-z0-9\-]*)\s+of\s+'
    r'(?:the|said|an?|each|first|second|third|fourth)\s+'
    r'([a-z][a-z0-9\-]*(?:\s+[a-z][a-z0-9\-]*){0,3})'
)
_INHERENT_PROP_NOUNS = frozenset({
    'surface', 'surfaces', 'length', 'width', 'height', 'depth', 'thickness',
    'diameter', 'radius', 'size', 'shape', 'direction', 'orientation',
    'curvature', 'interior', 'exterior', 'perimeter', 'center', 'middle',
    'top', 'bottom', 'front', 'rear', 'back', 'side', 'sides', 'edge', 'edges',
    'content', 'contents', 'output', 'input', 'remainder', 'rest',
    'beginning', 'duration', 'magnitude', 'frequency', 'address', 'header',
})
_IRREGULAR_PLURALS = {
    'analyses': 'analysis',
    'antennae': 'antenna',
    'apices': 'apex',
    'appendices': 'appendix',
    'avalanches': 'avalanche',
    'axes': 'axis',
    'bases': 'basis',
    'biases': 'bias',
    'buses': 'bus',
    'caches': 'cache',
    'canvases': 'canvas',
    'cortices': 'cortex',
    'crises': 'crisis',
    'criteria': 'criterion',
    'formulae': 'formula',
    'gases': 'gas',
    'halves': 'half',
    'helices': 'helix',
    'hypotheses': 'hypothesis',
    'indices': 'index',
    'knives': 'knife',
    'leaves': 'leaf',
    'lenses': 'lens',
    'matrices': 'matrix',
    'media': 'medium',
    'niches': 'niche',
    'parentheses': 'parenthesis',
    'phenomena': 'phenomenon',
    'quizzes': 'quiz',
    'shelves': 'shelf',
    'spectra': 'spectrum',
    'strata': 'stratum',
    'syntheses': 'synthesis',
    'theses': 'thesis',
    'vertices': 'vertex',
    'vortices': 'vortex',
    'aliases': 'alias',
}
_INVARIANT_SINGULARS = frozenset({
    'aes', 'alias', 'analysis', 'apparatus', 'axis', 'basis', 'bias', 'bios',
    'bus', 'calculus', 'canvas', 'chassis', 'cmos', 'consensus', 'corpus',
    'crisis', 'des', 'diagnosis', 'dns', 'dos', 'ellipsis', 'focus', 'gas',
    'https', 'hypothesis', 'lens', 'locus', 'means', 'modulus', 'nexus',
    'qos', 'radius', 'rtos', 'series', 'species', 'status', 'stimulus',
    'synopsis', 'synthesis', 'terminus', 'thesis', 'tls',
})
_DETERMINERS = (
    r'(?:(?:the|said|an?|each|one\s+or\s+more|at\s+least\s+one)\s+)+'
)
_LEADING_DET_RE = re.compile(r'(?i)^' + _DETERMINERS)
_ACTOR_STEP_RE = re.compile(
    r'(?i)(?:(?:\b[a-z][a-z\-]*ing\s*,?\s+by\s+)|'
    r'(?:(?:^|[:;])\s*(?:and\s+)?[a-z][a-z\-]*ing\s*,?\s+at\s+))'
    + _DETERMINERS
    + r'([^,;:.]+)'
)
_CLASS_ALIASES = {
    'media': 'medium',
    'mediums': 'medium',
    'apparatus': 'apparatus',
    'apparatuses': 'apparatus',
}
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*")
_SPEC_TOKEN_RE = re.compile(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*')

_STOP_NOUN_HEADS = frozenset({
    'method', 'system', 'apparatus', 'device', 'medium', 'claim', 'claims',
    'operations', 'actions', 'steps', 'one', 'least', 'more', 'first',
    'second', 'third', 'fourth', 'following', 'other', 'same', 'each',
    'plurality', 'set', 'subset', 'combination', 'response', 'time', 'order',
    'manner', 'result', 'form', 'data', 'information', 'end', 'start',
    'payload', 'payloads', 'portion', 'value', 'values', 'state',
    'improvement',
})
_CLAUSE_BOUNDARY_WORDS = frozenset({
    'a', 'an', 'the', 'said', 'wherein', 'whereby', 'comprising', 'comprises',
    'including', 'includes', 'storing', 'stores', 'configured', 'coupled',
    'based', 'that', 'which', 'when', 'while', 'during', 'prior', 'after',
    'before', 'without', 'using', 'via', 'from', 'into', 'to', 'in', 'on',
    'at', 'by', 'for', 'of', 'with', 'and', 'or', 'causing', 'cause', 'causes',
    'performed', 'performing', 'associated', 'corresponding', 'relative',
    'having', 'has', 'producing', 'produces', 'selected', 'determined',
    'generating', 'generated', 'derived', 'powered', 'monitored', 'stored',
    'adapted', 'arranged', 'operative', 'operable', 'responsive', 'indicative',
    'indicates', 'indicate', 'indicating', 'verifies', 'verify', 'verifying',
    'reads', 'restores', 'may', 'can', 'must', 'shall', 'will', 'should',
    'would', 'could', 'cannot', 'does', 'do', 'did', 'not', 'maintaining',
    'maintains', 'encoding', 'encodes', 'hashing', 'hashes', 'instantiating',
    'instantiates', 'computing', 'computes', 'receiving', 'receives',
    'transmitting', 'transmits', 'executing', 'executes', 'is', 'are', 'was',
    'were', 'as', 'according', 'determines', 'detects', 'over', 'under',
    'through', 'between', 'across', 'either', 'neither', 'further', 'comprise',
    'remains', 'remain', 'becomes', 'become', 'stays', 'exceeds', 'exceed',
    'equals', 'contains', 'contain', 'holds', 'exists', 'differs', 'persists',
    'occurs', 'lacks', 'follows', 'precedes',
    'assigned', 'matched', 'mapped', 'backed', 'claimed', 'marked', 'seeded',
    'allocated', 'populated', 'corresponds', 'correspond', 'allocate',
    'allocates', 'populate', 'populates', 'spans', 'span', 'maps', 'map',
    'targets', 'target', 'against', 'rather', 'than', 'upon', 'onto', 'toward',
    'towards', 'within', 'beyond', 'above', 'below', 'until', 'unless',
    'where', 'whether', 'conform', 'conforms', 'fail', 'fails', 'match',
    'matches', 'specified', 'located', 'disposed', 'positioned', 'connected',
    'written', 'triggered', 'validated', 'executed', 'dispatched',
    'identifies', 'identify', 'specifies', 'specify',
})
_PARTICIPLE_PREPOSITIONS = frozenset({
    'in', 'on', 'to', 'at', 'by', 'with', 'from', 'into', 'within', 'onto',
    'between', 'over', 'under', 'through', 'across', 'against', 'around',
    'inside', 'along', 'beneath', 'above', 'below',
})
# Words that start the object of a verb. A word ending in 's' directly before
# one of them is read as a third-person verb ('the value satisfies a
# threshold'), not as the head noun of the phrase.
_VERB_OBJECT_STARTS = frozenset({
    'a', 'an', 'the', 'said', 'one', 'each', 'every', 'any', 'all', 'another',
    'no', 'its', 'their', 'two', 'three', 'four', 'multiple', 'several',
})
# Generic structural/flowchart labels: valid reference-numeral prefixes under
# 37 CFR 1.84(p)(5), but skipped for head-noun collision checks so calling 202
# both 'block 202' and 'step 202' does not trigger USPTO-REFNUM-COLLISION.
_GENERIC_ELEMENT_WORDS = frozenset({
    'step', 'steps', 'block', 'blocks', 'operation', 'operations', 'stage',
    'stages', 'phase', 'phases', 'item', 'items', 'element', 'elements',
    'node', 'nodes', 'box', 'boxes', 'module', 'modules', 'component',
    'components', 'unit', 'units', 'part', 'parts', 'action', 'actions',
})
# Words that precede quantities, citations, or standard identifiers rather
# than drawing reference numerals.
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
_NEUTRAL_MODIFIERS = frozenset({
    'same', 'entire', 'whole', 'respective', 'particular', 'given', 'current',
})

_DISCLOSURE_REQUIRED_SECTIONS = (
    ('problem', re.compile(r'(?i)^problem\b')),
    ('related technology', re.compile(r'(?i)^related\s+technology\b')),
    ('details of invention', re.compile(r'(?i)^details\s+of\s+invention\b')),
    ('use of invention by org', re.compile(
        r'(?i)^use\s+of\s+invention\s+by\s+(?!others\b)\S'
    )),
    ('use of invention by others', re.compile(
        r'(?i)^use\s+of\s+invention\s+by\s+others\b'
    )),
    ('technology area', re.compile(r'(?i)^technology\s+area\b')),
    ('related industry standards', re.compile(
        r'(?i)^related\s+industry\s+standards\b'
    )),
)

_WORKING_NOTE_HEADING_RE = re.compile(r'(?im)^#{1,2}\s+working\s+note\b')
_WORKING_NOTE_REQUIRED_SECTIONS = (
    ('inventors and ownership', re.compile(
        r'(?i)^inventors\s+and\s+ownership\b'
    )),
    ('dates and disclosure status', re.compile(
        r'(?i)^dates\s+and\s+disclosure\s+status\b'
    )),
    ('related disclosures', re.compile(r'(?i)^related\s+disclosures\b')),
    ('claim strategy blueprint', re.compile(
        r'(?i)^claim\s+strategy\s+blueprint\b'
    )),
    ('open questions', re.compile(r'(?i)^open\s+questions\b')),
)

_CLAIMS_TITLE = (
    r'(?:CLAIMS|CLAIM\s+OR\s+CLAIMS|CLAIM\s+LISTING|'
    r'AMENDMENTS?\s+TO\s+THE\s+CLAIMS)\b'
)
_CLAIMS_HEADING_RE = re.compile(r'(?im)^#{1,3}\s+' + _CLAIMS_TITLE)
_CLAIMS_ONLY_HEADING_RE = re.compile(
    r'(?im)^#{1,2}\s+' + _CLAIMS_TITLE + r'\s*:?\s*$'
)
_CLAIMS_SECTION_TITLE_RE = re.compile(r'(?i)^' + _CLAIMS_TITLE)
_NON_TITLE_HEADING_RE = re.compile(
    r'(?i)^(?:CROSS-REFERENCE|BACKGROUND|FIELD|TECHNICAL\s+FIELD|'
    r'STATEMENT\s+REGARDING|THE\s+NAMES\s+OF|INCORPORATION-BY-REFERENCE)\b'
)

_BRIEF = 'BRIEF DESCRIPTION OF THE DRAWINGS'
_DETAIL = 'DETAILED DESCRIPTION'
# Each pattern matches the start of a heading, so the variants in the USPTO
# filing guide ('SUMMARY OF THE INVENTION', 'CLAIMS:') are accepted.
_USPTO_ORDERED_SECTIONS = (
    ('BACKGROUND', re.compile(r'(?i)^BACKGROUND\b')),
    ('BRIEF SUMMARY', re.compile(r'(?i)^(?:BRIEF\s+)?SUMMARY\b')),
    (_BRIEF, re.compile(
        r'(?i)^BRIEF\s+DESCRIPTION\s+OF\s+(?:THE\s+)?'
        r'(?:SEVERAL\s+VIEWS\s+OF\s+THE\s+)?DRAWINGS?\b'
    )),
    (_DETAIL, re.compile(r'(?i)^DETAILED\s+DESCRIPTION\b')),
    ('CLAIMS', _CLAIMS_SECTION_TITLE_RE),
    ('ABSTRACT', re.compile(r'(?i)^ABSTRACT(?:\s+OF\s+THE\s+DISCLOSURE)?\b')),
)
_SPEC_LABELS = ('BACKGROUND', 'BRIEF SUMMARY', _BRIEF, _DETAIL)
_DESCRIPTION_LABELS = ('BRIEF SUMMARY', _DETAIL)
_RULE_TOPICS = (
    'stage1', 'claims', 'specification', 'drawings', 'abstract', 'format',
    'style',
)


@dataclasses.dataclass(frozen=True)
class Finding:
  """A single deterministic validation result.

  Attributes:
    severity: 'BLOCKING', 'CHECK', or 'INFO'.
    code: Short stable rule code (e.g., 'USPTO-ABS-LEN').
    message: Actionable explanation and fix hint.
    line: 1-based line in the input file that the finding points to, or None
      when the finding has no single position.
  """

  severity: str
  code: str
  message: str
  line: int | None = None


@dataclasses.dataclass(frozen=True)
class Section:
  """A parsed Markdown heading section.

  Attributes:
    level: Heading '#' count (1-4).
    title: Raw heading title text.
    body: Text between this heading and the next heading.
    line: 1-based line of the heading in the input file (0 if unknown).
  """

  level: int
  title: str
  body: str
  line: int = 0


@dataclasses.dataclass(frozen=True)
class Claim:
  """A parsed patent claim.

  Attributes:
    number: Integer claim number.
    text: Full text of the claim after '<number>. '.
    parent: Parent claim number if dependent, or None if independent.
    is_multi_dependent: True if claim references multiple parent claims.
    line: 1-based line in the input file where the claim starts, or None.
    status: Lowercase status identifier of an amended claim listing, such as
      'currently amended' or 'canceled'; None when the claim has none.
    marked: True if the claim text carried amendment markings.
  """

  number: int
  text: str
  parent: int | None
  is_multi_dependent: bool
  line: int | None = None
  status: str | None = None
  marked: bool = False


@dataclasses.dataclass(frozen=True)
class _Rule:
  """Catalog entry for one rule code.

  Attributes:
    severity: Default severity: 'BLOCKING', 'CHECK', or 'INFO'.
    topic: One of _RULE_TOPICS; the part of the skill that covers the rule.
    description: One-line description of what the rule reports.
  """

  severity: str
  topic: str
  description: str


# Every rule code the linter can emit. _finding() and _hit_finding() take the
# severity from here, so a code has one severity everywhere.
_RULES: Mapping[str, _Rule] = {
    'GEN-TODO': _Rule(
        'BLOCKING', 'format', 'Unresolved TBD, TODO, FIXME, or XXX token.'
    ),
    'GEN-DUMMY-META': _Rule(
        'BLOCKING', 'format',
        'Invented name, docket ID, application number, or patent number.',
    ),
    'GEN-SAMPLE-NAME': _Rule(
        'CHECK', 'format',
        'Name that templates use as a sample (Jane Smith, Acme Corp).',
    ),
    'GEN-UNRESOLVED-MARKER': _Rule(
        'BLOCKING', 'format',
        'INVENTOR_CONFIRM or Open marker left in a filing draft.',
    ),
    'GEN-APPLICANT-FILL': _Rule(
        'CHECK', 'format', 'APPLICANT_FILL slot left in a filing draft.'
    ),
    'GEN-TEMPLATE-SLOT': _Rule(
        'BLOCKING', 'format',
        'Unfilled {template slot} left in the prose of a filing draft.',
    ),
    'GEN-LEGAL-NOTICE': _Rule(
        'BLOCKING', 'format',
        "'Not a legal opinion' notice inside a document that is filed.",
    ),
    'GEN-TRADEMARK': _Rule(
        'CHECK', 'specification', 'Trademark symbol or marker in the text.'
    ),
    'GEN-FILL-SLOTS': _Rule(
        'INFO', 'format',
        'Count of explicit fill and open slots left for the applicant.',
    ),
    'STYLE-R16-PRAISE': _Rule('CHECK', 'style', 'Subjective marketing word.'),
    'STYLE-R30-STAGECRAFT': _Rule(
        'CHECK', 'style', 'Stagecraft phrase in place of a plain statement.'
    ),
    'STYLE-R13-SENTLEN': _Rule(
        'CHECK', 'style', 'Average sentence length above 35 words.'
    ),
    'STYLE-ABSOLUTE-EFFECT': _Rule(
        'CHECK', 'style', 'Advantage stated as an absolute guarantee.'
    ),
    'LAW-PROPHETIC-TENSE': _Rule(
        'CHECK', 'specification',
        'Past-tense test result that may describe a prophetic example.',
    ),
    'IDF-MISSING-SEC': _Rule(
        'BLOCKING', 'stage1',
        'Disclosure lacks one of the seven template sections.',
    ),
    'IDF-CORP-FIREWALL': _Rule(
        'BLOCKING', 'stage1',
        'Patent citation in a Stage 1 document without --independent.',
    ),
    'IDF-PATENT-CHARACTERIZATION': _Rule(
        'CHECK', 'stage1',
        'Infringement or validity characterization in a Stage 1 document.',
    ),
    'IDF-EXTRA-SEC': _Rule(
        'CHECK', 'stage1',
        'Disclosure has a section beyond the seven template sections.',
    ),
    'IDF-LEGAL-NOTICE': _Rule(
        'CHECK', 'stage1',
        "'Not a legal opinion' notice inside the disclosure body.",
    ),
    'IDF-SOL-AS-PROB': _Rule(
        'CHECK', 'stage1',
        'Problem framed as the absence of the proposed solution.',
    ),
    'IDF-DETECTABILITY': _Rule(
        'CHECK', 'stage1',
        "'Use of Invention by Others' names no way to detect use.",
    ),
    'IDF-DIAGRAMS': _Rule(
        'CHECK', 'stage1', 'Fewer than two Mermaid diagrams in the disclosure.'
    ),
    'IDF-THIN-DETAILS': _Rule(
        'CHECK', 'stage1',
        "'Details of Invention' has fewer than 300 words of prose.",
    ),
    'IDF-BLUEPRINT': _Rule(
        'CHECK', 'stage1', 'Claim strategy blueprint inside the disclosure.'
    ),
    'IDF-LIMITING-MODALS': _Rule(
        'CHECK', 'stage1', 'Absolute or limiting word in the disclosure.'
    ),
    'IDF-UNRESOLVED-CONFIRM': _Rule(
        'CHECK', 'stage1',
        'Unresolved INVENTOR_CONFIRM or Open marker in the disclosure.',
    ),
    'WN-MISSING-SEC': _Rule(
        'BLOCKING', 'stage1', 'Working note lacks a required section.'
    ),
    'WN-NO-NOTICE': _Rule(
        'CHECK', 'stage1',
        "Working note lacks the one-line 'not a legal opinion' notice.",
    ),
    'WN-UNRESOLVED-CONFIRM': _Rule(
        'CHECK', 'stage1',
        'Unresolved INVENTOR_CONFIRM or Open marker in the working note.',
    ),
    'PROV-NO-TITLE': _Rule(
        'BLOCKING', 'format', 'Provisional draft has no title heading.'
    ),
    'PROV-SEC-MISSING': _Rule(
        'BLOCKING', 'format',
        'Provisional draft has no DETAILED DESCRIPTION section.',
    ),
    'PROV-NO-CLAIMS': _Rule(
        'INFO', 'claims', 'Provisional draft has no claims; they are optional.'
    ),
    'USPTO-NO-TITLE': _Rule(
        'BLOCKING', 'format', 'Application draft has no title heading.'
    ),
    'USPTO-SEC-MISSING': _Rule(
        'BLOCKING', 'format', 'Application lacks a 37 CFR 1.77(b) section.'
    ),
    'USPTO-SEC-ORDER': _Rule(
        'BLOCKING', 'format',
        'Sections are not in the order of 37 CFR 1.77(b).',
    ),
    'USPTO-PARA-NONE': _Rule(
        'CHECK', 'format', 'Specification paragraphs are not numbered.'
    ),
    'USPTO-PARA-FORMAT': _Rule(
        'BLOCKING', 'format', 'Paragraph number is not four digits.'
    ),
    'USPTO-PARA-SEQ': _Rule(
        'BLOCKING', 'format', 'Paragraph numbers are not consecutive.'
    ),
    'USPTO-TITLE-LEN': _Rule(
        'BLOCKING', 'specification', 'Title is longer than 500 characters.'
    ),
    'USPTO-TITLE-WORD': _Rule(
        'CHECK', 'specification',
        "Title begins with 'New', 'Improved', or a similar word.",
    ),
    'USPTO-GENERIC-TITLE': _Rule(
        'CHECK', 'specification',
        "Title begins with 'System and method for' or a similar opening.",
    ),
    'USPTO-PROFANITY': _Rule(
        'CHECK', 'specification',
        "'The present invention' or 'this invention' in the specification.",
    ),
    'USPTO-OBJECT-STMT': _Rule(
        'CHECK', 'specification',
        "'Object of the invention' statement in the specification.",
    ),
    'USPTO-BERKHEIMER': _Rule(
        'CHECK', 'specification',
        'Element called conventional, generic, routine, well-known, or '
        'off-the-shelf.',
    ),
    'USPTO-AAPA': _Rule(
        'CHECK', 'specification',
        "'Prior art' wording in a heading or in the specification.",
    ),
    'USPTO-LIMITING-MODALS': _Rule(
        'CHECK', 'specification',
        'Absolute or limiting word in the specification.',
    ),
    'USPTO-BG-SOL': _Rule(
        'CHECK', 'specification',
        'BACKGROUND framed as the absence of the proposed solution.',
    ),
    'USPTO-DESC-EMPTY': _Rule(
        'BLOCKING', 'specification', 'DETAILED DESCRIPTION section is empty.'
    ),
    'USPTO-184-COLOR': _Rule(
        'CHECK', 'drawings', 'Color in a Mermaid or DOT diagram.'
    ),
    'USPTO-SPEC-EMBED-IMAGE': _Rule(
        'CHECK', 'drawings', 'Image link embedded in the specification.'
    ),
    'USPTO-BRIEF-FIG-GROUPED': _Rule(
        'CHECK', 'drawings',
        'Brief description groups several figures in one entry.',
    ),
    'USPTO-BRIEF-FIG-REFNUM': _Rule(
        'CHECK', 'drawings',
        'Reference numeral in the brief description of the drawings.',
    ),
    'USPTO-FIG-UNMENTIONED': _Rule(
        'BLOCKING', 'drawings',
        'Figure listed in the brief description but never discussed.',
    ),
    'USPTO-FIG-SINGLE-LABEL': _Rule(
        'CHECK', 'drawings',
        "One-figure draft refers to 'FIG. 1'; a single view is not numbered.",
    ),
    'USPTO-FIG-UNDECLARED': _Rule(
        'BLOCKING', 'drawings',
        'Figure discussed but missing from the brief description.',
    ),
    'USPTO-REFNUM-COLLISION': _Rule(
        'CHECK', 'drawings',
        'One reference numeral paired with several component nouns '
        '(37 CFR 1.84(p)(4)).',
    ),
    'USPTO-DRAWING-NUMERALS': _Rule(
        'CHECK', 'drawings',
        'Reference numerals differ between diagrams and description '
        '(37 CFR 1.84(p)(5)).',
    ),
    'USPTO-CLM-PARANUM': _Rule(
        'BLOCKING', 'claims',
        'Specification paragraph number inside the claims.',
    ),
    'USPTO-CLM-BRACKET': _Rule(
        'BLOCKING', 'claims', 'Bracketed claim number such as [1].'
    ),
    'USPTO-CLM-SEQ': _Rule(
        'BLOCKING', 'claims', 'Claim numbers are not consecutive.'
    ),
    'USPTO-CLM-EMPTY': _Rule('BLOCKING', 'claims', 'No numbered claims found.'),
    'USPTO-CLM-INDEP-FEE': _Rule(
        'CHECK', 'claims', 'More than three independent claims (extra fee).'
    ),
    'USPTO-CLM-TOTAL-FEE': _Rule(
        'CHECK', 'claims', 'More than twenty claims (extra fee).'
    ),
    'USPTO-CLM-CAPITAL': _Rule(
        'CHECK', 'claims', 'Claim begins with a lowercase letter.'
    ),
    'USPTO-CLM-DUPLICATE': _Rule(
        'CHECK', 'claims', 'Claim repeats the text of an earlier claim.'
    ),
    'USPTO-101-USE-CLAIM': _Rule(
        'BLOCKING', 'claims',
        "'Use of' claim, which is not a statutory category.",
    ),
    'USPTO-CLM-PUNCT': _Rule(
        'BLOCKING', 'claims', 'Question or exclamation mark in a claim.'
    ),
    'USPTO-CLM-PERIOD': _Rule(
        'BLOCKING', 'claims', 'Claim does not end with a period.'
    ),
    'USPTO-CLM-SINGLE-SENT': _Rule(
        'BLOCKING', 'claims', 'Period inside a claim; a claim is one sentence.'
    ),
    'USPTO-CLM-PRECEDING-REF': _Rule(
        'CHECK', 'claims', "'Preceding claim' wording instead of claim numbers."
    ),
    'USPTO-CLM-CROSS-CLASS-REF': _Rule(
        'CHECK', 'claims',
        'Independent claim refers to another claim in its body.',
    ),
    'USPTO-CLM-MULTIDEP': _Rule(
        'CHECK', 'claims', 'Multiple dependent claim (extra fee).'
    ),
    'USPTO-CLM-MULTIDEP-CUMULATIVE': _Rule(
        'BLOCKING', 'claims',
        'Multiple dependent claim is not in the alternative.',
    ),
    'USPTO-CLM-MULTIDEP-CHAIN': _Rule(
        'BLOCKING', 'claims',
        'Multiple dependent claim depends on a multiple dependent claim.',
    ),
    'USPTO-CLM-PARENT': _Rule(
        'BLOCKING', 'claims', 'Claim refers to a later or missing claim.'
    ),
    'USPTO-101-NUIJTEN': _Rule(
        'BLOCKING', 'claims',
        "Computer-readable medium claim without 'non-transitory'.",
    ),
    'USPTO-112B-OMNIBUS': _Rule(
        'BLOCKING', 'claims', 'Claim refers to the drawings or description.'
    ),
    'USPTO-112B-INDEF': _Rule(
        'BLOCKING', 'claims',
        'Exemplary, optional, or and/or wording in a claim.',
    ),
    'USPTO-CLM-OPTIONAL-MODAL': _Rule(
        'CHECK', 'claims', "Permissive modal such as 'may' in a claim."
    ),
    'USPTO-CLM-JEPSON': _Rule(
        'CHECK', 'claims', 'Jepson or two-part claim wording.'
    ),
    'USPTO-112B-DEGREE': _Rule('CHECK', 'claims', 'Term of degree in a claim.'),
    'USPTO-112F-NONCE': _Rule(
        'CHECK', 'claims', 'Nonce or means-plus-function wording in a claim.'
    ),
    'USPTO-CLM-SAID': _Rule('CHECK', 'claims', "Archaic 'said' in a claim."),
    'USPTO-CLM-REFNUM': _Rule(
        'CHECK', 'claims', 'Parenthesized reference numeral in a claim.'
    ),
    'USPTO-CLM-CLASS': _Rule(
        'CHECK', 'claims',
        'Dependent claim names a different class than its parent.',
    ),
    'USPTO-271-ACTORS': _Rule(
        'CHECK', 'claims', 'Independent claim steps name more than one actor.'
    ),
    'USPTO-112B-ANTECEDENT': _Rule(
        'CHECK', 'claims',
        "'The' or 'said' phrase without an earlier introduction.",
    ),
    'USPTO-112A-SUPPORT': _Rule(
        'CHECK', 'claims', 'Claim term not found in the description.'
    ),
    'CLM-NO-SPEC': _Rule(
        'INFO', 'claims',
        'Claims-only audit; support in the description was not checked.',
    ),
    'RESP-STATUS-MISSING': _Rule(
        'CHECK', 'claims',
        'Some claims of an amended listing lack a status identifier.',
    ),
    'RESP-STATUS-MARKUP': _Rule(
        'CHECK', 'claims',
        'Amendment markings do not fit the status identifier of the claim.',
    ),
    'RESP-STATUS-INVALID': _Rule(
        'CHECK', 'claims',
        'Status identifier that 37 CFR 1.121(c) does not list.',
    ),
    'RESP-BRACKET-LEN': _Rule(
        'CHECK', 'claims',
        'Double-bracket deletion longer than five characters.',
    ),
    'RESP-MARK-TAG': _Rule(
        'CHECK', 'claims',
        '<ins>, <del>, or <s> tag used instead of <u> and ~~ markings.',
    ),
    'USPTO-ABS-PARANUM': _Rule(
        'BLOCKING', 'abstract', 'Paragraph number in the abstract.'
    ),
    'USPTO-ABS-MULTIPARA': _Rule(
        'CHECK', 'abstract', 'Abstract has more than one paragraph.'
    ),
    'USPTO-ABS-EMPTY': _Rule(
        'BLOCKING', 'abstract', 'Abstract section is empty.'
    ),
    'USPTO-ABS-LEN': _Rule(
        'CHECK', 'abstract',
        'Abstract is longer than the 150 words that 37 CFR 1.72(b) prefers.',
    ),
    'USPTO-FIG-ORDINAL': _Rule(
        'CHECK', 'drawings',
        "Claimed ordinal element (e.g. 'third header') has no figure label.",
    ),
    'USPTO-ABS-SHORT': _Rule(
        'CHECK', 'abstract', 'Abstract is shorter than 50 words.'
    ),
    'USPTO-ABS-OK': _Rule(
        'INFO', 'abstract', 'Abstract word count is within the limit.'
    ),
    'USPTO-ABS-LEGALESE': _Rule(
        'CHECK', 'abstract',
        "Claim wording such as 'means' or 'said' in the abstract.",
    ),
    'USPTO-ABS-REFNUM': _Rule(
        'CHECK', 'abstract', 'Reference numeral in the abstract.'
    ),
}


def _finding(code: str, message: str, line: int | None = None) -> Finding:
  """Builds a Finding with the catalog severity of its rule code."""
  return Finding(_RULES[code].severity, code, message, line)


def _line_of(text: str, offset: int) -> int:
  """Returns the 1-based line number of a character offset in text."""
  return text.count('\n', 0, offset) + 1


def _keep_line_breaks(match: re.Match[str]) -> str:
  """Replaces a match by its line breaks only, so line numbers stay valid."""
  return '\n' * match.group(0).count('\n')


class _Locator:
  """Line index of the input file for finding positions.

  Holds two copies of the text that have the same line breaks as the file:
  one with HTML comments and fenced code blocks blanked, and one with the
  fill placeholders blanked as well. A line number in a copy is therefore a
  line number in the file.
  """

  def __init__(self, text: str):
    """Builds the blanked line copies of text."""
    prose = _HTML_COMMENT_RE.sub(_keep_line_breaks, text)
    prose = _FENCE_RE.sub(_keep_line_breaks, prose)
    bare = _PLACEHOLDER_FILL_RE.sub(_keep_line_breaks, prose)
    self._prose = prose.split('\n')
    self._bare = bare.split('\n')

  def lines(self, lo: int, hi: int | None, bare: bool = False) -> list[str]:
    """Returns the blanked lines lo to hi - 1 (1-based; None is the end)."""
    source = self._bare if bare else self._prose
    return source[lo - 1:None if hi is None else hi - 1]


@dataclasses.dataclass(frozen=True)
class _Region:
  """A range of input lines, such as one section or the whole file.

  Attributes:
    locator: Line index of the input file.
    lo: First line of the range (1-based).
    hi: Line after the last line of the range, or None for the end of file.
    heading: Line of the heading that opens the range, or None.
  """

  locator: _Locator
  lo: int = 1
  hi: int | None = None
  heading: int | None = None

  def first(
      self,
      pattern: re.Pattern[str],
      bare: bool = False,
      scrub: re.Pattern[str] | None = None,
      group: int = 0,
  ) -> int | None:
    """Returns the line of the first hit of pattern in the range, or None.

    Args:
      pattern: Regex to search for.
      bare: True to search the copy without fill placeholders.
      scrub: Optional regex whose hits are blanked before the search.
      group: Regex group whose start gives the line.
    """
    text = '\n'.join(self.locator.lines(self.lo, self.hi, bare))
    if scrub is not None:
      text = scrub.sub(_keep_line_breaks, text)
    match = pattern.search(text)
    if match is None:
      return None
    return self.lo + text.count('\n', 0, match.start(group))

  def bracket_tokens(self) -> list[tuple[str, int]]:
    """Lists (digits, line) of each bracketed paragraph number in the range."""
    text = '\n'.join(self.locator.lines(self.lo, self.hi))
    tokens: list[tuple[str, int]] = []
    for match in _ANY_BRACKET_NUM_RE.finditer(text):
      group = 1 if match.group(1) else 2
      line = self.lo + text.count('\n', 0, match.start(group))
      tokens.append((match.group(group), line))
    return tokens

  def claim_lines(self, numbers: Sequence[int]) -> list[int | None]:
    """Returns the start line of each claim, in the order of numbers."""
    lines = self.locator.lines(self.lo, self.hi)
    found: list[int | None] = []
    cursor = 0
    for number in numbers:
      line = None
      for idx in range(cursor, len(lines)):
        start = _CLAIM_START_RE.match(lines[idx])
        if start and int(start.group(1)) == number:
          line, cursor = self.lo + idx, idx + 1
          break
      found.append(line)
    return found


def _first_line(
    regions: Sequence[_Region],
    pattern: re.Pattern[str],
    bare: bool = False,
    scrub: re.Pattern[str] | None = None,
) -> int | None:
  """Returns the line of the first hit of pattern in the regions, in order."""
  for region in regions:
    line = region.first(pattern, bare=bare, scrub=scrub)
    if line is not None:
      return line
  return None


def _hit_finding(
    code: str,
    pattern: re.Pattern[str],
    prose: str,
    template: str,
    regions: Sequence[_Region] = (),
    limit: int = 4,
    lower: bool = True,
    bare: bool = False,
) -> Finding | None:
  """Builds a finding that lists the distinct hits of pattern in prose.

  Args:
    code: Rule code.
    pattern: Regex without capturing groups.
    prose: Text to search.
    template: Message with a '{sample}' slot for the hits (str.format).
    regions: Line ranges that hold prose, used to locate the first hit.
    limit: Largest number of distinct hits to list.
    lower: True to lowercase the hits before they are compared and listed.
    bare: True to locate the hit in the text without fill placeholders.

  Returns:
    The finding, or None when pattern has no hit in prose.
  """
  hits = pattern.findall(prose)
  if not hits:
    return None
  distinct = {hit.lower() for hit in hits} if lower else set(hits)
  sample = ', '.join(sorted(distinct)[:limit])
  line = _first_line(regions, pattern, bare=bare)
  return _finding(code, template.format(sample=sample), line)


def _strip_code_and_comments(text: str) -> str:
  """Removes fenced code blocks and HTML comments from Markdown text."""
  without_comments = _HTML_COMMENT_RE.sub('', text)
  return _FENCE_RE.sub('', without_comments)


def _comment_shifts(text: str) -> list[tuple[int, int]]:
  """Lists (offset in comment-free text, characters removed before it)."""
  shifts: list[tuple[int, int]] = []
  removed = 0
  for match in _HTML_COMMENT_RE.finditer(text):
    removed += match.end() - match.start()
    shifts.append((match.end() - removed, removed))
  return shifts


def _original_offset(shifts: Sequence[tuple[int, int]], pos: int) -> int:
  """Maps an offset in comment-free text back to the original text."""
  removed = 0
  for offset, total in shifts:
    if offset > pos:
      break
    removed = total
  return pos + removed


def _parse_sections(text: str) -> Sequence[Section]:
  """Splits Markdown text into sequential Heading sections.

  A line that starts with '#' inside a fenced code block is not a heading.
  """
  cleaned = _HTML_COMMENT_RE.sub('', text)
  shifts = _comment_shifts(text)
  fences = [m.span() for m in _FENCE_RE.finditer(cleaned)]
  matches = [
      m for m in _HEADING_RE.finditer(cleaned)
      if not any(lo <= m.start() < hi for lo, hi in fences)
  ]
  sections: list[Section] = []
  for idx, match in enumerate(matches):
    start = match.end()
    end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cleaned)
    sections.append(
        Section(
            level=len(match.group(1)),
            title=match.group(2).strip(),
            body=cleaned[start:end].strip(),
            line=_line_of(text, _original_offset(shifts, match.start())),
        )
    )
  return sections


def _aggregate_section_body(
    sections: Sequence[Section],
    index: int,
    limit: int | None = None,
) -> str:
  """Joins a section body with the bodies of its nested sub-sections.

  _parse_sections splits at every heading, so the body of a section stops at
  its first sub-heading. This walks forward until the next heading of the
  same or a higher level (an equal or smaller '#' count).

  Args:
    sections: All parsed sections in document order.
    index: Position of the section to aggregate.
    limit: Optional position at which to stop even if the heading there is
      nested deeper (exclusive).

  Returns:
    The section body followed by the bodies of its sub-sections.
  """
  end = len(sections) if limit is None else limit
  top = sections[index]
  parts = [top.body]
  for sec in sections[index + 1:end]:
    if sec.level <= top.level:
      break
    parts.append(sec.body)
  return '\n\n'.join(parts)


def _section_region(
    locator: _Locator,
    sections: Sequence[Section],
    index: int,
    limit: int | None = None,
    nested: bool = True,
) -> _Region:
  """Returns the line range of a section, from its heading line.

  Args:
    locator: Line index of the input file.
    sections: All parsed sections in document order.
    index: Position of the section.
    limit: Optional position at which the range stops (exclusive), as in
      _aggregate_section_body.
    nested: True to include the sub-sections; False to stop at the next
      heading of any level.
  """
  top = sections[index]
  end = len(sections) if limit is None else limit
  stop = index + 1
  if nested:
    while stop < end and sections[stop].level > top.level:
      stop += 1
  hi = sections[stop].line if stop < len(sections) else None
  return _Region(locator, top.line, hi, top.line)


def _detect_mode(text: str) -> str:
  """Detects working-note, USPTO application, or Invention Disclosure mode."""
  cleaned = _strip_code_and_comments(text)
  if _WORKING_NOTE_HEADING_RE.search(cleaned):
    return 'working-note'
  if (
      _CLAIMS_ONLY_HEADING_RE.search(cleaned)
      or re.search(r'(?im)^What\s+is\s+claimed\s+is\s*:', cleaned)
      or re.search(
          r'(?im)^#{1,2}\s+(?:ABSTRACT\s+OF\s+THE\s+DISCLOSURE|'
          r'BRIEF\s+DESCRIPTION\s+OF\s+(?:THE\s+)?DRAWINGS?)\b',
          cleaned,
      )
  ):
    return 'uspto'
  return 'disclosure'


def _check_universal(
    text: str,
    prose_for_style: str,
    whole: _Region,
    style_regions: Sequence[_Region] | None = None,
) -> list[Finding]:
  """Runs metadata, placeholder, tense, and technical-writing style checks.

  Args:
    text: Raw input text.
    prose_for_style: Prose that the style rules apply to.
    whole: Line range of the whole file.
    style_regions: Line ranges that hold prose_for_style; the whole file
      when None.

  Returns:
    The findings, in a fixed rule order.
  """
  prose_no_fills = _PLACEHOLDER_FILL_RE.sub('', _strip_code_and_comments(text))
  everywhere = (whole,)
  styled = everywhere if style_regions is None else style_regions
  candidates = (
      _hit_finding(
          'GEN-TODO', _UNRESOLVED_TODO_RE, prose_no_fills,
          'Unresolved placeholder token(s) ({sample}); replace with concrete '
          'facts or explicit {{APPLICANT_FILL: ...}} / [Open: ...] markers.',
          everywhere, lower=False, bare=True,
      ),
      _hit_finding(
          'GEN-DUMMY-META', _DUMMY_META_RE, prose_no_fills,
          'Fabricated/dummy metadata detected ({sample}); never invent names, '
          'docket IDs, application numbers, or patent numbers.',
          everywhere, lower=False, bare=True,
      ),
      _hit_finding(
          'GEN-SAMPLE-NAME', _SAMPLE_NAME_RE, prose_no_fills,
          'Sample-looking name ({sample}); confirm it is a real person or '
          'company and not text left from a template.',
          everywhere, lower=False, bare=True,
      ),
      _hit_finding(
          'STYLE-R16-PRAISE', _MARKETING_PRAISE_RE, prose_for_style,
          'Subjective marketing word(s) ({sample}); replace with bounded '
          'quantities and units (technical-writing rule R16).',
          styled,
      ),
      _hit_finding(
          'STYLE-R30-STAGECRAFT', _STAGECRAFT_RE, prose_for_style,
          'Synthetic stagecraft phrase(s) ({sample}); state concrete behavior '
          'directly with plain verbs (technical-writing rules R30/R32).',
          styled, limit=3,
      ),
      _hit_finding(
          'LAW-PROPHETIC-TENSE', _PAST_TENSE_TEST_RE, prose_for_style,
          'Past-tense test or measurement statement ({sample}); verify real '
          'test data exists — prophetic examples must never use past tense '
          '(37 CFR 1.56 / MPEP 608.01(p)).',
          styled, limit=3,
      ),
      _hit_finding(
          'GEN-TRADEMARK', _TRADEMARK_RE, prose_no_fills,
          'Trademark symbol/marker ({sample}); replace proprietary brand names '
          'with generic technical terms (MPEP 608.01(v) / 2173.05(u)).',
          everywhere, limit=3, lower=False, bare=True,
      ),
      _hit_finding(
          'STYLE-ABSOLUTE-EFFECT', _ABSOLUTE_EFFECT_RE, prose_for_style,
          'Absolute effect claim ({sample}); state advantages in relative '
          "terms such as 'can reduce' rather than absolute guarantees (WM p. "
          '114).',
          styled, limit=3,
      ),
  )
  findings = [f for f in candidates if f is not None]
  fills = _PLACEHOLDER_FILL_RE.findall(text)
  first_fill = _PLACEHOLDER_FILL_RE.search(text)
  if first_fill is not None:
    findings.append(_finding(
        'GEN-FILL-SLOTS',
        f'{len(fills)} explicit fill/open slot(s) marked for applicant '
        'completion before filing.',
        _line_of(text, first_fill.start()),
    ))
  return findings


def _is_template_slot(content: str) -> bool:
  """Reports whether the text between braces reads as an unfilled slot.

  A slot is a short term ('mechanism', 'Organization_Name') or an
  instruction of four or more words. Comma lists of short items such as
  '{slot, parity}' and expressions such as '{x | x > 0}' are set notation.
  """
  content = content.strip()
  if not re.search(r'[A-Za-z]{2}', content):
    return False
  if _SLOT_SINGLE_TERM_RE.match(content):
    return True
  if re.search(r'[|=<>]', content):
    return False
  return len(content.split()) >= 4


def _filing_marker_findings(text: str, whole: _Region) -> list[Finding]:
  """Flags markers and template slots left in a draft that will be filed.

  Applies to the uspto, provisional, and claims modes. Fenced code, inline
  code spans, HTML comments, and '$...$' math are not searched.
  """
  prose = _INLINE_MATH_RE.sub(
      '', _INLINE_CODE_RE.sub('', _strip_code_and_comments(text))
  )
  findings: list[Finding] = []
  unresolved = _UNRESOLVED_CONFIRM_RE.findall(prose)
  if unresolved:
    findings.append(_finding(
        'GEN-UNRESOLVED-MARKER',
        f'{len(unresolved)} unresolved {{INVENTOR_CONFIRM: ...}} / '
        '[Open: ...] marker(s) in a filing draft; the exporter writes them '
        'into the document. Resolve each one with the inventor first.',
        whole.first(_UNRESOLVED_CONFIRM_RE),
    ))
  fills = _APPLICANT_FILL_RE.findall(prose)
  if fills:
    findings.append(_finding(
        'GEN-APPLICANT-FILL',
        f'{len(fills)} {{APPLICANT_FILL: ...}} slot(s) in a filing draft; '
        'fill each one before export, or record why it stays open.',
        whole.first(_APPLICANT_FILL_RE),
    ))
  unmarked = _PLACEHOLDER_FILL_RE.sub('', prose)
  slots = [
      match.group(0)
      for match in _TEMPLATE_SLOT_RE.finditer(unmarked)
      if _is_template_slot(match.group(1))
  ]
  if slots:
    sample = ', '.join(slot if len(slot) <= 40 else slot[:37] + '...}'
                       for slot in slots[:3])
    first = re.compile(re.escape(slots[0]))
    findings.append(_finding(
        'GEN-TEMPLATE-SLOT',
        f'{len(slots)} unfilled template slot(s) ({sample}) in a filing '
        'draft; replace each with the real text or delete the line.',
        whole.first(first),
    ))
  if _LEGAL_NOTICE_RE.search(_unquote(prose)):
    findings.append(_finding(
        'GEN-LEGAL-NOTICE',
        "A 'not a legal opinion' notice is in a document that is filed; "
        'keep the notice in the working note and the cover note only.',
        whole.first(_LEGAL_NOTICE_RE),
    ))
  return findings


def _check_prose_sentence_length(prose: str, label: str) -> Finding | None:
  """Flags dense specification/disclosure prose exceeding R13 limits."""
  stripped = re.sub(r'^\s*\[\d{4}\]\s*', '', prose, flags=re.MULTILINE)
  stripped = _SENT_ABBREV_RE.sub(
      lambda m: m.group(0).replace('.', ''), stripped
  )
  sentences = [
      s.strip()
      for s in re.split(r'(?<=[.!?])\s+', stripped)
      if len(s.split()) >= 5
  ]
  if not sentences:
    return None
  avg_words = sum(len(s.split()) for s in sentences) / len(sentences)
  if avg_words > _SPEC_AVG_SENTENCE_MAX_WORDS:
    return _finding(
        'STYLE-R13-SENTLEN',
        f'{label} prose averages {avg_words:.1f} words/sentence (target '
        '15-25 words for clarity and PCT translation safety; R13).',
    )
  return None


def _disclosure_section_findings(
    sections: Sequence[Section],
    locator: _Locator,
) -> list[Finding]:
  """Checks the Problem and 'Use of Invention by Others' sections."""
  findings: list[Finding] = []
  for index, sec in enumerate(sections):
    if re.search(r'(?i)^problem\b', sec.title):
      if _SOLUTION_AS_PROBLEM_RE.search(_strip_code_and_comments(sec.body)):
        region = _section_region(locator, sections, index, nested=False)
        findings.append(_finding(
            'IDF-SOL-AS-PROB',
            'Problem section appears framed around the absence of the '
            'proposed solution (R7); state measurable conventional failure.',
            region.first(_SOLUTION_AS_PROBLEM_RE) or sec.line,
        ))
    if re.search(r'(?i)^use\s+of\s+invention\s+by\s+others\b', sec.title):
      if not _DETECTABILITY_RE.search(sec.body):
        findings.append(_finding(
            'IDF-DETECTABILITY',
            "'Use of Invention by Others' lacks a concrete external "
            'infringement-detection method or trade-secret assessment.',
            sec.line,
        ))
  return findings


def _disclosure_detail_findings(
    text: str,
    sections: Sequence[Section],
) -> list[Finding]:
  """Checks the diagram count, the Details prose, and a stray blueprint."""
  findings: list[Finding] = []
  mermaid_count = len(_MERMAID_BLOCK_RE.findall(text))
  if mermaid_count < 2:
    findings.append(_finding(
        'IDF-DIAGRAMS',
        f'Found {mermaid_count} Mermaid diagram(s); include at least 2 '
        '(architecture boundary + operational flow) in Details of Invention.',
    ))

  details_idx = next(
      (
          i for i, sec in enumerate(sections)
          if re.search(r'(?i)^details\s+of\s+invention\b', sec.title)
      ),
      None,
  )
  if details_idx is not None:
    details_prose = _FENCE_RE.sub(
        '', _aggregate_section_body(sections, details_idx)
    )
    details_words = len(_WORD_RE.findall(details_prose))
    if details_words < _DETAILS_MIN_WORDS:
      findings.append(_finding(
          'IDF-THIN-DETAILS',
          f"'Details of Invention' has {details_words} words of prose (fewer "
          f'than {_DETAILS_MIN_WORDS}, excluding fenced code blocks); '
          'describe each component, each step, and the alternatives.',
          sections[details_idx].line,
      ))

  blueprint = next(
      (
          sec for sec in sections
          if re.search(r'(?i)claim\s+strategy\s+blueprint', sec.title)
      ),
      None,
  )
  if blueprint is not None:
    findings.append(_finding(
        'IDF-BLUEPRINT',
        "Remove the 'Claim Strategy Blueprint' section; the disclosure "
        'follows the seven template sections, so the blueprint belongs in a '
        'separate working note.',
        blueprint.line,
    ))
  return findings


def _characterization_findings(prose: str, whole: _Region) -> list[Finding]:
  """Flags infringement or validity statements in a Stage 1 document."""
  hits = _PATENT_CHARACTERIZATION_RE.findall(prose)
  if not hits:
    return []
  sample = ', '.join(sorted({hit.lower() for hit in hits})[:3])
  return [_finding(
      'IDF-PATENT-CHARACTERIZATION',
      f'Infringement or validity wording ({sample}); a corporate Stage 1 '
      'document does not characterize any patent. Describe how use can be '
      "observed instead, or pass --independent for a counsel-directed draft.",
      whole.first(_PATENT_CHARACTERIZATION_RE),
  )]


def _lint_disclosure(text: str, independent: bool) -> Sequence[Finding]:
  """Validates a Stage 1 Invention Disclosure document."""
  prose_clean = _strip_code_and_comments(text)
  locator = _Locator(text)
  whole = _Region(locator)
  findings = _check_universal(text, prose_clean, whole)
  sent_finding = _check_prose_sentence_length(prose_clean, 'Disclosure')
  if sent_finding is not None:
    findings.append(sent_finding)

  sections = _parse_sections(text)
  for label, pattern in _DISCLOSURE_REQUIRED_SECTIONS:
    if not any(pattern.search(sec.title) for sec in sections):
      findings.append(_finding(
          'IDF-MISSING-SEC',
          f"Missing required disclosure section '{label}' (from Method and "
          'Apparatus for Patent Disclosures).',
      ))

  if not independent:
    cites = _CORP_PATENT_CITE_RE.findall(prose_clean)
    if cites:
      sample = ', '.join(cites[:3])
      findings.append(_finding(
          'IDF-CORP-FIREWALL',
          f'Patent citation(s) ({sample}) in disclosure violate corporate IDF '
          'firewall rules (do not run proactive patent searches or '
          'characterize third-party patents; pass --independent only for '
          'independent/counsel-directed filings).',
          whole.first(_CORP_PATENT_CITE_RE),
      ))

    findings.extend(_characterization_findings(prose_clean, whole))

  extra = [
      sec for sec in sections[1:]
      if sec.level <= 2
      and not any(p.search(sec.title) for _, p in _DISCLOSURE_REQUIRED_SECTIONS)
      and not re.search(r'(?i)blueprint', sec.title)
  ]
  if extra:
    sample = ', '.join(f"'{sec.title}'" for sec in extra[:3])
    findings.append(_finding(
        'IDF-EXTRA-SEC',
        f'Section(s) {sample} are not among the seven template sections; '
        'move inventors, dates, ownership, and strategy to the working '
        'note.',
        extra[0].line,
    ))
  if _LEGAL_NOTICE_RE.search(_unquote(prose_clean)):
    findings.append(_finding(
        'IDF-LEGAL-NOTICE',
        "A 'not a legal opinion' notice is inside the disclosure body; "
        'keep it in the working note so counsel can paste or file the '
        'disclosure unchanged.',
        whole.first(_LEGAL_NOTICE_RE),
    ))

  findings.extend(_disclosure_section_findings(sections, locator))
  findings.extend(_disclosure_detail_findings(text, sections))

  modals = _hit_finding(
      'IDF-LIMITING-MODALS', _PROFANITY_CHECK_RE,
      _PLACEHOLDER_FILL_RE.sub('', prose_clean),
      'Absolute/limiting word(s) ({sample}) in disclosure; a provisional '
      "can be filed from it, so prefer 'in some implementations'.",
      (whole,), bare=True,
  )
  if modals is not None:
    findings.append(modals)

  confirm_hits = _UNRESOLVED_CONFIRM_RE.findall(
      _INLINE_CODE_RE.sub('', prose_clean)
  )
  if confirm_hits:
    findings.append(_finding(
        'IDF-UNRESOLVED-CONFIRM',
        f'{len(confirm_hits)} unresolved {{INVENTOR_CONFIRM: ...}} / '
        '[Open: ...] marker(s); resolve with the inventor before delivery.',
        whole.first(_UNRESOLVED_CONFIRM_RE, scrub=_INLINE_CODE_RE),
    ))

  return findings


def _unquote(text: str) -> str:
  """Removes Markdown blockquote markers so a wrapped notice still matches."""
  return re.sub(r'(?m)^[ \t]*>[ \t]?', '', text)


def _lint_working_note(
    text: str,
    independent: bool = False,
) -> Sequence[Finding]:
  """Validates a Stage 1 companion working note document."""
  prose_clean = _strip_code_and_comments(text)
  whole = _Region(_Locator(text))
  findings = _check_universal(text, prose_clean, whole)
  if not independent:
    cites = _CORP_PATENT_CITE_RE.findall(prose_clean)
    if cites:
      sample = ', '.join(cites[:3])
      findings.append(_finding(
          'IDF-CORP-FIREWALL',
          f'Patent citation(s) ({sample}) in working note violate corporate '
          'IDF firewall rules (pass --independent only for self-filing).',
          whole.first(_CORP_PATENT_CITE_RE),
      ))
    findings.extend(_characterization_findings(prose_clean, whole))
  sections = _parse_sections(text)
  for label, pattern in _WORKING_NOTE_REQUIRED_SECTIONS:
    if not any(pattern.search(sec.title) for sec in sections):
      findings.append(_finding(
          'WN-MISSING-SEC',
          f"Missing required working-note section '{label}'.",
      ))

  if not _LEGAL_NOTICE_RE.search(_unquote(text)):
    findings.append(_finding(
        'WN-NO-NOTICE',
        "The working note has no 'draft, not a legal opinion' notice; add "
        'the one-line notice from the template at the top of the note.',
    ))

  # A marker name quoted in an inline code span is not a marker.
  confirm_hits = _UNRESOLVED_CONFIRM_RE.findall(
      _INLINE_CODE_RE.sub('', prose_clean)
  )
  if confirm_hits:
    findings.append(_finding(
        'WN-UNRESOLVED-CONFIRM',
        f'{len(confirm_hits)} unresolved {{INVENTOR_CONFIRM: ...}} / '
        '[Open: ...] marker(s); resolve with the inventor before Stage 2.',
        whole.first(_UNRESOLVED_CONFIRM_RE, scrub=_INLINE_CODE_RE),
    ))
  return findings


def _usable_head(head: str) -> bool:
  """Reports whether a word can be checked as the head noun of a phrase."""
  return not (
      len(head) <= 2 or head in _STOP_NOUN_HEADS or head.endswith('ing')
  )


def _noun_phrase_words(phrase: str) -> list[str] | None:
  """Returns the words of a short claim noun phrase, head noun last.

  The phrase ends at the first clause boundary word. Returns None when no
  usable head noun is left.
  """
  tokens = [t.rstrip('.,;:') for t in phrase.lower().split()]
  cleaned: list[str] = []
  for idx, tok in enumerate(tokens):
    if not tok or tok in _CLAUSE_BOUNDARY_WORDS:
      break
    # 'a temperature indicator embedded in the wall': a past participle
    # directly before a preposition ends the phrase.
    if (
        cleaned and len(tok) > 4 and tok.endswith('ed')
        and not tok.endswith('eed') and idx + 1 < len(tokens)
        and tokens[idx + 1] in _PARTICIPLE_PREPOSITIONS
    ):
      break
    cleaned.append(tok)
  while len(cleaned) > 1 and cleaned[-1].endswith('ing'):
    cleaned.pop()
  if not cleaned:
    return None
  if not _usable_head(cleaned[-1]):
    return None
  return cleaned


def _singularize(word: str) -> str:
  """Normalizes English plurals (including irregulars) for head matching."""
  if word in _IRREGULAR_PLURALS:
    return _IRREGULAR_PLURALS[word]
  if word in _INVARIANT_SINGULARS:
    return word
  if word.endswith('ies') and len(word) > 4:
    return word[:-3] + 'y'
  if word.endswith(('ches', 'shes', 'xes', 'zzes', 'sses')) and len(word) > 4:
    return word[:-2]
  if (
      word.endswith('s')
      and not word.endswith(('ss', 'us', 'is'))
      and len(word) > 3
  ):
    return word[:-1]
  return word


def _np_follower(text: str, match: re.Match[str], count: int) -> str | None:
  """Returns the lowercase word after the first count words of group 1.

  Args:
    text: Text that match was found in.
    match: Hit of a noun-phrase regex whose group 1 holds the phrase words.
    count: Number of leading words of group 1 that form the phrase.

  Returns:
    The next word, or None when punctuation or the end of text follows.
  """
  tokens = match.group(1).lower().split()
  if count < len(tokens):
    return tokens[count]
  after = _NEXT_WORD_RE.match(text, match.end(1))
  return after.group(1).lower() if after else None


def _without_trailing_verb(
    words: Sequence[str],
    follower: str | None,
) -> list[str] | None:
  """Returns the words before a third-person verb in the phrase, or None.

  Heuristic. In 'the counter value satisfies a threshold' the phrase regex
  yields ['counter', 'value', 'satisfies']. A word is read as a verb only
  when it ends in 's', the word before it is singular, and the next word in
  the claim starts an object ('a', 'the', 'one', a digit, ...). A plural
  head noun before a preposition, a plural verb, or punctuation ('the
  payload hashes in the cache') is therefore kept.

  Args:
    words: Words of a noun phrase, head noun last.
    follower: Lowercase word that follows the phrase in the claim, or None.

  Returns:
    The words before the verb, or None when no verb is recognized.
  """
  for idx in range(1, len(words)):
    after = words[idx + 1] if idx + 1 < len(words) else follower
    if not after:
      continue
    if after not in _VERB_OBJECT_STARTS and not after[0].isdigit():
      continue
    verb, subject = words[idx], words[idx - 1]
    if (
        len(verb) >= 4
        and verb.endswith('s')
        and not verb.endswith(('ss', 'us', 'is'))
        and verb not in _INVARIANT_SINGULARS
        and _singularize(subject) == subject
    ):
      return list(words[:idx])
  return None


def _introduced_phrases(
    claim_text: str,
    keep_verb_heads: bool = True,
) -> list[tuple[str, frozenset[str]]]:
  """Lists (head noun, modifier words) for each phrase a claim introduces.

  Args:
    claim_text: Claim text to scan.
    keep_verb_heads: 'a counter exceeds a limit' introduces 'counter'. True
      also keeps the longer reading with 'exceeds' as the head, which is
      harmless for antecedent matching; False drops it, for callers that
      need nouns only.
  """
  phrases: list[tuple[str, frozenset[str]]] = []
  for pattern in (_INTRO_DET_NP_RE, _INTRO_ORDINAL_NP_RE):
    for match in pattern.finditer(claim_text):
      words = _noun_phrase_words(match.group(1))
      if words:
        subject = _without_trailing_verb(
            words, _np_follower(claim_text, match, len(words))
        )
        if subject is None or keep_verb_heads:
          phrases.append((words[-1], frozenset(words[:-1])))
        if subject and _usable_head(subject[-1]):
          phrases.append((subject[-1], frozenset(subject[:-1])))
      if pattern is _INTRO_DET_NP_RE:
        tail = re.split(r'[,;:.]', claim_text[match.start(1):], maxsplit=1)[0]
        coord = _COORD_SECOND_NP_RE.match(tail)
        if coord and _noun_phrase_words(coord.group(1)):
          second_words = _noun_phrase_words(coord.group(2))
          if second_words:
            phrases.append((second_words[-1], frozenset(second_words[:-1])))
  for match in _BARE_PLURAL_TRIGGER_RE.finditer(claim_text):
    words = _noun_phrase_words(match.group(1))
    if words and (
        _singularize(words[-1]) != words[-1]
        or words[-1] in _MASS_NOUN_HEADS
    ):
      phrases.append((words[-1], frozenset(words[:-1])))
  for match in _INTRO_ACRO_NP_RE.finditer(claim_text):
    acro = match.group(1).lower()
    tail_words = _noun_phrase_words(match.group(2))
    if tail_words:
      phrases.append((tail_words[-1], frozenset([acro, *tail_words[:-1]])))
  for match in _BARE_MASS_NP_RE.finditer(claim_text):
    words = _noun_phrase_words(match.group(1))
    if words and words[-1] in _MASS_NOUN_HEADS:
      phrases.append((words[-1], frozenset(words[:-1])))
  return phrases


def _collect_introduced_heads(claim_text: str) -> set[str]:
  """Collects normalized noun heads introduced in a single claim."""
  heads: set[str] = set()
  for head, _ in _introduced_phrases(claim_text, keep_verb_heads=False):
    heads.add(head)
    heads.add(_singularize(head))
  return heads


def _has_antecedent(
    words: Sequence[str],
    introduced: Sequence[tuple[str, frozenset[str]]],
) -> bool:
  """Reports whether a definite noun phrase matches an introduced phrase.

  Heuristic. A phrase matches when an earlier phrase has the same head noun
  (ignoring simple plurals) and carries every modifier of the definite
  phrase: 'the execution graph' and 'the graph' match 'an execution graph',
  but 'the front face' does not match 'an operating face'. Past-participle
  modifiers ('the received token') and neutral modifiers ('the same token')
  are ignored.

  Args:
    words: Words of the definite phrase, head noun last.
    introduced: (head noun, modifier words) of the phrases introduced so far.

  Returns:
    True if one introduced phrase can be the antecedent.
  """
  head_keys = {words[-1], _singularize(words[-1])}
  modifiers = {
      w for w in words[:-1]
      if not w.endswith('ed') and w not in _NEUTRAL_MODIFIERS
  }
  for intro_head, intro_modifiers in introduced:
    if head_keys.isdisjoint({intro_head, _singularize(intro_head)}):
      continue
    if modifiers <= intro_modifiers:
      return True
  return False


def _preamble_words(claim_text: str) -> list[str]:
  """Returns the lowercase preamble words before the first clause boundary.

  Leading determiners are dropped, and the text from a claim reference such
  as 'of claim 1' or 'according to claim 1' onward is ignored, so both 'A
  computer-implemented method comprising:' and 'The computer-implemented
  method of claim 1' yield ['computer-implemented', 'method'].
  """
  dep_match = _DEP_CLAIM_RE.search(claim_text)
  if dep_match:
    claim_text = claim_text[:dep_match.start()]
  text = _LEADING_DET_RE.sub('', claim_text.strip())
  words: list[str] = []
  for raw in text.split():
    tok = raw.lower().rstrip('.,;:')
    if not tok or tok in _CLAUSE_BOUNDARY_WORDS:
      break
    words.append(tok)
    if raw[-1] in ',;:':
      break
  return words


def _class_key(word: str) -> str:
  """Normalizes a preamble noun so singular and plural forms compare equal."""
  return _CLASS_ALIASES.get(word) or _singularize(word)


def _check_claim_class(
    claim: Claim,
    claim_by_num: Mapping[int, Claim],
) -> Finding | None:
  """Flags a dependent claim whose preamble noun differs from its parent's.

  Heuristic. The head noun is the last preamble word before the claim
  reference or the first clause boundary. The claim passes when that noun
  appears anywhere in the parent preamble, so 'The method of claim 1' and 'A
  method according to claim 1' match 'A computer-implemented method'. Claims
  that refer to another claim outside the preamble (for example 'A medium
  storing instructions to perform the method of claim 1') are skipped.
  """
  if claim.parent is None or claim.parent not in claim_by_num:
    return None
  dep_match = _DEP_CLAIM_RE.search(claim.text)
  child_words = _preamble_words(claim.text)
  parent_words = _preamble_words(claim_by_num[claim.parent].text)
  if dep_match is None or not child_words or not parent_words:
    return None
  prefix = _LEADING_DET_RE.sub('', claim.text[:dep_match.start()].strip())
  if len(prefix.split()) != len(child_words):
    return None
  if _class_key(child_words[-1]) in {_class_key(w) for w in parent_words}:
    return None
  return _finding(
      'USPTO-CLM-CLASS',
      f"Claim {claim.number} preamble recites '{child_words[-1]}' but parent "
      f"claim {claim.parent} recites '{parent_words[-1]}'; a dependent claim "
      'keeps the statutory class of its parent (35 U.S.C. 112(d); MPEP '
      '608.01(n)); fix the preamble or the claim reference.',
      claim.line,
  )


def _actor_key(phrase: str) -> str | None:
  """Reduces an actor noun phrase to a comparable lowercase key.

  Keeps the words before the first clause boundary and drops a trailing
  participle, so 'server system from a client device' and 'remote server
  operated by a different party' become 'server system' and 'remote server'.
  """
  phrase = _CLAIM_REFNUM_RE.sub('', ' ' + phrase).strip()
  words: list[str] = []
  for raw in phrase.lower().split():
    tok = raw.strip('.,;:')
    if not tok or (words and tok in _CLAUSE_BOUNDARY_WORDS):
      break
    words.append(tok)
  if len(words) > 1 and words[-1].endswith(('ed', 'ing')):
    words.pop()
  if not words:
    return None
  words[-1] = _singularize(words[-1])
  return ' '.join(words)


def _check_claim_actors(claim: Claim) -> Finding | None:
  """Flags an independent claim whose steps name more than one actor.

  Heuristic. Only steps written as '<gerund>, by a/an/the <actor>, ...' are
  recognized. Two actors are distinct when their normalized noun phrases
  differ, so 'a first server' and 'a second server' count as two actors.
  """
  if claim.parent is not None:
    return None
  actors: list[str] = []
  for match in _ACTOR_STEP_RE.finditer(claim.text):
    key = _actor_key(match.group(1))
    if key and key not in actors:
      actors.append(key)
  if len(actors) < 2:
    return None
  sample = ', '.join(f"'{a}'" for a in actors[:4])
  return _finding(
      'USPTO-271-ACTORS',
      f'Claim {claim.number} steps name {len(actors)} distinct actors '
      f'({sample}); a claim that needs more than one party to perform every '
      'step risks divided infringement under 35 U.S.C. 271(a); recite all '
      'steps from the viewpoint of a single actor.',
      claim.line,
  )


def _check_claim_support(
    claims: Sequence[Claim],
    description: str,
) -> list[Finding]:
  """Flags claim head nouns that never appear in the description.

  Heuristic. Checks head nouns only, not whole phrases: 'session token' is
  treated as supported when the word 'token' appears anywhere in the
  description. Matching is case-insensitive and ignores simple singular and
  plural forms.

  Args:
    claims: Parsed claims.
    description: BRIEF SUMMARY plus DETAILED DESCRIPTION prose.

  Returns:
    At most one USPTO-112A-SUPPORT finding per claim.
  """
  tokens = set(_SPEC_TOKEN_RE.findall(description.lower()))
  if not tokens:
    return []
  known = tokens | {_singularize(tok) for tok in tokens}
  findings: list[Finding] = []
  for claim in claims:
    missing: dict[str, str] = {}
    for head in _collect_introduced_heads(claim.text):
      key = _singularize(head)
      if head in known or key in known:
        continue
      if len(head) > len(missing.get(key, '')):
        missing[key] = head
    if not missing:
      continue
    terms = [missing[key] for key in sorted(missing)]
    sample = ', '.join(f"'{t}'" for t in terms[:_SUPPORT_MAX_TERMS])
    findings.append(_finding(
        'USPTO-112A-SUPPORT',
        f'Claim {claim.number} introduces {len(terms)} term(s) not found in '
        f'BRIEF SUMMARY or DETAILED DESCRIPTION ({sample}); claim terms need '
        'clear support or antecedent basis in the description (37 CFR '
        '1.75(d)(1)) and written description under 35 U.S.C. 112(a).',
        claim.line,
    ))
  return findings


@dataclasses.dataclass(frozen=True)
class _ClaimRefInfo:
  """Parsed dependency and cross-reference metadata for a single claim.

  Attributes:
    parent: First preamble parent claim number, or None if independent.
    preamble_refs: All parent claim numbers referenced in the preamble.
    all_refs: All claim numbers referenced anywhere in the claim.
    is_multi_dependent: True if preamble references multiple claims.
    is_cumulative_multidep: True if multi-dependent reference is not
      exclusively in the alternative (violates 37 CFR 1.75(c)).
    has_body_cross_ref: True if claim body references another claim.
    has_preceding_wording: True if claim uses 'preceding claim(s)' wording.
  """

  parent: int | None
  preamble_refs: tuple[int, ...]
  all_refs: tuple[int, ...]
  is_multi_dependent: bool
  is_cumulative_multidep: bool
  has_body_cross_ref: bool = False
  has_preceding_wording: bool = False


def _extract_para_tokens(pattern: re.Pattern[str], text: str) -> list[str]:
  """Extracts bracketed paragraph numbers from a two-branch regex."""
  return [m.group(1) or m.group(2) for m in pattern.finditer(text)]


def _referenced_claim_numbers(claim_text: str) -> list[int]:
  """Extracts all claim numbers referenced in a claim-reference clause."""
  clause = _DEP_REF_CLAUSE_RE.search(claim_text)
  if not clause:
    return []
  nums: list[int] = []
  for match in _RANGE_OR_NUM_RE.finditer(clause.group(1)):
    if match.group(3) is not None:
      val = int(match.group(3))
      if val not in nums:
        nums.append(val)
    else:
      lo, hi = int(match.group(1)), int(match.group(2))
      span = range(lo, hi + 1) if lo <= hi and hi - lo <= 500 else (lo, hi)
      for val in span:
        if val not in nums:
          nums.append(val)
  return nums


def _is_body_reference(claim_text: str, ref_start: int) -> bool:
  """Reports whether a claim reference is a body cross-reference.

  A claim that begins with the definite article ('The media storing
  instructions of claim 9') depends on the claim it names, whatever stands
  before the reference. Only a claim that begins with 'A', 'An', 'One or
  more', or 'At least one' and has a transition word before the reference
  ('A medium storing instructions to perform the method of claim 1') refers
  to the other claim from its body and stays independent.

  Args:
    claim_text: Full claim text.
    ref_start: Offset of the claim reference in claim_text.
  """
  if not _INDEFINITE_START_RE.match(claim_text):
    return False
  return bool(_BODY_TRANSITION_RE.search(claim_text[:ref_start]))


def _body_cross_ref(
    refs: Sequence[int],
    preceding: bool = False,
) -> _ClaimRefInfo:
  """Builds the reference metadata of a claim with a body cross-reference."""
  return _ClaimRefInfo(
      parent=None,
      preamble_refs=(),
      all_refs=tuple(refs),
      is_multi_dependent=False,
      is_cumulative_multidep=False,
      has_body_cross_ref=True,
      has_preceding_wording=preceding,
  )


def _analyze_claim_refs(num: int, full_text: str) -> _ClaimRefInfo:
  """Classifies preamble dependency vs. body cross-reference for a claim."""
  clause = _DEP_REF_CLAUSE_RE.search(full_text)
  if clause:
    refs = tuple(_referenced_claim_numbers(full_text))
    if _is_body_reference(full_text, clause.start()):
      return _body_cross_ref(refs)
    is_multi = bool(
        _MULTI_DEP_WORDS_RE.search(clause.group(0)) or len(refs) > 1
    )
    is_cum = (
        is_multi
        and not bool(_ANY_OR_EITHER_RE.search(clause.group(0)))
        and (
            bool(_CUMULATIVE_AND_RE.search(clause.group(1)))
            or not bool(_ALTERNATIVE_OR_RE.search(clause.group(1)))
        )
    )
    return _ClaimRefInfo(
        parent=refs[0] if refs else None,
        preamble_refs=refs,
        all_refs=refs,
        is_multi_dependent=is_multi,
        is_cumulative_multidep=is_cum,
    )

  prec = _PRECEDING_CLAIM_RE.search(full_text)
  if prec:
    is_any_prec = prec.group(1) is not None
    if is_any_prec:
      refs = tuple(range(1, num)) if num > 1 else (0,)
    else:
      refs = (num - 1,) if num > 1 else (0,)
    if _is_body_reference(full_text, prec.start()):
      return _body_cross_ref(refs, preceding=True)
    return _ClaimRefInfo(
        parent=refs[0],
        preamble_refs=refs,
        all_refs=refs,
        is_multi_dependent=is_any_prec and num > 2,
        is_cumulative_multidep=False,
        has_preceding_wording=True,
    )

  dep_match = _DEP_CLAIM_RE.search(full_text)
  if dep_match:
    ref = int(dep_match.group(1))
    if _is_body_reference(full_text, dep_match.start()):
      return _body_cross_ref((ref,))
    return _ClaimRefInfo(
        parent=ref,
        preamble_refs=(ref,),
        all_refs=(ref,),
        is_multi_dependent=dep_match.group(2) is not None,
        is_cumulative_multidep=False,
    )

  return _ClaimRefInfo(
      parent=None,
      preamble_refs=(),
      all_refs=(),
      is_multi_dependent=False,
      is_cumulative_multidep=False,
  )


def _ancestor_phrases(
    start_num: int,
    claim_by_num: Mapping[int, Claim],
) -> list[tuple[str, frozenset[str]]]:
  """Collects phrases introduced along a parent chain starting at start_num."""
  phrases: list[tuple[str, frozenset[str]]] = []
  cursor: int | None = start_num
  visited: set[int] = set()
  while (
      cursor is not None
      and cursor in claim_by_num
      and cursor not in visited
  ):
    visited.add(cursor)
    parent_claim = claim_by_num[cursor]
    phrases.extend(_introduced_phrases(parent_claim.text))
    if parent_claim.parent is None:
      pw = _preamble_words(parent_claim.text)
      if pw and len(pw[-1]) > 2 and pw[-1] not in _STOP_NOUN_HEADS:
        phrases.append((pw[-1], frozenset(pw[:-1])))
    cursor = parent_claim.parent
  return phrases


def _inherited_branches(
    claim: Claim,
    preamble_refs: Sequence[int],
    claim_by_num: Mapping[int, Claim],
) -> list[list[tuple[str, frozenset[str]]]]:
  """Returns one inherited-phrase list per valid parent dependency branch."""
  if claim.parent is None:
    seeded: list[tuple[str, frozenset[str]]] = []
    pw = _preamble_words(claim.text)
    if pw and len(pw[-1]) > 2 and pw[-1] not in _STOP_NOUN_HEADS:
      seeded.append((pw[-1], frozenset(pw[:-1])))
    return [seeded]
  valid_refs = [
      r for r in preamble_refs if r < claim.number and r in claim_by_num
  ]
  if not valid_refs:
    return [[]]
  return [_ancestor_phrases(r, claim_by_num) for r in valid_refs]


def _is_inherent_property(
    words: Sequence[str],
    tail_after_det: str,
    introduced: Sequence[tuple[str, frozenset[str]]],
    class_nouns: frozenset[str],
) -> bool:
  """Checks MPEP 2173.05(e) inherent genitives such as 'the surface of X'."""
  if len(words) != 1:
    return False
  prop = words[0]
  if (
      prop not in _INHERENT_PROP_NOUNS
      and _singularize(prop) not in _INHERENT_PROP_NOUNS
  ):
    return False
  inh = _INHERENT_OF_RE.match(tail_after_det)
  if not inh:
    return False
  owner_raw = inh.group(2)
  first_tok = owner_raw.split()[0].lower().rstrip('.,;:')
  if first_tok in class_nouns or _singularize(first_tok) in class_nouns:
    return True
  owner_words = _noun_phrase_words(owner_raw)
  return bool(owner_words and _has_antecedent(owner_words, introduced))


def _resolve_markings(text: str) -> str:
  """Returns the amended claim text: additions kept, deletions removed.

  Amendment markings (37 CFR 1.121(c)(2)): '<u>added</u>' text stays
  without its tags; '~~deleted~~' and '[[deleted]]' spans are removed.
  """
  text = _CLAIM_ADDED_TAG_RE.sub('', text)
  text = _CLAIM_DELETED_RE.sub('', text)
  text = re.sub(r'\s+([,;:.])(?=\s|$)', r'\1', text)
  return ' '.join(text.split())


def _split_claim_status(text: str) -> tuple[str | None, bool, str]:
  """Splits a claim of an amended listing into status, markings, and text.

  Args:
    text: Claim text after '<number>. ', as written in the listing.

  Returns:
    Tuple of (lowercase status identifier or None, True if the text carries
    amendment markings, amended text without identifier and markings).
  """
  status = None
  match = _CLAIM_STATUS_RE.match(text)
  if match:
    status = ' '.join(re.sub(r'[-–—]', ' - ', match.group(1).lower()).split())
    status = status.replace('cancelled', 'canceled')
    text = text[match.end():]
  marked = bool(_CLAIM_MARKING_RE.search(text))
  return status, marked, _resolve_markings(text)


def _collect_raw_claims(
    claims_body: str,
    listing: bool,
) -> list[tuple[int, list[str]]]:
  """Groups the lines of a claims text by claim number.

  Args:
    claims_body: Claims text without code blocks and comments.
    listing: True to accept the aggregated statement of an amended claim
      listing, such as '2-4. (Canceled)', as one claim per number.

  Returns:
    (claim number, stripped text lines) for each claim, in document order.
  """
  raw_claims: list[tuple[int, list[str]]] = []
  current_num: int | None = None
  current_lines: list[str] = []
  for line in claims_body.splitlines():
    stripped = line.strip()
    if not stripped or _CLAIMED_IS_RE.match(stripped):
      continue
    span = _CLAIM_STATUS_RANGE_RE.match(stripped) if listing else None
    start_match = _CLAIM_START_RE.match(line)
    if (span or start_match) and current_num is not None:
      raw_claims.append((current_num, current_lines))
      current_num = None
    if span:
      lo, hi = int(span.group(1)), int(span.group(2))
      numbers = range(lo, hi + 1) if lo <= hi and hi - lo <= 500 else (lo, hi)
      raw_claims.extend((num, [span.group(3)]) for num in numbers)
    elif start_match:
      current_num = int(start_match.group(1))
      current_lines = [start_match.group(2).strip()]
    elif current_num is not None:
      current_lines.append(stripped)
  if current_num is not None:
    raw_claims.append((current_num, current_lines))
  return raw_claims


def _parse_claims(
    claims_body: str,
    region: _Region | None = None,
    listing: bool = False,
) -> tuple[Sequence[Claim], list[Finding]]:
  """Parses numbered claims from the CLAIMS section body.

  Args:
    claims_body: Claims text without code blocks and comments.
    region: Line range of the claims in the input file, used to set the
      start line of each claim; None leaves the lines unset.
    listing: True for the amended claim listing of an office-action reply
      (37 CFR 1.121(c)): a status identifier such as '(Currently Amended)'
      after the claim number is split off, and the markings are resolved to
      the amended text.

  Returns:
    Tuple of (claims, findings about the claim numbering).
  """
  findings: list[Finding] = []
  if _BRACKETED_CLAIM_RE.search(claims_body):
    findings.append(_finding(
        'USPTO-CLM-BRACKET',
        'Bracketed claim numbers ([1]) violate 37 CFR 1.75 / Patent Center '
        'DOCX rules; use static Arabic numerals with a period (1., 2., ...).',
        region.first(_BRACKETED_CLAIM_RE, group=1) if region else None,
    ))

  raw_claims = _collect_raw_claims(claims_body, listing)
  numbers = [num for num, _ in raw_claims]
  starts = region.claim_lines(numbers) if region else [None] * len(numbers)
  claims: list[Claim] = []
  for idx, (num, c_lines) in enumerate(raw_claims, start=1):
    if num != idx:
      findings.append(_finding(
          'USPTO-CLM-SEQ',
          f'Non-consecutive claim number {num} (expected {idx}).',
          starts[idx - 1],
      ))
    full_text = ' '.join(c_lines).strip()
    status, marked = None, False
    if listing:
      tag = _FOREIGN_MARK_TAG_RE.search(full_text)
      if tag:
        findings.append(_finding(
            'RESP-MARK-TAG',
            f'Claim {num} uses {tag.group(0)}; the exporter marks only '
            '<u>added</u> text and ~~deleted~~ text, so this tag would be '
            'filed as literal text without underline or strike-through '
            '(37 CFR 1.121(c)(2)).',
            starts[idx - 1],
        ))
      for deletion in _CLAIM_BRACKET_DELETION_RE.findall(full_text):
        if len(deletion) > _BRACKET_DELETION_MAX_CHARS:
          findings.append(_finding(
              'RESP-BRACKET-LEN',
              f"Claim {num} deletes '{deletion[:30]}' with double brackets; "
              'double brackets mark a deletion of five or fewer consecutive '
              'characters, and longer deleted text is struck through '
              '(~~text~~) (37 CFR 1.121(c)(2)).',
              starts[idx - 1],
          ))
          break
      bad_status = None
      if not _CLAIM_STATUS_RE.match(full_text):
        bad_status = _CLAIM_BAD_STATUS_RE.match(full_text)
      if bad_status:
        findings.append(_finding(
            'RESP-STATUS-INVALID',
            f"Claim {num} carries '({bad_status.group(1)})', which is not a "
            'status identifier of 37 CFR 1.121(c); use (Original), '
            '(Currently Amended), (Canceled), (Withdrawn), (Previously '
            'Presented), (New), or (Not Entered).',
            starts[idx - 1],
        ))
        full_text = full_text[bad_status.end():]
      status, marked, full_text = _split_claim_status(full_text)
    ref_info = _analyze_claim_refs(num, full_text)
    claims.append(
        Claim(
            number=num,
            text=full_text,
            parent=ref_info.parent,
            is_multi_dependent=ref_info.is_multi_dependent,
            line=starts[idx - 1],
            status=status,
            marked=marked,
        )
    )

  return claims, findings


def _fee_claim_count(claims: Sequence[Claim]) -> int:
  """Counts the claims for fee purposes under 37 CFR 1.75(c).

  A multiple dependent claim counts as the number of claims it refers to
  directly, and a claim that depends from it counts as that same number.
  Every other claim counts once.
  """
  counts: dict[int, int] = {}
  for claim in claims:
    info = _analyze_claim_refs(claim.number, claim.text)
    if claim.is_multi_dependent and len(info.preamble_refs) > 1:
      counts[claim.number] = len(set(info.preamble_refs))
    elif claim.parent is not None and claim.parent < claim.number:
      counts[claim.number] = counts.get(claim.parent, 1)
    else:
      counts[claim.number] = 1
  return sum(counts.values())


def _claim_set_findings(
    claims: Sequence[Claim],
    line: int | None,
) -> list[Finding]:
  """Checks the claim counts against the basic filing fee limits."""
  findings: list[Finding] = []
  indep_claims = [c for c in claims if c.parent is None]
  if len(indep_claims) > _BASIC_MAX_INDEP_CLAIMS:
    findings.append(_finding(
        'USPTO-CLM-INDEP-FEE',
        f'{len(indep_claims)} independent claims exceed the 3-claim basic '
        'fee limit (37 CFR 1.16(h)); verify surcharge is intentional.',
        line,
    ))
  fee_total = _fee_claim_count(claims)
  if fee_total > _BASIC_MAX_TOTAL_CLAIMS:
    counted = (
        '' if fee_total == len(claims) else
        f' ({len(claims)} written claims; a multiple dependent claim and '
        'each claim that depends from it count once per claim referred to, '
        '37 CFR 1.75(c))'
    )
    findings.append(_finding(
        'USPTO-CLM-TOTAL-FEE',
        f'{fee_total} total claims{counted} exceed the 20-claim basic fee '
        'limit (37 CFR 1.16(i)); verify excess-claim surcharge is '
        'intentional.',
        line,
    ))
  return findings


def _claim_format_findings(
    claim: Claim,
    seen_norm_claims: dict[str, int],
) -> list[Finding]:
  """Checks capitalization, duplicates, category, and sentence form.

  Args:
    claim: Claim to check.
    seen_norm_claims: Claim number by normalized text of the claims checked
      so far; this claim is added when its text is new.
  """
  findings: list[Finding] = []
  if claim.text and 'a' <= claim.text[0] <= 'z':
    findings.append(_finding(
        'USPTO-CLM-CAPITAL',
        f'Claim {claim.number} begins with a lowercase letter '
        f"('{claim.text[0]}'); each claim starts with a capital letter "
        '(Patent Center warning).',
        claim.line,
    ))
  norm_text = ' '.join(claim.text.lower().split())
  if norm_text in seen_norm_claims:
    findings.append(_finding(
        'USPTO-CLM-DUPLICATE',
        f'Claim {claim.number} duplicates normalized text of claim '
        f'{seen_norm_claims[norm_text]} (Patent Center warning).',
        claim.line,
    ))
  else:
    seen_norm_claims[norm_text] = claim.number

  if _CLAIM_USE_RE.match(claim.text):
    findings.append(_finding(
        'USPTO-101-USE-CLAIM',
        f"Claim {claim.number} begins with 'Use of ...', which is not a "
        'statutory USPTO claim category (35 U.S.C. 101 / MPEP 2173.05(q)); '
        "rewrite as 'A method of ...'.",
        claim.line,
    ))

  if '?' in claim.text or '!' in claim.text:
    findings.append(_finding(
        'USPTO-CLM-PUNCT',
        f'Claim {claim.number} contains question/exclamation punctuation; '
        'every USPTO claim must be a declarative single sentence.',
        claim.line,
    ))

  if not claim.text.endswith('.'):
    findings.append(_finding(
        'USPTO-CLM-PERIOD',
        f'Claim {claim.number} does not end with a terminal period.',
        claim.line,
    ))
  scrubbed = _INTERNAL_PERIOD_ABBREV_RE.sub('', claim.text[:-1])
  if '.' in scrubbed:
    findings.append(_finding(
        'USPTO-CLM-SINGLE-SENT',
        f'Claim {claim.number} contains an internal period; every USPTO '
        'claim must be a single grammatical sentence (MPEP 608.01(m)).',
        claim.line,
    ))
  return findings


def _claim_dependency_findings(
    claim: Claim,
    ref_info: _ClaimRefInfo,
    claim_by_num: Mapping[int, Claim],
    dropped: frozenset[int] = frozenset(),
) -> list[Finding]:
  """Checks the claim references: wording, multiple dependency, targets.

  Args:
    claim: Claim to check.
    ref_info: Reference metadata of the claim.
    claim_by_num: Claims that have text, by number.
    dropped: Numbers of the canceled and not-entered claims of an amended
      listing; a reference to one of them is invalid.
  """
  findings: list[Finding] = []
  if ref_info.has_preceding_wording:
    findings.append(_finding(
        'USPTO-CLM-PRECEDING-REF',
        f"Claim {claim.number} uses EPO-style 'preceding claim(s)' wording; "
        'cite explicit claim numbers in USPTO practice (37 CFR 1.75(c)).',
        claim.line,
    ))
  if ref_info.has_body_cross_ref:
    findings.append(_finding(
        'USPTO-CLM-CROSS-CLASS-REF',
        f'Claim {claim.number} references another claim in its body '
        '(EPO-style cross-category reference); US practice recites the '
        'operations in full in each independent statutory-class claim.',
        claim.line,
    ))

  if claim.is_multi_dependent:
    findings.append(_finding(
        'USPTO-CLM-MULTIDEP',
        f'Claim {claim.number} is a multiple dependent claim; it is '
        'allowed only in the alternative and carries an extra fee (37 CFR '
        '1.75(c), 1.16(j)); confirm it is intended or split it into '
        'single-dependent claims.',
        claim.line,
    ))
    if ref_info.is_cumulative_multidep:
      findings.append(_finding(
          'USPTO-CLM-MULTIDEP-CUMULATIVE',
          f'Multiple dependent claim {claim.number} does not refer to '
          'prior claims exclusively in the alternative (37 CFR 1.75(c); '
          "use 'any one of claims ...' or 'claim X or Y').",
          claim.line,
      ))
    multi_parents = [
        ref for ref in ref_info.preamble_refs
        if ref in claim_by_num and claim_by_num[ref].is_multi_dependent
    ]
    if multi_parents:
      joined = ', '.join(str(r) for r in multi_parents)
      findings.append(_finding(
          'USPTO-CLM-MULTIDEP-CHAIN',
          f'Multiple dependent claim {claim.number} references multiple '
          f'dependent claim(s) {joined} (violates 37 CFR 1.75(c) and '
          'Patent Center validator).',
          claim.line,
      ))

  bad_refs = [
      ref for ref in ref_info.all_refs
      if ref >= claim.number or ref not in claim_by_num
  ]
  if bad_refs:
    joined_bad = ', '.join(str(r) for r in bad_refs)
    gone = ', '.join(str(r) for r in bad_refs if r in dropped)
    note = f' Claim(s) {gone} are canceled or not entered.' if gone else ''
    findings.append(_finding(
        'USPTO-CLM-PARENT',
        f'Claim {claim.number} references invalid/forward parent claim(s) '
        f'{joined_bad} (must reference existing claim(s) < {claim.number}).'
        f'{note}',
        claim.line,
    ))
  return findings


def _claim_status_findings(claims: Sequence[Claim]) -> list[Finding]:
  """Checks the status identifiers of an amended claim listing.

  Applies only when at least one claim carries a status identifier. Every
  claim of such a listing needs one, and only a currently amended claim
  shows markings (37 CFR 1.121(c)).
  """
  findings: list[Finding] = []
  if not any(claim.status for claim in claims):
    return findings
  missing = [claim for claim in claims if claim.status is None]
  if missing:
    sample = ', '.join(str(claim.number) for claim in missing[:6])
    findings.append(_finding(
        'RESP-STATUS-MISSING',
        f'Claim(s) {sample} carry no status identifier but other claims '
        'do; in an amendment every claim of the listing needs one, such as '
        '(Original), (Currently Amended), (Previously Presented), or '
        '(Canceled) (37 CFR 1.121(c)).',
        missing[0].line,
    ))
  for claim in claims:
    if claim.status is None:
      continue
    label = f"'({claim.status.title()})'"
    if claim.status in _NO_TEXT_STATUSES:
      if claim.text.strip(' .') or claim.marked:
        findings.append(_finding(
            'RESP-STATUS-MARKUP',
            f'Claim {claim.number} is marked {label} but includes claim text '
            'or markings; a canceled or not-entered claim must show only the '
            'claim number and status identifier (37 CFR 1.121(c)(4)).',
            claim.line,
        ))
      continue
    amended = claim.status in _AMENDED_STATUSES
    if claim.marked and not amended:
      findings.append(_finding(
          'RESP-STATUS-MARKUP',
          f'Claim {claim.number} is marked {label} but contains amendment '
          'markings (<u>, ~~, or [[ ]]); only a currently amended claim '
          'shows markings (37 CFR 1.121(c)(2)-(3)). Change the status '
          'identifier or remove the markings.',
          claim.line,
      ))
    elif amended and not claim.marked:
      findings.append(_finding(
          'RESP-STATUS-MARKUP',
          f'Claim {claim.number} is marked {label} but contains no '
          'markings; underline the added text and strike through or '
          'double-bracket the deleted text, or change the status identifier '
          '(37 CFR 1.121(c)(2)).',
          claim.line,
      ))
  return findings


def _claim_statutory_findings(claim: Claim) -> list[Finding]:
  """Checks 35 U.S.C. 101 medium wording and 112(b) indefinite phrases."""
  findings: list[Finding] = []
  if _CRM_RE.search(claim.text) and claim.parent is None:
    if not _NON_TRANSITORY_RE.search(claim.text):
      findings.append(_finding(
          'USPTO-101-NUIJTEN',
          f'Claim {claim.number} recites a computer-readable medium without '
          "'non-transitory' (ineligible signal under 35 U.S.C. 101 / "
          'Nuijten).',
          claim.line,
      ))

  omnibus_hit = _CLAIM_OMNIBUS_RE.search(claim.text)
  if omnibus_hit:
    findings.append(_finding(
        'USPTO-112B-OMNIBUS',
        f"Claim {claim.number} references drawings or description "
        f"('{omnibus_hit.group(0)}'); claims must stand alone without "
        'omnibus/figure incorporation (35 U.S.C. 112(b); MPEP 2173.05(r)).',
        claim.line,
    ))

  for label, pattern in _FORBIDDEN_CLAIM_PHRASES:
    hit = pattern.search(claim.text)
    if hit:
      findings.append(_finding(
          'USPTO-112B-INDEF',
          f"Claim {claim.number} contains {label} ('{hit.group(0)}') "
          '(indefinite under 35 U.S.C. 112(b) / MPEP 2173.05).',
          claim.line,
      ))
  return findings


def _claim_wording_findings(claim: Claim) -> list[Finding]:
  """Checks drafting conventions: modals, Jepson, degree, nonce, numerals."""
  findings: list[Finding] = []
  modal_hit = _CLAIM_OPTIONAL_MODAL_RE.search(claim.text)
  if modal_hit:
    findings.append(_finding(
        'USPTO-CLM-OPTIONAL-MODAL',
        f"Claim {claim.number} uses permissive modal "
        f"'{modal_hit.group(0)}'; optional claim language carries no "
        'patentable weight or risks 35 U.S.C. 112(b) indefiniteness '
        '(MPEP 2173.05(d)).',
        claim.line,
    ))

  jepson_hit = _CLAIM_JEPSON_RE.search(claim.text)
  if jepson_hit:
    findings.append(_finding(
        'USPTO-CLM-JEPSON',
        f"Claim {claim.number} uses Jepson/two-part phrasing "
        f"('{jepson_hit.group(0)}'); in US practice this admits the "
        'preamble as prior art (37 CFR 1.75(e) / In re Fout).',
        claim.line,
    ))

  deg_hit = _DEGREE_CLAIM_RE.search(claim.text)
  if deg_hit:
    findings.append(_finding(
        'USPTO-112B-DEGREE',
        f"Claim {claim.number} uses term of degree '{deg_hit.group(0)}'; "
        'confirm explicit numerical/objective standard in Specification.',
        claim.line,
    ))

  trans_match = _BODY_TRANSITION_RE.search(claim.text)
  body_slice = (
      claim.text[trans_match.start():] if trans_match else claim.text
  )
  nonce_hit = (
      _MEANS_STEP_112F_RE.search(claim.text)
      or _BODY_NONCE_112F_RE.search(body_slice)
  )
  if nonce_hit:
    findings.append(_finding(
        'USPTO-112F-NONCE',
        f"Claim {claim.number} uses functional nonce phrase "
        f"'{nonce_hit.group(0)}' (may invoke 35 U.S.C. 112(f) under "
        'Williamson; replace with processor/circuit structure unless '
        'intentionally invoking 112(f)).',
        claim.line,
    ))

  if _SAID_RE.search(claim.text):
    findings.append(_finding(
        'USPTO-CLM-SAID',
        f"Claim {claim.number} uses archaic 'said'; prefer 'the'.",
        claim.line,
    ))

  refnum_hit = _CLAIM_REFNUM_RE.search(claim.text)
  if refnum_hit:
    findings.append(_finding(
        'USPTO-CLM-REFNUM',
        f'Claim {claim.number} contains parenthesized reference numeral '
        f"'{refnum_hit.group(0).strip()}'; US practice omits reference "
        'numerals from claims by default.',
        claim.line,
    ))
  return findings


def _phrase_supported(
    words: Sequence[str],
    tail_after_det: str,
    scopes: Sequence[Sequence[tuple[str, frozenset[str]]]],
    class_nouns: frozenset[str],
) -> bool:
  """Reports whether a definite phrase has support in every scope.

  Args:
    words: Words of the definite phrase, head noun last.
    tail_after_det: Claim text from the first word of the phrase onward.
    scopes: Introduced phrases visible to the phrase, one list per parent
      branch of the claim.
    class_nouns: Preamble nouns of the claim, for inherent properties.
  """
  return all(
      _has_antecedent(words, scope)
      or _is_inherent_property(words, tail_after_det, scope, class_nouns)
      for scope in scopes
  )


def _verb_split_supported(
    words: Sequence[str],
    tail_after_det: str,
    scopes: Sequence[Sequence[tuple[str, frozenset[str]]]],
    class_nouns: frozenset[str],
) -> bool:
  """Reports whether an introduced phrase is followed by a verb and object.

  In 'the temperature indicator changes color' the phrase regex yields all
  four words. When the words before a third-person verb ('changes') have an
  antecedent and at least one word follows the verb, the phrase is
  supported. A phrase that ends in the s-word ('the register snapshots')
  is left to the caller, because the s-word can be a plural head noun.
  """
  for idx in range(len(words) - 2, 0, -1):
    verb, subject = words[idx], words[idx - 1]
    if (
        len(verb) >= 4 and verb.endswith('s')
        and not verb.endswith(('ss', 'us', 'is'))
        and verb not in _INVARIANT_SINGULARS
        and _singularize(subject) == subject
        and _usable_head(subject)
        and _phrase_supported(words[:idx], tail_after_det, scopes, class_nouns)
    ):
      return True
  return False


def _claim_antecedent_finding(
    claim: Claim,
    ref_info: _ClaimRefInfo,
    claim_by_num: Mapping[int, Claim],
) -> Finding | None:
  """Flags 'the'/'said' phrases that no earlier phrase introduces.

  Heuristic. A phrase is supported when the claim, or every parent branch of
  the claim, introduces a matching phrase before it, or when it is an
  inherent property ('the surface of the screen'). When the full phrase has
  no antecedent but ends in a third-person verb ('the counter value
  satisfies a threshold'), the phrase before the verb is checked instead.
  """
  branches = _inherited_branches(claim, ref_info.preamble_refs, claim_by_num)
  pw_self = _preamble_words(claim.text)
  class_nouns = frozenset({_singularize(w) for w in pw_self} | set(pw_self))
  missing_phrases: list[str] = []
  for match in _THE_NP_RE.finditer(claim.text):
    words = _noun_phrase_words(match.group(1))
    if words is None:
      continue
    local_intro = _introduced_phrases(claim.text[:match.start()])
    tail_after_det = claim.text[match.start(1):]
    scopes = [branch + local_intro for branch in branches]
    if _phrase_supported(words, tail_after_det, scopes, class_nouns):
      continue
    subject = _without_trailing_verb(
        words, _np_follower(claim.text, match, len(words))
    )
    if subject is not None:
      if not _usable_head(subject[-1]) or _phrase_supported(
          subject, tail_after_det, scopes, class_nouns
      ):
        continue
      words = subject
    elif _verb_split_supported(words, tail_after_det, scopes, class_nouns):
      continue
    phrase = ' '.join(words)
    if phrase not in missing_phrases:
      missing_phrases.append(phrase)
  if not missing_phrases:
    return None
  sample = ', '.join(f"'the {p}'" for p in missing_phrases[:3])
  return _finding(
      'USPTO-112B-ANTECEDENT',
      f'Claim {claim.number} potential missing antecedent basis for '
      f'{sample}; verify prior introduction with a/an/one or more.',
      claim.line,
  )


def _audit_claims(
    claims: Sequence[Claim],
    line: int | None = None,
) -> list[Finding]:
  """Audits parsed claims against 37 CFR 1.75 and 35 U.S.C. 101 / 112.

  A canceled or not-entered claim of an amended listing has no text: it is
  not audited and not counted, and a reference to it is invalid.

  Args:
    claims: Parsed claims in document order.
    line: Line of the claims heading, for findings about the whole set.
  """
  if not claims:
    return [_finding(
        'USPTO-CLM-EMPTY',
        'No numbered claims (1., 2., ...) found in CLAIMS section.',
        line,
    )]

  active = [c for c in claims if c.status not in _NO_TEXT_STATUSES]
  dropped = frozenset(c.number for c in claims) - {c.number for c in active}
  claim_by_num: Mapping[int, Claim] = {c.number: c for c in active}
  findings = _claim_set_findings(active, line)
  findings.extend(_claim_status_findings(claims))
  seen_norm_claims: dict[str, int] = {}
  for claim in active:
    ref_info = _analyze_claim_refs(claim.number, claim.text)
    findings.extend(_claim_format_findings(claim, seen_norm_claims))
    findings.extend(
        _claim_dependency_findings(claim, ref_info, claim_by_num, dropped)
    )
    findings.extend(_claim_statutory_findings(claim))
    findings.extend(_claim_wording_findings(claim))
    for content_finding in (
        _check_claim_class(claim, claim_by_num),
        _check_claim_actors(claim),
        _claim_antecedent_finding(claim, ref_info, claim_by_num),
    ):
      if content_finding is not None:
        findings.append(content_finding)
  return findings


@dataclasses.dataclass(frozen=True)
class _Application:
  """Parsed application draft shared by the per-section checks.

  Attributes:
    text: Raw input text.
    sections: All heading sections in document order.
    found: Position in sections of each standard section that is present,
      keyed by label, in the order of 37 CFR 1.77(b).
    locator: Line index of the input file.
    spec_clean: Prose before the CLAIMS heading, without code and comments.
    spec_region: Line range before the CLAIMS heading.
  """

  text: str
  sections: Sequence[Section]
  found: Mapping[str, int]
  locator: _Locator
  spec_clean: str
  spec_region: _Region

  def _limit(self, pos: int) -> int | None:
    """Returns the position of the next standard section after pos."""
    return next((p for p in sorted(self.found.values()) if p > pos), None)

  def section(self, label: str) -> Section | None:
    """Returns the standard section with the given label, if present."""
    pos = self.found.get(label)
    return None if pos is None else self.sections[pos]

  def full_body(self, label: str) -> str | None:
    """Returns the cleaned body of a section with its sub-sections."""
    pos = self.found.get(label)
    if pos is None:
      return None
    return _strip_code_and_comments(
        _aggregate_section_body(self.sections, pos, limit=self._limit(pos))
    )

  def joined(self, labels: Sequence[str]) -> str:
    """Joins the full bodies of the listed sections that are present."""
    return '\n'.join(
        self.full_body(label) or '' for label in self.found if label in labels
    )

  def region(self, label: str, nested: bool = True) -> _Region | None:
    """Returns the line range of a standard section, if present."""
    pos = self.found.get(label)
    if pos is None:
      return None
    return _section_region(
        self.locator, self.sections, pos, self._limit(pos), nested
    )

  def regions(self, labels: Sequence[str]) -> list[_Region]:
    """Returns the line ranges of the listed sections that are present."""
    found = [self.region(label) for label in self.found if label in labels]
    return [region for region in found if region is not None]


def _parse_application(text: str) -> _Application:
  """Parses the sections of a USPTO application draft."""
  sections = _parse_sections(text)
  found: dict[str, int] = {}
  for label, pattern in _USPTO_ORDERED_SECTIONS:
    matched_idx = next(
        (i for i, sec in enumerate(sections) if pattern.search(sec.title)),
        None,
    )
    if matched_idx is not None:
      found[label] = matched_idx
  locator = _Locator(text)
  drawings_idx = next(
      (
          i for i, sec in enumerate(sections)
          if re.search(r'(?i)^DRAWINGS?\b', sec.title)
      ),
      None,
  )
  end_indices = [
      idx for idx in (
          found.get('CLAIMS'),
          found.get('ABSTRACT'),
          drawings_idx,
      )
      if idx is not None
  ]
  if end_indices:
    spec_hi = sections[min(end_indices)].line
    spec_portion = ''.join(text.splitlines(keepends=True)[:spec_hi - 1])
  else:
    spec_portion, spec_hi = text, None
  return _Application(
      text=text,
      sections=sections,
      found=found,
      locator=locator,
      spec_clean=_strip_code_and_comments(spec_portion),
      spec_region=_Region(locator, 1, spec_hi),
  )


def _first_color_line(text: str) -> int | None:
  """Returns the line of the first color in a Mermaid or DOT block."""
  lines: list[int] = []
  for block_re, color_re in (
      (_MERMAID_BLOCK_RE, _MERMAID_COLOR_FILL_RE),
      (_DOT_BLOCK_RE, _DOT_COLOR_RE),
  ):
    for block in block_re.finditer(text):
      hit = color_re.search(block.group('body'))
      if hit:
        lines.append(_line_of(text, block.start('body') + hit.start()))
  return min(lines, default=None)


def _check_drawing_format(app: _Application) -> list[Finding]:
  """Checks diagrams for color and the specification for image links."""
  findings: list[Finding] = []
  # Mermaid/DOT diagrams must not use color fills (37 CFR 1.84).
  color_line = _first_color_line(app.text)
  if color_line is not None:
    findings.append(_finding(
        'USPTO-184-COLOR',
        'Color fill/stroke detected in Stage 2 diagram; 37 CFR 1.84(a) '
        'requires black-and-white line art unless a color petition is filed.',
        color_line,
    ))
  if _MD_IMAGE_RE.search(app.spec_clean):
    findings.append(_finding(
        'USPTO-SPEC-EMBED-IMAGE',
        'Embedded image link in Specification; keep views on separate '
        'drawing sheets in drawings.pdf (37 CFR 1.84; Patent Center warning).',
        app.spec_region.first(_MD_IMAGE_RE),
    ))
  return findings


def _check_title(app: _Application, provisional: bool) -> list[Finding]:
  """Checks the title heading: presence, length, and wording."""
  first = app.sections[0] if app.sections else None
  first_title = ''
  title_line = first.line if first is not None else None
  if first is not None and _TITLE_SECTION_RE.match(first.title):
    body_lines = [
        ln.strip()
        for ln in _strip_code_and_comments(first.body).splitlines()
        if ln.strip() and not ln.strip().startswith('>')
    ]
    first_title = ' '.join(body_lines)
    has_title = bool(first_title)
  else:
    has_title = (
        first is not None
        and not _NON_TITLE_HEADING_RE.search(first.title)
        and 0 not in app.found.values()
    )
    if has_title and first is not None:
      first_title = first.title
  if not has_title:
    if provisional:
      return [_finding(
          'PROV-NO-TITLE',
          'No title heading before the first section; start the draft with a '
          "'# <TITLE OF THE INVENTION>' heading. The provisional cover sheet "
          'must give the title (37 CFR 1.51(c)(1)).',
      )]
    return [_finding(
        'USPTO-NO-TITLE',
        'No title heading before the first section; start the draft with a '
        "'# <TITLE OF THE INVENTION>' heading (37 CFR 1.72(a)).",
    )]
  findings: list[Finding] = []
  if len(first_title) > _TITLE_MAX_CHARS:
    findings.append(_finding(
        'USPTO-TITLE-LEN',
        f'Title is {len(first_title)} chars (exceeds 500-char limit in '
        '37 CFR 1.72(a)).',
        title_line,
    ))
  if _TITLE_BAD_PREFIX_RE.search(first_title):
    findings.append(_finding(
        'USPTO-TITLE-WORD',
        "Title begins with a word such as 'New' or 'Improved'; the "
        'Office does not treat these as part of the title (MPEP 606).',
        title_line,
    ))
  if _TITLE_GENERIC_PREFIX_RE.search(first_title):
    findings.append(_finding(
        'USPTO-GENERIC-TITLE',
        'Title begins with a generic opening such as '
        "'System and method for'; name the specific subject matter "
        'directly (37 CFR 1.72(a)).',
        title_line,
    ))
  return findings


def _check_section_layout(
    app: _Application,
    provisional: bool,
) -> list[Finding]:
  """Checks that the required sections exist and that the order is right.

  A non-provisional draft needs every 37 CFR 1.77(b) section. A provisional
  draft needs only DETAILED DESCRIPTION; a missing CLAIMS section is noted
  once as INFO and the other sections are optional.
  """
  findings: list[Finding] = []
  for label, _ in _USPTO_ORDERED_SECTIONS:
    if label in app.found:
      continue
    if not provisional:
      findings.append(_finding(
          'USPTO-SEC-MISSING',
          f"Missing required 37 CFR 1.77(b) section '{label}'.",
      ))
    elif label == _DETAIL:
      findings.append(_finding(
          'PROV-SEC-MISSING',
          f"Missing '{label}' section; a provisional application needs a "
          'written description of the invention (35 U.S.C. 111(b)(1)(A), '
          '112(a); 37 CFR 1.51(c)(2)).',
      ))
    elif label == 'CLAIMS':
      findings.append(_finding(
          'PROV-NO-CLAIMS',
          'No CLAIMS section. Claims are optional in a provisional '
          'application (35 U.S.C. 111(b)(2)), but a later non-provisional '
          'application gets the provisional filing date only for subject '
          'matter that the provisional text supports (35 U.S.C. 119(e), '
          '112(a)).',
      ))

  ordered = list(app.found.items())
  for (cur_label, cur_pos), (nxt_label, nxt_pos) in zip(ordered, ordered[1:]):
    if cur_pos > nxt_pos:
      findings.append(_finding(
          'USPTO-SEC-ORDER',
          f"Section '{cur_label}' appears after '{nxt_label}' (violates "
          '37 CFR 1.77(b) ordering).',
          app.sections[cur_pos].line,
      ))
  return findings


def _check_paragraph_numbers(app: _Application) -> list[Finding]:
  """Checks the [0001] paragraph numbers of the specification."""
  raw_brackets = _extract_para_tokens(_ANY_BRACKET_NUM_RE, app.spec_clean)
  if not raw_brackets:
    return [_finding(
        'USPTO-PARA-NONE',
        'No [0001] paragraph numbers found in Specification; the USPTO '
        'filing guide calls numbered paragraphs desirable, not required. '
        'Consider numbering the paragraphs [0001], [0002], ....',
    )]
  findings: list[Finding] = []
  located = app.spec_region.bracket_tokens()
  bad_width = [b for b in raw_brackets if len(b) != 4]
  if bad_width:
    findings.append(_finding(
        'USPTO-PARA-FORMAT',
        f'Non-4-digit paragraph number(s) ([{bad_width[0]}]); format as '
        '[0001], [0002], ....',
        next((ln for tok, ln in located if tok == bad_width[0]), None),
    ))
  nums = [int(b) for b in _extract_para_tokens(_PARA_NUM_RE, app.spec_clean)]
  for pos, actual in enumerate(nums, start=1):
    if actual == pos:
      continue
    line = None
    if len(located) == len(nums) and int(located[pos - 1][0]) == actual:
      line = located[pos - 1][1]
    findings.append(_finding(
        'USPTO-PARA-SEQ',
        'Specification paragraph numbering breaks sequence at '
        f'[{actual:04d}] (expected [{pos:04d}]).',
        line,
    ))
    break
  return findings


def _aapa_finding(
    app: _Application,
    spec_prose: str,
    spec_regions: Sequence[_Region],
) -> Finding | None:
  """Flags 'prior art' wording in a heading or in the specification."""
  titled = next((s for s in app.sections if _AAPA_RE.search(s.title)), None)
  if titled is None and not _AAPA_RE.search(
      _NON_ADMISSION_RE.sub('', spec_prose)
  ):
    return None
  if titled is not None:
    line: int | None = titled.line
  else:
    line = _first_line(spec_regions, _AAPA_RE, scrub=_NON_ADMISSION_RE)
  return _finding(
      'USPTO-AAPA',
      "'Prior art' wording in headings or specification; statements about "
      'prior art in the application can be used by the examiner as prior '
      "art. Prefer 'BACKGROUND' / 'conventional approaches'.",
      line,
  )


def _background_finding(app: _Application) -> Finding | None:
  """Flags a BACKGROUND that frames the problem as the missing solution."""
  background = app.section('BACKGROUND')
  if background is None or not _SOLUTION_AS_PROBLEM_RE.search(
      _strip_code_and_comments(background.body)
  ):
    return None
  region = app.region('BACKGROUND', nested=False)
  return _finding(
      'USPTO-BG-SOL',
      'BACKGROUND frames problem as absence of the proposed solution (R7).',
      (region.first(_SOLUTION_AS_PROBLEM_RE) if region else None)
      or background.line,
  )


def _check_spec_wording(app: _Application) -> list[Finding]:
  """Checks the specification prose for scope-limiting wording."""
  spec_prose = app.joined(_SPEC_LABELS)
  spec_regions = app.regions(_SPEC_LABELS)
  candidates = (
      _hit_finding(
          'USPTO-PROFANITY', _LIMITING_PHRASE_RE, spec_prose,
          'Phrase(s) ({sample}) in Specification; USPTO drafting guidance '
          "warns that phrases such as 'the present invention' can be used to "
          "limit claim scope. Prefer 'this specification' / 'some "
          "implementations'.",
          spec_regions, limit=3,
      ),
      _hit_finding(
          'USPTO-OBJECT-STMT', _OBJECT_STMT_RE, spec_prose,
          'Statement of object ({sample}) in Specification; prefer omitting '
          "'object of the invention' to avoid narrowing claim scope.",
          spec_regions, limit=3,
      ),
      _hit_finding(
          'USPTO-BERKHEIMER', _BERKHEIMER_RE,
          app.joined(_DESCRIPTION_LABELS),
          'Routine/conventional admission ({sample}) in Summary or Detailed '
          'Description; avoid admitting elements are conventional under '
          '35 U.S.C. 101 Step 2B (Berkheimer; MPEP 2106.05(d)).',
          app.regions(_DESCRIPTION_LABELS),
      ),
      _aapa_finding(app, spec_prose, spec_regions),
      _hit_finding(
          'USPTO-LIMITING-MODALS', _PROFANITY_CHECK_RE, spec_prose,
          'Absolute/limiting word(s) ({sample}) in Specification; confirm '
          'none characterize an embodiment feature as mandatory.',
          spec_regions,
      ),
      _background_finding(app),
  )
  return [f for f in candidates if f is not None]


def _check_detailed_description(app: _Application) -> list[Finding]:
  """Flags a DETAILED DESCRIPTION section without any prose."""
  detail_clean = app.full_body(_DETAIL)
  section = app.section(_DETAIL)
  if detail_clean is None or section is None:
    return []
  if _WORD_RE.search(_PLACEHOLDER_FILL_RE.sub('', detail_clean)):
    return []
  return [_finding(
      'USPTO-DESC-EMPTY',
      'DETAILED DESCRIPTION section is empty (35 U.S.C. 112(a) / '
      '37 CFR 1.71).',
      section.line,
  )]


def _is_quantity_followed(text: str, end: int) -> bool:
  """Reports whether a unit word follows text[:end]."""
  after = _FOLLOWING_WORD_RE.match(text[end:])
  return bool(after and after.group(1).lower() in _QUANTITY_UNIT_WORDS)


def _extract_prose_refnums(
    prose: str,
) -> tuple[dict[str, set[str]], set[str], list[str]]:
  """Extracts component nouns and reference numerals from prose.

  Args:
    prose: Cleaned specification prose (without code blocks or comments).

  Returns:
    Tuple of (numeral_nouns for 37 CFR 1.84(p)(4) collision checks,
    spec_refnums for 37 CFR 1.84(p)(5) presence checks, sample strings).
  """
  numeral_nouns: dict[str, set[str]] = {}
  spec_refnums: set[str] = set()
  samples: list[str] = []
  for match in _PAREN_REFNUM_RE.finditer(prose):
    num = match.group(1)
    spec_refnums.add(num)
    samples.append(f'({num})')
  for match in _REF_NUMERAL_PAIR_RE.finditer(prose):
    noun_raw, num = match.group(1), match.group(2)
    noun_low = noun_raw.lower()
    noun_sing = _singularize(noun_low)
    if (
        noun_low in _NON_REFNUM_PREFIX_WORDS
        or noun_sing in _NON_REFNUM_PREFIX_WORDS
        or _is_quantity_followed(prose, match.end())
    ):
      continue
    spec_refnums.add(num)
    samples.append(f'{noun_raw} {num}')
    is_acronym = noun_raw.isupper() or (
        any(ch.isupper() for ch in noun_raw[1:])
    )
    if (
        not is_acronym
        and len(noun_sing) > 2
        and noun_low not in _GENERIC_ELEMENT_WORDS
        and noun_sing not in _GENERIC_ELEMENT_WORDS
    ):
      numeral_nouns.setdefault(num, set()).add(noun_sing)
    pos = match.end()
    while True:
      cont = _REF_NUMERAL_CONT_RE.match(prose[pos:])
      if not cont or _is_quantity_followed(prose, pos + cont.end()):
        break
      spec_refnums.add(cont.group(1))
      pos += cont.end()
  return numeral_nouns, spec_refnums, samples


def _refnum_samples(prose: str) -> list[str]:
  """Lists reference numerals in prose: '(102)' and 'controller 102' forms."""
  _, _, samples = _extract_prose_refnums(prose)
  return samples


def _check_brief_description(app: _Application) -> list[Finding]:
  """Checks the brief description for grouped figures and numerals."""
  section = app.section(_BRIEF)
  region = app.region(_BRIEF, nested=False)
  if section is None or region is None:
    return []
  findings: list[Finding] = []
  brief_clean = _strip_code_and_comments(section.body)
  grouped_hit = _BRIEF_GROUPED_FIGS_RE.search(brief_clean)
  if grouped_hit:
    findings.append(_finding(
        'USPTO-BRIEF-FIG-GROUPED',
        'Brief Description groups multiple figures '
        f"('{grouped_hit.group(0)}'); list each view (e.g., FIG. 1A, "
        'FIG. 1B) separately.',
        region.first(_BRIEF_GROUPED_FIGS_RE) or section.line,
    ))
  brief_refnums = _refnum_samples(brief_clean)
  if brief_refnums:
    sample = ', '.join(brief_refnums[:3])
    findings.append(_finding(
        'USPTO-BRIEF-FIG-REFNUM',
        f'Reference numeral(s) ({sample}) in Brief Description of the '
        'Drawings; keep component numerals in Detailed Description.',
        section.line,
    ))
  return findings


def _figure_line(region: _Region | None, figure: str) -> int | None:
  """Returns the line of the first 'FIG. <figure>' in the region."""
  if region is None:
    return None
  pattern = re.compile(r'(?i)\bFIGS?\.\s*' + re.escape(figure) + r'\b')
  return region.first(pattern) or region.heading


def _extract_fig_refs(text: str) -> set[str]:
  """Extracts figure labels from FIG./FIGS. references including lists/ranges."""
  figs: set[str] = set()
  for match in _FIG_REF_SPAN_RE.finditer(text):
    plural = match.group(1)
    tokens = [tok.upper() for tok in _FIG_REF_TOKEN_RE.findall(match.group(2))]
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
    figs.update(names)
  return figs


def _check_figures(app: _Application) -> list[Finding]:
  """Cross-checks the figures of the brief and the detailed description."""
  brief = app.section(_BRIEF)
  detail_clean = app.full_body(_DETAIL)
  if brief is None or detail_clean is None:
    return []
  # 'Fig. 1' and 'FIG. 1' name the same figure; expand FIGS. lists/ranges.
  brief_figs = _extract_fig_refs(_strip_code_and_comments(brief.body))
  detail_figs = _extract_fig_refs(detail_clean)
  unmentioned = sorted(brief_figs - detail_figs)
  undeclared = sorted(detail_figs - brief_figs)
  findings: list[Finding] = []
  if brief_figs | detail_figs == {'1'}:
    findings.append(_finding(
        'USPTO-FIG-SINGLE-LABEL',
        "The draft has one figure and calls it 'FIG. 1'; a single view is "
        "not numbered and 'FIG.' does not appear on the sheet (37 CFR "
        "1.84(u)(1)). Refer to it as 'the figure' or 'the drawing', or add "
        'a second view.',
        _figure_line(app.region(_BRIEF, nested=False), '1'),
    ))
  if unmentioned:
    findings.append(_finding(
        'USPTO-FIG-UNMENTIONED',
        f"FIG. {', FIG. '.join(unmentioned)} listed in Brief Description "
        'but never discussed in Detailed Description.',
        _figure_line(app.region(_BRIEF, nested=False), unmentioned[0]),
    ))
  if undeclared:
    findings.append(_finding(
        'USPTO-FIG-UNDECLARED',
        f"FIG. {', FIG. '.join(undeclared)} referenced in Detailed "
        'Description but missing from Brief Description of the Drawings.',
        _figure_line(app.region(_DETAIL), undeclared[0]),
    ))
  return findings


def _diagram_block_numerals(block_text: str) -> set[str]:
  """Extracts drawing reference numerals from one Mermaid or DOT block."""
  cleaned = _DIAGRAM_COMMENT_RE.sub(' ', block_text)
  cleaned = _DOT_NUM_ATTR_RE.sub(' ', cleaned)
  cleaned = _CSS_NUM_ATTR_RE.sub(' ', cleaned)
  cleaned = _DIAGRAM_FIG_LABEL_RE.sub(' ', cleaned)
  found: set[str] = set()
  for match in _DRAWING_NUMERAL_RE.finditer(cleaned):
    if _is_quantity_followed(cleaned, match.end()):
      continue
    before = _PRECEDING_WORD_RE.search(cleaned[:match.start()])
    if before and before.group(1).lower() in _STANDARD_PREFIX_WORDS:
      continue
    found.add(match.group(1))
  return found


def _diagram_numeral_line(text: str, numeral: str) -> int | None:
  """Returns the line of a reference numeral inside a diagram block."""
  pattern = re.compile(r'(?<![#=0-9A-Za-z])\b' + re.escape(numeral) + r'\b')
  for block in _DIAGRAM_BLOCK_RE.finditer(text):
    body = _DIAGRAM_COMMENT_RE.sub(_keep_line_breaks, block.group('body'))
    hit = pattern.search(body)
    if hit:
      return _line_of(text, block.start('body') + hit.start())
  return None


def _check_numerals(app: _Application) -> list[Finding]:
  """Checks reference numerals in the description and in the diagrams."""
  detail_clean = app.full_body(_DETAIL)
  region = app.region(_DETAIL)
  if detail_clean is None or region is None:
    return []
  findings: list[Finding] = []
  numeral_nouns, spec_refnums, _ = _extract_prose_refnums(detail_clean)
  collisions = [
      f'{num} ({", ".join(sorted(nouns))})'
      for num, nouns in sorted(numeral_nouns.items())
      if len(nouns) > 1
  ]
  if collisions:
    findings.append(_finding(
        'USPTO-REFNUM-COLLISION',
        'Reference numeral(s) paired with multiple component head nouns '
        f'(37 CFR 1.84(p)(4)): {"; ".join(collisions[:4])}.',
        region.heading,
    ))

  diagram_nums: set[str] = set()
  for block in _DIAGRAM_BLOCK_RE.finditer(_HTML_COMMENT_RE.sub('', app.text)):
    diagram_nums.update(_diagram_block_numerals(block.group('body')))
  if not diagram_nums:
    return findings
  described_tokens = {
      m.group(1) for m in _DRAWING_NUMERAL_RE.finditer(detail_clean)
  }
  undescribed = sorted(diagram_nums - described_tokens)
  if undescribed:
    sample = ', '.join(undescribed[:6])
    findings.append(_finding(
        'USPTO-DRAWING-NUMERALS',
        f'Diagram reference numeral(s) ({sample}) never mentioned in '
        'Detailed Description (37 CFR 1.84(p)(5)).',
        _diagram_numeral_line(app.text, undescribed[0]),
    ))
  unshown = sorted(spec_refnums - diagram_nums)
  if unshown:
    sample = ', '.join(unshown[:6])
    findings.append(_finding(
        'USPTO-DRAWING-NUMERALS',
        f'Detailed Description reference numeral(s) ({sample}) missing '
        'from diagram blocks (37 CFR 1.84(p)(5)).',
        region.first(re.compile(r'\b' + re.escape(unshown[0]) + r'\b')),
    ))
  return findings


def _check_claims_text(
    claims_clean: str,
    description: str | None,
    region: _Region,
    listing: bool = False,
) -> list[Finding]:
  """Parses and audits the text of a CLAIMS section or of a claims file.

  Args:
    claims_clean: Claims text without code blocks and comments.
    description: Description prose for the support check; None skips the
      check.
    region: Line range that holds the claims.
    listing: True to accept the status identifiers and markings of an
      amended claim listing (see _parse_claims).
  """
  findings: list[Finding] = []
  if _ANY_BRACKET_NUM_RE.search(
      claims_clean
  ) and not _BRACKETED_CLAIM_RE.search(claims_clean):
    tokens = region.bracket_tokens()
    findings.append(_finding(
        'USPTO-CLM-PARANUM',
        'Remove [00NN] specification paragraph numbers from CLAIMS section.',
        tokens[0][1] if tokens else region.heading,
    ))
  parsed_claims, parse_findings = _parse_claims(claims_clean, region, listing)
  findings.extend(parse_findings)
  findings.extend(_audit_claims(parsed_claims, region.heading))
  if description is not None:
    findings.extend(_check_claim_support(parsed_claims, description))
  return findings


def _check_claims_section(app: _Application) -> list[Finding]:
  """Audits the CLAIMS section of an application draft, if present."""
  section = app.section('CLAIMS')
  region = app.region('CLAIMS', nested=False)
  if section is None or region is None:
    return []
  return _check_claims_text(
      _strip_code_and_comments(section.body),
      app.joined(_DESCRIPTION_LABELS),
      region,
  )


def _abstract_length_finding(count: int, line: int) -> Finding:
  """Builds the finding for the word count of the abstract."""
  if not count:
    return _finding(
        'USPTO-ABS-EMPTY',
        'Abstract section is empty; 37 CFR 1.72(b) requires a narrative '
        'abstract of <= 150 words.',
        line,
    )
  if count > _ABSTRACT_MAX_WORDS:
    return _finding(
        'USPTO-ABS-LEN',
        f'Abstract is {count} words; 37 CFR 1.72(b) says "preferably not '
        'exceeding 150 words", and Patent Center warns above 150. Shorten '
        'it, or record why the longer abstract stays.',
        line,
    )
  if count < _ABSTRACT_MIN_WORDS:
    return _finding(
        'USPTO-ABS-SHORT',
        f'Abstract is only {count} words (aim for 90-135 words).',
        line,
    )
  return _finding(
      'USPTO-ABS-OK',
      f'Abstract word count: {count} / {_ABSTRACT_MAX_WORDS} words.',
      line,
  )


def _check_abstract(
    app: _Application,
    provisional: bool = False,
) -> list[Finding]:
  """Checks the abstract: numbering, paragraphs, length, and wording."""
  section = app.section('ABSTRACT')
  region = app.region('ABSTRACT', nested=False)
  if section is None or region is None:
    return []
  findings: list[Finding] = []
  abs_clean = _strip_code_and_comments(section.body).strip()
  if _ANY_BRACKET_NUM_RE.search(abs_clean):
    tokens = region.bracket_tokens()
    findings.append(_finding(
        'USPTO-ABS-PARANUM',
        'Remove [00NN] paragraph number from ABSTRACT OF THE DISCLOSURE.',
        tokens[0][1] if tokens else section.line,
    ))
  paragraphs = [
      p.strip() for p in re.split(r'\n\s*\n', abs_clean) if p.strip()
  ]
  if len(paragraphs) > 1:
    findings.append(_finding(
        'USPTO-ABS-MULTIPARA',
        f'Abstract has {len(paragraphs)} paragraphs; the abstract is '
        'generally limited to a single paragraph (37 CFR 1.72(b)).',
        section.line,
    ))
  words = _WORD_RE.findall(_PLACEHOLDER_FILL_RE.sub('', abs_clean))
  length = _abstract_length_finding(len(words), section.line)
  # The abstract is optional in a provisional; its length is not reported.
  if not (provisional and length.code == 'USPTO-ABS-LEN'):
    findings.append(length)
  abs_bad = _ABSTRACT_FORBIDDEN_RE.findall(abs_clean)
  if abs_bad:
    sample = ', '.join(sorted({w.lower() for w in abs_bad}))
    findings.append(_finding(
        'USPTO-ABS-LEGALESE',
        f'Abstract contains claim wording ({sample}); legal phraseology '
        "such as 'means' and 'said' should be avoided in the abstract "
        '(MPEP 608.01(b)).',
        region.first(_ABSTRACT_FORBIDDEN_RE) or section.line,
    ))
  abs_refnums = _refnum_samples(abs_clean)
  if abs_refnums:
    sample = ', '.join(abs_refnums[:3])
    findings.append(_finding(
        'USPTO-ABS-REFNUM',
        f'Reference numeral(s) ({sample}) in Abstract; US practice omits '
        'reference numerals from the abstract (WM p. 121).',
        section.line,
    ))
  return findings


_ORDINAL_WORDS = (
    'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh',
    'eighth',
)
_DIAGRAM_FENCE_RE = re.compile(r'(?ms)^```(?:mermaid|dot|graphviz)\b(.*?)^```')
_DIAGRAM_LABEL_RE = re.compile(
    r'\[\[?"?([^\]"]+)"?\]?\]|\(\(?"?([^)"]+)"?\)?\)|\{"?([^}"]+)"?\}'
    r'|label\s*=\s*"([^"]+)"'
)
_ORDINAL_LABEL_RE = re.compile(
    r'(?i)^(' + '|'.join(_ORDINAL_WORDS) + r')\s+([a-z][a-z -]*?)\s*\d*[a-z]?$'
)


def _figure_ordinal_families(text: str) -> dict[str, set[str]]:
  """Maps a noun ('sequence value') to the ordinals its figure labels use.

  Only a label of the form 'First Header 302' counts: an ordinal, a noun
  phrase, and an optional reference numeral.
  """
  families: dict[str, set[str]] = {}
  for block in _DIAGRAM_FENCE_RE.findall(text):
    for groups in _DIAGRAM_LABEL_RE.findall(block):
      label = next((g for g in groups if g), '')
      label = re.sub(r'(?i)<br\s*/?>|\\n', ' ', label)
      match = _ORDINAL_LABEL_RE.match(' '.join(label.split()))
      if match:
        noun = match.group(2).lower().strip()
        families.setdefault(noun, set()).add(match.group(1).lower())
  return families


def _check_claimed_ordinals(app: _Application) -> list[Finding]:
  """Flags a claimed ordinal element that no figure labels.

  Conservative: a noun is checked only when the figures already label it
  with at least one ordinal ('First Header 302', 'Second Header 312'), so a
  claim that adds 'a third header' is expected in a figure as well.
  """
  section = app.section('CLAIMS')
  region = app.region('CLAIMS', nested=False)
  if section is None or region is None:
    return []
  claims = _strip_code_and_comments(section.body).lower()
  missing: list[str] = []
  for noun, shown in sorted(_figure_ordinal_families(app.text).items()):
    pattern = re.compile(
        r'\b(' + '|'.join(_ORDINAL_WORDS) + r')\s+' + re.escape(noun) + r'\b'
    )
    for ordinal in sorted(set(pattern.findall(claims)) - shown):
      missing.append(f'{ordinal} {noun}')
  if not missing:
    return []
  sample = ', '.join(f"'{m}'" for m in missing[:3])
  first = re.compile(r'(?i)\b' + re.escape(missing[0]) + r'\b')
  return [_finding(
      'USPTO-FIG-ORDINAL',
      f'The claims recite {sample}, but the figures label only other '
      'ordinals of the same element; the drawings must show every feature '
      'specified in the claims (37 CFR 1.83(a)). Add the element to a '
      'figure, or confirm that an existing view shows it.',
      region.first(first) or section.line,
  )]


def _lint_application(
    text: str,
    provisional: bool = False,
) -> Sequence[Finding]:
  """Validates a Stage 2 USPTO Patent Application draft.

  Args:
    text: Raw Markdown text of the draft.
    provisional: True for a provisional application (37 CFR 1.53(c)), which
      needs only a title heading and a DETAILED DESCRIPTION. Every section
      that is present gets the same checks as in a non-provisional draft.
  """
  app = _parse_application(text)
  findings = _check_universal(
      text, app.spec_clean, _Region(app.locator), (app.spec_region,)
  )
  findings.extend(_filing_marker_findings(text, _Region(app.locator)))
  sent_finding = _check_prose_sentence_length(app.spec_clean, 'Specification')
  if sent_finding is not None:
    findings.append(sent_finding)
  findings.extend(_check_drawing_format(app))
  findings.extend(_check_title(app, provisional))
  findings.extend(_check_section_layout(app, provisional))
  for check in (
      _check_paragraph_numbers,
      _check_spec_wording,
      _check_detailed_description,
      _check_brief_description,
      _check_figures,
      _check_numerals,
      _check_claims_section,
  ):
    findings.extend(check(app))
  findings.extend(_check_abstract(app, provisional))
  if not provisional:
    findings.extend(_check_claimed_ordinals(app))
  return findings


def _lint_claims_only(text: str) -> Sequence[Finding]:
  """Audits a claims-only draft that has no specification.

  The input is a list of numbered claims, with or without a '# CLAIMS'
  heading or a 'What is claimed is:' line. Missing sections are not
  reported, and support in the description cannot be checked. The amended
  claim listing of an office-action reply is accepted: status identifiers
  such as '(Currently Amended)' are split off and checked, and the audits
  run on the amended text ('<u>added</u>' kept, '~~deleted~~' and
  '[[deleted]]' removed).
  """
  locator = _Locator(text)
  whole = _Region(locator)
  findings = _check_universal(text, '', whole, ())
  findings.extend(_filing_marker_findings(text, whole))
  sections = _parse_sections(text)
  claims_idx = next(
      (
          i for i, sec in enumerate(sections)
          if _CLAIMS_SECTION_TITLE_RE.search(sec.title)
      ),
      None,
  )
  if claims_idx is not None:
    body = _aggregate_section_body(sections, claims_idx)
    region = _section_region(locator, sections, claims_idx)
  else:
    body = _HEADING_RE.sub('', _HTML_COMMENT_RE.sub('', text))
    region = whole
  findings.extend(_check_claims_text(
      _strip_code_and_comments(body), None, region, listing=True
  ))
  findings.append(_finding(
      'CLM-NO-SPEC',
      'Claims-only audit: support for the claim terms in the description '
      'was not checked (37 CFR 1.75(d)(1)); lint the full application in '
      'uspto mode before filing.',
  ))
  return findings


def lint_document(
    path: pathlib.Path,
    mode: str,
    independent: bool,
) -> tuple[str, Sequence[Finding]]:
  """Reads and lints a disclosure, working note, application, or claim set.

  Args:
    path: Path to the Markdown draft file.
    mode: 'auto', 'disclosure', 'working-note', 'uspto', 'provisional', or
      'claims'. 'auto' resolves to disclosure, working-note, or uspto only.
    independent: True if independent/counsel-directed search mode is active.

  Returns:
    Tuple of (resolved_mode, sequence_of_findings).
  """
  # utf-8-sig drops a byte-order mark, as the exporter and the drawings
  # builder do. A '\\newpage' line is a page-break marker for the exporter,
  # not text: blank it and keep the line numbers.
  text = _PAGE_BREAK_CMD_RE.sub('', path.read_text(encoding='utf-8-sig'))
  resolved_mode = _detect_mode(text) if mode == 'auto' else mode
  if resolved_mode == 'uspto':
    return resolved_mode, _lint_application(text)
  if resolved_mode == 'provisional':
    return resolved_mode, _lint_application(text, provisional=True)
  if resolved_mode == 'claims':
    return resolved_mode, _lint_claims_only(text)
  if resolved_mode == 'working-note':
    return resolved_mode, _lint_working_note(text, independent=independent)
  return resolved_mode, _lint_disclosure(text, independent=independent)


def _format_output(
    path: pathlib.Path,
    resolved_mode: str,
    findings: Sequence[Finding],
    as_json: bool,
) -> str:
  """Formats findings as human-readable lines or JSON."""
  blocking = sum(1 for f in findings if f.severity == 'BLOCKING')
  checks = sum(1 for f in findings if f.severity == 'CHECK')
  if as_json:
    payload = {
        'file': str(path),
        'mode': resolved_mode,
        'blocking_count': blocking,
        'check_count': checks,
        'findings': [dataclasses.asdict(f) for f in findings],
    }
    return json.dumps(payload, indent=2)

  lines = [
      f'patent_lint ({resolved_mode}): {path.name} -> '
      f'{blocking} BLOCKING, {checks} CHECK'
  ]
  for finding in findings:
    where = '' if finding.line is None else f' L{finding.line}'
    lines.append(
        f'  [{finding.severity}] {finding.code}{where}: {finding.message}'
    )
  return '\n'.join(lines)


def _format_rules(as_json: bool) -> str:
  """Formats the rule catalog, one rule per line, or as a JSON list."""
  if as_json:
    return json.dumps(
        [
            {'code': code, **dataclasses.asdict(rule)}
            for code, rule in _RULES.items()
        ],
        indent=2,
    )
  width = max(len(code) for code in _RULES)
  return '\n'.join(
      f'{code:<{width}}  {rule.severity:<8}  {rule.topic:<13}  '
      f'{rule.description}'
      for code, rule in _RULES.items()
  )


def _build_parser() -> argparse.ArgumentParser:
  """Builds the command-line argument parser."""
  parser = argparse.ArgumentParser(
      description='Lint Stage 1 Invention Disclosures and Stage 2 USPTO drafts.'
  )
  parser.add_argument(
      'file',
      nargs='?',
      type=pathlib.Path,
      help='Markdown draft to lint (not needed with --list-rules).',
  )
  parser.add_argument(
      '--mode',
      choices=_MODES,
      default='auto',
      help=(
          'Validation profile: ' + ', '.join(_MODES) + ' (default: auto). '
          'auto picks disclosure, working-note, or uspto; select provisional '
          '(only a title and DETAILED DESCRIPTION are required) and claims '
          '(claims-only audit) explicitly.'
      ),
  )
  parser.add_argument(
      '--independent',
      action='store_true',
      help='Allow patent citations in Stage 1 (independent/counsel mode).',
  )
  parser.add_argument(
      '--strict',
      action='store_true',
      help='Exit 1 on CHECK warnings in addition to BLOCKING errors.',
  )
  parser.add_argument(
      '--json',
      action='store_true',
      help='Emit machine-readable JSON output.',
  )
  parser.add_argument(
      '--list-rules',
      action='store_true',
      help=(
          'Print every rule code with its default severity, topic, and '
          'description, then exit (combine with --json for a list).'
      ),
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
    resolved_mode, findings = lint_document(
        args.file, mode=args.mode, independent=args.independent
    )
  except OSError as err:
    print(f'Error reading {args.file}: {err}', file=sys.stderr)
    return 2
  except UnicodeDecodeError as err:
    print(
        f'Error reading {args.file}: not valid UTF-8 ({err}); save the file '
        'as UTF-8 and run again.',
        file=sys.stderr,
    )
    return 2

  print(_format_output(args.file, resolved_mode, findings, as_json=args.json))
  has_blocking = any(f.severity == 'BLOCKING' for f in findings)
  has_check = any(f.severity == 'CHECK' for f in findings)
  if has_blocking or (args.strict and has_check):
    return 1
  return 0


if __name__ == '__main__':
  sys.exit(main())
