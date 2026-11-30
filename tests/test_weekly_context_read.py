"""Check bounded retrieval against saved adverts without APIs or credentials."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jobs_bot.weekly_context_read import read_case


class WeeklyContextReadTests(unittest.TestCase):
    """Keep retrieval useful while limiting repeated and parallel reads."""

    def setUp(self):
        """Create a tiny indexed archive in an isolated directory."""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / "output"
        self.directory.mkdir()
        archive = self.root / "archive" / "day"
        archive.mkdir(parents=True)
        (archive / "candidates.json").write_text(
            json.dumps(
                [
                    {"id": "a", "title": "Graduate", "description": "abc" * 100},
                    {"id": "b", "title": "Analyst", "description": "def"},
                ]
            )
        )
        self.index = {
            "cases": {
                key: {"id": value, "path": "archive/day/candidates.json"}
                for key, value in (("C001", "a"), ("C002", "b"))
            },
            "settings": {
                "max_advert_chars": 20,
                "max_retrieved_chars": 10000,
                "max_full_adverts": 1,
            },
        }
        self.save_index()

    def save_index(self):
        """Persist changed limits for the next call."""
        (self.directory / "context_index.json").write_text(json.dumps(self.index))

    def test_wording_and_truncation_are_explicit(self):
        """Preserve title and exact ID alongside bounded vacancy wording."""
        result = read_case(self.root, self.directory, "C001")
        self.assertEqual(result["description"], ("abc" * 100)[:20])
        self.assertEqual(result["description_characters"], 300)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["title"], "Graduate")
        usage = json.loads((self.directory / "context_usage.json").read_text())
        self.assertEqual(
            usage["characters"], len(json.dumps(result, ensure_ascii=False))
        )

    def test_distinct_and_repeated_reads_are_bounded(self):
        """Charge repeats and deny another distinct advert after the cap."""
        read_case(self.root, self.directory, "C001")
        self.assertEqual(
            read_case(self.root, self.directory, "C002")["status"], "budget_exhausted"
        )
        self.index["settings"]["max_retrieved_chars"] = 1
        self.save_index()
        self.assertEqual(
            read_case(self.root, self.directory, "C001")["status"], "budget_exhausted"
        )

    def test_parallel_calls_do_not_lose_charges(self):
        """Serialize accounting even when the agent starts concurrent tools."""
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(
                    lambda _: read_case(self.root, self.directory, "C001"), range(4)
                )
            )
        usage = json.loads((self.directory / "context_usage.json").read_text())
        self.assertEqual(usage["calls"], 4)
        self.assertEqual(
            usage["characters"],
            sum(len(json.dumps(r, ensure_ascii=False)) for r in results),
        )

    def test_unknown_missing_and_escaping_evidence_fail(self):
        """Never turn arbitrary tool arguments into filesystem reads."""
        with self.assertRaisesRegex(ValueError, "Unknown"):
            read_case(self.root, self.directory, "../../secret")
        for path in ("../outside.json", "/tmp/outside.json", "archive/.env.json"):
            self.index["cases"]["C001"]["path"] = path
            self.save_index()
            with self.assertRaises(ValueError):
                read_case(self.root, self.directory, "C001")
        self.index["cases"]["C001"].update(
            path="archive/day/candidates.json", id="missing"
        )
        self.save_index()
        with self.assertRaisesRegex(ValueError, "missing"):
            read_case(self.root, self.directory, "C001")
