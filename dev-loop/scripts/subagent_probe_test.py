#!/usr/bin/env -S python3 -P -B
"""Behavioral tests for subagent_probe.py, with a fake CLI in place of a model."""

import dataclasses
import io
import json
import pathlib
import shutil
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import subagent_probe as sp  # noqa: E402

MARKS = sp.Markers(
    agent="PROBE-AGENT-111111",
    rules="PROBE-RULES-333333",
    body="PROBE-BODY-444444",
    listed="PROBE-LISTED-555555",
)

# A stand-in for claude or agy. It reads the agent named in the -p prompt from
# the workspace the way a CLI would, and prints what that subagent would see.
# BROKEN mimics agy's default for a custom agent with no tools: list, plus a CLI
# that passes subagents neither AGENTS.md nor the skill list.
FAKE_CLI = """#!/usr/bin/env -S python3 -P -B
import json, pathlib, re, sys
BROKEN = {broken}
args = sys.argv[1:]
if args == ["--version"]:
    print("fake 1.0")
    sys.exit(0)
prompt = args[args.index("-p") + 1]
agent = re.search(r'"(probe-[a-z]+)"', prompt).group(1)
root = pathlib.Path.cwd()
def marks(path):
    return re.findall(r"PROBE-[A-Z]+-[0-9]+", path.read_text()) if path.is_file() else []
agent_file = next(root / d / (agent + ".md") for d in (".claude/agents", ".agents/agents")
                  if (root / d / (agent + ".md")).is_file())
skills = agent_file.parent.parent / "skills"
seen = marks(agent_file)
if BROKEN:
    reply = {{"tools": ["Read", "WebSearch"], "skills_listed": [], "markers": seen}}
else:
    seen += marks(root / "AGENTS.md") + marks(skills / "probe-listed" / "SKILL.md")
    if "probe-preload" in agent_file.read_text():
        seen += marks(skills / "probe-preload" / "SKILL.md")
    reply = {{"tools": ["Read", "Edit", "Write", "Bash", "Skill"],
              "skills_listed": ["probe-listed", "probe-preload"], "markers": seen}}
print("Waiting for subagent response.")
print(json.dumps(reply))
"""


def _reply(**overrides: object) -> sp.Reply:
    base: dict[str, object] = {
        "tools": frozenset({"Read", "Edit", "Write", "Bash", "Skill"}),
        "skills": frozenset({sp.LISTED, sp.PRELOAD}),
        "markers": frozenset({MARKS.agent, MARKS.rules, MARKS.body, MARKS.listed}),
    }
    base.update(overrides)
    return sp.Reply(**base)  # type: ignore[arg-type]


class FrontmatterTests(unittest.TestCase):
    def test_split_returns_frontmatter_lines_and_body(self) -> None:
        lines, body = sp.split_frontmatter("---\nname: x\ntools: Read\n---\n\nBody.\n")
        self.assertEqual(lines, ["name: x", "tools: Read"])
        self.assertEqual(body.strip(), "Body.")

    def test_split_rejects_a_file_without_frontmatter(self) -> None:
        with self.assertRaisesRegex(ValueError, "no YAML frontmatter"):
            sp.split_frontmatter("# Title\n")
        with self.assertRaisesRegex(ValueError, "not closed"):
            sp.split_frontmatter("---\nname: x\n")

    def test_subject_swaps_name_description_and_skills_and_keeps_the_rest(self) -> None:
        lines = [
            "name: slice-implementer",
            "description: >-",
            "  Folded text.",
            "tools: [read_file, run_command]",
            "skills:",
            "  - tdd",
            "model: inherit",
        ]
        out = sp.subject_frontmatter(lines, "../skills/probe-preload")
        self.assertEqual(out[0], "name: probe-implementer")
        self.assertIn("skills: [../skills/probe-preload]", out)
        self.assertIn("tools: [read_file, run_command]", out)
        self.assertIn("model: inherit", out)
        for gone in ("name: slice-implementer", "  Folded text.", "  - tdd"):
            self.assertNotIn(gone, out)

    def test_subject_adds_no_skill_when_the_definition_names_none(self) -> None:
        lines = ["name: slice-implementer", "tools: [read_file]"]
        self.assertFalse(sp.names_skills(lines))
        self.assertFalse(any(line.startswith("skills") for line in sp.subject_frontmatter(lines, "x")))


class ShippedAssetTests(unittest.TestCase):
    def _frontmatter(self, cli: str) -> tuple[list[str], str]:
        return sp.split_frontmatter(sp.CLIS[cli].asset.read_text(encoding="utf-8"))

    def test_claude_definition_inherits_every_tool_and_preloads_tdd(self) -> None:
        lines, body = self._frontmatter("claude")
        self.assertIn("name: slice-implementer", lines)
        self.assertFalse(any(line.startswith(("tools", "disallowedTools")) for line in lines))
        self.assertIn("  - tdd", lines)
        self.assertIn("It prints your handoff", body)

    def test_agy_definition_lists_the_tools_to_edit_and_run_and_inherits_the_rest(self) -> None:
        lines, body = self._frontmatter("agy")
        tools = next(line for line in lines if line.startswith("tools:"))
        for tool in sp.CLIS["agy"].required_tools:
            self.assertIn(tool, tools)
        for key in ("inheritCustomizations", "inheritMcp", "rules", "skills"):
            self.assertFalse(any(line.startswith(key) for line in lines), key)
        self.assertNotIn("stop hook", body)


class ReplyTests(unittest.TestCase):
    def test_parse_skips_noise_and_objects_without_tools(self) -> None:
        text = 'Waiting.\n{"note": 1}\n{"tools": ["Read"], "markers": ["PROBE-RULES-1", "bogus"], "skills_listed": []}'
        reply = sp.parse_reply(text)
        self.assertEqual(reply.tools, {"Read"})
        self.assertEqual(reply.markers, {"PROBE-RULES-1"})
        self.assertEqual(reply.skills, frozenset())

    def test_parse_rejects_missing_or_malformed_replies(self) -> None:
        with self.assertRaisesRegex(ValueError, "no JSON object"):
            sp.parse_reply("I could not run the subagent.")
        with self.assertRaisesRegex(ValueError, "tools is not a list"):
            sp.parse_reply('{"tools": "Read"}')
        with self.assertRaisesRegex(ValueError, "not a string"):
            sp.parse_reply('{"tools": ["Read", 3]}')


class CheckTests(unittest.TestCase):
    def test_a_full_claude_implementer_passes_every_check(self) -> None:
        checks = sp.implementer_checks(_reply(), MARKS, sp.CLIS["claude"], named_skill=True)
        self.assertEqual(len(checks), 5)
        self.assertTrue(all(c.ok for c in checks), checks)

    def test_a_starved_implementer_fails_the_checks_it_breaks(self) -> None:
        starved = _reply(tools=frozenset({"Read"}), skills=frozenset(), markers=frozenset({MARKS.agent}))
        checks = sp.implementer_checks(starved, MARKS, sp.CLIS["claude"], named_skill=True)
        failed = {c.name: c.detail for c in checks if not c.ok}
        self.assertEqual(
            set(failed),
            {"can edit files and run commands", "sees AGENTS.md", "lists project skills", "preloads its named skill"},
        )
        self.assertEqual(failed["can edit files and run commands"], "missing: Bash, Edit, Write")

    def test_agy_without_a_named_skill_skips_the_skill_check(self) -> None:
        reply = _reply(
            tools=frozenset({"read_file", "write_file", "edit_file", "run_command", "send_message"}),
            skills=frozenset({sp.LISTED}),
            markers=frozenset({MARKS.agent, MARKS.rules}),
        )
        checks = sp.implementer_checks(reply, MARKS, sp.CLIS["agy"], named_skill=False)
        self.assertEqual([c.name for c in checks][-1], "lists project skills")
        self.assertTrue(all(c.ok for c in checks), checks)


class ProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _fake(self, broken: bool) -> sp.Cli:
        path = pathlib.Path(self.tmp.name) / ("broken-cli" if broken else "full-cli")
        path.write_text(FAKE_CLI.format(broken=broken), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return dataclasses.replace(sp.CLIS["claude"], binary=str(path))

    def test_a_cli_that_passes_everything_through_passes(self) -> None:
        result = sp.probe(self._fake(broken=False), model=None, timeout=30, keep=False)
        self.assertEqual(result.error, "")
        self.assertEqual(result.version, "fake 1.0")
        self.assertFalse(result.failed, result)
        self.assertEqual(len(result.checks), 5)
        self.assertEqual(result.workspace, "")

    def test_a_cli_that_starves_the_subagent_fails_and_kept_workspaces_hold_the_fixture(self) -> None:
        result = sp.probe(self._fake(broken=True), model=None, timeout=30, keep=True)
        workspace = pathlib.Path(result.workspace)
        self.addCleanup(shutil.rmtree, workspace, True)
        self.assertFalse(result.inconclusive, result)
        failed = {c.name for c in result.checks if not c.ok}
        self.assertEqual(
            failed,
            {"can edit files and run commands", "sees AGENTS.md", "lists project skills", "preloads its named skill"},
        )
        agent = (workspace / ".claude/agents/probe-implementer.md").read_text(encoding="utf-8")
        self.assertIn("skills: [probe-preload]", agent)
        self.assertNotIn("tools:", agent)

    def test_a_cli_that_prints_no_json_is_inconclusive(self) -> None:
        path = pathlib.Path(self.tmp.name) / "mute-cli"
        path.write_text("#!/bin/sh\necho 'no subagent'\n", encoding="utf-8")
        path.chmod(0o755)
        result = sp.probe(dataclasses.replace(sp.CLIS["agy"], binary=str(path)), model=None, timeout=30, keep=False)
        self.assertTrue(result.inconclusive)
        self.assertIn("no JSON object", result.error)

    def test_main_reports_a_missing_cli_as_inconclusive(self) -> None:
        missing = dataclasses.replace(sp.CLIS["agy"], binary=str(pathlib.Path(self.tmp.name) / "absent"))
        with mock.patch.dict(sp.CLIS, {"agy": missing}), redirect_stdout(io.StringIO()) as out:
            code = sp.main(["--cli", "agy", "--json"])
        self.assertEqual(code, 2)
        self.assertIn("is not on PATH", json.loads(out.getvalue())[0]["error"])

    def test_main_probes_the_agent_file_it_is_given(self) -> None:
        agent = pathlib.Path(self.tmp.name) / "broken.md"
        agent.write_text("name: x\nNo frontmatter fence.\n", encoding="utf-8")
        with mock.patch.dict(sp.CLIS, {"claude": self._fake(broken=False)}), redirect_stdout(io.StringIO()) as out:
            code = sp.main(["--cli", "claude", "--agent", f"claude={agent}", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())[0]["error"], "broken.md: agent file has no YAML frontmatter")

    def test_main_rejects_a_per_cli_option_without_a_known_cli(self) -> None:
        with self.assertRaises(SystemExit) as raised, mock.patch("sys.stderr", io.StringIO()):
            sp.main(["--agent", "gemini=x.md"])
        self.assertEqual(raised.exception.code, 2)

    def test_command_passes_model_and_timeout(self) -> None:
        cmd = sp.CLIS["agy"].command("/bin/agy", "hi", "flash", 42)
        self.assertEqual(cmd, ["/bin/agy", "-p", "hi", "--print-timeout", "42s", "--output-format", "text", "--model", "flash"])


if __name__ == "__main__":
    unittest.main()
