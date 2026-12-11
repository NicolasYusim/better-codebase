import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import host_antigravity as host


class AntigravityEvaluation(unittest.TestCase):
    def test_disposable_read_only_agent_and_native_skill_discovery_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            area = Path(temp).resolve()
            work, resources = area / "work", area / "resources"
            work.mkdir()
            skill = resources / "skills" / "sample"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# sample", encoding="utf-8")
            args, _, env = host.prepare(work, resources, "test-model", 20,
                                        {"PATH": "", "AGY_OTHER": "ignored", "AGY_ADC_AUTH": "true",
                                         "GOOGLE_CLOUD_QUOTA_PROJECT": "billing-fixture"})
            self.assertEqual([], list(work.iterdir()))
            self.assertNotIn("AGY_OTHER", env)
            self.assertEqual("true", env["AGY_ADC_AUTH"])
            self.assertEqual("billing-fixture", env["GOOGLE_CLOUD_QUOTA_PROJECT"])
            self.assertEqual("true", env["AGY_CLI_DISABLE_AUTO_UPDATE"])
            self.assertIn("--sandbox", args)
            self.assertIn("20s", args)
            settings = json.loads(args[args.index("--settings") + 1])
            self.assertEqual("strict", settings["toolPermission"])
            self.assertFalse(settings["useG1Credits"])
            cfg = Path(env["HOME"]) / ".gemini/config"
            agent = (cfg / "agents" / (host.AGENT + ".md")).read_text(encoding="utf-8")
            self.assertIn("  - view_file\n", agent)
            self.assertNotIn("run_command", agent)
            self.assertTrue((cfg / "skills/sample/SKILL.md").is_file())
            (work / ".agents").mkdir()
            with self.assertRaisesRegex(ValueError, "customizations"):
                host.prepare(work, resources, "test-model", 20, {})

    def test_stream_contract_and_incomplete_or_unexpected_tools(self):
        prompt = "Review the checkout.\nPath ✓"
        self.assertEqual(prompt, json.loads(host.encode_input(prompt))["message"]["content"])
        init = {"event": "init", "init": {"model": "test", "agent": host.AGENT,
                "tools": list(host.READ_TOOLS), "permission_mode": "request-review"}}
        end = {"event": "result", "result": {"status": "SUCCESS", "response": "review", "usage": {"total_tokens": 8}}}
        line = lambda *items: "\n".join(map(json.dumps, items))
        answer, usage, models, error = host.decode_trace(line(init, end))
        self.assertEqual(("review", ["test"], None), (answer, models, error))
        self.assertEqual(8, usage[0]["usage"]["total_tokens"])
        unexpected = {"event": "step_update", "step_update": {"step_type": "tool", "tool_name": "run_command"}}
        self.assertIn("unexpected", host.decode_trace(line(init, unexpected, end))[3])
        broad = {"event": "init", "init": {**init["init"], "tools": ["view_file", "run_command"]}}
        self.assertIn("tool set", host.decode_trace(line(broad, end))[3])
        for mode in (None, "always-proceed"):
            wrong_mode = {"event": "init", "init": {**init["init"], "permission_mode": mode}}
            self.assertIn("restricted primary agent", host.decode_trace(line(wrong_mode, end))[3])
        for missing in (["finish"], ["view_file"], ["grep_search"]):
            deficient = {"event": "init", "init": {**init["init"], "tools": missing}}
            self.assertIn("lacks", host.decode_trace(line(deficient, end))[3])
        self.assertIn("initialization", host.decode_trace(line(end))[3])
        self.assertIn("terminal", host.decode_trace(line(init))[3])
        end["result"].update(status="ERROR", error="authentication required")
        self.assertEqual("authentication required", host.decode_trace(line(end))[3])

    def test_results_are_bound_to_one_prompt_and_one_conversation(self):
        init = {"event": "init", "conversation_id": "A", "init": {
                "agent": host.AGENT, "permission_mode": "request-review", "tools": ["view_file", "grep_search"]}}
        step = {"event": "step_update", "step_update": {
                "conversation_id": "A", "step_type": "tool", "tool_name": "view_file"}}
        end = {"event": "result", "result": {
               "conversation_id": "A", "num_turns": 1, "status": "SUCCESS", "response": "first review"}}
        def decode(*rows):
            return host.decode_trace("\n".join(map(json.dumps, rows)))
        self.assertIsNone(decode(init, step, end)[3])
        other = {"event": "result", "result": {**end["result"], "conversation_id": "B", "response": "other review"}}
        self.assertIn("conversation IDs", decode(init, step, other)[3])
        self.assertIn("multiple", decode(init, end, other)[3])
        self.assertIn("multiple", decode(init, end, end)[3])
        self.assertEqual("first review", decode(init, end, other)[0])
        step["step_update"]["conversation_id"] = "B"
        self.assertIn("conversation IDs", decode(init, step, end)[3])
        end["result"]["num_turns"] = 2
        self.assertIn("number of turns", decode(init, end)[3])
