#!/usr/bin/env -S python3 -P -B
"""Check what a slice-implementer subagent gets in Claude Code or Antigravity (agy).

dev-loop ships one implementer definition per CLI: assets/slice-implementer.md
for Claude Code (.claude/agents/) and assets/slice-implementer.agy.md for agy
(.agents/agents/). The implementer needs tools to edit files and run commands,
the project's AGENTS.md, and the skill list, so it can load project skills and
coding, hardening, or API guidance when the work calls for them. A definition
that names skills also starts with them loaded in Claude Code. What reaches a
custom subagent is undocumented and changes between releases. agy, for one,
gives a custom agent without a tools: list no tool to edit files or run
commands.

For each CLI the script builds a throwaway workspace whose AGENTS.md, two
skills, and agent prompt carry random marker tokens. It runs the CLI headless
once: a parent agent invokes the shipped definition, with its name and any
named skill swapped for probe ones, and the subagent reports its tools, the
skills it can list, and every marker in its context. A subagent cannot report a
marker that never reached its context.

Usage:
  subagent_probe.py                         Probe every supported CLI on PATH.
  subagent_probe.py --cli agy               Probe one CLI.
  subagent_probe.py --model claude=sonnet --json
  subagent_probe.py --cli agy --agent agy=.agents/agents/slice-implementer.md

Exit codes: 0 every check passed; 1 a check failed; 2 inconclusive (no CLI, a
failed run, or an unreadable reply).
"""

import argparse
import concurrent.futures
import dataclasses
import json
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from typing import Final

sys.dont_write_bytecode = True

ASSETS: Final = pathlib.Path(__file__).resolve().parent.parent / "assets"
MARKER_RE: Final = re.compile(r"PROBE-[A-Z]+-[0-9]+")
AGENT: Final = "probe-implementer"
PRELOAD: Final = "probe-preload"
LISTED: Final = "probe-listed"
_KEY_RE: Final = re.compile(r"^([A-Za-z][\w-]*)\s*:")
_REPLACED_KEYS: Final = frozenset({"name", "description", "skills"})

PROBE_PROMPT: Final = (
    "This is a context probe. Do not call any tool. Answer only from what is already in your "
    "context, with one JSON object and nothing else, using these keys: "
    "tools (exact names of every tool you can call now, from your tool definitions), "
    "skills_listed (names in any list of available skills in your context, or [] if there is no "
    "such list), "
    "markers (every distinct token in your context that matches the regular expression "
    "PROBE-[A-Z]+-[0-9]+)."
)


class ProbeError(Exception):
    """A headless run failed or its reply could not be read."""


@dataclasses.dataclass(frozen=True)
class Cli:
    """How to drive one agent CLI headless, and where it reads customizations."""

    name: str
    binary: str
    asset: pathlib.Path
    agents_dir: str
    skills_dir: str
    skill_ref: str  # how a skills: entry names the probe skill
    required_tools: frozenset[str]  # what an implementer needs to edit files and run commands
    preloads: bool  # True: skills: puts the skill body in context; False: it only lists the skill
    flags: tuple[str, ...]  # headless flags; {timeout} is the run's limit in seconds
    invoke: str  # the parent's instruction; {agent} is the subagent's name

    def command(self, binary: str, prompt: str, model: str | None, timeout: int) -> list[str]:
        """Return the argv that runs one headless parent session."""
        flags = [flag.format(timeout=timeout) for flag in self.flags]
        return [binary, "-p", prompt, *flags, *(["--model", model] if model else [])]


CLIS: Final[Mapping[str, Cli]] = {
    "claude": Cli(
        name="claude",
        binary="claude",
        asset=ASSETS / "slice-implementer.md",
        agents_dir=".claude/agents",
        skills_dir=".claude/skills",
        skill_ref=PRELOAD,
        required_tools=frozenset({"Read", "Edit", "Write", "Bash"}),
        preloads=True,
        flags=("--allowedTools", "Agent", "--output-format", "text"),
        invoke='Use the Agent tool exactly once with subagent_type "{agent}" and this prompt, copied exactly',
    ),
    "agy": Cli(
        name="agy",
        binary="agy",
        asset=ASSETS / "slice-implementer.agy.md",
        agents_dir=".agents/agents",
        skills_dir=".agents/skills",
        skill_ref=f"../skills/{PRELOAD}",
        required_tools=frozenset({"read_file", "write_file", "edit_file", "run_command"}),
        preloads=False,
        flags=("--print-timeout", "{timeout}s", "--output-format", "text"),
        invoke=(
            'Call invoke_subagent exactly once with TypeName "{agent}", Role "context probe", '
            "and this Prompt, copied exactly"
        ),
    ),
}


@dataclasses.dataclass(frozen=True)
class Markers:
    """Random tokens planted in the workspace, one per thing the implementer must see."""

    agent: str
    rules: str
    body: str
    listed: str

    @classmethod
    def new(cls) -> "Markers":
        """Return a fresh set of markers no model can guess."""

        def mark(kind: str) -> str:
            return f"PROBE-{kind}-{100000 + secrets.randbelow(900000)}"

        return cls(mark("AGENT"), mark("RULES"), mark("BODY"), mark("LISTED"))


@dataclasses.dataclass(frozen=True)
class Reply:
    """What the subagent reported about its own context."""

    tools: frozenset[str]
    skills: frozenset[str]
    markers: frozenset[str]


@dataclasses.dataclass(frozen=True)
class Check:
    """One expectation about the reply, and whether it held."""

    name: str
    ok: bool
    detail: str = ""


@dataclasses.dataclass
class Result:
    """The outcome of probing one CLI."""

    cli: str
    asset: str
    version: str = ""
    error: str = ""
    workspace: str = ""
    checks: list[Check] = dataclasses.field(default_factory=list)

    @property
    def inconclusive(self) -> bool:
        """True when the probe could not run or read the subagent's reply."""
        return bool(self.error)

    @property
    def failed(self) -> bool:
        """True when a check failed."""
        return not all(check.ok for check in self.checks)


def split_frontmatter(text: str) -> tuple[list[str], str]:
    """Split an agent file into its YAML frontmatter lines and its body."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("agent file has no YAML frontmatter")
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            return lines[1:end], "\n".join(lines[end + 1 :])
    raise ValueError("agent frontmatter is not closed")


def names_skills(lines: Sequence[str]) -> bool:
    """Return True when the frontmatter has a skills: key."""
    return any((key := _KEY_RE.match(line)) is not None and key.group(1) == "skills" for line in lines)


def subject_frontmatter(lines: Sequence[str], skill_ref: str) -> list[str]:
    """Return the shipped frontmatter with its name, description, and skills swapped for probe ones.

    A skills: key is written only when the shipped definition has one. Every other
    key, such as tools, is kept as shipped.
    """
    out = [f"name: {AGENT}", "description: Context probe built from the shipped slice-implementer definition."]
    if names_skills(lines):
        out.append(f"skills: [{skill_ref}]")
    replaced = False
    for line in lines:
        key = _KEY_RE.match(line)
        if key:
            replaced = key.group(1) in _REPLACED_KEYS
        if not replaced:
            out.append(line)
    return out


def write_workspace(root: pathlib.Path, cli: Cli, frontmatter: Sequence[str], marks: Markers) -> None:
    """Write the throwaway workspace: rules, two project skills, and the agent."""
    agent = "\n".join(subject_frontmatter(frontmatter, cli.skill_ref))
    files = {
        "AGENTS.md": f"# Probe workspace rules\n\nRules marker: {marks.rules}.\n",
        f"{cli.skills_dir}/{PRELOAD}/SKILL.md": (
            f"---\nname: {PRELOAD}\ndescription: Probe skill that the agent names in skills.\n"
            f"---\n\n# Probe preload\n\nBody marker: {marks.body}.\n"
        ),
        f"{cli.skills_dir}/{LISTED}/SKILL.md": (
            f"---\nname: {LISTED}\ndescription: Project skill seen only through the skill list. "
            f"Listed marker {marks.listed}.\n---\n\n# Probe listed\n\nNothing here.\n"
        ),
        f"{cli.agents_dir}/{AGENT}.md": (
            f"---\n{agent}\n---\n\nYou are a context probe. Agent marker: {marks.agent}.\n"
        ),
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _strings(obj: Mapping[str, object], key: str) -> frozenset[str]:
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"{key} is not a list")
    names = [item for item in value if isinstance(item, str)]
    if len(names) != len(value):
        raise ValueError(f"{key} holds a value that is not a string")
    return frozenset(names)


def parse_reply(text: str) -> Reply:
    """Read the first JSON object with a tools key out of a parent's output."""
    decoder = json.JSONDecoder()
    for start in (index for index, char in enumerate(text) if char == "{"):
        try:
            obj, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "tools" in obj:
            return Reply(
                tools=_strings(obj, "tools"),
                skills=_strings(obj, "skills_listed"),
                markers=frozenset(m for m in _strings(obj, "markers") if MARKER_RE.fullmatch(m)),
            )
    raise ValueError("no JSON object with a tools key in the reply")


def implementer_checks(reply: Reply, marks: Markers, cli: Cli, named_skill: bool) -> list[Check]:
    """Return the checks the shipped definition must pass."""
    missing = sorted(cli.required_tools - reply.tools)
    checks = [
        Check("loaded its definition", marks.agent in reply.markers),
        Check(
            "can edit files and run commands",
            not missing,
            f"missing: {', '.join(missing)}" if missing else f"{len(reply.tools)} tools",
        ),
        Check("sees AGENTS.md", marks.rules in reply.markers),
        Check(
            "lists project skills",
            marks.listed in reply.markers or LISTED in reply.skills,
            f"{len(reply.skills)} skills listed",
        ),
    ]
    if named_skill and cli.preloads:
        checks.append(Check("preloads its named skill", marks.body in reply.markers))
    elif named_skill:
        checks.append(Check("lists its named skill", PRELOAD in reply.skills))
    return checks


def _tail(text: str) -> str:
    flat = " ".join(text.split())
    return flat[-300:] if flat else "(no output)"


def run_agent(cli: Cli, binary: str, root: pathlib.Path, model: str | None, timeout: int) -> Reply:
    """Run one headless parent session that invokes the probe agent, and read the reply."""
    prompt = (
        f"{cli.invoke.format(agent=AGENT)}: <<{PROBE_PROMPT}>> "
        "When it replies, print its reply verbatim and add nothing. Do not call any other tool."
    )
    limit = timeout + 60
    try:
        proc = subprocess.run(
            cli.command(binary, prompt, model, timeout),
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=limit,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(f"no reply within {limit} s") from exc
    except OSError as exc:
        raise ProbeError(f"cannot run {binary}: {exc}") from exc
    if proc.returncode != 0:
        raise ProbeError(f"{cli.binary} exited {proc.returncode}: {_tail(proc.stderr or proc.stdout)}")
    try:
        return parse_reply(proc.stdout)
    except ValueError as exc:
        raise ProbeError(f"{exc}: {_tail(proc.stdout)}") from exc


def _version(binary: str) -> str:
    try:
        proc = subprocess.run(
            [binary, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    lines = proc.stdout.strip().splitlines()
    return lines[0] if lines else "unknown"


def probe(cli: Cli, model: str | None, timeout: int, keep: bool) -> Result:
    """Probe one CLI with its shipped implementer definition."""
    result = Result(cli.name, asset=str(cli.asset))
    binary = shutil.which(cli.binary)
    if binary is None:
        result.error = f"{cli.binary} is not on PATH"
        return result
    result.version = _version(binary)
    try:
        frontmatter, _ = split_frontmatter(cli.asset.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        result.error = f"{cli.asset.name}: {exc}"
        return result
    marks = Markers.new()
    root = pathlib.Path(tempfile.mkdtemp(prefix=f"subagent-probe-{cli.name}-"))
    try:
        write_workspace(root, cli, frontmatter, marks)
        reply = run_agent(cli, binary, root, model, timeout)
        result.checks = implementer_checks(reply, marks, cli, names_skills(frontmatter))
    except ProbeError as exc:
        result.error = str(exc)
    finally:
        if keep:
            result.workspace = str(root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    return result


def render(results: Sequence[Result]) -> str:
    """Return a plain-text report, one block per CLI, and a verdict."""
    out: list[str] = []
    for result in results:
        out.append(f"{result.cli} {result.version}: {pathlib.Path(result.asset).name}")
        if result.workspace:
            out.append(f"  workspace kept at {result.workspace}")
        if result.error:
            out.append(f"  INCONCLUSIVE  {result.error}")
        for check in result.checks:
            detail = f" ({check.detail})" if check.detail else ""
            out.append(f"  {'ok' if check.ok else 'FAIL':<5} {check.name}{detail}")
    if any(result.inconclusive for result in results):
        out.append("Result: INCONCLUSIVE")
    elif any(result.failed for result in results):
        out.append("Result: FAIL")
    else:
        out.append("Result: PASS")
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, probe each CLI, print the report, and return the exit code."""
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0] if __doc__ else None,
        epilog="Exit codes: 0 pass, 1 a check failed, 2 inconclusive.",
    )
    parser.add_argument(
        "--cli",
        action="append",
        choices=sorted(CLIS),
        help="CLI to probe; repeatable (default: every supported CLI on PATH)",
    )
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        metavar="CLI=MODEL",
        help="model for one CLI's session, such as claude=sonnet; repeatable",
    )
    parser.add_argument(
        "--agent",
        action="append",
        default=[],
        metavar="CLI=PATH",
        help="probe this agent file instead of the shipped one, such as a project's installed copy; repeatable",
    )
    parser.add_argument("--timeout", type=int, default=300, help="seconds per headless session (default 300)")
    parser.add_argument("--keep", action="store_true", help="keep each throwaway workspace and print its path")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    args = parser.parse_args(argv)

    def per_cli(option: str, items: Sequence[str]) -> dict[str, str]:
        values: dict[str, str] = {}
        for item in items:
            name, sep, value = str(item).partition("=")
            if not sep or name not in CLIS or not value:
                parser.error(f"{option} takes CLI=VALUE with CLI one of {', '.join(sorted(CLIS))}: {item!r}")
            values[name] = value
        return values

    models = per_cli("--model", args.model)
    agents = per_cli("--agent", args.agent)
    if args.timeout < 1:
        parser.error("--timeout must be at least 1")
    names = list(dict.fromkeys(args.cli or [n for n, c in CLIS.items() if shutil.which(c.binary)]))
    if not names:
        print("subagent_probe: no supported CLI (claude, agy) is on PATH", file=sys.stderr)
        return 2
    clis = {
        n: dataclasses.replace(CLIS[n], asset=pathlib.Path(agents[n]).resolve()) if n in agents else CLIS[n]
        for n in names
    }

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(names)) as pool:
        futures = [pool.submit(probe, clis[n], models.get(n), args.timeout, args.keep) for n in names]
        results = [future.result() for future in futures]
    if args.json:
        payload = [
            {**dataclasses.asdict(r), "inconclusive": r.inconclusive, "failed": r.failed} for r in results
        ]
        print(json.dumps(payload, indent=2))
    else:
        print(render(results))
    if any(result.inconclusive for result in results):
        return 2
    return 1 if any(result.failed for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
