"""Exercise the public export boundary using invented offline archive records."""

import json
import tempfile
import unittest
from pathlib import Path

from jobs_bot.dashboard import build


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "source"
        self.output = Path(self.temp.name) / "site"
        self.evidence = self.root / "archive" / "2026-12-21_06-30-00_GMT"
        self.report = self.evidence / "job-run-report"
        self.report.mkdir(parents=True)
        (self.root / "config.toml").write_text(
            '[search]\nprovider="jsearch"\nprivate_note="DO_NOT_EXPORT"\n'
        )
        self.write(
            self.evidence / "manifest.json",
            {"source_run_id": "123", "conclusion": "success"},
        )

    def write(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_join_preserves_indices_descriptions_and_decisions_without_raw_report(self):
        self.write(
            self.report / "report.json",
            {
                "state": "accepted_history_saved",
                "ranking_records": "DO_NOT_EXPORT",
                "exclusions": [{"id": "b", "reason": "already_emailed"}],
            },
        )
        self.write(
            self.report / "candidates.json",
            [
                {
                    "id": "a",
                    "title": "Analyst",
                    "description": "Full advert <script>alert(1)</script>",
                    "fetched_index": 7,
                },
                {"id": "b", "fetched_index": 9},
            ],
        )
        self.write(
            self.report / "assessments.json",
            [
                {
                    "id": "a",
                    "suitability": "strong_fit",
                    "probabilities": {"strong_fit": 0.8},
                    "salary_assessment": {"source": "description"},
                }
            ],
        )
        self.write(self.report / "shortlist.json", [{"id": "a", "email_index": 1}])
        (self.report / "email.txt").write_text("Prepared email", encoding="utf-8")
        build(self.root, self.output, "owner/repo")
        payload = json.loads((self.output / "run-123.json").read_text())
        first, second = payload["jobs"]
        self.assertEqual((first["fetched_index"], first["email_index"]), (7, 1))
        self.assertEqual(first["suitability"], "strong_fit")
        self.assertIn("Full advert", first["description"])
        self.assertEqual(first["salary_assessment"]["source"], "description")
        self.assertEqual(second["exclusion"], "already_emailed")
        self.assertIsNone(second["suitability"])
        self.assertEqual(payload["email"], "Prepared email")
        self.assertNotIn("DO_NOT_EXPORT", (self.output / "index.html").read_text())

    def test_old_missing_report_is_visible_without_inventing_an_email(self):
        build(self.root, self.output, "owner/repo")
        self.assertEqual(
            json.loads((self.output / "run-123.json").read_text()),
            {"jobs": [], "email": None},
        )
        self.assertIn('"state": null', (self.output / "index.html").read_text())

    def test_malformed_json_stops_publication(self):
        (self.report / "candidates.json").write_text("broken")
        with self.assertRaises(json.JSONDecodeError):
            build(self.root, self.output, "owner/repo")

    def test_index_cannot_be_terminated_by_saved_text(self):
        self.write(
            self.report / "report.json",
            {"provider": "</script><script>alert(1)</script>"},
        )
        build(self.root, self.output, "owner/repo")
        self.assertIn(r"\u003c/script>", (self.output / "index.html").read_text())

    def test_unsafe_identifiers_and_source_overwrite_are_rejected(self):
        with self.assertRaises(ValueError):
            build(self.root, self.output, "../bad/repo")
        with self.assertRaises(ValueError):
            build(self.root, self.root / "archive", "owner/repo")
        self.write(self.evidence / "manifest.json", {"source_run_id": "../escape"})
        with self.assertRaises(ValueError):
            build(self.root, self.output, "owner/repo")
