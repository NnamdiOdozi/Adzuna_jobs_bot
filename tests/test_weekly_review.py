import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from jobs_bot.weekly_review import collect, markdown, week_start


class WeeklyReviewTests(unittest.TestCase):
    def test_preceding_completed_week_for_each_day(self):
        for day in range(23, 30):
            with self.subTest(day=day):
                expected = date(2026, 11, 16) if day < 28 else date(2026, 11, 23)
                self.assertEqual(week_start(date(2026, 11, day)), expected)
        self.assertEqual(week_start(date(2026, 11, 30)), date(2026, 11, 23))

    @patch("jobs_bot.weekly_review._source_policies")
    def test_missing_days_and_files_are_incomplete(self, policies):
        policies.return_value = {
            "config.toml": "[candidate]\nprofile = 'example'",
            "prompts/jev_suitability.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "archive/2026-11-23_06-30-00_GMT"
            run.mkdir(parents=True)
            (run / "manifest.json").write_text(
                json.dumps(
                    {
                        "workflow": ".github/workflows/daily-jobs.yml",
                        "source_local_time": "2026-11-23T06:30:00+00:00",
                        "source_commit": "a" * 40,
                        "sha256": {"absent.json": "0" * 64},
                    }
                )
            )
            result = collect(root, date(2026, 11, 28))
        self.assertFalse(result["complete"])
        self.assertIn(
            "manifest file missing: absent.json", result["days"]["2026-11-23"][0]["errors"]
        )
        self.assertIn("review incomplete", markdown(result))
        self.assertIn("No archived daily runs found", markdown(result))

    @patch("jobs_bot.weekly_review._source_policies")
    def test_integrity_and_all_attempts_are_reported(self, policies):
        policies.return_value = {
            "config.toml": "[candidate]\nprofile = 'example'",
            "prompts/jev_suitability.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for number in range(2):
                run = root / f"archive/2026-11-23_06-30-0{number}_GMT"
                (run / "job-run-report").mkdir(parents=True)
                (run / "job-candidates").mkdir()
                (run / "job-ranking-receipts").mkdir()
                (run / "job-candidates/a.json").write_text("{}")
                (run / "job-ranking-receipts/a.json").write_text("{}")
                for name in (
                    "report.json",
                    "candidates.json",
                    "assessments.json",
                    "shortlist.json",
                ):
                    (run / "job-run-report" / name).write_text("{}")
                (run / "job-run-report/email.txt").write_text("email")
                (run / "manifest.json").write_text(
                    json.dumps(
                        {
                            "workflow": ".github/workflows/daily-jobs.yml",
                            "source_local_time": "2026-11-23T06:30:00+00:00",
                            "source_commit": "a" * 40,
                            "sha256": {
                                "job-candidates/a.json": hashlib.sha256(b"wrong").hexdigest()
                            },
                        }
                    )
                )
            result = collect(root, date(2026, 11, 28))
        runs = result["days"]["2026-11-23"]
        self.assertEqual(len(runs), 2)
        self.assertTrue(
            all(
                "manifest fingerprint mismatch: job-candidates/a.json" in r["errors"]
                for r in runs
            )
        )

    @patch("jobs_bot.weekly_review._source_policies")
    def test_complete_week_and_unavailable_historical_salary_policy(self, policies):
        policies.return_value = {
            "config.toml": "[jev]\nsalary_policy_path = 'prompts/jev_salary.json'",
            "prompts/jev_suitability.json": "{}",
            "prompts/jev_salary.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for day in range(23, 28):
                run = root / f"archive/2026-11-{day}_06-30-00_GMT"
                (run / "job-run-report").mkdir(parents=True)
                (run / "job-candidates").mkdir()
                (run / "job-ranking-receipts").mkdir()
                files = {
                    "job-run-report/report.json": json.dumps(
                        {"fetched": 0, "assessed": 0, "selected": 0}
                    ),
                    "job-run-report/candidates.json": "[]",
                    "job-run-report/assessments.json": "[]",
                    "job-run-report/shortlist.json": "[]",
                    "job-run-report/email.txt": "body",
                    "job-candidates/a.json": "{}",
                    "job-ranking-receipts/a.json": "{}",
                }
                for name, value in files.items():
                    (run / name).write_text(value)
                (run / "manifest.json").write_text(
                    json.dumps(
                        {
                            "workflow": ".github/workflows/daily-jobs.yml",
                            "source_local_time": f"2026-11-{day}T06:30:00+00:00",
                            "source_commit": "a" * 40,
                            "sha256": {
                                name: hashlib.sha256(value.encode()).hexdigest()
                                for name, value in files.items()
                            },
                        }
                    )
                )
            result = collect(root, date(2026, 11, 28))
            self.assertTrue(result["complete"])
            policies.return_value["prompts/jev_salary.json"] = None
            result = collect(root, date(2026, 11, 28))
        self.assertFalse(result["complete"])
        self.assertIn(
            "source salary policy unavailable", result["days"]["2026-11-23"][0]["errors"]
        )


if __name__ == "__main__":
    unittest.main()
