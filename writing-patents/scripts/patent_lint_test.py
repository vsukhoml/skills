#!/usr/bin/env -S python3 -P -B
"""Regression tests for patent_lint.py.

Run from any working directory:
  <path>/patent_lint_test.py -v
"""

from __future__ import annotations

from collections.abc import Sequence
import contextlib
import dataclasses
import io
import itertools
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
# Keep the skill directory free of __pycache__ when the tests run.
sys.dont_write_bytecode = True

import patent_lint  # pylint: disable=wrong-import-position

_TITLE = 'DIFFERENTIAL CHECKPOINT HANDOFF BETWEEN EXECUTION HARNESSES'

_SPEC = """\
# BACKGROUND

[0001] Long-running automated tasks are often executed by an execution
harness that keeps an execution graph in volatile memory. When a task moves
to another harness, conventional approaches serialize the whole graph and
evaluate every node again, which wastes compute time.

# BRIEF SUMMARY

[0002] This specification describes a method, a system, and a non-transitory
computer-readable medium for handing a task from a first execution harness to
a second execution harness. An orchestration controller receives a handoff
trigger and computes a differential checkpoint. The system includes one or
more processors and one or more memories storing instructions for the
operations.

# BRIEF DESCRIPTION OF THE DRAWINGS

[0003] FIG. 1 is a block diagram of an example system.

[0004] FIG. 2 is a flowchart of an example handoff process.

# DETAILED DESCRIPTION

[0005] FIG. 1 shows an orchestration controller 102 coupled to a first
execution harness 104 and a second execution harness 106. The first execution
harness 104 maintains an execution graph 108 in volatile memory. Each node of
the execution graph 108 stores a payload.

[0006] FIG. 2 shows an example process. The orchestration controller 102
receives a handoff trigger. The orchestration controller 102 computes a
differential checkpoint that encodes the modified nodes relative to a
baseline digest. In some implementations, the orchestration controller 102
hashes the payloads of the modified nodes into a Merkle subtree digest.

[0007] The orchestration controller 102 instantiates the second execution
harness 106 from the differential checkpoint. The second execution harness
106 reuses the unmodified nodes and does not evaluate them again.
"""

_CLAIM_1_PREAMBLE = '1. A computer-implemented method comprising:'
_CLAIM_2_PREAMBLE = '2. The computer-implemented method of claim 1,'
_CLAIM_4_PREAMBLE = '4. A non-transitory computer-readable medium storing'

_STEPS = """\
receiving a handoff trigger during execution of a first execution harness
maintaining an execution graph in volatile memory;
computing a differential checkpoint encoding one or more modified nodes of
the execution graph relative to a baseline digest; and
instantiating a second execution harness from the differential checkpoint
without re-evaluating unmodified nodes of the execution graph."""

_CLAIMS = f"""\
{_CLAIM_1_PREAMBLE}
receiving, by an orchestration controller, a handoff trigger during execution
of a first execution harness maintaining an execution graph in volatile
memory;
computing, by the orchestration controller, a differential checkpoint
encoding one or more modified nodes of the execution graph relative to a
baseline digest; and
instantiating, by the orchestration controller, a second execution harness
from the differential checkpoint without re-evaluating unmodified nodes of
the execution graph.

{_CLAIM_2_PREAMBLE} wherein computing the
differential checkpoint comprises hashing payloads of the one or more
modified nodes into a Merkle subtree digest.

3. A system comprising:
one or more processors; and
one or more memories storing instructions that, when executed by the one or
more processors, cause the system to perform operations comprising:
{_STEPS}

{_CLAIM_4_PREAMBLE}
instructions that, when executed by one or more processors, cause the one or
more processors to perform operations comprising:
{_STEPS}
"""

_ABSTRACT = """\
An orchestration controller receives a handoff trigger while a first
execution harness runs a task and maintains an execution graph in volatile
memory. The orchestration controller computes a differential checkpoint that
encodes the nodes of the execution graph that changed relative to a baseline
digest. The orchestration controller then instantiates a second execution
harness from the differential checkpoint. The second execution harness
reuses the nodes that did not change, so the task continues without
evaluating those nodes again.
"""

# A document in the format of the USPTO format sample: FIELD and SUMMARY
# headings, 'CLAIMS:', no paragraph numbers, 'Fig.' in the brief description
# and 'FIG.' in the detailed description, 'A device according to claim N'.
_SAMPLE_CLAIMS = """\
1. A device comprising an operating face, wherein at least a substantial
portion of the front face has a concave shape.

2. A device according to claim 1, wherein the front face has a first extent
and a second extend and the operating face is concave in at least one of the
extends.

3. A device according to claim 2, wherein in the first extend is larger than
the second extend and wherein the front face is concave in the direction of
the second extend.

4. A device according to claim 3, wherein the front face is a retracted
surface that extends from edges of the front face that are substantially
disposed in the direction of the first extend.

5. A device according to claim 1, wherein the housing of the device comprises
a curved panel with a concave front face and a convex rear face.

6. A device according to claim 1, wherein the front face is an operating
face.

7. A device according to claim 1, wherein the operating face comprises
elements of a user interface.

8. A device according to claim 1, wherein the operating face includes a
display screen, and wherein the surface of the display screen is concave.

9. A device according to claim 8, wherein the surface of the display screen
has a curvature that substantially matches the curvature of the front panel.

10. A device according to claim 6, wherein the operating face includes a
touch pad or touch screen, and wherein the surface of the touch pad or the
touch screen is concave.
"""

_SAMPLE_DOC = f"""\
# DEVICE WITH RETRACTED FRONT FACE

# FIELD

The present application relates to handheld devices, and in particular to the
shape of the housing of a handheld device.

# BACKGROUND

Handheld devices commonly have a flat front face that carries a display
screen. A flat front face touches the surface on which the device is placed
face down, so the display screen can be scratched.

# SUMMARY

The present invention provides a device in which at least a substantial
portion of the front face has a concave shape. The front face can be an
operating face that carries elements of a user interface.

# BRIEF DESCRIPTION OF THE DRAWINGS

Fig. 1 is a perspective view of a device.

Fig. 2 is a side view of the device of Fig. 1.

Fig. 3 is a cross-sectional view of the device of Fig. 1.

# DETAILED DESCRIPTION

FIG. 1 shows a device 200 with a housing 201. The housing 201 has a front
face 210 and a rear face 220. The front face 210 is an operating face that
includes a display screen 230 and a touch pad 240.

FIG. 2 shows that the front face 210 has a first extent along the length of
the housing 201 and a second extent along the width of the housing 201. The
front face 210 is concave in the direction of the second extent.

FIG. 3 shows a curved panel 250 that forms the housing 201. The curved panel
250 has a concave front face 210 and a convex rear face 220. The surface of
the display screen 230 has a curvature that matches the curvature of the
curved panel 250.

# CLAIMS:

{_SAMPLE_CLAIMS}
# ABSTRACT

A device has a housing with a front face and a rear face. At least a
substantial portion of the front face has a concave shape, so the front face
is retracted relative to its edges. The front face can be an operating face
that carries a display screen, a touch pad, or other elements of a user
interface. The surface of the display screen follows the curvature of the
front face. When the device lies face down, the edges of the front face
support the device and the display screen does not touch the supporting
surface.
"""

_DETAILS = """\
The invention moves a running task from one execution harness to another
without evaluating the whole execution graph again. An orchestration
controller decides when to move the task and what state to carry over.

### Architecture

```mermaid
flowchart LR
  C[Orchestration controller] --> H1[First execution harness]
  C --> H2[Second execution harness]
  H1 --> G[Execution graph]
```

The orchestration controller runs outside both harnesses. The first execution
harness holds the execution graph in volatile memory. Each node of the graph
stores a payload and a digest of that payload. The controller keeps a
baseline digest for the graph, which it recorded when the first harness
started or when the previous checkpoint was taken. The controller can read
node digests from the first harness over a local interface. It can start the
second harness on the same host or on a different host. Both harnesses can
read a shared baseline store that holds the payloads of the baseline graph.

### Operation

```mermaid
flowchart TD
  T[Handoff trigger] --> D[Compare node digests]
  D --> K[Build differential checkpoint]
  K --> S[Start second harness]
```

The controller receives a handoff trigger. Examples of a trigger are a memory
limit, a planned host restart, and a request from an operator. The controller
compares each node digest with the baseline digest and marks the nodes that
changed. It then builds a differential checkpoint that contains only the
payloads of the changed nodes and a Merkle subtree digest that covers them.
The controller starts the second harness and gives it the differential
checkpoint. The second harness loads the unchanged nodes from the shared
baseline store and applies the changed payloads. It verifies the Merkle
subtree digest before it continues the task. If verification fails, the
controller leaves the task on the first harness and reports the failure.

### Alternatives

In one alternative, the first harness computes the differential checkpoint
itself and the controller only forwards it. In another alternative, the
baseline digest is a rolling hash instead of a Merkle root. A rolling hash
lowers the cost of each comparison but does not locate the changed nodes. In
a third alternative, the controller compresses the changed payloads before it
sends them. In each alternative the second harness does not evaluate the
unchanged nodes again. The amount of data moved grows with the number of
changed nodes instead of the size of the whole graph.
"""

_TWO_DIAGRAMS = """\
```mermaid
flowchart LR
  A[Controller] --> B[Harness]
```

```mermaid
flowchart TD
  A[Trigger] --> B[Checkpoint]
```
"""

_RELATED_TECHNOLOGY = """\
Process checkpoint tools save the whole memory image of a process. Workflow
engines store the result of each completed step in a database and replay the
workflow history after a restart."""

# A realistic 12-claim hardware application that is written to be clean:
# method, apparatus, and media claims, finite verbs after definite phrases
# ('the counter value satisfies'), 'about' as a preposition, and a dependent
# media claim with 'storing' before its claim reference.
_HW_SPEC = """\
# RETENTION-BACKED ROLLBACK COUNTER FOR A SECURITY CONTROLLER

# BACKGROUND

[0001] A security controller stores a rollback counter in flash memory. Flash
writes are slow and wear the memory cells.

# BRIEF SUMMARY

[0002] This specification describes a security controller that includes a
processor, a retention register, a flash memory, and a monotonic counter. The
controller stores information about the device in the flash memory. A
non-transitory computer-readable medium stores instructions for one or more
processors. A system 100a includes the controller.

# BRIEF DESCRIPTION OF THE DRAWINGS

[0003] FIG. 1 is a block diagram of an example system. FIG. 2 is a timing
diagram of the example system.

# DETAILED DESCRIPTION

[0004] FIG. 1 shows a security controller 102 with a processor 104, a
retention register 106, and a flash memory 108. The processor 104 reads a
counter value from the retention register 106 in response to a reset signal.
The processor 104 compares the counter value with a threshold, derives a
first key and a second key from a device secret, and writes the counter value
to the flash memory 108 when a power-loss indicator is asserted. Each memory
cell of a plurality of memory cells stores one bit. The device secret is held
in a key ladder. A host device sends a command to the controller. FIG. 2
shows the timing of the reset signal.
"""

_HW_CLAIMS = """\
1. A method performed by a security controller, the method comprising:
reading, by a processor of the security controller and in response to a reset
signal, a counter value from a retention register;
determining that the counter value satisfies a threshold;
responsive to determining that the counter value satisfies the threshold,
deriving a first key and a second key from a device secret; and
writing the counter value to a flash memory when a power-loss indicator is
asserted.

2. The method of claim 1, wherein the flash memory comprises a plurality of
memory cells, and wherein each memory cell of the plurality of memory cells
stores one bit.

3. The method of claim 2, further comprising storing information about the
security controller in the flash memory.

4. The method of claim 1, wherein the first key is different from the second
key.

5. The method of claim 1, wherein deriving the first key comprises using a
key ladder that holds the device secret.

6. The method of claim 1, further comprising receiving a command from a host
device, wherein the reading is performed before the command is received.

7. A security controller comprising:
a retention register;
a flash memory; and
a processor configured to perform operations comprising:
reading, in response to a reset signal, a counter value from the retention
register;
determining that the counter value satisfies a threshold; and
writing the counter value to the flash memory.

8. The security controller of claim 7, wherein the processor is further
configured to derive at least one of a first key or a second key from a
device secret.

9. One or more non-transitory computer-readable media storing instructions
that, when executed by one or more processors of a security controller, cause
the one or more processors to perform operations comprising:
reading a counter value from a retention register; and
writing the counter value to a flash memory.

10. The one or more non-transitory computer-readable media of claim 9,
wherein the operations further comprise determining that the counter value
satisfies a threshold.

11. The non-transitory computer-readable media storing instructions of
claim 9, wherein the counter value is a monotonic counter.

12. The method of claim 1, wherein the threshold is 2.5 volts.
"""

_HW_ABSTRACT = """\
A security controller reads a counter value from a retention register in
response to a reset signal and determines that the counter value satisfies a
threshold. The controller then derives a first key and a second key from a
device secret. The controller writes the counter value to a flash memory when
a power-loss indicator is asserted, so the flash memory is written less often
and the memory cells wear more slowly than with a write on every update.
"""

_HW_PARENTS = [None, 1, 2, 1, 1, 1, None, 7, None, 9, 9, 1]


def _hw_doc(
    spec: str = _HW_SPEC,
    claims: str = _HW_CLAIMS,
    abstract: str = _HW_ABSTRACT,
) -> str:
  """Builds the hardware application draft from the given parts."""
  return (
      f'{spec}\n# CLAIMS\n\n{claims}\n'
      f'# ABSTRACT OF THE DISCLOSURE\n\n{abstract}'
  )


def _hw_method_claim(steps: str) -> str:
  """Builds a one-claim CLAIMS body for the hardware application."""
  return f'1. A method comprising:\n{steps}\n'


def _line_with(text: str, needle: str) -> int:
  """Returns the 1-based line of the single occurrence of needle in text."""
  if text.count(needle) != 1:
    raise AssertionError(f'expected exactly one {needle!r} in the text')
  return text.count('\n', 0, text.index(needle)) + 1


def _hw_listing() -> str:
  """Builds the amended claim listing of an office-action reply.

  Every claim of _HW_CLAIMS gets a status identifier; claim 1 and claim 8
  carry markings whose amended text equals the original claim, claim 3 is
  canceled, and claim 11 is not entered.
  """
  swaps = (
      ('1. A method performed', '1. (Currently Amended) A method performed'),
      (
          'signal, a counter value from a retention register;',
          'signal, a counter value from a ~~volatile~~ <u>retention</u> '
          'register[[s]];',
      ),
      ('\n2. The method of claim 1', '\n2. (Original) The method of claim 1'),
      (
          '3. The method of claim 2, further comprising storing information '
          'about the\nsecurity controller in the flash memory.',
          '3. (Canceled)',
      ),
      ('4. The method', '4. (Previously Presented) The method'),
      ('5. The method', '5. (Original) The method'),
      ('6. The method', '6. (New) The method'),
      ('7. A security controller', '7. (Withdrawn) A security controller'),
      (
          '8. The security controller of claim 7, wherein the processor is '
          'further',
          '8. (Withdrawn - Currently Amended) The security controller of '
          'claim 7, wherein the processor is <u>further</u>',
      ),
      ('9. One or more', '9. (Original) One or more'),
      ('10. The one or more', '10. (Previously presented) The one or more'),
      (
          '11. The non-transitory computer-readable media storing '
          'instructions of\nclaim 9, wherein the counter value is a '
          'monotonic counter.',
          '11. (Not Entered)',
      ),
      ('12. The method', '12. (Original) The method'),
  )
  listing = _HW_CLAIMS
  for old, new in swaps:
    listing = _swap(listing, old, new)
  return listing


def _swap(text: str, old: str, new: str) -> str:
  """Replaces the single occurrence of old, failing if it is not unique."""
  if text.count(old) != 1:
    raise AssertionError(f'expected exactly one {old!r} in the fixture')
  return text.replace(old, new)


def _words(count: int) -> str:
  """Returns a sentence of exactly count words drawn from the abstract."""
  source = [w.strip('.,') for w in _ABSTRACT.split()]
  return ' '.join(itertools.islice(itertools.cycle(source), count)) + '.'


def _uspto_doc(
    title: str = _TITLE,
    spec: str = _SPEC,
    claims: str = _CLAIMS,
    abstract: str = _ABSTRACT,
) -> str:
  """Builds a USPTO application draft from the given parts."""
  return (
      f'# {title}\n\n{spec}\n# CLAIMS\n\n{claims}\n'
      f'# ABSTRACT OF THE DISCLOSURE\n\n{abstract}'
  )


def _method_claim(steps: str) -> str:
  """Builds a one-claim CLAIMS body from the given method steps."""
  return f'1. A computer-implemented method comprising:\n{steps}\n'


def _disclosure(
    details: str = _DETAILS,
    related: str = _RELATED_TECHNOLOGY,
) -> str:
  """Builds a seven-section invention disclosure."""
  return f"""\
# Differential Checkpoint Handoff Between Execution Harnesses

## Problem

A long-running automated task keeps its state in an execution graph in
volatile memory. When the task moves to another execution harness,
conventional systems serialize the whole graph and evaluate every node again.
The task makes no progress during that time.

## Related Technology

{related}

## Details of Invention

{details}

## Use of Invention by Example Org

An orchestration service for long-running tasks can use the handoff during
planned host maintenance.

## Use of Invention by Others

A product that uses this technique sends a handoff message whose size grows
with the number of changed nodes. This is observable in network traffic
between hosts, so use can be detected without access to source code.

## Technology Area

Distributed computing, task orchestration, and state checkpointing.

## Related Industry Standards

None identified.
"""


def _working_note(extra: str = '') -> str:
  """Builds a Stage 1 companion working note."""
  return f"""\
> Draft working note for patent counsel triage. Not a legal opinion.

# Working note: Differential Checkpoint Handoff Between Execution Harnesses

## Inventors and ownership

* **Inventors:** Alex Rivera, differential checkpoint encoding.
* **Ownership:** Assigned to Example Org.
* **Target territories:** US, EP, JP.

## Dates and disclosure status

* **Conception, first internal disclosure, first working version:** 2026-10-01.
* **Public disclosure, publication, launch, sale, or standards submission:**
  None.
* **Planned publication or launch:** None planned.

## Related disclosures the inventor knows of

None known.

## Claim strategy blueprint

* **Commercial purpose:** Cloud task orchestration runtime.
* **Filing track:** Non-provisional (37 CFR 1.53(b)).
* **Single actor:** Orchestration controller.
* **Claim 1 core (method):** Receive trigger, compute differential checkpoint,
  instantiate second harness without re-evaluating unchanged nodes.

## Open questions

None.{extra}
"""


def _codes(
    findings: Sequence[patent_lint.Finding],
    severity: str,
) -> set[str]:
  """Returns the codes of the findings with the given severity."""
  return {f.code for f in findings if f.severity == severity}


def _messages(
    findings: Sequence[patent_lint.Finding],
    code: str,
) -> list[str]:
  """Returns the messages of the findings with the given code."""
  return [f.message for f in findings if f.code == code]


class _LintTestCase(unittest.TestCase):
  """Base class that writes a fixture to a temporary file and lints it."""

  def setUp(self):
    super().setUp()
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self._path = pathlib.Path(tmp.name) / 'draft.md'

  def lint_resolved(
      self,
      text: str,
      mode: str,
      independent: bool = False,
  ) -> tuple[str, Sequence[patent_lint.Finding]]:
    """Lints text and returns the resolved mode and the findings."""
    self._path.write_text(text, encoding='utf-8')
    return patent_lint.lint_document(
        self._path, mode=mode, independent=independent
    )

  def lint(
      self,
      text: str,
      mode: str,
      independent: bool = False,
  ) -> Sequence[patent_lint.Finding]:
    """Lints text in the given mode and returns the findings."""
    resolved, findings = self.lint_resolved(text, mode, independent)
    self.assertEqual(resolved, mode)
    return findings

  def assert_clean(self, findings: Sequence[patent_lint.Finding]):
    """Asserts that there is no BLOCKING and no CHECK finding."""
    noisy = [f for f in findings if f.severity in ('BLOCKING', 'CHECK')]
    self.assertEqual(noisy, [])

  def assert_only_check(
      self,
      findings: Sequence[patent_lint.Finding],
      code: str,
  ):
    """Asserts that code is the only CHECK and that nothing is BLOCKING."""
    self.assertEqual(_codes(findings, 'CHECK'), {code})
    self.assertEqual(_codes(findings, 'BLOCKING'), set())


class UsptoModeTest(_LintTestCase):

  def lint_uspto(self, text: str) -> Sequence[patent_lint.Finding]:
    return self.lint(text, 'uspto')

  def test_clean_document_has_no_blocking_and_no_check(self):
    findings = self.lint_uspto(_uspto_doc())
    self.assert_clean(findings)
    self.assertIn('USPTO-ABS-OK', _codes(findings, 'INFO'))

  # Antecedent basis.

  def test_missing_antecedent_reports_every_term(self):
    claims = _method_claim(
        'receiving a handoff trigger; and\n'
        'storing the session token in the cache.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    messages = _messages(findings, 'USPTO-112B-ANTECEDENT')
    self.assertEqual(len(messages), 1)
    self.assertIn("'the session token'", messages[0])
    self.assertIn("'the cache'", messages[0])
    self.assertIn('USPTO-112B-ANTECEDENT', _codes(findings, 'CHECK'))

  def test_antecedent_requires_matching_modifiers(self):
    claims = _method_claim(
        'receiving a first handoff trigger; and\n'
        'storing the second handoff trigger.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-112B-ANTECEDENT')
    message = _messages(findings, 'USPTO-112B-ANTECEDENT')[0]
    self.assertIn("'the second handoff trigger'", message)

  def test_antecedent_accepts_shorter_and_participle_forms(self):
    claims = _method_claim(
        'receiving a handoff trigger;\n'
        'storing the trigger; and\n'
        'transmitting the received handoff trigger.'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(claims=claims)))

  # Dependent claims and claim class.

  def test_dependent_claim_reference_forms_are_detected(self):
    forms = (
        'of',
        'according to',
        'as claimed in',
        'as recited in',
        'as defined in',
        'as in',
    )
    for form in forms:
      with self.subTest(form=form):
        claims = _swap(
            _CLAIMS,
            _CLAIM_2_PREAMBLE,
            f'2. The computer-implemented method {form} claim 1,',
        )
        parsed, _ = patent_lint._parse_claims(claims)
        self.assertEqual([c.parent for c in parsed], [None, 1, None, None])
        # A missed parent would leave 'the differential checkpoint' in
        # claim 2 without antecedent basis.
        self.assert_clean(self.lint_uspto(_uspto_doc(claims=claims)))

  def test_any_of_claims_sets_parent_and_inherits_antecedents(self):
    for ref in (
        'of any of claims 1 or 2',
        'of any one of claims 1-2',
        'of any one of claims 1 to 2',
        'of any of claims 1 through 2',
    ):
      with self.subTest(ref=ref):
        claims = _CLAIMS + (
            f'\n5. The computer-implemented method {ref}, wherein the '
            'baseline digest is stored by the first execution harness.\n'
        )
        parsed, _ = patent_lint._parse_claims(claims)
        self.assertEqual(parsed[-1].parent, 1)
        self.assertTrue(parsed[-1].is_multi_dependent)
        findings = self.lint_uspto(_uspto_doc(claims=claims))
        self.assert_only_check(findings, 'USPTO-CLM-MULTIDEP')

  def test_dependent_claim_of_another_class_is_flagged(self):
    for preamble in (
        '2. The system of claim 1,',
        '2. A system according to claim 1,',
    ):
      with self.subTest(preamble=preamble):
        claims = _swap(_CLAIMS, _CLAIM_2_PREAMBLE, preamble)
        findings = self.lint_uspto(_uspto_doc(claims=claims))
        self.assert_only_check(findings, 'USPTO-CLM-CLASS')
        message = _messages(findings, 'USPTO-CLM-CLASS')[0]
        self.assertIn('Claim 2', message)
        self.assertIn("'system'", message)
        self.assertIn("'method'", message)

  def test_dependent_claim_of_the_same_class_is_accepted(self):
    independents = (
        '1. A computer-implemented method comprising:',
        '1. A method performed by a security controller, comprising:',
    )
    dependents = (
        '2. The method of claim 1,',
        '2. The computer-implemented method of claim 1,',
        '2. A method according to claim 1,',
    )
    for independent, dependent in itertools.product(independents, dependents):
      with self.subTest(independent=independent, dependent=dependent):
        claims = _swap(_CLAIMS, _CLAIM_1_PREAMBLE, independent)
        claims = _swap(claims, _CLAIM_2_PREAMBLE, dependent)
        self.assert_clean(self.lint_uspto(_uspto_doc(claims=claims)))

  def test_dependent_medium_claim_is_accepted(self):
    claims = _CLAIMS + (
        '\n5. The non-transitory computer-readable medium of claim 4, '
        'wherein the baseline digest is stored by the first execution '
        'harness.\n'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(claims=claims)))

  def test_multiple_dependent_claim_is_check(self):
    claims = _CLAIMS + (
        '\n5. The computer-implemented method of claim 1 or 2, wherein the '
        'baseline digest is stored by the first execution harness.\n'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-CLM-MULTIDEP')
    message = _messages(findings, 'USPTO-CLM-MULTIDEP')[0]
    self.assertIn('Claim 5', message)
    self.assertIn('in the alternative', message)
    self.assertIn('extra fee', message)

  # Actors.

  def test_two_actors_are_flagged(self):
    claims = _method_claim(
        'receiving, by a controller, a trigger; and\n'
        'validating, by a remote server operated by a different party, the '
        'trigger.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertIn('USPTO-271-ACTORS', _codes(findings, 'CHECK'))
    message = _messages(findings, 'USPTO-271-ACTORS')[0]
    self.assertIn("'controller'", message)
    self.assertIn("'remote server'", message)
    self.assertIn('35 U.S.C. 271(a)', message)
    self.assertIn('divided infringement', message)

  def test_single_actor_is_not_flagged(self):
    claims = _method_claim(
        'receiving, by a server system from a client device, a token;\n'
        'validating, by the server system, the token; and\n'
        'transmitting, by the server system to the client device, a grant.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertEqual(_messages(findings, 'USPTO-271-ACTORS'), [])
    self.assertEqual(_messages(findings, 'USPTO-112B-ANTECEDENT'), [])

  # Specification support.

  def test_unsupported_claim_term_is_flagged(self):
    claims = _method_claim(
        'receiving a handoff trigger; and\n'
        'storing a differential checkpoint in a quantum annealer.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-112A-SUPPORT')
    messages = _messages(findings, 'USPTO-112A-SUPPORT')
    self.assertEqual(len(messages), 1)
    self.assertIn('Claim 1', messages[0])
    self.assertIn("('annealer')", messages[0])
    self.assertIn('37 CFR 1.75(d)(1)', messages[0])
    self.assertIn('35 U.S.C. 112(a)', messages[0])

  def test_support_finding_lists_at_most_four_terms(self):
    claims = _method_claim(
        'receiving a widget, a gadget, a sprocket, a flange, and a gasket.'
    )
    messages = _messages(
        self.lint_uspto(_uspto_doc(claims=claims)), 'USPTO-112A-SUPPORT'
    )
    self.assertEqual(len(messages), 1)
    self.assertIn('5 term(s)', messages[0])
    self.assertIn("('flange', 'gadget', 'gasket', 'sprocket')", messages[0])

  def test_term_in_description_sub_section_counts_as_support(self):
    spec = _swap(
        _SPEC,
        '[0007] The orchestration',
        '## Instantiation\n\n[0007] A ledger records each handoff. The '
        'orchestration',
    )
    claims = _method_claim(
        'receiving a handoff trigger; and\n'
        'storing a differential checkpoint in a ledger.'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec, claims=claims)))

  def test_claims_text_does_not_count_as_support(self):
    claims = _method_claim(
        'receiving a handoff trigger; and\n'
        'storing a differential checkpoint in a quantum annealer.'
    )
    text = _swap(_uspto_doc(claims=claims), '\n# CLAIMS\n', '\n## CLAIMS\n')
    self.assert_only_check(self.lint_uspto(text), 'USPTO-112A-SUPPORT')

  # Drafting advice is CHECK, not BLOCKING.

  def test_non_admission_sentence_does_not_trigger_aapa(self):
    spec = _swap(
        _SPEC,
        'which wastes compute time.',
        'which wastes compute time. Nothing in this section is admitted to '
        'be prior art.',
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec)))

  def test_prior_art_heading_is_check(self):
    spec = _swap(
        _SPEC, '# BACKGROUND\n', '# BACKGROUND\n\n## Prior Art Systems\n'
    )
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assert_only_check(findings, 'USPTO-AAPA')
    self.assertIn('examiner', _messages(findings, 'USPTO-AAPA')[0])

  def test_prior_art_sentence_is_check(self):
    spec = _swap(
        _SPEC,
        'conventional approaches serialize',
        'prior art approaches serialize',
    )
    self.assert_only_check(
        self.lint_uspto(_uspto_doc(spec=spec)), 'USPTO-AAPA'
    )

  def test_present_invention_is_check(self):
    spec = _swap(
        _SPEC,
        '[0002] This specification describes',
        '[0002] The present invention provides',
    )
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assert_only_check(findings, 'USPTO-PROFANITY')
    message = _messages(findings, 'USPTO-PROFANITY')[0]
    self.assertIn('(the present invention)', message)
    self.assertIn('limit claim scope', message)

  def test_object_of_the_invention_is_allowed(self):
    spec = _swap(
        _SPEC,
        'which wastes compute time.',
        'which wastes compute time. An object of the invention is to reduce '
        'that time.',
    )
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assert_only_check(findings, 'USPTO-OBJECT-STMT')

  def test_object_of_the_invention_variants_are_check(self):
    for phrase in (
        'Objects of the invention include fast handoff.',
        'An object of the present invention is fast handoff.',
    ):
      with self.subTest(phrase=phrase):
        spec = _swap(
            _SPEC, 'which wastes compute time.', f'which wastes time. {phrase}'
        )
        findings = self.lint_uspto(_uspto_doc(spec=spec))
        self.assertIn('USPTO-OBJECT-STMT', _codes(findings, 'CHECK'))
        self.assertEqual(_codes(findings, 'BLOCKING'), set())

  def test_limiting_modal_required_in_spec_is_check(self):
    spec = _swap(
        _SPEC,
        'Each node of',
        'A baseline digest is required. Each node of',
    )
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assert_only_check(findings, 'USPTO-LIMITING-MODALS')
    self.assertIn(
        '(required)', _messages(findings, 'USPTO-LIMITING-MODALS')[0]
    )

  def test_berkheimer_words_flagged_in_summary_and_details_only(self):
    for word in ('conventional', 'generic', 'well-known', 'off-the-shelf'):
      with self.subTest(word=word):
        spec = _swap(
            _SPEC,
            'an orchestration controller 102',
            f'a {word} orchestration controller 102',
        )
        findings = self.lint_uspto(_uspto_doc(spec=spec))
        self.assert_only_check(findings, 'USPTO-BERKHEIMER')

  def test_generic_title_openings_are_check(self):
    for prefix in (
        'System and method for',
        'Systems and methods for',
        'Method and apparatus for',
        'Apparatus and method for',
        'Method and system for',
        'A system and method for',
        'An apparatus and method for',
    ):
      with self.subTest(prefix=prefix):
        findings = self.lint_uspto(
            _uspto_doc(title=f'{prefix} differential checkpoint handoff')
        )
        self.assert_only_check(findings, 'USPTO-GENERIC-TITLE')

  def test_lowercase_claim_start_is_check(self):
    claims = _swap(_CLAIMS, '1. A computer', '1. a computer')
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-CLM-CAPITAL')

  def test_multidep_claim_referencing_multidep_claim_is_blocking(self):
    base_multi = (
        '\n5. The computer-implemented method of claim 1 or 2, wherein the '
        'baseline digest is stored by the first execution harness.\n'
    )
    for sixth in (
        '6. The computer-implemented method of any of claims 1, 2, or 5, '
        'wherein the handoff trigger is received over a network.\n',
        '6. The computer-implemented method of any of claims 1-5, wherein '
        'the handoff trigger is received over a network.\n',
    ):
      with self.subTest(sixth=sixth):
        findings = self.lint_uspto(
            _uspto_doc(claims=_CLAIMS + base_multi + sixth)
        )
        self.assertEqual(
            _codes(findings, 'BLOCKING'), {'USPTO-CLM-MULTIDEP-CHAIN'}
        )
    # A single-dependent claim referencing a multiple-dependent claim is valid.
    single_on_multi = (
        '6. The computer-implemented method of claim 5, wherein the '
        'baseline digest is a root hash.\n'
    )
    findings = self.lint_uspto(
        _uspto_doc(claims=_CLAIMS + base_multi + single_on_multi)
    )
    self.assertEqual(_codes(findings, 'BLOCKING'), set())

  def test_duplicate_claim_is_check(self):
    dup = (
        '\n5.   The computer-implemented method of claim 1, wherein '
        'computing the differential checkpoint comprises hashing payloads of '
        'the one or more modified nodes into a merkle subtree digest.\n'
    )
    findings = self.lint_uspto(_uspto_doc(claims=_CLAIMS + dup))
    self.assert_only_check(findings, 'USPTO-CLM-DUPLICATE')

  def test_claim_reference_numeral_is_check_not_statute_or_list_marker(self):
    claims = _swap(
        _CLAIMS,
        'by an orchestration controller,',
        'by an orchestration controller (102),',
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-CLM-REFNUM')
    non_refnum_claims = _swap(
        _CLAIMS,
        'receiving, by an orchestration controller,',
        '(1) receiving, under 112(a), by an orchestration controller,',
    )
    self.assertNotIn(
        'USPTO-CLM-REFNUM',
        _codes(self.lint_uspto(_uspto_doc(claims=non_refnum_claims)), 'CHECK'),
    )

  def test_abstract_reference_numeral_is_check(self):
    for replacement in (
        'An orchestration controller (102) receives',
        'An orchestration controller 102 receives',
    ):
      with self.subTest(replacement=replacement):
        abstract = _swap(
            _ABSTRACT, 'An orchestration controller receives', replacement
        )
        findings = self.lint_uspto(_uspto_doc(abstract=abstract))
        self.assert_only_check(findings, 'USPTO-ABS-REFNUM')

  def test_drawing_numerals_checked_against_detailed_description(self):
    matched_diagrams = (
        '\n# DRAWINGS\n\n```mermaid\nflowchart LR\n'
        '  A[Controller 102] --> B[Harness 104]\n'
        '  style A fill:#fff,stroke:#333\n```\n\n'
        '```dot\ndigraph G {\n  graph [dpi=300];\n'
        '  n1 [label="Harness 106"];\n  n2 [label="Graph 108"];\n'
        '  n1 -> n2;\n}\n```\n'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc() + matched_diagrams))
    unmatched = _swap(matched_diagrams, 'Graph 108', 'Cache 199')
    findings = self.lint_uspto(_uspto_doc() + unmatched)
    self.assert_only_check(findings, 'USPTO-DRAWING-NUMERALS')
    self.assertIn(
        '(199)', _messages(findings, 'USPTO-DRAWING-NUMERALS')[0]
    )

  def test_missing_paragraph_numbers_is_check(self):
    spec = re.sub(r'\[\d{4}\] ', '', _SPEC)
    self.assertNotIn('[0', spec)
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assert_only_check(findings, 'USPTO-PARA-NONE')
    self.assertIn('desirable', _messages(findings, 'USPTO-PARA-NONE')[0])

  def test_abstract_with_two_paragraphs_is_check(self):
    abstract = f'{_words(40)}\n\n{_words(40)}\n'
    findings = self.lint_uspto(_uspto_doc(abstract=abstract))
    self.assert_only_check(findings, 'USPTO-ABS-MULTIPARA')

  def test_abstract_with_claim_wording_is_check(self):
    abstract = _swap(
        _ABSTRACT,
        'An orchestration controller receives',
        'Said orchestration controller receives',
    )
    findings = self.lint_uspto(_uspto_doc(abstract=abstract))
    self.assert_only_check(findings, 'USPTO-ABS-LEGALESE')
    self.assertIn('(said)', _messages(findings, 'USPTO-ABS-LEGALESE')[0])

  def test_title_starting_with_improved_is_check_not_blocking(self):
    findings = self.lint_uspto(_uspto_doc(title='Improved ' + _TITLE))
    self.assert_only_check(findings, 'USPTO-TITLE-WORD')

  # Rule violations and plain defects stay BLOCKING.

  def test_abstract_of_151_words_is_check_not_blocking(self):
    findings = self.lint_uspto(_uspto_doc(abstract=_words(151) + '\n'))
    self.assertEqual(_codes(findings, 'BLOCKING'), set())
    message = _messages(findings, 'USPTO-ABS-LEN')
    self.assertEqual(len(message), 1)
    self.assertIn('preferably not exceeding 150 words', message[0])

  def test_abstract_length_is_not_reported_for_a_provisional(self):
    findings = self.lint(_hw_doc(abstract=_words(151) + '\n'), 'provisional')
    self.assertNotIn('USPTO-ABS-LEN', {f.code for f in findings})

  def test_routine_as_a_noun_is_not_a_berkheimer_admission(self):
    for noun_use in (
        'an update routine 112 orchestration controller 102',
        'a boot routine that reads an orchestration controller 102',
    ):
      with self.subTest(text=noun_use):
        spec = _swap(_SPEC, 'an orchestration controller 102', noun_use)
        findings = self.lint_uspto(_uspto_doc(spec=spec))
        self.assertNotIn('USPTO-BERKHEIMER', {f.code for f in findings})
    for admission in (
        'a routine orchestration controller 102',
        'an orchestration controller 102, which is routine,',
        'an orchestration controller 102 that is routine in the art',
    ):
      with self.subTest(text=admission):
        spec = _swap(_SPEC, 'an orchestration controller 102', admission)
        findings = self.lint_uspto(_uspto_doc(spec=spec))
        self.assertIn('USPTO-BERKHEIMER', {f.code for f in findings})

  def test_linking_verb_ends_the_antecedent_phrase(self):
    claims = (
        '1. A method comprising:\n'
        '    storing an active configuration in a slot; and\n'
        '    writing a header while the active configuration remains stored '
        'in the slot.\n'
    )
    findings = self.lint(claims, 'claims')
    self.assertEqual(_messages(findings, 'USPTO-112B-ANTECEDENT'), [])
    missing = _swap(claims, 'storing an active configuration in a slot; and',
                    'erasing a slot; and')
    self.assertEqual(
        len(_messages(self.lint(missing, 'claims'), 'USPTO-112B-ANTECEDENT')),
        1,
    )

  def test_claimed_ordinal_without_a_figure_label_is_check(self):
    figures = (
        '\n# DRAWINGS\n\n## FIG. 1\n\n```mermaid\nflowchart LR\n'
        '    A[First Header 302] --- B[Second<br/>Header 312]\n```\n'
    )
    base = _uspto_doc()
    shown = base + figures
    self.assertNotIn(
        'USPTO-FIG-ORDINAL', {f.code for f in self.lint_uspto(shown)}
    )
    claimed = _swap(base, '# ABSTRACT OF THE DISCLOSURE', (
        '99. The method of claim 1, further comprising writing a third '
        'header.\n\n# ABSTRACT OF THE DISCLOSURE'
    )) + figures
    message = _messages(self.lint_uspto(claimed), 'USPTO-FIG-ORDINAL')
    self.assertEqual(len(message), 1)
    self.assertIn("'third header'", message[0])
    self.assertNotIn(
        'USPTO-FIG-ORDINAL',
        {f.code for f in self.lint(claimed, 'provisional')},
    )

  def test_abstract_of_150_words_is_not_blocking(self):
    findings = self.lint_uspto(_uspto_doc(abstract=_words(150) + '\n'))
    self.assert_clean(findings)
    self.assertIn('150 / 150', _messages(findings, 'USPTO-ABS-OK')[0])

  def test_bracketed_claim_number_is_blocking(self):
    claims = _swap(_CLAIMS, '1. A computer', '[1] A computer')
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertIn('USPTO-CLM-BRACKET', _codes(findings, 'BLOCKING'))

  def test_medium_without_non_transitory_is_blocking(self):
    claims = _swap(
        _CLAIMS, _CLAIM_4_PREAMBLE, '4. A computer-readable medium storing'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-101-NUIJTEN'})
    self.assertIn('Claim 4', _messages(findings, 'USPTO-101-NUIJTEN')[0])

  def test_paragraph_numbering_gap_is_blocking(self):
    spec = _swap(_SPEC, '[0004]', '[0005]')
    spec = _swap(spec, '[0005] FIG. 1 shows', '[0006] FIG. 1 shows')
    spec = _swap(spec, '[0006] FIG. 2 shows', '[0007] FIG. 2 shows')
    spec = _swap(spec, '[0007] The orchestration', '[0008] The orchestration')
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-PARA-SEQ'})
    message = _messages(findings, 'USPTO-PARA-SEQ')[0]
    self.assertIn('[0005] (expected [0004])', message)

  def test_rule_violations_and_defects_stay_blocking(self):
    one_sentence = 'Merkle subtree digest.'
    wasted = 'which wastes compute time.'
    cases = (
        ('USPTO-CLM-SINGLE-SENT', _uspto_doc(claims=_swap(
            _CLAIMS, one_sentence, one_sentence + ' The payloads are hashed.'
        ))),
        ('USPTO-CLM-PERIOD', _uspto_doc(claims=_swap(
            _CLAIMS, one_sentence, 'Merkle subtree digest'
        ))),
        ('USPTO-CLM-SEQ', _uspto_doc(claims=_swap(
            _CLAIMS, '3. A system comprising:', '5. A system comprising:'
        ))),
        ('USPTO-CLM-PARENT', _uspto_doc(claims=_swap(
            _CLAIMS,
            _CLAIM_2_PREAMBLE,
            '2. The computer-implemented method of claim 3,',
        ))),
        ('USPTO-SEC-MISSING', _uspto_doc(spec=_swap(
            _SPEC, '# BRIEF SUMMARY\n', '# OVERVIEW\n'
        ))),
        ('USPTO-SEC-ORDER', (
            f'# {_TITLE}\n\n{_SPEC}\n# ABSTRACT\n\n{_ABSTRACT}\n'
            f'# CLAIMS\n\n{_CLAIMS}'
        )),
        ('USPTO-FIG-UNMENTIONED', _uspto_doc(spec=_swap(
            _SPEC, 'FIG. 2 shows an example process.', 'A process follows.'
        ))),
        ('USPTO-FIG-UNDECLARED', _uspto_doc(spec=_swap(
            _SPEC,
            'FIG. 2 is a flowchart of an example handoff process.',
            'The drawings are schematic.',
        ))),
        ('USPTO-PARA-FORMAT', _uspto_doc(spec=_swap(
            _SPEC, '[0003]', '[3]'
        ))),
        ('GEN-TODO', _uspto_doc(spec=_swap(
            _SPEC, wasted, wasted + ' TODO add the measured time.'
        ))),
        ('GEN-DUMMY-META', _uspto_doc(spec=_swap(
            _SPEC, wasted, wasted + ' The inventor is John Doe.'
        ))),
        ('USPTO-TITLE-LEN', _uspto_doc(title='HARNESS ' * 70)),
    )
    for code, text in cases:
      with self.subTest(code=code):
        findings = self.lint_uspto(text)
        self.assertEqual(_codes(findings, 'BLOCKING'), {code})

  # Heading variants and the USPTO format sample.

  def test_heading_variants_are_accepted(self):
    variants = (
        ('# BACKGROUND\n', (
            'BACKGROUND OF THE INVENTION',
            'BACKGROUND:',
        )),
        ('# BRIEF SUMMARY\n', (
            'SUMMARY',
            'SUMMARY OF THE INVENTION',
            'BRIEF SUMMARY OF THE INVENTION',
            'SUMMARY:',
        )),
        ('# BRIEF DESCRIPTION OF THE DRAWINGS\n', (
            'BRIEF DESCRIPTION OF THE SEVERAL VIEWS OF THE DRAWING',
            'BRIEF DESCRIPTION OF THE DRAWINGS:',
        )),
        ('# DETAILED DESCRIPTION\n', (
            'DETAILED DESCRIPTION OF THE INVENTION',
            'DETAILED DESCRIPTION:',
        )),
        ('# CLAIMS\n', (
            'CLAIMS:',
            'CLAIM OR CLAIMS',
            'CLAIM OR CLAIMS:',
            'CLAIM LISTING',
        )),
        ('# ABSTRACT OF THE DISCLOSURE\n', (
            'ABSTRACT',
            'ABSTRACT:',
        )),
    )
    doc = _uspto_doc()
    for old, titles in variants:
      for title in titles:
        with self.subTest(title=title):
          text = _swap(doc, old, f'# {title}\n')
          resolved, findings = self.lint_resolved(text, 'auto')
          self.assertEqual(resolved, 'uspto')
          self.assert_clean(findings)

  def test_fig_and_uppercase_fig_name_the_same_figure(self):
    spec = _swap(_SPEC, '[0003] FIG. 1 is', '[0003] Fig. 1 is')
    spec = _swap(spec, '[0004] FIG. 2 is', '[0004] Fig. 2 is')
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec)))

  def test_uspto_format_sample_has_no_blocking(self):
    resolved, findings = self.lint_resolved(_SAMPLE_DOC, 'auto')
    self.assertEqual(resolved, 'uspto')
    self.assertEqual(_codes(findings, 'BLOCKING'), set())
    checks = _codes(findings, 'CHECK')
    self.assertNotIn('USPTO-CLM-INDEP-FEE', checks)
    self.assertNotIn('USPTO-CLM-CLASS', checks)
    self.assertIn('USPTO-PARA-NONE', checks)
    self.assertIn('USPTO-PROFANITY', checks)
    self.assertIn('USPTO-ABS-OK', _codes(findings, 'INFO'))

  def test_uspto_format_sample_has_one_independent_claim(self):
    parsed, parse_findings = patent_lint._parse_claims(_SAMPLE_CLAIMS)
    self.assertEqual(parse_findings, [])
    self.assertEqual(
        [c.parent for c in parsed], [None, 1, 2, 3, 1, 1, 1, 1, 8, 6]
    )
    self.assertFalse(any(c.is_multi_dependent for c in parsed))

  def test_uspto_format_sample_claim_1_lacks_antecedent(self):
    findings = self.lint(_SAMPLE_DOC, 'uspto')
    self.assertIn('USPTO-112B-ANTECEDENT', _codes(findings, 'CHECK'))
    claim_1 = [
        m for m in _messages(findings, 'USPTO-112B-ANTECEDENT')
        if m.startswith('Claim 1 ')
    ]
    self.assertEqual(len(claim_1), 1)
    self.assertIn("'the front face'", claim_1[0])


  def test_figure_discussed_under_sub_heading_is_found(self):
    spec = _swap(
        _SPEC,
        '[0006] FIG. 2 shows',
        '## Handoff process\n\n[0006] FIG. 2 shows',
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec)))

  def test_singularize_handles_technical_and_irregular_plurals(self):
    expected = {
        'latches': 'latch',
        'switches': 'switch',
        'hashes': 'hash',
        'boxes': 'box',
        'buzzes': 'buzz',
        'processes': 'process',
        'matrices': 'matrix',
        'vertices': 'vertex',
        'indices': 'index',
        'leaves': 'leaf',
        'caches': 'cache',
        'phases': 'phase',
        'cases': 'case',
        'databases': 'database',
        'sizes': 'size',
        'buses': 'bus',
        'status': 'status',
        'modulus': 'modulus',
        'chassis': 'chassis',
        'bios': 'bios',
    }
    for word, singular in expected.items():
      with self.subTest(word=word):
        self.assertEqual(patent_lint._singularize(word), singular)

  def test_wrapped_array_index_and_link_def_do_not_trigger_para_format(self):
    spec = _swap(
        _SPEC,
        'Each node of\nthe execution graph 108 stores a payload.',
        'Each node reads slot\n[0] of the payload.\n\n[1]: https://example.com',
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec)))

  def test_forward_parent_on_second_multidep_branch_is_blocking(self):
    claims = _swap(
        _CLAIMS,
        _CLAIM_2_PREAMBLE,
        '2. The computer-implemented method of claim 1 or 3,',
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-CLM-PARENT'})
    self.assertIn('3', _messages(findings, 'USPTO-CLM-PARENT')[0])

  def test_cumulative_multidep_claim_is_blocking(self):
    for bad_ref in (
        'of claims 1 and 2',
        'of claims 1, 2, and 3',
        'of claims 1-2',
        'of claim 1 and claim 2 or 3',
    ):
      with self.subTest(bad_ref=bad_ref):
        extra = (
            f'\n5. The computer-implemented method {bad_ref}, wherein the '
            'baseline digest is stored in volatile memory.\n'
        )
        findings = self.lint_uspto(_uspto_doc(claims=_CLAIMS + extra))
        self.assertEqual(
            _codes(findings, 'BLOCKING'), {'USPTO-CLM-MULTIDEP-CUMULATIVE'}
        )
    for ok_ref in (
        'of any one of claims 1, 2, and 3',
        'of either of claims 1 and 2',
    ):
      with self.subTest(ok_ref=ok_ref):
        extra = (
            f'\n5. The computer-implemented method {ok_ref}, wherein the '
            'baseline digest is stored in volatile memory.\n'
        )
        findings = self.lint_uspto(_uspto_doc(claims=_CLAIMS + extra))
        self.assertEqual(_codes(findings, 'BLOCKING'), set())

  def test_multidep_antecedent_checked_across_every_parent_branch(self):
    extra = (
        '\n5. The computer-implemented method of claim 2 or 1, wherein the '
        'Merkle subtree digest is stored in volatile memory.\n'
    )
    findings = self.lint_uspto(_uspto_doc(claims=_CLAIMS + extra))
    self.assertIn('USPTO-112B-ANTECEDENT', _codes(findings, 'CHECK'))
    self.assertIn(
        "'the merkle subtree digest'",
        _messages(findings, 'USPTO-112B-ANTECEDENT')[0],
    )

  def test_cross_class_body_ref_stays_independent_and_checks_nuijten(self):
    cross = _swap(
        _CLAIMS,
        f'{_CLAIM_4_PREAMBLE}\ninstructions that, when executed by one or '
        'more processors, cause the one or\nmore processors to perform '
        f'operations comprising:\n{_STEPS}',
        '4. A computer-readable medium storing instructions configured to '
        'perform the method of claim 1.',
    )
    parsed, _ = patent_lint._parse_claims(cross)
    self.assertIsNone(parsed[3].parent)
    findings = self.lint_uspto(_uspto_doc(claims=cross))
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-101-NUIJTEN'})
    self.assertIn('USPTO-CLM-CROSS-CLASS-REF', _codes(findings, 'CHECK'))

  def test_preceding_claim_wording_is_parsed_and_flagged(self):
    claims = _CLAIMS + (
        '\n5. The computer-implemented method of any preceding claim, '
        'wherein the baseline digest is stored in volatile memory.\n'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assertIn('USPTO-CLM-PRECEDING-REF', _codes(findings, 'CHECK'))
    self.assertNotIn('USPTO-112B-ANTECEDENT', _codes(findings, 'CHECK'))
    bad_first = _swap(
        _CLAIMS, _CLAIM_1_PREAMBLE, '1. The method of the preceding claim:'
    )
    self.assertIn(
        'USPTO-CLM-PARENT',
        _codes(self.lint_uspto(_uspto_doc(claims=bad_first)), 'BLOCKING'),
    )

  def test_use_claim_punct_and_omnibus_are_blocking(self):
    cases = (
        ('USPTO-101-USE-CLAIM', '1. Use of an orchestration controller.\n'),
        ('USPTO-CLM-PUNCT', _method_claim('receiving a handoff trigger?.')),
        (
            'USPTO-112B-OMNIBUS',
            _method_claim('receiving a handoff trigger as shown in FIG. 2.'),
        ),
    )
    for code, claims in cases:
      with self.subTest(code=code):
        findings = self.lint_uspto(_uspto_doc(claims=claims))
        self.assertIn(code, _codes(findings, 'BLOCKING'))
    eg_claim = _method_claim('receiving a handoff trigger, e.g., a signal.')
    eg_findings = self.lint_uspto(_uspto_doc(claims=eg_claim))
    self.assertEqual(_codes(eg_findings, 'BLOCKING'), {'USPTO-112B-INDEF'})

  def test_optional_modal_jepson_and_scoped_112f_nonce_are_check(self):
    modal = _method_claim('receiving a handoff trigger that may expire.')
    self.assert_only_check(
        self.lint_uspto(_uspto_doc(claims=modal)), 'USPTO-CLM-OPTIONAL-MODAL'
    )
    jepson = (
        '1. In an execution harness, wherein the improvement comprises '
        'receiving a handoff trigger.\n'
    )
    self.assert_only_check(
        self.lint_uspto(_uspto_doc(claims=jepson)), 'USPTO-CLM-JEPSON'
    )
    body_nonce = (
        '1. A system comprising: a module configured to compute a '
        'differential checkpoint.\n'
    )
    mod_spec = _SPEC + '\n[0008] A module computes the digest.\n'
    self.assert_only_check(
        self.lint_uspto(_uspto_doc(spec=mod_spec, claims=body_nonce)),
        'USPTO-112F-NONCE',
    )
    preamble_for = (
        '1. A device for handing off a task, comprising: an orchestration '
        'controller.\n'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(claims=preamble_for)))
    mmu_claim = (
        '1. A system comprising: a memory management unit configured to '
        'receive a handoff trigger specifying a baseline digest, wherein '
        'the handoff trigger corresponds to an execution harness.\n'
    )
    mmu_spec = _SPEC + '\n[0008] A memory management unit handles mapping.\n'
    self.assert_clean(
        self.lint_uspto(_uspto_doc(spec=mmu_spec, claims=mmu_claim))
    )

  def test_step_initial_at_actors_are_detected(self):
    claims = _method_claim(
        'receiving, at a first execution harness, a handoff trigger; and\n'
        'computing, at an orchestration controller, a differential checkpoint.'
    )
    findings = self.lint_uspto(_uspto_doc(claims=claims))
    self.assert_only_check(findings, 'USPTO-271-ACTORS')

  def test_shared_article_bare_plural_and_inherent_antecedents_accepted(self):
    spec = _SPEC + (
        '\n[0008] The orchestration controller 102 reads hardware registers '
        'having a bit length.\n'
    )
    claims = _method_claim(
        'initializing an orchestration controller and execution graph;\n'
        'reading hardware registers of the orchestration controller;\n'
        'comparing first node digests with second node digests; and\n'
        'storing the first node digests based on the length of the '
        'execution graph and the hardware registers.'
    )
    self.assert_clean(self.lint_uspto(_uspto_doc(spec=spec, claims=claims)))
    # In _SAMPLE_DOC, Claims 8 and 10 ('the surface of the display screen'
    # and 'a touch pad or touch screen ... the touch screen') have valid
    # antecedents and must not be flagged.
    sample_antecedents = _messages(
        self.lint(_SAMPLE_DOC, 'uspto'), 'USPTO-112B-ANTECEDENT'
    )
    for msg in sample_antecedents:
      self.assertFalse(msg.startswith('Claim 8 '), msg)
      self.assertFalse(msg.startswith('Claim 10 '), msg)
    # Unintroduced ordinal with 'the' does not self-introduce on repeat use.
    bad_ord = _method_claim(
        'receiving a first handoff trigger;\n'
        'storing the second handoff trigger; and\n'
        'transmitting the second handoff trigger.'
    )
    self.assert_only_check(
        self.lint_uspto(_uspto_doc(claims=bad_ord)), 'USPTO-112B-ANTECEDENT'
    )

  def test_brief_fig_checks_reverse_numerals_dot_color_and_empty_sections(self):
    grouped_spec = _swap(
        _SPEC,
        '[0003] FIG. 1 is a block diagram of an example system.',
        '[0003] FIGS. 1-2 show an orchestration controller 102.',
    )
    grouped_findings = self.lint_uspto(_uspto_doc(spec=grouped_spec))
    self.assertEqual(
        _codes(grouped_findings, 'CHECK'),
        {'USPTO-BRIEF-FIG-GROUPED', 'USPTO-BRIEF-FIG-REFNUM'},
    )
    partial_diag = (
        '\n# DRAWINGS\n\n```dot\ndigraph G {\n'
        '  n1 [label="Controller 102", fillcolor=yellow];\n'
        '  n2 [label="Harness 104"];\n  n3 [label="Harness 106"];\n'
        '  n1 -> n2 -> n3;\n}\n```\n'
    )
    diag_findings = self.lint_uspto(_uspto_doc() + partial_diag)
    self.assertEqual(
        _codes(diag_findings, 'CHECK'),
        {'USPTO-184-COLOR', 'USPTO-DRAWING-NUMERALS'},
    )
    self.assertIn(
        '(108) missing from diagram',
        _messages(diag_findings, 'USPTO-DRAWING-NUMERALS')[0],
    )
    # Top-level X00 system/process numeral in text must appear in a drawing
    # (37 CFR 1.84(p)(5)), e.g. as a subgraph label, not be silently skipped.
    sys100_spec = _swap(
        _SPEC, 'FIG. 1 shows an', 'FIG. 1 shows a system 100 with an'
    )
    full_diag = (
        '\n# DRAWINGS\n\n```mermaid\nflowchart LR\n'
        '  A[Controller 102] --> B[Harness 104]\n'
        '  B --> C[Harness 106]\n  C --> D[Graph 108]\n```\n'
    )
    sys100_findings = self.lint_uspto(_uspto_doc(spec=sys100_spec) + full_diag)
    self.assert_only_check(sys100_findings, 'USPTO-DRAWING-NUMERALS')
    self.assertIn(
        '(100)', _messages(sys100_findings, 'USPTO-DRAWING-NUMERALS')[0]
    )
    full_diag_with_100 = _swap(
        full_diag,
        'flowchart LR\n',
        'flowchart LR\n  subgraph S["System 100"]\n',
    ).replace('```\n', '  end\n```\n')
    self.assert_clean(
        self.lint_uspto(_uspto_doc(spec=sys100_spec) + full_diag_with_100)
    )
    # Empty abstract and USPTO auto-detection when CLAIMS section is missing.
    self.assertIn(
        'USPTO-ABS-EMPTY',
        _codes(self.lint_uspto(_uspto_doc(abstract='   \n')), 'BLOCKING'),
    )
    no_claims = (
        f'# {_TITLE}\n\n{_SPEC}\n# ABSTRACT OF THE DISCLOSURE\n\n{_ABSTRACT}'
    )
    mode_nc, nc_findings = self.lint_resolved(no_claims, 'auto')
    self.assertEqual(mode_nc, 'uspto')
    self.assertEqual(_codes(nc_findings, 'BLOCKING'), {'USPTO-SEC-MISSING'})

  def test_trademark_absolute_effect_and_embed_image_are_check(self):
    spec = _swap(
        _SPEC,
        'which wastes compute time.',
        'which wastes AcmeCloud™ time and completely eliminates latency. '
        '![fig](fig1.png)',
    )
    findings = self.lint_uspto(_uspto_doc(spec=spec))
    self.assertEqual(
        _codes(findings, 'CHECK'),
        {'GEN-TRADEMARK', 'STYLE-ABSOLUTE-EFFECT', 'USPTO-SPEC-EMBED-IMAGE'},
    )


class DisclosureModeTest(_LintTestCase):

  def lint_disclosure(
      self,
      text: str,
      independent: bool = False,
  ) -> Sequence[patent_lint.Finding]:
    return self.lint(text, 'disclosure', independent=independent)

  def test_clean_disclosure_has_no_blocking_and_no_check(self):
    # The Details prose is spread over sub-sections; the text directly under
    # the 'Details of Invention' heading is far below the 300-word floor.
    text = _disclosure()
    self.assertEqual(text.count('```mermaid'), 2)
    self.assert_clean(self.lint_disclosure(text))

  def test_disclosure_is_detected_in_auto_mode(self):
    resolved, findings = self.lint_resolved(_disclosure(), 'auto')
    self.assertEqual(resolved, 'disclosure')
    self.assert_clean(findings)

  def test_blueprint_heading_present_warns(self):
    text = _disclosure() + (
        '\n## Claim Strategy Blueprint\n\nMethod, system, and medium.\n'
    )
    findings = self.lint_disclosure(text)
    self.assert_only_check(findings, 'IDF-BLUEPRINT')
    message = _messages(findings, 'IDF-BLUEPRINT')[0]
    self.assertIn('separate working note', message)
    self.assertIn('seven template sections', message)

  def test_thin_details_warns(self):
    details = 'The controller builds a differential checkpoint.\n\n'
    findings = self.lint_disclosure(_disclosure(details + _TWO_DIAGRAMS))
    self.assert_only_check(findings, 'IDF-THIN-DETAILS')

  def test_details_word_floor_is_300(self):
    for count, expect_thin in ((299, True), (300, False)):
      with self.subTest(count=count):
        details = f'{_words(count)}\n\n{_TWO_DIAGRAMS}'
        findings = self.lint_disclosure(_disclosure(details))
        codes = _codes(findings, 'CHECK')
        self.assertEqual('IDF-THIN-DETAILS' in codes, expect_thin)

  def test_fenced_code_does_not_count_as_details_prose(self):
    details = (
        f'The controller builds a differential checkpoint.\n\n'
        f'```text\n{_words(400)}\n```\n\n{_TWO_DIAGRAMS}'
    )
    findings = self.lint_disclosure(_disclosure(details))
    self.assertIn('IDF-THIN-DETAILS', _codes(findings, 'CHECK'))

  def test_patent_number_in_related_technology_is_blocking(self):
    related = (
        _RELATED_TECHNOLOGY
        + ' U.S. Patent No. 8,765,432 describes a checkpoint tool.'
    )
    findings = self.lint_disclosure(_disclosure(related=related))
    self.assertEqual(_codes(findings, 'BLOCKING'), {'IDF-CORP-FIREWALL'})

  def test_patent_number_is_allowed_in_independent_mode(self):
    related = (
        _RELATED_TECHNOLOGY
        + ' U.S. Patent No. 8,765,432 describes a checkpoint tool.'
    )
    findings = self.lint_disclosure(
        _disclosure(related=related), independent=True
    )
    self.assert_clean(findings)

  def test_missing_required_section_is_blocking(self):
    text = _swap(_disclosure(), '## Technology Area', '## Field')
    findings = self.lint_disclosure(text)
    self.assertEqual(_codes(findings, 'BLOCKING'), {'IDF-MISSING-SEC'})
    self.assertIn(
        "'technology area'", _messages(findings, 'IDF-MISSING-SEC')[0]
    )


  def test_hash_line_in_fenced_block_is_not_a_heading(self):
    fence = '```bash\n# build the checkpoint tool\nmake tool\n```\n\n'
    findings = self.lint_disclosure(_disclosure(details=fence + _DETAILS))
    self.assert_clean(findings)

  def test_limiting_modals_in_disclosure_are_check(self):
    for word in ('required', 'essential', 'must'):
      with self.subTest(word=word):
        details = _swap(
            _DETAILS,
            'keeps a\nbaseline digest',
            f'keeps a {word}\nbaseline digest',
        )
        findings = self.lint_disclosure(_disclosure(details=details))
        self.assert_only_check(findings, 'IDF-LIMITING-MODALS')

  def test_unresolved_confirm_markers_in_disclosure_are_check(self):
    for marker in (
        '{INVENTOR_CONFIRM: confirm digest width}',
        '[Open: confirm host transport]',
    ):
      with self.subTest(marker=marker):
        details = _DETAILS + f'\n{marker}\n'
        findings = self.lint_disclosure(_disclosure(details=details))
        self.assert_only_check(findings, 'IDF-UNRESOLVED-CONFIRM')


class WorkingNoteModeTest(_LintTestCase):

  def test_clean_working_note_detected_in_auto_mode(self):
    resolved, findings = self.lint_resolved(_working_note(), 'auto')
    self.assertEqual(resolved, 'working-note')
    self.assert_clean(findings)

  def test_working_note_missing_required_sections_is_blocking(self):
    headings = (
        ('## Inventors and ownership', 'inventors and ownership'),
        ('## Dates and disclosure status', 'dates and disclosure status'),
        (
            '## Related disclosures the inventor knows of',
            'related disclosures',
        ),
        ('## Claim strategy blueprint', 'claim strategy blueprint'),
        ('## Open questions', 'open questions'),
    )
    for heading, label in headings:
      with self.subTest(label=label):
        text = _swap(_working_note(), heading, '## Miscellaneous')
        findings = self.lint(text, 'working-note')
        self.assertEqual(_codes(findings, 'BLOCKING'), {'WN-MISSING-SEC'})
        self.assertIn(f"'{label}'", _messages(findings, 'WN-MISSING-SEC')[0])

  def test_working_note_unresolved_confirm_markers_are_check(self):
    for marker in (
        ' {INVENTOR_CONFIRM: confirm conception date}',
        ' [Open: confirm EP filing]',
    ):
      with self.subTest(marker=marker):
        findings = self.lint(_working_note(extra=marker), 'working-note')
        self.assert_only_check(findings, 'WN-UNRESOLVED-CONFIRM')

  def test_working_note_and_disclosure_firewall_and_always_on(self):
    wn_cite = _working_note(extra=' See US 11,234,567 B2.')
    self.assertEqual(
        _codes(self.lint(wn_cite, 'working-note'), 'BLOCKING'),
        {'IDF-CORP-FIREWALL'},
    )
    self.assert_clean(self.lint(wn_cite, 'working-note', independent=True))
    # Patent citation outside Related Technology in disclosure is also caught.
    details_cite = _DETAILS + '\nCompares favorably with WO 2024/123456.\n'
    details_findings = self.lint(
        _disclosure(details=details_cite), 'disclosure'
    )
    self.assertEqual(
        _codes(details_findings, 'BLOCKING'), {'IDF-CORP-FIREWALL'}
    )
    # Hardware 'always-on' domain term is not flagged as a limiting modal.
    always_on = _DETAILS + '\nThe controller runs in an always-on domain.\n'
    self.assert_clean(self.lint(_disclosure(details=always_on), 'disclosure'))


class HardwareApplicationTest(_LintTestCase):
  """False positives that a realistic hardware claim set used to produce."""

  def test_realistic_hardware_application_is_clean(self):
    findings = self.lint(_hw_doc(), 'uspto')
    self.assert_clean(findings)
    self.assertEqual(_codes(findings, 'INFO'), {'USPTO-ABS-OK'})

  def test_trailing_verb_is_not_taken_as_the_head_noun(self):
    for steps in (
        # 'the counter value satisfies a threshold': verb after the phrase.
        'reading a counter value from a retention register; and\n'
        'determining that the retention register holds the counter value.',
        # 'a monotonic counter exceeds a threshold' introduces the counter.
        'determining that a monotonic counter exceeds a threshold; and\n'
        'writing the monotonic counter to a flash memory.',
        'reading a retention register, wherein the retention register '
        'keeps one bit.',
    ):
      with self.subTest(steps=steps):
        doc = _hw_doc(claims=_hw_method_claim(steps))
        self.assert_clean(self.lint(doc, 'uspto'))

  def test_trailing_verb_rule_keeps_unintroduced_head_nouns(self):
    cases = (
        # A plural head noun before a preposition is not a verb.
        (
            'reading a retention register; and\n'
            'storing the register snapshots in a flash memory.',
            "'the register snapshots'",
        ),
        # A plural head noun before a plural verb is not a verb.
        (
            'reading a retention register, wherein the register snapshots '
            'are stored in a flash memory.',
            "'the register snapshots'",
        ),
        # The subject before a real verb still needs an introduction.
        (
            'reading a retention register, wherein the session token '
            'unlocks a flash memory.',
            "'the session token'",
        ),
    )
    for steps, phrase in cases:
      with self.subTest(phrase=phrase, steps=steps):
        doc = _hw_doc(claims=_hw_method_claim(steps))
        findings = self.lint(doc, 'uspto')
        self.assert_only_check(findings, 'USPTO-112B-ANTECEDENT')
        message = _messages(findings, 'USPTO-112B-ANTECEDENT')[0]
        self.assertIn(phrase, message)
        self.assertNotIn('unlocks', message)

  def test_about_is_a_term_of_degree_only_before_a_quantity(self):
    for quantity in ('about 5 volts', 'about half a volt', 'about ten volts'):
      with self.subTest(quantity=quantity):
        claims = _swap(_HW_CLAIMS, 'is 2.5 volts.', f'is {quantity}.')
        findings = self.lint(claims, 'claims')
        self.assert_only_check(findings, 'USPTO-112B-DEGREE')
        message = _messages(findings, 'USPTO-112B-DEGREE')[0]
        self.assertIn('Claim 12', message)
        self.assertIn("'about'", message)
    for plain in (
        'storing information about the security controller',
        'storing a record about a reset signal',
    ):
      with self.subTest(plain=plain):
        claims = _swap(
            _HW_CLAIMS,
            'storing information about the\nsecurity controller',
            plain,
        )
        self.assert_clean(self.lint(claims, 'claims'))

  def test_claim_that_begins_with_the_depends_on_its_reference(self):
    parsed, parse_findings = patent_lint._parse_claims(_HW_CLAIMS)
    self.assertEqual(parse_findings, [])
    self.assertEqual([c.parent for c in parsed], _HW_PARENTS)
    cases = (
        # (claim text, parent, body cross-reference)
        ('The media storing instructions of claim 9, wherein x.', 9, False),
        ('The apparatus comprising the processor of claim 3.', 3, False),
        ('A device according to claim 1, wherein x.', 1, False),
        ('An apparatus as claimed in claim 2, comprising: x.', 2, False),
        ('A medium storing instructions to perform the method of claim 1.',
         None, True),
        ('An apparatus comprising means for performing the method of '
         'claim 1.', None, True),
        ('One or more media storing instructions to perform the method of '
         'claim 1.', None, True),
    )
    for text, parent, cross_ref in cases:
      with self.subTest(text=text):
        info = patent_lint._analyze_claim_refs(12, text)
        self.assertEqual(info.parent, parent)
        self.assertEqual(info.has_body_cross_ref, cross_ref)

  def test_all_spec_refnums_cross_checked_without_quantity_noise(self):
    spec = _swap(
        _SPEC,
        'FIG. 1 shows an',
        'FIG. 1 shows a system 100b, a variant 200c, a memory management unit '
        '(MMU) 110, and steps 202 and 204 (delay 250 ms, buffer 256 bytes, '
        'AES 256, 512-bit, section 101) with an',
    )
    diagram = (
        '\n# DRAWINGS\n\n```mermaid\nflowchart LR\n'
        '  %% old 199\n'
        '  A[Controller 102] --> B[Harness 104]\n'
        '  B --> C[Harness 106]\n  C --> D[Graph 108]\n```\n'
    )
    findings = self.lint(_uspto_doc(spec=spec) + diagram, 'uspto')
    self.assert_only_check(findings, 'USPTO-DRAWING-NUMERALS')
    msg = _messages(findings, 'USPTO-DRAWING-NUMERALS')[0]
    for expected in ('100b', '110', '200c', '202', '204'):
      self.assertIn(expected, msg)
    for ignored in ('250', '256', '512', '101', '199'):
      self.assertNotIn(ignored, msg)
    # Matching all numerals (including MMU 110 and block/step 202 without
    # false collision) is clean.
    clean_spec = _swap(
        spec,
        'each node of',
        'The MMU 110 runs at block 202 and step 202; each node of',
    ) if 'each node of' in spec else (
        spec + '\n[0008] The MMU 110 runs at block 202 and step 202.\n'
    )
    clean_diag = (
        '\n# DRAWINGS\n\n```mermaid\nflowchart LR\n'
        '  subgraph S["System 100b / Variant 200c"]\n'
        '    A[Controller 102] --> B[Harness 104]\n'
        '    B --> C[Harness 106]\n    C --> D[Graph 108]\n'
        '    D --> E[MMU 110]\n    E --> F[Step 202]\n    F --> G[Step 204]\n'
        '  end\n```\n'
    )
    self.assert_clean(
        self.lint(_uspto_doc(spec=clean_spec) + clean_diag, 'uspto')
    )

  def test_acronym_mass_noun_and_amendments_to_the_claims_heading(self):
    claims = (
        '1. A hardware controller mapped to a memory-mapped input/output '
        '(MMIO) address space, comprising:\n'
        '   a register region located at a base of the MMIO address space;\n'
        '   control circuitry configured to validate a size field against an '
        'expected size and write a status word upon completion; and\n'
        '   an interface circuit coupled to the register region and the '
        'control circuitry.\n'
    )
    self.assert_clean(self.lint(claims, 'claims'))
    reply = (
        '# AMENDMENT AND REPLY\n\n'
        '## Amendments to the Claims\n\n'
        '1. (Currently Amended) A method comprising: reading a '
        '<u>retention</u> register.\n\n'
        '## Remarks\n\n'
        'Support appears in [0004]. Two sentences follow cleanly.\n'
    )
    self.assert_clean(self.lint(reply, 'claims'))


class ProvisionalModeTest(_LintTestCase):

  def lint_provisional(self, text: str) -> Sequence[patent_lint.Finding]:
    return self.lint(text, 'provisional')

  def test_specification_without_claims_and_abstract_is_accepted(self):
    findings = self.lint_provisional(_HW_SPEC)
    self.assert_clean(findings)
    self.assertEqual(
        [f.code for f in findings if f.severity == 'INFO'], ['PROV-NO-CLAIMS']
    )
    message = _messages(findings, 'PROV-NO-CLAIMS')[0]
    self.assertIn('optional', message)
    self.assertIn('only for subject matter', message)

  def test_title_and_description_alone_are_enough(self):
    text = (
        '# ROLLBACK COUNTER\n\n# DETAILED DESCRIPTION\n\n'
        '[0001] A controller reads a counter value from a register.\n'
    )
    findings = self.lint_provisional(text)
    self.assert_clean(findings)
    self.assertEqual(_codes(findings, 'INFO'), {'PROV-NO-CLAIMS'})

  def test_missing_title_or_description_is_blocking(self):
    no_title = _swap(
        _HW_SPEC,
        '# RETENTION-BACKED ROLLBACK COUNTER FOR A SECURITY CONTROLLER\n\n',
        '',
    )
    no_detail = _swap(_HW_SPEC, '# DETAILED DESCRIPTION\n', '# NOTES\n')
    empty_detail = '# ROLLBACK COUNTER\n\n# DETAILED DESCRIPTION\n\n'
    cases = (
        ('PROV-NO-TITLE', no_title),
        ('PROV-NO-TITLE', 'A controller reads a counter value.\n'),
        ('PROV-SEC-MISSING', no_detail),
        ('USPTO-DESC-EMPTY', empty_detail),
    )
    for code, text in cases:
      with self.subTest(code=code, text=text[:40]):
        findings = self.lint_provisional(text)
        self.assertIn(code, _codes(findings, 'BLOCKING'))
        self.assertNotIn('USPTO-SEC-MISSING', _codes(findings, 'BLOCKING'))
    self.assertEqual(
        _codes(self.lint_provisional(no_title), 'BLOCKING'), {'PROV-NO-TITLE'}
    )
    self.assertEqual(
        _codes(self.lint_provisional(no_detail), 'BLOCKING'),
        {'PROV-SEC-MISSING'},
    )

  def test_sections_that_are_present_get_the_uspto_checks(self):
    findings = self.lint_provisional(_hw_doc())
    self.assert_clean(findings)
    self.assertEqual(_codes(findings, 'INFO'), {'USPTO-ABS-OK'})
    reordered = (
        f'{_HW_SPEC}\n# ABSTRACT\n\n{_HW_ABSTRACT}\n# CLAIMS\n\n{_HW_CLAIMS}'
    )
    cases = (
        ('USPTO-CLM-PERIOD', _hw_doc(claims=_swap(
            _HW_CLAIMS, 'is 2.5 volts.', 'is 2.5 volts'
        ))),
        ('USPTO-FIG-UNDECLARED', _hw_doc(spec=_swap(
            _HW_SPEC,
            'FIG. 1 is a block diagram of an example system.',
            'The drawings are schematic.',
        ))),
        ('USPTO-PARA-SEQ', _swap(
            _HW_SPEC, '[0004] FIG. 1 shows', '[0005] FIG. 1 shows'
        )),
        ('USPTO-SEC-ORDER', reordered),
    )
    for code, text in cases:
      with self.subTest(code=code):
        findings = self.lint_provisional(text)
        self.assertEqual(_codes(findings, 'BLOCKING'), {code})
    unsupported = _hw_doc(claims=_hw_method_claim(
        'reading a retention register; and\n'
        'storing a counter value in a quantum annealer.'
    ))
    self.assert_only_check(
        self.lint_provisional(unsupported), 'USPTO-112A-SUPPORT'
    )

  def test_auto_mode_never_selects_provisional(self):
    resolved, findings = self.lint_resolved(_HW_SPEC, 'auto')
    self.assertEqual(resolved, 'uspto')
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-SEC-MISSING'})


class ClaimsModeTest(_LintTestCase):

  def lint_claims(self, text: str) -> Sequence[patent_lint.Finding]:
    return self.lint(text, 'claims')

  def test_claims_only_input_forms_are_clean(self):
    for prefix in (
        '',
        '# CLAIMS\n\n',
        'What is claimed is:\n\n',
        '## CLAIMS:\n\nWhat is claimed is:\n\n',
        '# Rollback counter, claim draft 2\n\n',
    ):
      with self.subTest(prefix=prefix):
        findings = self.lint_claims(prefix + _HW_CLAIMS)
        self.assert_clean(findings)
        self.assertEqual(
            [f.code for f in findings if f.severity == 'INFO'],
            ['CLM-NO-SPEC'],
        )
        self.assertIn(
            'was not checked', _messages(findings, 'CLM-NO-SPEC')[0]
        )

  def test_claim_audits_run_without_section_or_support_findings(self):
    claims = _hw_method_claim(
        'reading a quantum annealer; and\n'
        'storing the session token in the cache'
    )
    findings = self.lint_claims(claims)
    self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-CLM-PERIOD'})
    self.assertEqual(_codes(findings, 'CHECK'), {'USPTO-112B-ANTECEDENT'})
    message = _messages(findings, 'USPTO-112B-ANTECEDENT')[0]
    self.assertIn("'the session token'", message)
    self.assertIn("'the cache'", message)
    cases = (
        ('USPTO-CLM-SEQ', _swap(
            _HW_CLAIMS, '12. The method', '14. The method'
        )),
        ('USPTO-CLM-PARENT', _swap(
            _HW_CLAIMS, '4. The method of claim 1', '4. The method of claim 5'
        )),
        ('USPTO-CLM-BRACKET', _swap(_HW_CLAIMS, '1. A method', '[1] A method')),
        ('USPTO-CLM-EMPTY', 'The claims are not written yet.\n'),
        ('GEN-TODO', _HW_CLAIMS + '\nTODO add a system claim.\n'),
    )
    for code, text in cases:
      with self.subTest(code=code):
        self.assertIn(code, _codes(self.lint_claims(text), 'BLOCKING'))
    fees = self.lint_claims(
        _HW_CLAIMS + ''.join(
            f'\n{num}. The method of claim 1, wherein the threshold is '
            f'{num} volts.\n' for num in range(13, 22)
        )
    )
    self.assert_only_check(fees, 'USPTO-CLM-TOTAL-FEE')

  def test_cli_accepts_claims_mode(self):
    self._path.write_text(_HW_CLAIMS, encoding='utf-8')
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      status = patent_lint.main([str(self._path), '--mode', 'claims'])
    self.assertEqual(status, 0)
    self.assertIn('patent_lint (claims)', out.getvalue())
    self.assertIn('0 BLOCKING, 0 CHECK', out.getvalue())


class ClaimListingTest(_LintTestCase):
  """Amended claim listing of an office-action reply, in claims mode."""

  def lint_claims(self, text: str) -> Sequence[patent_lint.Finding]:
    return self.lint(text, 'claims')

  def test_amended_listing_is_clean(self):
    findings = self.lint_claims(_hw_listing())
    self.assert_clean(findings)
    self.assertEqual(_codes(findings, 'INFO'), {'CLM-NO-SPEC'})

  def test_status_is_split_off_and_markings_are_resolved(self):
    parsed, parse_findings = patent_lint._parse_claims(
        _hw_listing(), listing=True
    )
    plain, _ = patent_lint._parse_claims(_HW_CLAIMS)
    self.assertEqual(parse_findings, [])
    self.assertEqual([c.number for c in parsed], list(range(1, 13)))
    self.assertEqual(
        [c.status for c in parsed],
        [
            'currently amended', 'original', 'canceled',
            'previously presented', 'original', 'new', 'withdrawn',
            'withdrawn - currently amended', 'original',
            'previously presented', 'not entered', 'original',
        ],
    )
    self.assertEqual(
        [c.number for c in parsed if c.marked], [1, 8]
    )
    for claim, original in zip(parsed, plain):
      with self.subTest(claim=claim.number):
        if claim.number in (3, 11):
          self.assertEqual(claim.text, '')
          self.assertIsNone(claim.parent)
        else:
          self.assertEqual(claim.text, ' '.join(original.text.split()))
          self.assertEqual(claim.parent, original.parent)
    self.assertEqual(
        patent_lint._resolve_markings(
            'a ~~first~~ <u>second</u> key[[s]] , and a value of .5 volts'
        ),
        'a second key, and a value of .5 volts',
    )

  def test_status_and_markings_are_read_in_claims_mode_only(self):
    parsed, _ = patent_lint._parse_claims(_hw_listing())
    self.assertEqual({c.status for c in parsed}, {None})
    self.assertTrue(parsed[0].text.startswith('(Currently Amended) A method'))
    self.assertIn('~~volatile~~', parsed[0].text)

  def test_dependency_on_canceled_or_not_entered_claim_is_blocking(self):
    for old, new, gone in (
        ('The method of claim 1, wherein the first', 'claim 3', '3'),
        ('The one or more non-transitory computer-readable media of claim 9',
         'claim 11', '11'),
    ):
      with self.subTest(gone=gone):
        listing = _swap(_hw_listing(), old, old.rsplit('claim', 1)[0] + new)
        findings = self.lint_claims(listing)
        self.assertEqual(_codes(findings, 'BLOCKING'), {'USPTO-CLM-PARENT'})
        message = _messages(findings, 'USPTO-CLM-PARENT')[0]
        self.assertIn(f'parent claim(s) {gone} ', message)
        self.assertIn(f'Claim(s) {gone} are canceled or not entered', message)

  def test_canceled_claims_keep_their_numbers_and_are_not_counted(self):
    listing = (
        '1. (Original) A method comprising: reading a retention register.\n\n'
        '2-4. (Canceled)\n\n'
        'Claims 5 to 6 (Not Entered)\n\n'
        '7. (Cancelled)\n\n'
        '8. (Previously Presented) The method of claim 1, wherein the '
        'retention register keeps one bit.\n'
    )
    parsed, parse_findings = patent_lint._parse_claims(listing, listing=True)
    self.assertEqual(parse_findings, [])
    self.assertEqual([c.number for c in parsed], list(range(1, 9)))
    self.assertEqual(
        [c.status for c in parsed[1:7]],
        ['canceled'] * 3 + ['not entered'] * 2 + ['canceled'],
    )
    self.assert_clean(self.lint_claims(listing))
    # 22 numbered claims with 2 of them canceled stay within the 20-claim fee.
    many = _hw_listing() + ''.join(
        f'\n{num}. (New) The method of claim 1, wherein the threshold is '
        f'{num} volts.\n' for num in range(13, 23)
    )
    self.assert_clean(self.lint_claims(many))

  def test_missing_status_identifier_is_check(self):
    listing = _swap(_hw_listing(), '5. (Original) The', '5. The')
    listing = _swap(listing, '12. (Original) The', '12. The')
    findings = self.lint_claims(listing)
    self.assert_only_check(findings, 'RESP-STATUS-MISSING')
    missing = [f for f in findings if f.code == 'RESP-STATUS-MISSING']
    self.assertEqual(len(missing), 1)
    self.assertIn('Claim(s) 5, 12 carry no status', missing[0].message)
    self.assertIn('37 CFR 1.121(c)', missing[0].message)
    self.assertEqual(missing[0].line, _line_with(listing, '5. The method'))
    # Claims without any status identifier are an ordinary claim set.
    self.assert_clean(self.lint_claims(_HW_CLAIMS))

  def test_markings_that_do_not_fit_the_status_are_check(self):
    cases = (
        # (old, new, claim number, status shown, 'no' when markings lack)
        ('wherein the first key is different',
         'wherein the first key is <u>different</u>',
         4, '(Previously Presented)', ''),
        ('wherein the flash memory comprises',
         'wherein the flash memory ~~includes~~ comprises',
         2, '(Original)', ''),
        ('receiving a command from a host',
         'receiving a command[[s]] from a host',
         6, '(New)', ''),
        ('from a ~~volatile~~ <u>retention</u> register[[s]];',
         'from a retention register;',
         1, '(Currently Amended)', 'no '),
        ('the processor is <u>further</u>',
         'the processor is further',
         8, '(Withdrawn - Currently Amended)', 'no '),
    )
    for old, new, number, status, lacking in cases:
      with self.subTest(number=number):
        listing = _swap(_hw_listing(), old, new)
        findings = self.lint_claims(listing)
        self.assert_only_check(findings, 'RESP-STATUS-MARKUP')
        markup = [f for f in findings if f.code == 'RESP-STATUS-MARKUP']
        self.assertEqual(len(markup), 1)
        self.assertIn(
            f"Claim {number} is marked '{status}' but contains {lacking}",
            markup[0].message,
        )
        start = re.search(rf'(?m)^{number}\. \(', listing).start()
        self.assertEqual(markup[0].line, listing.count('\n', 0, start) + 1)

  def test_claim_audits_run_on_the_amended_text(self):
    # The deleted text would be an antecedent error; the added text is one.
    listing = _swap(
        _hw_listing(),
        'writing the counter value to a flash memory when',
        'writing the ~~session token~~ counter value to <u>the cache '
        'and</u> a flash memory when',
    )
    findings = self.lint_claims(listing)
    self.assert_only_check(findings, 'USPTO-112B-ANTECEDENT')
    message = _messages(findings, 'USPTO-112B-ANTECEDENT')[0]
    self.assertIn("'the cache'", message)
    self.assertNotIn('session token', message)


class FindingLineTest(_LintTestCase):
  """Findings carry the 1-based input line when the position is known."""

  def by_code(
      self,
      findings: Sequence[patent_lint.Finding],
      code: str,
  ) -> patent_lint.Finding:
    matches = [f for f in findings if f.code == code]
    self.assertEqual(len(matches), 1, code)
    return matches[0]

  def test_section_claim_and_prose_findings_carry_lines(self):
    # A comment and a code block before the hits shift the line numbers; the
    # TODO inside the comment is not a hit.
    spec = _swap(
        _HW_SPEC,
        '# BACKGROUND\n',
        '<!-- reviewer note:\nTODO hidden in a comment\n-->\n\n'
        '```text\nTODO in a code block\n```\n\n# BACKGROUND\n',
    )
    spec = _swap(spec, 'Flash\nwrites are slow', 'Flash\nwrites are TODO slow')
    spec = _swap(spec, 'held\nin a key ladder', 'held\nin a seamless ladder')
    claims = _swap(_HW_CLAIMS, 'is 2.5 volts.', 'is about 2.5 volts')
    text = _hw_doc(spec=spec, claims=claims)
    findings = self.lint(text, 'uspto')
    expected = {
        'GEN-TODO': _line_with(text, 'writes are TODO slow'),
        'STYLE-R16-PRAISE': _line_with(text, 'in a seamless ladder'),
        'USPTO-CLM-PERIOD': _line_with(text, '12. The method'),
        'USPTO-112B-DEGREE': _line_with(text, '12. The method'),
        'USPTO-ABS-OK': _line_with(text, '# ABSTRACT OF THE DISCLOSURE'),
    }
    for code, line in expected.items():
      with self.subTest(code=code):
        self.assertEqual(self.by_code(findings, code).line, line)
    self.assertEqual(
        {f.code for f in findings}, set(expected), 'unexpected findings'
    )

  def test_format_sequence_and_figure_findings_carry_lines(self):
    spec = _swap(_HW_SPEC, '[0004] FIG. 1 shows', '[0005] FIG. 3 shows')
    text = _hw_doc(spec=spec)
    findings = self.lint(text, 'uspto')
    self.assertEqual(
        self.by_code(findings, 'USPTO-PARA-SEQ').line,
        _line_with(text, '[0005] FIG. 3 shows'),
    )
    self.assertEqual(
        self.by_code(findings, 'USPTO-FIG-UNMENTIONED').line,
        _line_with(text, '[0003] FIG. 1 is'),
    )
    self.assertEqual(
        self.by_code(findings, 'USPTO-FIG-UNDECLARED').line,
        _line_with(text, '[0005] FIG. 3 shows'),
    )
    reordered = (
        f'{_HW_SPEC}\n# ABSTRACT\n\n{_HW_ABSTRACT}\n# CLAIMS\n\n{_HW_CLAIMS}'
    )
    self.assertEqual(
        self.by_code(self.lint(reordered, 'uspto'), 'USPTO-SEC-ORDER').line,
        _line_with(reordered, '# CLAIMS'),
    )

  def test_finding_without_a_position_has_no_line(self):
    findings = self.lint(_HW_SPEC, 'uspto')
    missing = [f for f in findings if f.code == 'USPTO-SEC-MISSING']
    self.assertEqual([f.line for f in missing], [None, None])
    parsed, _ = patent_lint._parse_claims(_HW_CLAIMS)
    self.assertEqual({c.line for c in parsed}, {None})

  def test_stage_1_findings_carry_lines(self):
    text = _disclosure() + (
        '\n## Claim Strategy Blueprint\n\nMethod, system, and medium.\n'
    )
    blueprint = self.by_code(self.lint(text, 'disclosure'), 'IDF-BLUEPRINT')
    self.assertEqual(
        blueprint.line, _line_with(text, '## Claim Strategy Blueprint')
    )
    note = _working_note(extra=' See US 11,234,567 B2.')
    firewall = self.by_code(
        self.lint(note, 'working-note'), 'IDF-CORP-FIREWALL'
    )
    self.assertEqual(firewall.line, _line_with(note, 'US 11,234,567 B2'))

  def test_claims_mode_claim_lines_count_from_the_file_start(self):
    text = '# Draft\n\nWhat is claimed is:\n\n' + _swap(
        _HW_CLAIMS, 'different from the second\nkey.', 'different from a\nkey'
    )
    period = self.by_code(self.lint(text, 'claims'), 'USPTO-CLM-PERIOD')
    self.assertEqual(period.line, _line_with(text, '4. The method'))

  def test_text_and_json_output_show_the_line(self):
    text = _hw_doc(claims=_swap(_HW_CLAIMS, 'is 2.5 volts.', 'is 2.5 volts'))
    resolved, findings = self.lint_resolved(text, 'uspto')
    line = _line_with(text, '12. The method')
    shown = patent_lint._format_output(self._path, resolved, findings, False)
    self.assertIn(f'  [BLOCKING] USPTO-CLM-PERIOD L{line}: Claim 12 ', shown)
    payload = json.loads(
        patent_lint._format_output(self._path, resolved, findings, True)
    )
    by_code = {f['code']: f for f in payload['findings']}
    self.assertEqual(by_code['USPTO-CLM-PERIOD']['line'], line)
    self.assertEqual(payload['blocking_count'], 1)
    no_line = patent_lint.Finding('INFO', 'X', 'no position')
    self.assertIn(
        '  [INFO] X: no position',
        patent_lint._format_output(self._path, 'uspto', [no_line], False),
    )


class RuleCatalogTest(unittest.TestCase):

  def run_main(self, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      status = patent_lint.main(list(argv))
    return status, out.getvalue()

  def test_every_emitted_code_is_in_the_catalog_and_none_is_unused(self):
    source = pathlib.Path(patent_lint.__file__).read_text(encoding='utf-8')
    emitted = set(
        re.findall(r"\b_(?:hit_)?finding\(\s*'([A-Z0-9][A-Z0-9-]*)'", source)
    )
    self.assertGreater(len(emitted), 80)
    self.assertEqual(emitted - set(patent_lint._RULES), set(), 'not in catalog')
    self.assertEqual(set(patent_lint._RULES) - emitted, set(), 'never emitted')
    # Every finding takes its severity from the catalog: no Finding is built
    # with a literal severity outside _finding().
    literal = re.findall(r"\bFinding\(\s*'(?:BLOCKING|CHECK|INFO)'", source)
    self.assertEqual(literal, [])

  def test_catalog_entries_are_well_formed(self):
    topics = set()
    for code, rule in patent_lint._RULES.items():
      with self.subTest(code=code):
        self.assertIn(rule.severity, ('BLOCKING', 'CHECK', 'INFO'))
        self.assertIn(rule.topic, patent_lint._RULE_TOPICS)
        self.assertNotIn('\n', rule.description)
        self.assertTrue(rule.description.endswith('.'))
        topics.add(rule.topic)
    self.assertEqual(
        set(patent_lint._RULE_TOPICS),
        {'stage1', 'claims', 'specification', 'drawings', 'abstract',
         'format', 'style'},
    )
    self.assertEqual(topics, set(patent_lint._RULE_TOPICS))

  def test_list_rules_needs_no_file_and_prints_one_rule_per_line(self):
    status, output = self.run_main('--list-rules')
    self.assertEqual(status, 0)
    lines = output.splitlines()
    self.assertEqual(len(lines), len(patent_lint._RULES))
    for line, (code, rule) in zip(lines, patent_lint._RULES.items()):
      self.assertEqual(
          line.split(None, 3),
          [code, rule.severity, rule.topic, rule.description],
      )

  def test_list_rules_json_is_a_list_of_rules(self):
    status, output = self.run_main('--list-rules', '--json')
    self.assertEqual(status, 0)
    rules = json.loads(output)
    self.assertEqual([r['code'] for r in rules], list(patent_lint._RULES))
    self.assertEqual(
        rules[0],
        {
            'code': 'GEN-TODO',
            'severity': 'BLOCKING',
            'topic': 'format',
            'description': 'Unresolved TBD, TODO, FIXME, or XXX token.',
        },
    )

  def test_file_is_required_without_list_rules(self):
    with contextlib.redirect_stderr(io.StringIO()):
      with self.assertRaises(SystemExit) as raised:
        patent_lint.main([])
    self.assertEqual(raised.exception.code, 2)

  def test_help_lists_every_mode(self):
    shown = ' '.join(patent_lint._build_parser().format_help().split())
    self.assertIn(
        'auto, disclosure, working-note, uspto, provisional, claims', shown
    )
    self.assertIn('--list-rules', shown)


class RegressionFixesTest(unittest.TestCase):
  """Regression tests for disclosure, figure, title, claim, and fence fixes."""

  def _lint(self, text: str, mode: str) -> Sequence[patent_lint.Finding]:
    with tempfile.TemporaryDirectory() as tmp:
      path = pathlib.Path(tmp) / 'draft.md'
      path.write_text(text, encoding='utf-8')
      _, findings = patent_lint.lint_document(path, mode, independent=False)
      return findings

  def test_missing_use_by_org_flagged_even_when_use_by_others_present(self):
    text = (
        '# HARDWARE ROLLBACK LATCH\n\n'
        '## Problem\n\nConventional latches lose state on brownout.\n\n'
        '## Related Technology\n\nFlash counters wear out.\n\n'
        '## Details of Invention\n\n'
        + ('The controller updates a latch register on wake. ' * 60)
        + '\n\n```mermaid\nflowchart LR\n  A[Host 102] --> B[Latch 104]\n```\n\n'
        '```mermaid\nflowchart TD\n  C[Step 202] --> D[Step 204]\n```\n\n'
        '## Use of Invention by Others\n\n'
        'Detectable via bus protocol traces.\n\n'
        '## Technology Area\n\nHardware security.\n\n'
        '## Related Industry Standards\n\nNone identified.\n'
    )
    findings = self._lint(text, 'disclosure')
    missing = [f for f in findings if f.code == 'IDF-MISSING-SEC']
    self.assertTrue(
        any('use of invention by org' in f.message for f in missing),
        msg=str(missing),
    )

  def test_plural_fig_refs_and_brief_code_fence_no_false_positive(self):
    spec = (
        '# BACKGROUND\n\n[0001] Background text.\n\n'
        '# BRIEF SUMMARY OF THE INVENTION\n\n'
        '[0002] An orchestration controller receives a handoff trigger, '
        'computes a differential checkpoint, and instantiates a second '
        'execution harness.\n\n'
        '# BRIEF DESCRIPTION OF THE DRAWINGS\n\n'
        '[0003] FIG. 1 is a system diagram.\n\n'
        '[0004] FIG. 2 is a flow diagram.\n\n'
        '[0005] FIG. 3 is a state diagram.\n\n'
        '```text\nFIG. 99 inside a code fence is ignored.\n```\n\n'
        '# DETAILED DESCRIPTION\n\n'
        '[0006] FIGS. 1 and 2 show a controller 102A and harness 104B. '
        'FIGS. 1-3 illustrate the handoff sequence.\n'
    )
    doc = (
        f'# {_TITLE}\n\n{spec}\n'
        '# CLAIMS\n\n'
        '1. A computer-implemented method comprising:\n'
        '   receiving a trigger formatted per version 802.11.1;\n'
        '   computing a differential checkpoint; and\n'
        '   instantiating a second execution harness.\n\n'
        f'# ABSTRACT OF THE DISCLOSURE\n\n{_ABSTRACT}\n\n'
        '# DRAWINGS\n\n'
        '~~~mermaid\nflowchart LR\n'
        '  A[Controller 102A] --> B[Harness 104B]\n~~~\n'
    )
    findings = self._lint(doc, 'uspto')
    codes = {f.code for f in findings}
    self.assertNotIn('USPTO-FIG-UNMENTIONED', codes, msg=str(findings))
    self.assertNotIn('USPTO-FIG-UNDECLARED', codes, msg=str(findings))
    self.assertNotIn('USPTO-CLM-SINGLE-SENT', codes, msg=str(findings))
    self.assertNotIn('USPTO-DRAWING-NUMERALS', codes, msg=str(findings))

  def test_canceled_or_not_entered_claim_with_text_is_flagged(self):
    claims = (
        '# Amendments to the Claims\n\n'
        '1. (Original) A mug having a side wall.\n\n'
        '2. (Canceled) The mug of claim 1, wherein the wall is glass.\n\n'
        '3. (Not entered) ~~The mug of claim 1, wherein the wall is wood.~~\n'
    )
    findings = self._lint(claims, 'claims')
    markup = [f for f in findings if f.code == 'RESP-STATUS-MARKUP']
    self.assertEqual(len(markup), 2, msg=str(findings))

  def test_title_checks_new_prefix_missing_title_and_title_section_body(self):
    # Bare 'New ...' triggers USPTO-TITLE-WORD.
    findings_new = self._lint(_uspto_doc(title='New ' + _TITLE), 'uspto')
    self.assertIn('USPTO-TITLE-WORD', {f.code for f in findings_new})

    # Missing title in uspto mode triggers USPTO-NO-TITLE.
    no_title = f'{_SPEC}\n# CLAIMS\n\n{_CLAIMS}\n# ABSTRACT\n\n{_ABSTRACT}\n'
    findings_no_title = self._lint(no_title, 'uspto')
    self.assertIn('USPTO-NO-TITLE', {f.code for f in findings_no_title})

    # '# TITLE OF THE INVENTION' checks body text as the title.
    titled_body = (
        '# TITLE OF THE INVENTION\n\n'
        f'New {_TITLE}\n\n'
        f'{_SPEC}\n# CLAIMS\n\n{_CLAIMS}\n# ABSTRACT\n\n{_ABSTRACT}\n'
    )
    findings_body = self._lint(titled_body, 'uspto')
    self.assertNotIn('USPTO-NO-TITLE', {f.code for f in findings_body})
    self.assertIn('USPTO-TITLE-WORD', {f.code for f in findings_body})

  def test_commented_claims_heading_does_not_truncate_spec(self):
    spec_with_comment = _swap(
        _SPEC,
        '# DETAILED DESCRIPTION\n',
        '<!-- # CLAIMS -->\n# DETAILED DESCRIPTION\n',
    )
    spec_with_comment += '\n[0007] This uses a routine step.\n'
    doc = (
        f'# {_TITLE}\n\n{spec_with_comment}\n'
        f'# CLAIMS\n\n{_CLAIMS}\n# ABSTRACT\n\n{_ABSTRACT}\n'
    )
    findings = self._lint(doc, 'uspto')
    self.assertIn('USPTO-BERKHEIMER', {f.code for f in findings})

  def test_sentence_length_does_not_split_on_patent_abbreviations(self):
    # One long 42-word sentence packed with abbreviations should still trigger
    # STYLE-R13-SENTLEN rather than splitting into tiny fragments at each dot.
    long_sent = (
        '[0001] As illustrated in FIG. 1 and FIGS. 2 and 3 under 35 U.S.C. '
        '112 and 37 C.F.R. 1.75 for Patent No. 1234567 and Nos. 1 and 2, '
        'e.g. Smith et al. and i.e. the controller processes every single '
        'incoming packet payload with deterministic bounded cryptographic '
        'verification latency across all channels.'
    )
    finding = patent_lint._check_prose_sentence_length(
        long_sent, 'Specification'
    )
    self.assertIsNotNone(finding)
    assert finding is not None
    self.assertEqual(finding.code, 'STYLE-R13-SENTLEN')


class ReviewFixesTest(_LintTestCase):
  """Filing-draft markers, encodings, firewall forms, and claim counting."""

  def test_markers_and_template_slots_block_a_filing_draft(self):
    spec = _swap(
        _SPEC, 'FIG. 1 shows an orchestration controller 102',
        'FIG. 1 shows {mechanism} and an orchestration controller 102',
    )
    findings = self.lint(_uspto_doc(spec=spec), 'uspto')
    self.assertIn('GEN-TEMPLATE-SLOT', _codes(findings, 'BLOCKING'))
    marked = _SPEC + (
        '\n[0099] The counter {INVENTOR_CONFIRM: is four bits wide}. '
        '[Open: confirm the reset value] Filed as '
        '{APPLICANT_FILL: application number}.\n'
    )
    findings = self.lint(_uspto_doc(spec=marked), 'uspto')
    self.assertIn('GEN-UNRESOLVED-MARKER', _codes(findings, 'BLOCKING'))
    self.assertIn('GEN-APPLICANT-FILL', _codes(findings, 'CHECK'))
    self.assertNotIn('GEN-TEMPLATE-SLOT', _codes(findings, 'BLOCKING'))
    claims = self.lint('1. A method comprising {step}.\n', 'claims')
    self.assertIn('GEN-TEMPLATE-SLOT', _codes(claims, 'BLOCKING'))

  def test_set_notation_code_and_math_are_not_template_slots(self):
    for text in (
        'The tuple {slot, parity} is stored.',
        'The set {x | x > 0} is used.',
        'The value `{mechanism}` is a literal.',
        'The ratio $\\frac{a}{b}$ holds, and so does {0, 1}.',
        '```\n{mechanism}\n```',
    ):
      with self.subTest(text=text):
        findings = patent_lint._filing_marker_findings(
            text, patent_lint._Region(patent_lint._Locator(text))
        )
        self.assertEqual(findings, [])

  def test_legal_notice_is_flagged_in_filed_and_disclosure_text(self):
    spec = _SPEC + '\n[0099] This draft is not a legal opinion.\n'
    findings = self.lint(_uspto_doc(spec=spec), 'uspto')
    self.assertIn('GEN-LEGAL-NOTICE', _codes(findings, 'BLOCKING'))
    disclosure = _disclosure() + '\n> Draft, not a legal opinion.\n'
    findings = self.lint(disclosure, 'disclosure')
    self.assertIn('IDF-LEGAL-NOTICE', _codes(findings, 'CHECK'))

  def test_newpage_marker_is_not_claim_or_abstract_text(self):
    doc = _uspto_doc()
    with_marker = _swap(
        doc, '# ABSTRACT OF THE DISCLOSURE',
        '\\newpage\n\n# ABSTRACT OF THE DISCLOSURE',
    )
    self.assertEqual(
        [(f.code, f.line) for f in self.lint(with_marker, 'uspto')
         if f.severity != 'INFO'],
        [(f.code, f.line) for f in self.lint(doc, 'uspto')
         if f.severity != 'INFO'],
    )

  def test_bom_is_dropped_and_bad_encoding_is_an_input_error(self):
    self._path.write_bytes(b'\xef\xbb\xbf' + _uspto_doc().encode('utf-8'))
    _, findings = patent_lint.lint_document(self._path, 'uspto', False)
    self.assertNotIn('USPTO-NO-TITLE', _codes(findings, 'BLOCKING'))
    self._path.write_bytes(b'# TITLE \xd7 X\n')
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(
        io.StringIO()
    ):
      code = patent_lint.main([str(self._path), '--mode', 'uspto'])
    self.assertEqual(code, 2)
    self.assertIn('not valid UTF-8', err.getvalue())

  def test_sample_names_are_a_check_not_a_blocker(self):
    findings = self.lint(
        _working_note('\nInventor: Jane Smith of Acme Corp.\n'), 'working-note'
    )
    self.assertIn('GEN-SAMPLE-NAME', _codes(findings, 'CHECK'))
    self.assertNotIn('GEN-DUMMY-META', _codes(findings, 'BLOCKING'))
    findings = self.lint(
        _working_note('\nInventor: John Doe.\n'), 'working-note'
    )
    self.assertIn('GEN-DUMMY-META', _codes(findings, 'BLOCKING'))

  def test_firewall_patent_citation_forms(self):
    cited = (
        'US20200123456A1', 'U.S. Pat. Appl. Pub. No. 2020/0123456',
        'United States Patent 9,123,456', 'patent number 9123456',
        "the '456 patent", 'JP 2019-123456 A', 'CN112345678A',
        'KR 10-2020-0012345', 'EP 1 234 567 B1', 'DE 10 2019 123 456 A1',
        'U.S. Patent No. 9,123,456', 'US 9,123,456 B2', 'EP1234567',
        'WO 2020/123456',
    )
    for text in cited:
      with self.subTest(cited=text):
        self.assertIsNotNone(patent_lint._CORP_PATENT_CITE_RE.search(text))
    for text in (
        'commit CA1234567', 'part number AU1234567', 'JP1234567 board',
        'RFC 9000', 'ISO 26262', 'CVE-2024-12345', 'IEEE 802.11',
    ):
      with self.subTest(clean=text):
        self.assertIsNone(patent_lint._CORP_PATENT_CITE_RE.search(text))

  def test_patent_characterization_needs_a_patent_context(self):
    hit = patent_lint._PATENT_CHARACTERIZATION_RE.search
    self.assertIsNotNone(hit('Their product infringes the vendor patent.'))
    self.assertIsNotNone(hit("The competitor's patent is invalid."))
    self.assertIsNone(hit('An external infringement-detection method.'))
    findings = self.lint(
        _disclosure() + '\nTheir product infringes the vendor patent.\n',
        'disclosure',
    )
    self.assertIn('IDF-PATENT-CHARACTERIZATION', _codes(findings, 'CHECK'))

  def test_extra_disclosure_section_is_reported(self):
    findings = self.lint(
        _disclosure() + '\n## Inventors\n\nA. Rivera.\n', 'disclosure'
    )
    self.assertIn('IDF-EXTRA-SEC', _codes(findings, 'CHECK'))
    self.assertNotIn(
        'IDF-EXTRA-SEC', _codes(self.lint(_disclosure(), 'disclosure'), 'CHECK')
    )

  def test_prophetic_tense_covers_tests_and_measurements(self):
    hit = patent_lint._PAST_TENSE_TEST_RE.search
    for text in (
        'Tests showed that writes fell by 35%.', 'We measured 5 ms.',
        'Results confirmed the saving.', 'The delay was measured at 5 ms.',
        'Benchmarks demonstrated a gain.',
    ):
      with self.subTest(text=text):
        self.assertIsNotNone(hit(text))
    self.assertIsNone(hit('The controller tests the counter value.'))

  def test_single_figure_draft_that_says_fig_1(self):
    spec = _swap(
        _HW_SPEC,
        'FIG. 1 is a block diagram of an example system. FIG. 2 is a timing\n'
        'diagram of the example system.',
        'FIG. 1 is a block diagram of an example system.',
    )
    spec = _swap(
        spec, ' FIG. 2\nshows the timing of the reset signal.', ''
    )
    findings = self.lint(_hw_doc(spec=spec), 'uspto')
    self.assertIn('USPTO-FIG-SINGLE-LABEL', _codes(findings, 'CHECK'))

  def test_participle_and_verb_do_not_extend_the_noun_phrase(self):
    claims = (
        '1. A container comprising a side wall and a temperature indicator '
        'embedded in the side wall.\n\n'
        '2. The container of claim 1, wherein the temperature indicator '
        'changes color at a threshold temperature.\n'
    )
    findings = self.lint(claims, 'claims')
    self.assertNotIn('USPTO-112B-ANTECEDENT', _codes(findings, 'CHECK'))
    missing = self.lint(
        '1. A container comprising a side wall, wherein the pressure '
        'indicator changes color.\n', 'claims',
    )
    self.assertIn('USPTO-112B-ANTECEDENT', _codes(missing, 'CHECK'))

  def test_multiple_dependent_claims_count_per_claim_referred_to(self):
    lines = ['1. A method comprising reading a value.', '',
             '2. The method of claim 1, wherein the value is a count.', '',
             '3. The method of claim 1 or 2, wherein the value is signed.', '']
    for num in range(4, 21):
      lines += [f'{num}. The method of claim 1, wherein the value has '
                f'{num} bits.', '']
    findings = self.lint('\n'.join(lines), 'claims')
    message = _messages(findings, 'USPTO-CLM-TOTAL-FEE')
    self.assertEqual(len(message), 1)
    self.assertIn('21 total claims (20 written claims', message[0])
    parsed, _ = patent_lint._parse_claims('\n'.join(lines))
    self.assertEqual(patent_lint._fee_claim_count(parsed), 21)
    parsed[3:] = []
    parsed.append(dataclasses.replace(parsed[2], number=4, parent=3,
                                      is_multi_dependent=False,
                                      text='The method of claim 3.'))
    self.assertEqual(patent_lint._fee_claim_count(parsed), 6)

  def test_in_accordance_with_is_a_dependency(self):
    parsed, _ = patent_lint._parse_claims(
        '1. A method comprising reading a value.\n\n'
        '2. The method in accordance with claim 1, wherein the value is '
        'signed.\n'
    )
    self.assertEqual([claim.parent for claim in parsed], [None, 1])

  def test_revision_tags_in_a_claim_listing_are_check(self):
    listing = (
        '1. (Currently Amended) A container comprising a <ins>glazed</ins> '
        '<del>plain</del> side wall.\n'
    )
    findings = self.lint(listing, 'claims')
    self.assertEqual(len(_messages(findings, 'RESP-MARK-TAG')), 1)
    clean = (
        '1. (Currently Amended) A container comprising a <u>glazed</u> '
        '~~plain~~ side wall.\n'
    )
    self.assertEqual(_messages(self.lint(clean, 'claims'), 'RESP-MARK-TAG'), [])

  def test_marker_name_quoted_in_code_is_not_an_unresolved_marker(self):
    quoted = ' The `{INVENTOR_CONFIRM: ...}` and `[Open: ...]` forms are used.'
    findings = self.lint(_working_note(extra=quoted), 'working-note')
    self.assertNotIn('WN-UNRESOLVED-CONFIRM', {f.code for f in findings})

  def test_working_note_without_legal_notice_is_check(self):
    note = _working_note()
    self.assertEqual(_messages(self.lint(note, 'working-note'), 'WN-NO-NOTICE'), [])
    stripped = '\n'.join(
        line for line in note.splitlines() if 'legal opinion' not in line.lower()
    )
    self.assertEqual(
        len(_messages(self.lint(stripped, 'working-note'), 'WN-NO-NOTICE')), 1
    )

  def test_invalid_status_identifier_and_long_bracket_deletion(self):
    listing = (
        '1. (Amended) A container comprising a <u>glazed</u> side wall.\n\n'
        '2. (Currently Amended) The container of claim 1, wherein the side '
        'wall is [[ceramic and glazed]] <u>stoneware</u>.\n\n'
        '3. (Currently Amended) The container of claim 1, wherein the side '
        'wall has [[3]] <u>4</u> layers.\n'
    )
    findings = self.lint(listing, 'claims')
    invalid = _messages(findings, 'RESP-STATUS-INVALID')
    self.assertEqual(len(invalid), 1)
    self.assertIn("'(Amended)'", invalid[0])
    long_bracket = _messages(findings, 'RESP-BRACKET-LEN')
    self.assertEqual(len(long_bracket), 1)
    self.assertIn('Claim 2', long_bracket[0])
    self.assertEqual(_codes(findings, 'BLOCKING'), set())


if __name__ == '__main__':
  unittest.main()
