"""Offline checks for the end-to-end harness; no agent/model calls."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pkr_e2e", ROOT / "scripts/benchmark_pkr_e2e.py")
e2e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e2e)


class TestTelemetry(unittest.TestCase):
    def events(self, *events):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")
            return e2e.parse_events(path)

    def test_usage_and_answer(self):
        usage = {"input_tokens": 100, "cached_input_tokens": 25, "output_tokens": 10}
        call = {"type": "command_execution", "command": "python retrieve_knowledge.py",
                "aggregated_output": "PKR OK:"}
        result = self.events({"type": "item.completed", "item": call},
                             {"type": "item.completed", "item": {"type": "agent_message", "text": "answer"}},
                             {"type": "turn.completed", "usage": usage})
        self.assertEqual(result, (usage, [call], "answer"))

    def test_missing_telemetry_not_zero(self):
        self.assertIsNone(self.events({"type": "turn.failed"})[0])
        self.assertIsNone(self.events({"type": "turn.completed", "usage": {"input_tokens": 100}})[0])

    def test_ambiguous_multiple_turns(self):
        event = {"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 1}}
        self.assertIsNone(self.events(event, event)[0])

    def test_all_skills_have_rubric(self):
        self.assertEqual({case["skill"] for case in e2e.CASES},
                         {"embedded-architect", "embedded-developer", "embedded-qa"})
        self.assertTrue(all(len(case["rubric"]) == 5 for case in e2e.CASES))


if __name__ == "__main__":
    unittest.main()
