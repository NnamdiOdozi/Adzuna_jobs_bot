"""Check weekly evidence inventories and permitted proposal paths offline."""

import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from jobs_bot.weekly_review import (
    check_outcome,
    collect,
    markdown,
    patch_paths,
    week_start,
)


class WeeklyReviewTests(unittest.TestCase):
    """Validate review dates and incomplete archived evidence."""

    def test_preceding_completed_week_for_each_day(self):
        """Verify preceding completed week for each day."""
        for day in range(23, 30):
            with self.subTest(day=day):
                expected = date(2026, 11, 16) if day < 28 else date(2026, 11, 23)
                self.assertEqual(week_start(date(2026, 11, day)), expected)
        self.assertEqual(week_start(date(2026, 11, 30)), date(2026, 11, 23))

    @patch("jobs_bot.weekly_review._source_policies")
    def test_missing_days_and_files_are_incomplete(self, policies):
        """Verify missing days and files are incomplete."""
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
            "manifest file missing: absent.json",
            result["days"]["2026-11-23"][0]["errors"],
        )
        self.assertIn("review incomplete", markdown(result))
        self.assertIn("No archived daily runs found", markdown(result))

    @patch("jobs_bot.weekly_review._source_policies")
    def test_integrity_and_all_attempts_are_reported(self, policies):
        """Verify integrity and all attempts are reported."""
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
                                "job-candidates/a.json": hashlib.sha256(
                                    b"wrong"
                                ).hexdigest()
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
        """Verify complete week and unavailable historical salary policy."""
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
            "source salary policy unavailable",
            result["days"]["2026-11-23"][0]["errors"],
        )

    @patch("jobs_bot.weekly_review._source_policies")
    def test_intentional_skip_does_not_require_adverts_or_prepared_email(
        self, policies
    ):
        """Distinguish a legitimate skipped attempt from a missing bulletin."""
        policies.return_value = {
            "config.toml": "[candidate]\nprofile='example'",
            "prompts/jev_suitability.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "archive/2026-11-23_08-30-00_GMT"
            (run / "job-run-report").mkdir(parents=True)
            files = {
                "job-run-report/report.json": json.dumps(
                    {
                        "state": "skipped_already_sent",
                        "fetched": 0,
                        "assessed": 0,
                        "selected": 0,
                    }
                ),
                "job-run-report/candidates.json": "[]",
                "job-run-report/assessments.json": "[]",
                "job-run-report/shortlist.json": "[]",
            }
            for name, value in files.items():
                (run / name).write_text(value)
            (run / "manifest.json").write_text(
                json.dumps(
                    {
                        "workflow": ".github/workflows/daily-jobs.yml",
                        "source_local_time": "2026-11-23T08:30:00+00:00",
                        "source_commit": "a" * 40,
                        "sha256": {
                            name: hashlib.sha256(value.encode()).hexdigest()
                            for name, value in files.items()
                        },
                    }
                )
            )
            result = collect(root, date(2026, 11, 28))
        errors = result["days"]["2026-11-23"][0]["errors"]
        self.assertEqual(
            errors,
            ["Only skipped attempts saved; original bulletin evidence unavailable"],
        )

    def _save_attempt(self, root, stamp, state, *, fetched=0, complete=True):
        """Create fingerprinted evidence, with optional legacy empty output."""
        run = root / "archive" / stamp
        (run / "job-run-report").mkdir(parents=True)
        files = {
            "job-run-report/report.json": json.dumps(
                {
                    "state": state,
                    "mode": "send",
                    "fetched": fetched,
                    "assessed": 0,
                    "selected": 0,
                }
            ),
            "job-run-report/candidates.json": json.dumps([{"id": "a"}] * fetched),
            "job-run-report/assessments.json": "[]",
            "job-run-report/shortlist.json": "[]",
        }
        if complete:
            files.update(
                {
                    "job-run-report/email.txt": "email",
                    "job-candidates/a.json": "{}",
                    "job-ranking-receipts/a.json": "{}",
                }
            )
        for name, value in files.items():
            (run / name).parent.mkdir(exist_ok=True)
            (run / name).write_text(value)
        (run / "manifest.json").write_text(
            json.dumps(
                {
                    "workflow": ".github/workflows/daily-jobs.yml",
                    "source_local_time": stamp[:10]
                    + "T"
                    + stamp[11:19].replace("-", ":")
                    + "+00:00",
                    "source_commit": "a" * 40,
                    "conclusion": "success",
                    "sha256": {
                        name: hashlib.sha256(value.encode()).hexdigest()
                        for name, value in files.items()
                    },
                }
            )
        )
        return run

    @patch("jobs_bot.weekly_review._source_policies")
    def test_legacy_empty_extra_attempt_is_explained_without_false_gap(self, policies):
        """A later empty record does not invalidate five complete bulletins."""
        policies.return_value = {
            "config.toml": "[candidate]",
            "prompts/jev_suitability.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for day in range(23, 28):
                self._save_attempt(
                    root, f"2026-11-{day}_06-30-00_GMT", "accepted_history_saved"
                )
            later = self._save_attempt(
                root, "2026-11-23_08-30-00_GMT", "no_new_report", complete=False
            )
            result = collect(root, date(2026, 11, 28))
            self.assertTrue(result["complete"])
            extra = result["days"]["2026-11-23"][1]
            self.assertEqual(extra["errors"], [])
            self.assertIn("reason", " ".join(extra["warnings"]))
            rendered = markdown(result)
            self.assertIn("5 of 5", rendered)
            self.assertIn("earlier bulletin", rendered)
            # The exception must not conceal a corrupted empty record.
            (later / "job-run-report/candidates.json").write_text("[{}]")
            self.assertFalse(collect(root, date(2026, 11, 28))["complete"])

    @patch("jobs_bot.weekly_review._source_policies")
    def test_legacy_record_without_prior_bulletin_or_with_activity_stays_incomplete(
        self, policies
    ):
        """Do not infer a harmless skip from the legacy state alone."""
        policies.return_value = {
            "config.toml": "[candidate]",
            "prompts/jev_suitability.json": "{}",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._save_attempt(
                root, "2026-11-23_05-30-00_GMT", "no_new_report", complete=False
            )
            self._save_attempt(
                root, "2026-11-23_06-30-00_GMT", "accepted_history_saved"
            )
            self._save_attempt(
                root,
                "2026-11-23_08-30-00_GMT",
                "no_new_report",
                fetched=1,
                complete=False,
            )
            result = collect(root, date(2026, 11, 28))
            self.assertTrue(result["days"]["2026-11-23"][0]["errors"])
            self.assertTrue(result["days"]["2026-11-23"][2]["errors"])
            rendered = markdown(result)
            self.assertIn("cannot", rendered)
            self.assertIn("email", rendered)


def _diff(path, extra=""):
    return (
        f"diff --git a/{path} b/{path}\n{extra}"
        f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-a\n+b\n"
    )


class PatchValidationTests(unittest.TestCase):
    """Keep proposed changes inside the reviewed publication boundary."""

    def test_allowed_paths(self):
        """Verify allowed paths."""
        patch = _diff("prompts/jev_salary.json") + _diff("tests/test_new.py")
        self.assertEqual(
            patch_paths(patch), ["prompts/jev_salary.json", "tests/test_new.py"]
        )

    def test_rejected_paths_and_changes(self):
        """Verify rejected paths and changes."""
        for path in (
            ".github/workflows/daily-jobs.yml",
            "state/delivery.json",
            "archive/2026-11-23/manifest.json",
            ".coverage-check.toml",
            "jobs_bot/weekly_review.py",
            "tests/test_weekly_review.py",
            "jobs_bot/weekly_context.py",
            "jobs_bot/weekly_context_read.py",
            "jobs_bot/weekly_advert_fetch.py",
            "jobs_bot/weekly_context_check.py",
            "tests/test_weekly_context_check.py",
            "tests/test_weekly_context.py",
            "tests/test_weekly_context_read.py",
            "jobs_bot/weekly_sample.py",
            "jobs_bot/weekly_report.py",
            "tests/test_weekly_sample.py",
            "tests/test_weekly_report.py",
            "config.weekly-review.toml",
            "docs/WEEKLY_REPORT_GUIDE.md",
            "docs/WEEKLY_REVIEW_LESSONS.md",
            "docs/weekly_review_cases.json",
            "jobs_bot/sub/x.py",
            "../etc/passwd",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                patch_paths(_diff(path))
        with self.assertRaises(ValueError):
            patch_paths(_diff("config.toml", "deleted file mode 100644\n"))
        with self.assertRaises(ValueError):
            patch_paths(_diff("config.toml", "new file mode 120000\n"))
        with self.assertRaises(ValueError):
            patch_paths(_diff("config.toml") + _diff("config.toml"))
        with self.assertRaises(ValueError):
            patch_paths(_diff("config.toml") + "x" * 70_000)

    def test_actual_apply_headers_cannot_target_a_different_file(self):
        """Reject patches whose declared safe path hides a protected actual target."""
        patch = _diff("config.toml").replace(
            "--- a/config.toml\n+++ b/config.toml",
            "--- a/.github/workflows/weekly-review.yml\n"
            "+++ b/.github/workflows/weekly-review.yml",
        )
        with self.assertRaisesRegex(ValueError, "do not match"):
            patch_paths(patch)
        for text in (
            "--- a/config.toml\n+++ b/config.toml\n",
            "diff --git a/config.toml b/config.toml\n",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                patch_paths(text)

    def test_new_regular_file_headers_are_supported(self):
        """Permit a new regression test while checking its actual destination."""
        patch = _diff("tests/test_new.py", "new file mode 100644\n")
        patch = patch.replace("--- a/tests/test_new.py", "--- /dev/null")
        self.assertEqual(patch_paths(patch), ["tests/test_new.py"])

    def test_outcome_rules(self):
        """Verify outcome rules."""
        patch = _diff("config.toml")
        self.assertEqual(
            check_outcome("Material findings: yes\n", patch), ["config.toml"]
        )
        self.assertEqual(check_outcome("Material findings: no\n", ""), [])
        with self.assertRaisesRegex(ValueError, "must discuss operational"):
            check_outcome("Material findings: no\n", "", require_operations=True)
        self.assertEqual(
            check_outcome(
                "Material findings: no\n## Operational errors and recovery\n"
                "Legacy logs were not recorded; errors remain unknown.\n",
                "",
                require_operations=True,
            ),
            [],
        )
        for review, text in (
            ("Material findings: yes\n", ""),
            ("Material findings: no\n", patch),
            ("No declaration\n", ""),
            ("Material findings: yes\nMaterial findings: no\n", patch),
        ):
            with self.subTest(review=review), self.assertRaises(ValueError):
                check_outcome(review, text)


if __name__ == "__main__":
    unittest.main()
