#!/usr/bin/env -S python3 -P -B
"""Unit tests for mine_signals.py.

Run from any working directory:
  <path>/mine_signals_test.py -v
"""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import mine_signals  # pylint: disable=wrong-import-position

_SEP = mine_signals._FIELD_SEP
_REC = mine_signals._RECORD_SEP
_RATIONALE = (
    'Instead of pre-filling a buffer in RAM, this workaround eliminates copy '
    'overhead and reduces latency across the trust boundary.\n'
)


def _record(sha: str, subject: str, files: str, body: str = _RATIONALE) -> str:
  """Builds one git log record in the format that scan_git_history asks."""
  return (
      f'{_REC}{sha}{_SEP}2026-10-01{_SEP}2026-09-20{_SEP}'
      f'Alex Rivera <alex@example.com>'
      f'{_SEP}{subject}{_SEP}{body}{_SEP}{files}\n'
  )


def _git(repo: pathlib.Path, *args: str) -> None:
  """Runs a git command inside repo."""
  subprocess.run(
      ['git', '-C', str(repo), *args], check=True, capture_output=True
  )


def _init_repo(repo: pathlib.Path) -> None:
  """Creates an empty git repository with a committer identity."""
  subprocess.run(['git', 'init', '-q', str(repo)], check=True)
  _git(repo, 'config', 'user.email', 'dev@example.com')
  _git(repo, 'config', 'user.name', 'Dev One')


class ScanTextTest(unittest.TestCase):

  def test_code_signals_rank_workaround_and_invariant_high(self):
    src = (
        '// WORKAROUND: silicon bug causes stale read after sleep.\n'
        '// INVARIANT: do not reorder this fence before the atomic swap.\n'
        'void flush_zero_copy(void) {}\n'
    )
    lead = mine_signals.scan_text(src, 'driver.c', is_doc=False)
    self.assertIsNotNone(lead)
    self.assertEqual(lead.kind, 'code')
    self.assertEqual(
        set(lead.categories),
        {'workaround', 'invariant', 'concurrency_atomicity',
         'extreme_constraint'},
    )
    self.assertGreaterEqual(lead.score, 20)

  def test_interface_definitions_are_leads_without_friction_words(self):
    for src in (
        'struct __attribute__((packed)) frame { uint8_t opcode; };\n',
        '#[repr(C)]\npub struct Header { version: u8 }\n',
        '/* The wire format carries a protocol version byte. */\n',
    ):
      with self.subTest(src=src):
        lead = mine_signals.scan_text(src, 'proto.h', is_doc=False)
        self.assertIsNotNone(lead)
        self.assertEqual(lead.categories, ('interface_boundary',))

  def test_doc_signals_detect_alternatives_threats_and_proposals(self):
    doc = (
        '# Design Doc\n\n'
        '## Alternatives Considered\n\n'
        'The conventional approach fails under brownout because of a\n'
        'fundamental limit in flash write latency.\n\n'
        '## Threat Model\n\n'
        'Protects the isolation boundary against replay attack.\n\n'
        'We propose to standardize the command frame.\n'
    )
    lead = mine_signals.scan_text(doc, 'design.md', is_doc=True)
    self.assertIsNotNone(lead)
    self.assertEqual(
        set(lead.categories),
        {'alternatives_rejected', 'contradiction_bottleneck',
         'threat_and_mitigation', 'proposal_delta', 'concurrency_atomicity'},
    )

  def test_document_is_scored_on_code_cues_too(self):
    text = (
        'WORKAROUND for silicon bug. INVARIANT: do not reorder.\n'
        'A lock-free, zero-copy wire format. This is subtle.\n'
    )
    doc = mine_signals.scan_text(text, 'design.md', is_doc=True)
    code = mine_signals.scan_text(text, 'design.c', is_doc=False)
    self.assertIsNotNone(doc)
    self.assertEqual(doc.kind, 'doc')
    self.assertEqual(doc.score, code.score)
    self.assertIn('workaround', doc.categories)

  def test_repeated_hits_of_one_category_are_capped(self):
    one = mine_signals.scan_text('// workaround\n', 'a.c', is_doc=False)
    many = mine_signals.scan_text('// workaround\n' * 50, 'a.c', is_doc=False)
    self.assertEqual(many.score - one.score, mine_signals._REPEAT_HIT_CAP)

  def test_plain_boilerplate_returns_none(self):
    self.assertIsNone(mine_signals.scan_text(
        'int add(int a, int b) { return a + b; }\n', 'math.c', is_doc=False
    ))

  def test_extreme_constraint_inflected_terms_match(self):
    for term in (
        'wear-leveling', 'glitch-resistant', 'zero-allocation',
        'side-channels', 'fault-injections',
    ):
      with self.subTest(term=term):
        lead = mine_signals.scan_text(f'// {term}\n', 'hw.c', is_doc=False)
        self.assertIsNotNone(lead)
        self.assertIn('extreme_constraint', lead.categories)

  def test_hits_prefer_distinct_categories_before_repeats(self):
    src = (
        '// workaround 1\n'
        '// workaround 2\n'
        '// workaround 3\n'
        '// workaround 4\n'
        '// INVARIANT: ordering requirement\n'
        '// wear-leveling ring\n'
    )
    lead = mine_signals.scan_text(src, 'flash.c', is_doc=False, max_hits=5)
    self.assertIsNotNone(lead)
    top_three = [hit.category for hit in lead.hits[:3]]
    self.assertEqual(
        top_three, ['workaround', 'invariant', 'extreme_constraint']
    )


class ScanDirectoryTest(unittest.TestCase):

  def test_directory_skips_excluded_and_binary_files(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      (root / 'src').mkdir()
      (root / 'src' / 'core.rs').write_text(
          '// WORKAROUND: lock-free ring avoids race condition\n',
          encoding='utf-8',
      )
      (root / 'spec.md').write_text(
          '## Alternatives Considered\nRejected because of latency.\n',
          encoding='utf-8',
      )
      (root / 'src' / 'plain.py').write_text('print("x")\n', encoding='utf-8')
      (root / 'blob.c').write_bytes(b'\x00\x01WORKAROUND\x00')
      (root / 'build').mkdir()
      (root / 'build' / 'gen.c').write_text('// WORKAROUND\n', encoding='utf-8')

      stats, leads = mine_signals.scan_directory(root)
      self.assertEqual(stats.files_scanned, 3)
      self.assertEqual(stats.leads_total, 2)
      self.assertFalse(stats.cap_reached)
      self.assertEqual(stats.skipped_large, ())
      self.assertEqual(stats.by_top_dir, (('.', 1, 1), ('src', 2, 1)))
      self.assertEqual(
          {lead.path for lead in leads}, {'src/core.rs', 'spec.md'}
      )

  def test_file_cap_and_size_skips_are_reported(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      for index in range(3):
        (root / f'f{index}.c').write_text('// workaround\n', encoding='utf-8')
      (root / 'big.c').write_text(
          '// workaround\n' + 'x' * (mine_signals._MAX_FILE_BYTES + 1),
          encoding='utf-8',
      )
      stats, _ = mine_signals.scan_directory(root, max_files=2)
      self.assertEqual(stats.files_scanned, 2)
      self.assertTrue(stats.cap_reached)
      self.assertEqual(stats.skipped_large, ('big.c',))
      report = mine_signals.ScanReport(str(root), stats, ())
      text = mine_signals.format_report(report, as_json=False)
      self.assertIn('**File cap reached:** yes, stopped at 2 files', text)
      self.assertIn('**Skipped for size:** 1', text)
      self.assertIn('  * `big.c`', text)
      self.assertIn('An unflagged file was not judged.', text)
      full, _ = mine_signals.scan_directory(root)
      self.assertFalse(full.cap_reached)

  def test_unsupported_types_and_excluded_dirs_are_reported(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      root = pathlib.Path(tmp_dir)
      for rel in (
          'src/a.c', 'src/Makefile', 'src/n.ipynb', 'docs/spec.pdf',
          'docs/design.html', 'docs/more.html', 'build/gen.py',
          'src/vendor/lib.c', '.git/config',
      ):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('// workaround\n', encoding='utf-8')
      stats, leads = mine_signals.scan_directory(root)
      self.assertEqual([lead.path for lead in leads], ['src/a.c'])
      self.assertEqual(
          stats.skipped_types,
          (('.html', 2), ('(no extension)', 1), ('.ipynb', 1), ('.pdf', 1)),
      )
      self.assertEqual(stats.excluded_dirs, ('build', 'src/vendor'))
      report = mine_signals.ScanReport(str(root), stats, leads)
      text = mine_signals.format_report(report, as_json=False)
      self.assertIn('**Not scanned, file type not supported:** 5', text)
      self.assertIn('  * `.html`: 2', text)
      self.assertIn('**Excluded directories not entered:** 2', text)
      self.assertIn('  * `src/vendor/`', text)


class GitHistoryTest(unittest.TestCase):

  def test_parse_git_log_scores_rationale_and_skips_merges(self):
    raw = (
        _record('abc1234', 'Avoid scratch buffer via zero-copy bus mapping',
                'src/bus.c\nsrc/driver.h')
        + _record('def5678', 'Merge branch main', 'a.c')
        + _record('1112223', 'Fix typo in comment', 'README.md',
                  body='Small typo.')
    )
    commits = mine_signals.parse_git_log(raw)
    self.assertEqual([c.sha for c in commits], ['abc1234'])
    self.assertEqual(commits[0].author, 'Alex Rivera <alex@example.com>')
    self.assertEqual(commits[0].files, ('src/bus.c', 'src/driver.h'))
    self.assertIn('workaround_or_errata', commits[0].categories)
    self.assertIn('tradeoff_or_alternative', commits[0].categories)

  def test_structural_shift_inflected_terms_match(self):
    for term in (
        'deduplication', 'pipelining', 'speculative', 'compression', 'batching',
    ):
      with self.subTest(term=term):
        commits = mine_signals.parse_git_log(_record(
            'abc1234', f'Add {term} stage', 'src/core.rs', body='Details.\n',
        ))
        self.assertEqual(len(commits), 1)
        self.assertIn('structural_shift', commits[0].categories)

  def test_commit_that_mostly_touches_build_files_is_demoted(self):
    code = mine_signals.parse_git_log(
        _record('aaa1111', 'Change the bus mapping', 'src/bus.c\nsrc/bus.h')
    )[0]
    build = mine_signals.parse_git_log(_record(
        'bbb2222', 'Change the bus mapping',
        'Cargo.lock\nBUILD.bazel\nsrc/bus.c',
    ))[0]
    self.assertNotIn('mostly_build_files', code.categories)
    self.assertIn('mostly_build_files', build.categories)
    self.assertEqual(build.score, code.score // 2)

  def test_routine_subject_is_demoted(self):
    real = mine_signals.parse_git_log(
        _record('aaa1111', 'Change the bus mapping', 'src/bus.c')
    )[0]
    rename = mine_signals.parse_git_log(
        _record('ccc3333', 'Renamed internal functions', 'src/bus.c')
    )[0]
    self.assertIn('routine_subject', rename.categories)
    self.assertEqual(rename.score, real.score // 2)

  def test_document_hits_are_spread_across_the_file(self):
    text = '\n'.join(
        f'Line {n}: we rejected this alternative because of a trade-off.'
        for n in range(1, 201)
    )
    lead = mine_signals.scan_text(text, 'DESIGN.md', is_doc=True)
    self.assertIsNotNone(lead)
    self.assertGreater(lead.hits[-1].line, 150)
    self.assertEqual(lead.hits[0].line, 1)

  def test_history_is_limited_to_the_target_directory(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      repo = pathlib.Path(tmp_dir)
      _init_repo(repo)
      for sub in ('alpha', 'beta'):
        (repo / sub).mkdir()
        (repo / sub / 'f.c').write_text('int x;\n', encoding='utf-8')
        _git(repo, 'add', '.')
        _git(
            repo, 'commit', '-q', '-m', f'{sub}: workaround instead of locks',
            '-m', _RATIONALE,
        )
      alpha = mine_signals.scan_git_history(repo / 'alpha')
      self.assertEqual(
          [c.subject for c in alpha], ['alpha: workaround instead of locks']
      )
      self.assertEqual(len(mine_signals.scan_git_history(repo)), 2)
      one_file = mine_signals.scan_git_history(repo / 'beta' / 'f.c')
      self.assertEqual(
          [c.subject for c in one_file], ['beta: workaround instead of locks']
      )


class CliTest(unittest.TestCase):

  def run_main(self, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
      status = mine_signals.main(list(argv))
    return status, out.getvalue(), err.getvalue()

  def test_json_output_on_a_real_git_repo(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      repo = pathlib.Path(tmp_dir)
      _init_repo(repo)
      (repo / 'engine.py').write_text(
          '# INVARIANT: atomic commit before index swap\n', encoding='utf-8'
      )
      _git(repo, 'add', 'engine.py')
      _git(
          repo, 'commit', '-q', '-m', 'Atomic double-buffered commit',
          '-m', 'Instead of locking writes, use atomic swap to reduce '
          'latency on crash recovery.',
      )
      status, out, _ = self.run_main(str(repo), '--git', '--json')
      self.assertEqual(status, 0)
      payload = json.loads(out)
      self.assertEqual(payload['stats']['files_scanned'], 1)
      self.assertEqual(payload['stats']['cap_reached'], False)
      self.assertEqual(len(payload['file_leads']), 1)
      self.assertEqual(len(payload['commit_leads']), 1)
      self.assertEqual(payload['git_error'], '')
      self.assertEqual(
          payload['commit_leads'][0]['author'], 'Dev One <dev@example.com>'
      )
      self.assertRegex(
          payload['commit_leads'][0]['author_date'], r'^\d{4}-\d{2}-\d{2}$'
      )

  def test_git_failure_keeps_the_file_leads_and_exits_1(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      (pathlib.Path(tmp_dir) / 'a.c').write_text(
          '// WORKAROUND: race condition\n', encoding='utf-8'
      )
      status, out, err = self.run_main(tmp_dir, '--git')
    self.assertEqual(status, 1)
    self.assertIn('* `a.c` (code, score', out)
    self.assertIn('## Git history', out)
    self.assertIn('* Not scanned:', out)
    self.assertIn('git history scan failed', err)

  def test_missing_path_exits_2(self):
    status, out, err = self.run_main('/nonexistent/path/for/mine_signals')
    self.assertEqual((status, out), (2, ''))
    self.assertIn('path not found', err)

  def test_git_with_zero_rationale_commits_prints_none_section(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      repo = pathlib.Path(tmp_dir)
      _init_repo(repo)
      (repo / 'plain.py').write_text('x = 1\n', encoding='utf-8')
      _git(repo, 'add', 'plain.py')
      _git(repo, 'commit', '-q', '-m', 'Add file')
      status, out, _ = self.run_main(str(repo), '--git')
    self.assertEqual(status, 0)
    self.assertIn('## Top git rationale commits\n', out)
    self.assertIn('* **Commits read:** 1', out)
    self.assertTrue(out.rstrip().endswith('* None.'))

  def test_non_positive_numeric_flags_exit_2(self):
    with tempfile.TemporaryDirectory() as tmp_dir:
      for flag, val in (
          ('--top', '0'),
          ('--top', '-3'),
          ('--max-commits', '0'),
          ('--max-files', '0'),
      ):
        with self.subTest(flag=flag, val=val):
          status, out, err = self.run_main(tmp_dir, flag, val)
          self.assertEqual((status, out), (2, ''))
          self.assertIn(flag, err)


if __name__ == '__main__':
  unittest.main()
