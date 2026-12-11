"""Capture host counters from an unfinished phase without turning them into a completed usage bill."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals/experiments/supermarket-receipt"))
import host


class HostTelemetry(unittest.TestCase):
    def test_unfinished_rollout_uses_last_cumulative_sample_and_structured_command_time(self):
        def interrupted(argv, **opts):
            sessions = Path(opts["env"]["CODEX_HOME"]) / "sessions"
            sessions.mkdir()
            rows = [
                {"type": "turn_context", "payload": {"model": host.MODEL, "effort": host.EFFORT}},
                *[{"type": "event_msg", "payload": {"type": "token_count", "info": {
                    "total_token_usage": {"input_tokens": n, "output_tokens": 4}, "last_token_usage": {"input_tokens": 1}
                }}} for n in (7, 19)],
                {"type": "event_msg", "payload": {"type": "token_count", "info": None}},
                {"type": "event_msg", "payload": {"type": "exec_command_end", "command": ["python", "bc.py",
                    "query", "--operation", "find"], "duration": {"secs": 1, "nanos": 250_000_000}}},
                {"type": "event_msg", "payload": {"type": "exec_command_end", "command": ["python", "bc.py",
                    "review", "--graph", "build"]}},
                {"type": "response_item", "payload": {"type": "function_call", "name": "exec_command",
                    "call_id": "q1", "arguments": json.dumps({"cmd": "python bc.py query --operation impact"})}},
                {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "q1",
                    "output": "Chunk ID: a087\nWall time: 0.03 seconds\nProcess exited with code 0\nOutput:\n{}"}},
            ]
            (sessions / "run.jsonl").write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows) + b"{")
            opts["stdout"].write(b'{"type":"turn.started"}\n')
            raise subprocess.TimeoutExpired(argv, 1)

        with tempfile.TemporaryDirectory() as name:
            area = Path(name)
            for d in ("project", "resources", "scratch"):
                (area / d).mkdir()
            with patch.object(host, "AUTH_HOME", area), patch.object(host, "run_managed", interrupted):
                result = host.invoke(area / "project", area / "resources", area / "scratch", area / "out",
                                     "offline fixture", "review", time.monotonic() + 2)
            self.assertEqual("failed", result["status"])
            self.assertEqual([], result["usage"])
            self.assertEqual({"input_tokens": 19, "output_tokens": 4}, result["partial_usage"])
            self.assertEqual([("query", 1.25), ("build_or_refresh", None), ("query", 0.03)],
                             [(t["operation"], t["duration_seconds"]) for t in result["graph_command_timings"]])
            self.assertEqual(6, len((area / "out/host-telemetry.jsonl").read_bytes().splitlines()))
