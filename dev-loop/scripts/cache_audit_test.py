#!/usr/bin/env -S python3 -P -B
"""Unit tests for dev-loop/scripts/cache_audit.py."""

from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cache_audit  # noqa: E402


def _write_jsonl(path: pathlib.Path, records: list[dict[str, object]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


class CacheAuditTests(unittest.TestCase):
    def _run(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        code = cache_audit.main(list(args), stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def test_clean_claude_code_transcript_dedups_chunks_and_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "session.jsonl"
            _write_jsonl(
                p,
                [
                    {"type": "user", "message": {"role": "user", "content": "Fix bug A"}},
                    # Streaming chunks of same message.id must deduplicate to 1 call.
                    {
                        "type": "assistant",
                        "message": {
                            "id": "msg_1",
                            "model": "claude-sonnet-5-5",
                            "usage": {
                                "input_tokens": 100,
                                "cache_creation_input_tokens": 15_000,
                                "cache_read_input_tokens": 0,
                                "output_tokens": 50,
                            },
                        },
                    },
                    {
                        "type": "assistant",
                        "message": {
                            "id": "msg_1",
                            "model": "claude-sonnet-5-5",
                            "usage": {
                                "input_tokens": 100,
                                "cache_creation_input_tokens": 15_000,
                                "cache_read_input_tokens": 0,
                                "output_tokens": 400,
                            },
                        },
                    },
                    # Tool result stays inside Turn 1 (must NOT increment turn counter).
                    {
                        "type": "user",
                        "message": {
                            "role": "user",
                            "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}],
                        },
                    },
                    {
                        "type": "assistant",
                        "message": {
                            "id": "msg_2",
                            "model": "claude-sonnet-5-5",
                            "usage": {
                                "input_tokens": 50,
                                "cache_creation_input_tokens": 2_000,
                                "cache_read_input_tokens": 15_100,
                                "output_tokens": 300,
                            },
                        },
                    },
                    # Turn 2: reads almost all of Turn 1's 17,150 prompt from cache -> clean!
                    {"type": "user", "message": {"role": "user", "content": "Now fix bug B"}},
                    {
                        "type": "assistant",
                        "message": {
                            "id": "msg_3",
                            "model": "claude-sonnet-5-5",
                            "usage": {
                                "input_tokens": 20,
                                "cache_creation_input_tokens": 1_200,
                                "cache_read_input_tokens": 17_100,
                                "output_tokens": 250,
                            },
                        },
                    },
                ],
            )
            code, out, err = self._run(str(p), "--json", "--strict")
            self.assertEqual(code, 0, msg=f"{out}\n{err}")
            data = json.loads(out)
            self.assertEqual(data["turns"], 2)
            self.assertEqual(data["calls"], 3)
            self.assertEqual(data["output_total"], 950)
            self.assertEqual(data["defects"], [])

    def test_detects_shortfall_d1_d3_and_uncached_tail_d4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "broken.jsonl"
            _write_jsonl(
                p,
                [
                    {"turn": 1, "fresh_input": 50, "cache_write_tokens": 40_000, "cache_read_tokens": 0, "output": 500},
                    # Turn 2: prefix rewrite — only 3,749 read from cache out of 40,050 prior prompt!
                    {
                        "turn": 2,
                        "fresh_input": 50,
                        "cache_write_tokens": 38_000,
                        "cache_read_tokens": 3_749,
                        "output": 400,
                    },
                    # Turn 2 call 2: D4 uncached tail (6,500 fresh_input alongside cache reads).
                    {
                        "turn": 2,
                        "fresh_input": 6_500,
                        "cache_write_tokens": 0,
                        "cache_read_tokens": 41_749,
                        "output": 300,
                    },
                ],
            )
            code, out, _ = self._run(str(p), "--json", "--strict")
            self.assertEqual(code, 1)
            data = json.loads(out)
            kinds = [d["kind"] for d in data["defects"]]
            self.assertEqual(kinds, ["shortfall", "uncached_tail"])
            self.assertEqual(data["defects"][0]["shortfall"], 40_050 - 3_749)
            self.assertEqual(data["defects"][1]["fresh_input"], 6_500)

    def test_compaction_marker_suppresses_false_shortfall_alarm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "compacted.jsonl"
            _write_jsonl(
                p,
                [
                    {"type": "user", "message": {"role": "user", "content": "Turn 1"}},
                    {
                        "type": "assistant",
                        "message": {
                            "id": "m1",
                            "usage": {
                                "input_tokens": 100,
                                "cache_creation_input_tokens": 80_000,
                                "cache_read_input_tokens": 0,
                                "output_tokens": 200,
                            },
                        },
                    },
                    {"type": "system", "subtype": "compact_boundary"},
                    {"type": "user", "message": {"role": "user", "content": "Turn 2 after compact"}},
                    {
                        "type": "assistant",
                        "message": {
                            "id": "m2",
                            "usage": {
                                "input_tokens": 100,
                                "cache_creation_input_tokens": 20_000,
                                "cache_read_input_tokens": 10_000,
                                "output_tokens": 200,
                            },
                        },
                    },
                ],
            )
            code, out, err = self._run(str(p), "--json", "--strict")
            self.assertEqual(code, 0, msg=f"{out}\n{err}")
            data = json.loads(out)
            self.assertEqual(data["defects"], [])
            self.assertEqual(data["compaction_events"], 1)

    def test_missing_file_returns_exit_2(self) -> None:
        code, _, err = self._run("/nonexistent/does-not-exist.jsonl")
        self.assertEqual(code, 2)
        self.assertIn("transcript not found", err)


if __name__ == "__main__":
    unittest.main()
