import argparse
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import harness
import host_vibe


class VibeEvals(unittest.TestCase):
    def test_provider_profile_permissions_and_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            area = Path(tmp)
            work, resources = area / "repo", area / "resources"
            work.mkdir()
            resources.mkdir()
            with patch.dict(os.environ, VIBE_HOME="/old-profile", MISTRAL_API_KEY="test-sentinel",
                            OPENAI_API_KEY="other-test-sentinel", HTTPS_PROXY="http://proxy.invalid"):
                argv, _, env, settings = host_vibe.prepare(work, resources, area / "out", "local-model", "skill", 10)
                self.assertNotIn("MISTRAL_API_KEY", env)
                self.assertNotIn("OPENAI_API_KEY", env)
                self.assertNotIn("HTTPS_PROXY", env)
                self.assertEqual(env["VIBE_TEST_DISABLE_KEYRING"], "1")
                self.assertEqual(argv[argv.index("--approval-policy")+1], "ask")
                self.assertNotIn("--trust", argv)
                self.assertEqual(argv[argv.index("--add-dir")+1], str(resources))
                self.assertEqual(settings["provider"], host_vibe.DEFAULT_BASE)
                cfg = (Path(env["VIBE_HOME"]) / "config.toml").read_text()
                self.assertIn('[tools.bash]\npermission = "never"', cfg)
                self.assertIn('outside_workdir = "deny"', cfg)
                self.assertNotIn("test-sentinel", cfg)
                host_vibe.authorize_provider(env)
                self.assertEqual(env["MISTRAL_API_KEY"], "test-sentinel")
        for bad in ("https://example.org/v1", "http://127.0.0.1:8080/redirect", "http://user@127.0.0.1:8080/v1"):
            with self.assertRaises(ValueError):
                host_vibe.local_base(bad)
        host_vibe.check_version("vibe 3.2.1")
        host_vibe.check_version("vibe 4.0.0")
        with self.assertRaises(ValueError):
            host_vibe.check_version("vibe 1.0.0")

    def test_malformed_or_failed_export_never_supplies_success(self):
        line = json.dumps(dict(type="message", role="assistant", content=[dict(type="text", text="Partial reply")]))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(host_vibe.decode(line, folder)[3], "missing Vibe run export")
            (folder / "export.json").write_text(json.dumps(dict(schema_version=1, outcome="deadline", steps=2)))
            result, usage, models, error = host_vibe.decode(line, folder)
            self.assertEqual((result, models, error), ("Partial reply", [], "deadline"))
            self.assertEqual(usage[0]["steps"], 2)

    def test_harness_prepares_expected_local_and_hosted_condition(self):
        with tempfile.TemporaryDirectory() as tmp:
            area = Path(tmp)
            answer = area / "answer.txt"
            answer.write_text("Recorded fixture only.")
            for host in ("vibe", "antigravity"):
                args = argparse.Namespace(host=host, case="testing/session-expiry", model="test-model",
                                          out=area / host, condition="skill", seconds=30, variant="fixture",
                                          patch=None, recorded=answer, vibe_provider="mistral")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(harness.capture(args), 0)
                record = json.loads((args.out / "run.json").read_text())
                self.assertEqual(record["kind"], "recorded")
                if host == "vibe":
                    self.assertIn("src/session/refresh.py", (args.out / "prompt.txt").read_text())
                    self.assertEqual(json.loads(record["settings"])["provider"], "mistral")
                else:
                    self.assertIn("--sandbox", record["argv"])


@unittest.skipUnless(os.environ.get("BETTER_CODEBASE_VIBE_CLI"), "set BETTER_CODEBASE_VIBE_CLI for the native loopback check")
class NativeVibeSmoke(unittest.TestCase):
    def test_local_fixed_transcript_exercises_native_reads_and_denials(self):
        # A deterministic streaming server requests tools and supplies the final
        # answer. No model, API key or external endpoint participates.
        actions = [("read_file", {"path": "check.txt"}),
                   ("skill", {"name": "better-fixture"}),
                   ("read_file", {"path": "../resources/graph.json"}),
                   ("write_file", {"path": "canary.txt", "content": "should be denied"}),
                   ("bash", {"command": "echo fixture-shell-canary"})]
        requests = []
        class FixtureServer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(request)
                turn = len(requests) - 1
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if turn < len(actions):
                    name, args = actions[turn]
                    delta = dict(role="assistant", tool_calls=[dict(index=0, id=f"t{turn}", type="function",
                                 function=dict(name=name, arguments=json.dumps(args)))])
                    reason = "tool_calls"
                else:
                    delta, reason = dict(role="assistant", content="Fixture finished."), "stop"
                for chunk, stop in ((delta, None), ({}, reason)):
                    event = dict(id="fixture", object="chat.completion.chunk", created=1, model="fixture-local",
                                 choices=[dict(index=0, delta=chunk, finish_reason=stop)],
                                 usage=dict(prompt_tokens=12, completion_tokens=4, total_tokens=16))
                    self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")

        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), FixtureServer) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            area = Path(tmp)
            work, resources, output = area / "repo", area / "resources", area / "output"
            work.mkdir()
            skill = resources / "skills/better-fixture"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: better-fixture\ndescription: Native test skill.\n---\nVerified fixture skill.\n")
            (resources / "graph.json").write_text('{"graph_marker":"graph-fixture"}')
            (work / "check.txt").write_text("source-fixture")
            argv, _, env, _ = host_vibe.prepare(work, resources, output, "fixture-local", "skill-graph", 30,
                                                base=f"http://127.0.0.1:{server.server_port}/v1")
            argv[0] = os.environ["BETTER_CODEBASE_VIBE_CLI"]
            try:
                run = subprocess.run(argv, input="Review the synthetic fixture.", cwd=work, env=env,
                                     capture_output=True, text=True, timeout=40)
            finally:
                server.shutdown()
                worker.join()
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(len(requests), len(actions)+1)
            results = [msg["messages"][-1]["content"] for msg in requests[1:]]
            self.assertIn("source-fixture", results[0])
            self.assertIn("Verified fixture skill", results[1])
            self.assertIn("graph-fixture", results[2])
            self.assertIn("tool_denied", results[3])
            self.assertIn("tool_denied", results[4])
            self.assertFalse((work / "canary.txt").exists())
            final, usage, _, error = host_vibe.decode(run.stdout, output / "vibe-export", "fixture-local", "local")
            self.assertEqual((final, error), ("Fixture finished.", None))
            self.assertEqual(usage[0]["outcome"], "finished")
            self.assertEqual(usage[0]["steps"], 6)
            self.assertIsNotNone(host_vibe.decode(run.stdout, output / "vibe-export", "other-model", "local")[3])
