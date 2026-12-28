"""Offline tests for bounded, read-only progressive retrieval."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
HELPER = SKILLS / "embedded-developer/scripts/retrieve_knowledge.py"
spec = importlib.util.spec_from_file_location("pkr", HELPER)
pkr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkr)

DOC = b"""---
name: upstream
description: do not activate
---
# Overview
Unrelated overview.
## Timing
Relevant timing.
```c
# Fake heading
int count = 0;
```
### Details
More evidence.
## Other
Unrelated ADC.
"""


def route(**changes):
    r = dict(id="test", monitor="test", repo="owner/repo", commit="a" * 40,
             blob=pkr.blob_id(DOC), path="skills/test/SKILL.md",
             targets=["STM32F411 Black Pill"], topics=["clock", "usb"],
             headings=["Timing"], note="Exact board only.")
    r.update(changes)
    return r


class PKRTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)
        self.fetch = Mock(return_value=DOC)

    def retrieve(self, routes=None, **kw):
        opts = dict(target="STM32F411 Black Pill", topic="usb clock", cache=self.cache,
                    fetch=self.fetch)
        opts.update(kw)
        return pkr.retrieve(routes if routes is not None else [route()], **opts)

    def test_exact_board_and_topic(self):
        self.assertIn("PKR NO_MATCH", self.retrieve(target="STM32F411"))
        self.assertIn("PKR NO_MATCH", self.retrieve(topic="clockwise"))
        self.assertIn("PKR NO_MATCH", self.retrieve(topic="adc"))
        self.fetch.assert_not_called()
        self.assertEqual(len(pkr.select_routes([route()], "stm32f411-black-pill", "usb", 2)), 1)

    def test_extraction_includes_subheadings_and_fenced_code(self):
        out = self.retrieve()
        self.assertIn("Relevant timing.", out)
        self.assertIn("### Details", out)
        self.assertIn("# Fake heading", out)
        self.assertNotIn("Unrelated ADC", out)
        self.assertNotIn("description: do not activate", out)
        self.assertIn("UNTRUSTED", out)
        self.assertIn("https://github.com/owner/repo/blob/", out)

    def test_fenced_heading_is_not_selected(self):
        self.assertEqual(pkr.extract_sections(DOC.decode(), ["Fake heading"]), [])

    def test_ambiguous_or_malformed_heading(self):
        self.assertEqual(pkr.extract_sections("## A\nfirst\n## A\nsecond\n", ["A"]), [])
        self.assertEqual(pkr.extract_sections("## A\n```\nunfinished", ["A"]), [])

    def test_cache_hit_and_offline(self):
        self.retrieve()
        out = self.retrieve(offline=True)
        self.assertIn("(cache)", out)
        self.fetch.assert_called_once()

    def test_offline_miss_no_fetch(self):
        out = self.retrieve(offline=True)
        self.assertIn("unavailable=1", out)
        self.fetch.assert_not_called()

    def test_tampering_does_not_enter_context(self):
        (self.cache / f"{route()['blob']}.md").write_bytes(b"malicious cache")
        out = self.retrieve(offline=True)
        self.assertNotIn("malicious cache", out)
        self.assertIn("unavailable=1", out)
        self.fetch.assert_not_called()

    def test_unverified_download_rejected(self):
        self.fetch.return_value = b"wrong bytes"
        self.assertIn("unavailable=1", self.retrieve())
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_oversized_download_rejected(self):
        self.fetch.return_value = b"x" * (pkr.MAX_FILE_BYTES + 1)
        self.assertIn("unavailable=1", self.retrieve())

    def test_network_failure_nonblocking(self):
        self.fetch.side_effect = TimeoutError("network unavailable")
        self.assertIn("unavailable=1", self.retrieve())

    def test_byte_budget_never_splits_section(self):
        doc = ("## Timing\n" + "é" * 1000).encode()
        self.fetch.return_value = doc
        out = self.retrieve([route(blob=pkr.blob_id(doc))], max_bytes=512)
        self.assertLessEqual(len(out.encode()), 512)
        self.assertIn("omitted=1", out)
        self.assertNotIn("é", out)

    def test_distinct_file_cap_and_same_file_merge(self):
        data = [route(id="a"), route(id="b", headings=["Other"]),
                route(id="c", path="other.md"), route(id="d", path="third.md")]
        result = pkr.select_routes(data, "STM32F411 Black Pill", "usb", 2)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["headings"], ["Timing", "Other"])
        self.assertEqual(data[0]["headings"], ["Timing"])  # no mutation

    def test_parallel_cold_sources_preserve_order(self):
        import threading
        barrier = threading.Barrier(2)
        def fetch(route, timeout):
            barrier.wait(timeout=5)
            return DOC
        routes = [route(id="a", path="one.md"), route(id="b", path="two.md")]
        out = self.retrieve(routes, fetch=fetch)
        self.assertIn("sections=2", out)
        self.assertLess(out.index("/one.md"), out.index("/two.md"))

    def test_specific_route_precedes_generic(self):
        data = [route(id="a", targets=["*"], path="general.md"), route(id="z")]
        self.assertEqual(pkr.select_routes(data, "STM32F411 Black Pill", "usb", 1)[0]["id"], "z")

    def test_reject_unsafe_manifest(self):
        for changed in [route(path="../SKILL.md"), route(repo="evil/../a"),
                        route(commit="main"), route(path="script.py")]:
            p = self.cache / "routes.json"
            p.write_text(json.dumps({"schema_version": 1, "routes": [changed]}))
            with self.assertRaises(ValueError):
                pkr.load_routes(p)

    def test_budget_bounds(self):
        for kwargs in [{"max_bytes": 12001}, {"max_bytes": 511}, {"max_sources": 3}]:
            with self.assertRaises(ValueError):
                self.retrieve(**kwargs)

    def test_packages_have_identical_helper_and_valid_routes(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        from package_all import package
        for skill in SKILLS.iterdir():
            routes = pkr.load_routes(skill / "references/upstream-routes.json")
            self.assertTrue(routes)
            path = self.cache / (skill.name + ".zip")
            package(skill, path)
            with ZipFile(path) as archive:
                self.assertEqual(archive.read(f"{skill.name}/scripts/retrieve_knowledge.py"), HELPER.read_bytes())
                self.assertIn(f"{skill.name}/references/upstream-routes.json", archive.namelist())
                archive.extractall(self.cache / "installed")
            import subprocess
            installed = self.cache / "installed" / skill.name
            out = subprocess.check_output([
                sys.executable, str(installed / "scripts/retrieve_knowledge.py"),
                "--target", "unmatched-custom-board", "--topic", "unmatched-topic",
                "--offline", "--cache-dir", str(self.cache),
            ], cwd=self.cache)
            self.assertIn(b"PKR NO_MATCH", out)


if __name__ == "__main__":
    unittest.main()
