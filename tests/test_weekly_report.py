"""Check the published weekly report header without GitHub or Copilot."""

import json
import tempfile
import unittest
from pathlib import Path

from jobs_bot.weekly_report import _audited_verdicts, compose


class WeeklyReportTests(unittest.TestCase):
    """The header states Python facts and always carries the reading guide."""

    def test_old_missing_daily_decision_is_unknown_not_a_rejection(self):
        """Never manufacture an original decision when historical metadata is absent."""
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            (directory / "verdicts.json").write_text(
                json.dumps({"C001": {"verdict": "supported", "evidence": "Graduate"}})
            )
            result = _audited_verdicts(directory)["C001"]["daily_decision"]
            self.assertIsNone(result["suitability"])
            self.assertIsNone(result["selected_for_email"])
            self.assertIsNone(result["suitability_margin"])
            self.assertNotIn("salary_margin", result)

    def test_both_tiers_preserve_saved_margins_and_deep_selection_reason(self):
        """Publish existing margins without asking Copilot to calculate them."""
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            index = {
                "cases": {
                    "C001": {"margin": 0.02},
                    "C002": {"margin": 0.7},
                },
                "investigation": {"C001": "close_call"},
            }
            verdicts = {
                "C001": {"tier": "deep", "verdict": "supported"},
                "C002": {"tier": "light", "verdict": "supported"},
            }
            (directory / "context_index.json").write_text(json.dumps(index))
            (directory / "verdicts.json").write_text(json.dumps(verdicts))
            result = _audited_verdicts(directory)
            self.assertEqual(
                result["C001"]["daily_decision"]["suitability_margin"], 0.02
            )
            self.assertEqual(result["C001"]["deep_review_reason"], "close_call")
            self.assertEqual(
                result["C002"]["daily_decision"]["suitability_margin"], 0.7
            )
            self.assertIsNone(result["C002"]["deep_review_reason"])

    def test_report_has_facts_guide_and_review_in_order(self):
        """Counts come from the manifest and verdicts, not Copilot's text."""
        with tempfile.TemporaryDirectory() as name:
            directory, output = Path(name) / "in", Path(name) / "out"
            directory.mkdir()
            files = {
                "context_manifest.json": {
                    "archive_complete": True,
                    "candidate_total": 3,
                    "distinct_adverts": 2,
                    "settings": {"max_retrieved_chars": 80000},
                    "facts": {
                        "exa_status": {"enriched": 2, "none": 1},
                        "unassessed_by_reason": {"role_title": 1},
                        "runs_without_skip_reasons": [],
                    },
                },
                "context_index.json": {
                    "groups": {"C002": ["C001", "C002"], "C003": ["C003"]},
                    "investigation": {"C003": "close_call"},
                    "cases": {
                        "C003": {
                            "title": "Senior Analyst",
                            "suitability": "unlikely_fit",
                            "selected": False,
                            "salary_category": "above_cap",
                            "path": "archive/example/job-run-report/candidates.json",
                            "id": "example-senior",
                        }
                    },
                },
                "verdicts.json": {
                    "C003": {"verdict": "supported", "evidence": "Graduate"}
                },
                "context_usage.json": {"deep_adverts": ["x"], "adverts": []},
            }
            for file_name, value in files.items():
                (directory / file_name).write_text(json.dumps(value))
            (directory / "inventory.md").write_text(
                "# Inventory\n\nStatus\n\n## Evidence inventory\n\n- run\n"
            )
            (directory / "review.md").write_text("Material findings: no\n")
            guide = Path(name) / "guide.md"
            guide.write_text("### How to read this report\n- **Protected example.**")
            path = compose(directory, guide, "2026-12-07", output)
            text = path.read_text()
            # Phone order: title and status, review, then inventory and guide.
            self.assertLess(text.index("Status"), text.index("Material"))
            self.assertLess(text.index("Material"), text.index("## Evidence inventory"))
            self.assertLess(text.index("## Evidence inventory"), text.index("## Counts behind this review"))
            self.assertLess(text.index("Material"), text.index("Protected example"))
            self.assertIn("read in full 1 of 1, judged from a summary 0 of 1. Missing: C002.", text)
            self.assertIn("fuller web page (fetched by Exa) 2, search listing only (no fetch tried) 1", text)
            self.assertIn("excluded word in the title 1", text)
            kept = json.loads(path.with_suffix(".context.json").read_text())
            self.assertEqual(kept["verdicts"]["C003"]["verdict"], "supported")
            audited = kept["verdicts"]["C003"]
            self.assertEqual(audited["daily_decision"]["suitability"], "unlikely_fit")
            self.assertIs(audited["daily_decision"]["selected_for_email"], False)
            self.assertEqual(audited["title"], "Senior Analyst")
            self.assertEqual(audited["job_id"], "example-senior")
            with self.assertRaises(ValueError):
                compose(directory, guide, "not-a-date", output)


if __name__ == "__main__":
    unittest.main()
