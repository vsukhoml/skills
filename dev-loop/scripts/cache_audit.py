#!/usr/bin/env -S python3 -P -B
"""Audit coding-agent session transcripts for silent prompt-cache rewrites.

Implements the two-number cache-health diagnostic from Torun & Yilmaz (2026):
1. Shortfall rule (D1-D3 prefix/effort/tool rewrites): on every resumed turn,
   compare the first call's `cache_read` against the prior turn's final total
   prompt (`fresh_input + cache_write + cache_read`). A shortfall exceeding
   both `--shortfall-tokens` (default 5,000) and `--shortfall-ratio` (default
   10%) flags a prefix rewrite (unless explicit compaction occurred).
2. Uncached-tail rule (D4 displaced cache breakpoint): flag any call after the
   first cached call whose uncached `fresh_input` exceeds `--fresh-tail-tokens`
   (default 2,000).

Supports Claude Code native JSONL transcripts and generic normalized JSONL
records containing `{turn, usage}` or top-level token fields.

Exit codes:
  0  Audit succeeded (and zero defects when `--strict` is set).
  1  One or more cache defects detected under `--strict`.
  2  CLI usage or file-read error.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import pathlib
import sys
from typing import Final, TextIO

DEFAULT_SHORTFALL_TOKENS: Final = 5_000
DEFAULT_SHORTFALL_RATIO: Final = 0.10
DEFAULT_FRESH_TAIL_TOKENS: Final = 2_000


@dataclass(frozen=True, slots=True)
class CallUsage:
    """Normalized token usage for a single model API call."""

    turn: int
    call_index: int
    model: str
    fresh_input: int
    cache_write: int
    cache_read: int
    output: int
    message_id: str = ""

    @property
    def prompt_tokens(self) -> int:
        return self.fresh_input + self.cache_write + self.cache_read


@dataclass(frozen=True, slots=True)
class CacheDefect:
    """A single detected prompt-cache anomaly."""

    kind: str  # "shortfall" (D1-D3) or "uncached_tail" (D4)
    turn: int
    call_index: int
    message: str
    prev_prompt: int = 0
    cache_read: int = 0
    shortfall: int = 0
    fresh_input: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "turn": self.turn,
            "call_index": self.call_index,
            "message": self.message,
            "prev_prompt": self.prev_prompt,
            "cache_read": self.cache_read,
            "shortfall": self.shortfall,
            "fresh_input": self.fresh_input,
        }


@dataclass(frozen=True, slots=True)
class AuditReport:
    """Aggregate cache-health metrics and detected defects for one transcript."""

    path: str
    turns: int
    calls: int
    fresh_input_total: int
    cache_write_total: int
    cache_read_total: int
    output_total: int
    compaction_events: int
    defects: tuple[CacheDefect, ...]

    @property
    def cache_hit_ratio(self) -> float:
        denom = self.fresh_input_total + self.cache_write_total + self.cache_read_total
        return (self.cache_read_total / denom) if denom > 0 else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "turns": self.turns,
            "calls": self.calls,
            "fresh_input_total": self.fresh_input_total,
            "cache_write_total": self.cache_write_total,
            "cache_read_total": self.cache_read_total,
            "output_total": self.output_total,
            "cache_hit_ratio": round(self.cache_hit_ratio, 4),
            "compaction_events": self.compaction_events,
            "defects": [d.to_dict() for d in self.defects],
        }


def _as_int(val: object) -> int:
    if isinstance(val, bool):
        return 0
    if isinstance(val, int):
        return max(val, 0)
    return 0


def _is_user_turn_boundary(rec: Mapping[str, object]) -> bool:
    """Return True when a Claude Code JSONL record begins a new user turn."""
    if rec.get("type") != "user" or rec.get("isMeta") is True:
        return False
    msg = rec.get("message")
    if not isinstance(msg, Mapping):
        return False
    content = msg.get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        has_tool_result = False
        has_user_text = False
        for block in content:
            if isinstance(block, Mapping):
                btype = block.get("type")
                if btype == "tool_result":
                    has_tool_result = True
                elif btype == "text" and isinstance(block.get("text"), str) and block["text"].strip():
                    has_user_text = True
        return has_user_text and not has_tool_result
    return False


def _is_compaction_marker(rec: Mapping[str, object]) -> bool:
    """Return True when a transcript record signals an intentional context compaction."""
    rtype = str(rec.get("type", "")).lower()
    subtype = str(rec.get("subtype", "")).lower()
    if "compact" in rtype or "compact" in subtype:
        return True
    if rec.get("isCompactSummary") is True:
        return True
    return False


def _extract_usage(rec: Mapping[str, object]) -> tuple[str, str, int, int, int, int] | None:
    """Extract `(message_id, model, fresh, write, read, output)` if present."""
    msg = rec.get("message")
    if isinstance(msg, Mapping):
        usage = msg.get("usage")
        if isinstance(usage, Mapping):
            fresh = _as_int(usage.get("input_tokens"))
            write = _as_int(usage.get("cache_creation_input_tokens"))
            read = _as_int(usage.get("cache_read_input_tokens"))
            out = _as_int(usage.get("output_tokens"))
            if fresh or write or read or out:
                mid = str(msg.get("id", ""))
                model = str(msg.get("model", ""))
                return mid, model, fresh, write, read, out

    usage_top = rec.get("usage")
    src: Mapping[str, object] = usage_top if isinstance(usage_top, Mapping) else rec
    has_any_key = any(
        k in src
        for k in (
            "input_tokens",
            "fresh_input",
            "cache_creation_input_tokens",
            "cache_write_tokens",
            "cache_read_input_tokens",
            "cache_read_tokens",
        )
    )
    if not has_any_key:
        return None
    fresh = _as_int(src.get("fresh_input", src.get("input_tokens")))
    write = _as_int(src.get("cache_write_tokens", src.get("cache_creation_input_tokens")))
    read = _as_int(src.get("cache_read_tokens", src.get("cache_read_input_tokens")))
    out = _as_int(src.get("output_tokens", src.get("output")))
    if not (fresh or write or read or out):
        return None
    mid = str(rec.get("id", ""))
    model = str(rec.get("model", ""))
    return mid, model, fresh, write, read, out


def parse_transcript(path: pathlib.Path) -> tuple[list[CallUsage], set[int]]:
    """Parse a JSONL transcript into deduplicated per-call usage and compacted turns."""
    raw_calls: list[CallUsage] = []
    by_msg_id: dict[str, int] = {}
    compacted_turns: set[int] = set()
    current_turn = 0
    call_idx = 0

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped or not stripped.startswith("{"):
                continue
            try:
                rec_obj: object = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec_obj, Mapping):
                continue

            if _is_compaction_marker(rec_obj):
                compacted_turns.add(max(current_turn, 1))
                compacted_turns.add(current_turn + 1)

            explicit_turn = rec_obj.get("turn")
            if isinstance(explicit_turn, int) and not isinstance(explicit_turn, bool) and explicit_turn > 0:
                current_turn = explicit_turn
            elif _is_user_turn_boundary(rec_obj):
                current_turn += 1

            extracted = _extract_usage(rec_obj)
            if extracted is None:
                continue
            mid, model, fresh, write, read, out = extracted
            turn_num = current_turn if current_turn > 0 else 1

            # Deduplicate streaming chunks sharing the same API message ID, keeping
            # the latest chunk (which carries the final output token count).
            if mid and mid in by_msg_id:
                existing_pos = by_msg_id[mid]
                prev = raw_calls[existing_pos]
                raw_calls[existing_pos] = CallUsage(
                    turn=prev.turn,
                    call_index=prev.call_index,
                    model=model or prev.model,
                    fresh_input=max(prev.fresh_input, fresh),
                    cache_write=max(prev.cache_write, write),
                    cache_read=max(prev.cache_read, read),
                    output=max(prev.output, out),
                    message_id=mid,
                )
                continue

            call_idx += 1
            if mid:
                by_msg_id[mid] = len(raw_calls)
            raw_calls.append(
                CallUsage(
                    turn=turn_num,
                    call_index=call_idx,
                    model=model,
                    fresh_input=fresh,
                    cache_write=write,
                    cache_read=read,
                    output=out,
                    message_id=mid,
                )
            )

    return raw_calls, compacted_turns


def audit_calls(
    path: str,
    calls: Sequence[CallUsage],
    compacted_turns: set[int],
    *,
    shortfall_tokens: int = DEFAULT_SHORTFALL_TOKENS,
    shortfall_ratio: float = DEFAULT_SHORTFALL_RATIO,
    fresh_tail_tokens: int = DEFAULT_FRESH_TAIL_TOKENS,
) -> AuditReport:
    """Evaluate shortfall (D1-D3) and uncached-tail (D4) rules across calls."""
    defects: list[CacheDefect] = []
    by_turn: dict[int, list[CallUsage]] = {}
    for call in calls:
        by_turn.setdefault(call.turn, []).append(call)

    ordered_turns = sorted(by_turn)
    prev_final_prompt = 0
    for idx, turn in enumerate(ordered_turns):
        tcalls = by_turn[turn]
        first = tcalls[0]
        if idx > 0 and turn not in compacted_turns and prev_final_prompt > 0:
            shortfall = prev_final_prompt - first.cache_read
            ratio = shortfall / prev_final_prompt
            if shortfall > shortfall_tokens and ratio > shortfall_ratio:
                defects.append(
                    CacheDefect(
                        kind="shortfall",
                        turn=turn,
                        call_index=first.call_index,
                        message=(
                            f"Turn {turn} first call read {first.cache_read:,} cached tokens vs prior turn "
                            f"final prompt {prev_final_prompt:,} (shortfall {shortfall:,}, {ratio:.1%}): "
                            "likely prefix/tool/effort cache rewrite (D1-D3)."
                        ),
                        prev_prompt=prev_final_prompt,
                        cache_read=first.cache_read,
                        shortfall=shortfall,
                    )
                )
        prev_final_prompt = tcalls[-1].prompt_tokens

    seen_cache_hit = False
    for call in calls:
        if seen_cache_hit and call.fresh_input > fresh_tail_tokens:
            defects.append(
                CacheDefect(
                    kind="uncached_tail",
                    turn=call.turn,
                    call_index=call.call_index,
                    message=(
                        f"Turn {call.turn} call #{call.call_index} sent {call.fresh_input:,} fresh uncached "
                        f"input tokens alongside {call.cache_read:,} cache reads: likely displaced cache "
                        "breakpoint / uncached tail (D4)."
                    ),
                    cache_read=call.cache_read,
                    fresh_input=call.fresh_input,
                )
            )
        if call.cache_read > 0 or call.cache_write > 0:
            seen_cache_hit = True

    return AuditReport(
        path=path,
        turns=len(ordered_turns),
        calls=len(calls),
        fresh_input_total=sum(c.fresh_input for c in calls),
        cache_write_total=sum(c.cache_write for c in calls),
        cache_read_total=sum(c.cache_read for c in calls),
        output_total=sum(c.output for c in calls),
        compaction_events=len(compacted_turns) // 2,
        defects=tuple(defects),
    )


def _render_text(report: AuditReport) -> str:
    lines = [
        f"Transcript: {report.path}",
        f"Turns: {report.turns} | Calls: {report.calls} | Cache hit ratio: {report.cache_hit_ratio:.1%}",
        (
            f"Tokens: cache_read={report.cache_read_total:,}  cache_write={report.cache_write_total:,}  "
            f"fresh_input={report.fresh_input_total:,}  output={report.output_total:,}"
        ),
    ]
    if not report.defects:
        lines.append("Cache health: OK (0 shortfall/uncached-tail defects)")
    else:
        lines.append(f"Cache health: {len(report.defects)} defect(s) detected")
        for defect in report.defects:
            lines.append(f"- [{defect.kind}] {defect.message}")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit agent JSONL session transcripts for prompt-cache rewrites (D1-D4)."
    )
    parser.add_argument("transcript", type=pathlib.Path, help="Path to JSONL session transcript.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any cache defect is detected.")
    parser.add_argument(
        "--shortfall-tokens",
        type=int,
        default=DEFAULT_SHORTFALL_TOKENS,
        help=f"Minimum token shortfall to flag D1-D3 rewrite (default: {DEFAULT_SHORTFALL_TOKENS}).",
    )
    parser.add_argument(
        "--shortfall-ratio",
        type=float,
        default=DEFAULT_SHORTFALL_RATIO,
        help=f"Minimum shortfall ratio of prior prompt to flag D1-D3 rewrite (default: {DEFAULT_SHORTFALL_RATIO}).",
    )
    parser.add_argument(
        "--fresh-tail-tokens",
        type=int,
        default=DEFAULT_FRESH_TAIL_TOKENS,
        help=f"Minimum fresh_input after caching starts to flag D4 tail (default: {DEFAULT_FRESH_TAIL_TOKENS}).",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO = sys.stdout,
    stderr: TextIO = sys.stderr,
) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    path: pathlib.Path = args.transcript
    if not path.is_file():
        stderr.write(f"error: transcript not found: {path}\n")
        return 2
    calls, compacted = parse_transcript(path)
    report = audit_calls(
        str(path),
        calls,
        compacted,
        shortfall_tokens=args.shortfall_tokens,
        shortfall_ratio=args.shortfall_ratio,
        fresh_tail_tokens=args.fresh_tail_tokens,
    )
    if args.json:
        stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
    else:
        stdout.write(_render_text(report))
    if args.strict and report.defects:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
