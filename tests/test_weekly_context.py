"""Check bounded review context using synthetic archives without paid services."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jobs_bot.weekly_context import load_settings, prepare_context


class WeeklyContextTests(unittest.TestCase):
    """Keep previous decisions compact without hiding missing evidence."""

    def setUp(self):
        """Create a tiny repository with independently recognisable advert text."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = {
            "min_quote_chars": 10,
            "max_initial_words": 5000,
            "max_operations_words": 500,
            "max_total_words": 5500,
            "max_lessons_chars": 1000,
            "max_history_reviews": 2,
            "max_history_chars": 400,
            "max_protected_cases": 3,
            "max_case_summary_chars": 200,
            "max_digest_entry_chars": 200,
            "max_full_adverts": 2,
            "max_retrieved_chars": 2000,
            "max_advert_chars": 1000,
        }
        self.write_config()
        (self.root / "docs").mkdir()
        (self.root / "docs/lessons.md").write_text("Owner-approved: protect juniors.")
        self.write_json("docs/cases.json", {"schema_version": 1, "cases": []})
        (self.root / "config.toml").write_text(
            '[candidate]\nprofile="Junior finance graduate"\n'
            '[search]\nlocation="London"\nmax_salary_gbp=50000\n'
        )
        for name in ("jev_suitability", "jev_salary"):
            self.write_json(f"prompts/{name}.json", {"rule": name})
        self.inventory = {
            "monday": "2026-11-23",
            "friday": "2026-11-27",
            "complete": True,
            "days": {"2026-11-23": []},
        }
        self.output = self.root / "out"

    def write_config(self):
        """Write test-owned budgets rather than mutating the real project."""
        text = "[context]\n" + "\n".join(
            f"{key} = {value}" for key, value in self.settings.items()
        )
        text += (
            "\n[review]\ndeep_sample_size = 2\ndeep_title_rule_removals = 1\n"
            "deep_incomplete_evidence = 0\ndeep_salary_close_calls = 0\n"
            'deep_random_controls = 0\nextract_keywords = ["experience"]\n'
            "extract_window_chars = 20\nmax_extracts = 2\n"
        )
        text += (
            '\n[sources]\nlessons="docs/lessons.md"\n'
            'cases="docs/cases.json"\nreviews_directory="reports/weekly"\n'
        )
        (self.root / "config.weekly-review.toml").write_text(text)

    def write_json(self, name, value):
        """Persist one test evidence file."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def add_run(self, suffix, jobs, selected=()):
        """Add an archived attempt with assessments separate from selection."""
        directory = f"archive/2026-11-23_{suffix}_GMT"
        base = directory + "/job-run-report/"
        self.write_json(base + "candidates.json", jobs)
        self.write_json(
            base + "assessments.json",
            [
                {
                    "id": job["id"],
                    "suitability": "possible_fit",
                    "salary_category": "unknown",
                }
                for job in jobs
            ],
        )
        self.write_json(base + "shortlist.json", [{"id": key} for key in selected])
        self.inventory["days"]["2026-11-23"].append(
            {"directory": directory, "manifest": {"source_commit": "a" * 40}}
        )
        return base + "candidates.json"

    def job(self, identity, title="Accounts Assistant"):
        """Return a job whose full wording must stay out of the initial pack."""
        return {
            "id": identity,
            "title": title,
            "description": "SECRET_ADVERT_TEXT",
            "original_description": "ORIGINAL_ADVERT_TEXT",
            "fetched_index": 1,
        }

    def test_pack_is_deterministic_and_descriptions_are_not_bulk_included(self):
        """Preserve selected and unselected decisions without their long texts."""
        self.add_run("06-30-00", [self.job("one"), self.job("two")], ["one"])
        first = prepare_context(self.root, self.inventory, self.output)
        text = (self.output / "bundle.md").read_text()
        index = json.loads((self.output / "context_index.json").read_text())
        self.assertEqual(first, prepare_context(self.root, self.inventory, self.output))
        self.assertEqual(first["candidate_total"], 2)
        self.assertEqual(first["candidate_included"], 2)
        self.assertIn("selected |", text)
        self.assertIn("nonselected |", text)
        self.assertNotIn("SECRET_ADVERT_TEXT", text)
        self.assertNotIn("ORIGINAL_ADVERT_TEXT", json.dumps(index))
        self.assertEqual(first["sha256"], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(index["cases"]["C001"]["source_commit"], "a" * 40)

    def test_unassessed_vacancies_show_the_recorded_reason(self):
        """Separate recorded, unexplained and pre-record unassessed vacancies."""
        jobs = [self.job("old"), self.job("cut"), self.job("lost")]
        base = "archive/2026-11-23_{}_GMT/job-run-report/"
        self.add_run("06-30-00", jobs[:1])
        self.write_json(base.format("06-30-00") + "assessments.json", [])
        self.add_run("08-30-00", jobs[1:])
        self.write_json(base.format("08-30-00") + "assessments.json", [])
        self.write_json(
            base.format("08-30-00") + "report.json",
            {"exclusions": [{"id": "cut", "reason": "role_title", "term": "sales"}]},
        )
        prepare_context(self.root, self.inventory, self.output)
        text = (self.output / "bundle.md").read_text()
        self.assertIn("not assessed: reason not recorded", text)
        self.assertIn('not assessed: role_title "sales"', text)
        self.assertIn("not assessed: unexplained", text)

    def test_two_tiers_group_repeats_and_mark_deep_and_light(self):
        """Repeats share one verdict; the deep list and LIGHT lines cover the rest."""
        jobs = [
            self.job("one", "Analyst"),
            self.job("two", "Analyst"),
            self.job("three", "Clerk"),
        ]
        jobs[2]["original_description"] = "Needs 2 years experience in audit."
        self.add_run("06-30-00", jobs)
        manifest = prepare_context(self.root, self.inventory, self.output)
        index = json.loads((self.output / "context_index.json").read_text())
        text = (self.output / "bundle.md").read_text()
        by_title = {row["title"]: ref for ref, row in index["cases"].items()}
        self.assertEqual(manifest["distinct_adverts"], 2)
        self.assertEqual(
            sorted(index["groups"].values(), key=len)[-1], ["C001", "C003"]
        )
        self.assertIn("C001 2026-11-23 | same advert as C003", text)
        self.assertIn(by_title["Clerk"], index["groups"])
        self.assertEqual(len(index["investigation"]), 2)
        self.assertIn("## Deep investigation list", text)
        self.assertIn("years experience", text)

    def test_latest_attempt_replaces_same_id(self):
        """A repeated advert is counted once and retains the latest evidence."""
        self.add_run("06-30-00", [self.job("one", "Old title")], ["one"])
        latest = self.add_run("08-30-00", [self.job("one", "New title")])
        manifest = prepare_context(self.root, self.inventory, self.output)
        cases = json.loads((self.output / "context_index.json").read_text())["cases"]
        self.assertEqual(manifest["duplicates_collapsed"], 1)
        self.assertEqual(cases["C001"]["path"], latest)
        self.assertFalse(cases["C001"]["selected"])
        self.assertNotIn("Old title", (self.output / "bundle.md").read_text())

    def test_initial_limit_never_silently_drops_a_weekday(self):
        """Refuse an oversized complete digest rather than omit later jobs."""
        self.add_run(
            "06-30-00", [self.job(str(i), "Long finance title " * 5) for i in range(30)]
        )
        full = prepare_context(self.root, self.inventory, self.output)
        self.settings["max_initial_words"] = full["vacancy_pack_words"] - 1
        self.write_config()
        with self.assertRaisesRegex(ValueError, "complete vacancy digest.*required"):
            prepare_context(self.root, self.inventory, self.output)

    def test_operational_words_have_separate_and_combined_limits(self):
        """Operational growth cannot consume the vacancy allowance or vanish."""
        self.add_run("06-30-00", [self.job("one")])
        with patch(
            "jobs_bot.weekly_context.weekly_summary", return_value="event " * 150
        ):
            full = prepare_context(self.root, self.inventory, self.output)
            self.settings["max_initial_words"] = full["vacancy_pack_words"]
            self.write_config()
            self.assertEqual(
                prepare_context(self.root, self.inventory, self.output)[
                    "candidate_included"
                ],
                1,
            )
            self.settings["max_operations_words"] = full["operations_words"] - 1
            self.write_config()
            with self.assertRaisesRegex(ValueError, "Operational section needs"):
                prepare_context(self.root, self.inventory, self.output)
            self.settings["max_operations_words"] = full["operations_words"]
            self.settings["max_total_words"] = full["initial_words"] - 1
            self.write_config()
            with self.assertRaisesRegex(ValueError, "Combined review pack"):
                prepare_context(self.root, self.inventory, self.output)

    def test_archive_status_is_separate_from_reading_limits(self):
        """A valid archive remains complete when an older excerpt is shortened."""
        p = self.root / "reports/weekly/2026-11-16.md"
        p.parent.mkdir(parents=True)
        p.write_text("## Findings\n" + "Earlier recommendation. " * 100)
        m = prepare_context(self.root, self.inventory, self.output)
        self.assertTrue(m["archive_complete"])
        self.assertTrue(m["digest_complete"])
        self.assertEqual(m["missing_evidence"], [])
        self.assertTrue(m["reading_limited"])

    def test_old_reviews_are_bounded_and_not_accepted_memory(self):
        """Include already-published same-week reviews, never future weeks."""
        for day in (
            "2026-11-02",
            "2026-11-09",
            "2026-11-16",
            "2026-11-23",
            "2026-11-30",
        ):
            path = self.root / "reports/weekly" / f"{day}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "# Header\n\n## Findings\n"
                + day
                + " finding " * 100
                + "\n\nSECOND_PARAGRAPH\n"
            )
        manifest = prepare_context(self.root, self.inventory, self.output)
        text = (self.output / "bundle.md").read_text()
        self.assertIn("UNAPPROVED prior review excerpts", text)
        self.assertIn("2026-11-16.md", text)
        self.assertNotIn("2026-11-02.md", text)
        self.assertIn("2026-11-23.md", text)
        self.assertNotIn("2026-11-30.md", text)
        self.assertNotIn("SECOND_PARAGRAPH", text)
        self.assertEqual(manifest["prior_reviews_included"], 2)
        self.assertEqual(manifest["prior_reviews_omitted"], 2)
        self.assertTrue(manifest["shortened_sections"])

    def test_protected_cases_are_linked_to_real_ids(self):
        """A protected expectation does not manufacture an absent vacancy."""
        path = self.add_run("06-30-00", [self.job("one")])
        case = {
            "reference": "P01",
            "status": "watch",
            "title": "Accounts",
            "expected_treatment": "Do not assume permanent work rights.",
            "evidence_path": path,
            "job_id": "one",
        }
        self.write_json("docs/cases.json", {"schema_version": 1, "cases": [case]})
        manifest = prepare_context(self.root, self.inventory, self.output)
        index = json.loads((self.output / "context_index.json").read_text())
        self.assertEqual(index["cases"]["P01"]["id"], "one")
        self.assertIn("[watch]", (self.output / "bundle.md").read_text())
        self.assertEqual(manifest["missing_evidence"], [])
        case["job_id"] = "absent"
        self.write_json("docs/cases.json", {"schema_version": 1, "cases": [case]})
        manifest = prepare_context(self.root, self.inventory, self.output)
        self.assertIn("P01", manifest["missing_evidence"][0])

    def test_missing_archives_and_unassessed_jobs_are_not_hidden(self):
        """Describe missing coverage instead of claiming no problems occurred."""
        self.add_run("06-30-00", [self.job("one")])
        self.inventory["complete"] = False
        self.inventory["days"]["2026-11-23"].append(
            {"directory": "archive/2026-11-23_09-00-00_GMT"}
        )
        self.write_json(
            "archive/2026-11-23_06-30-00_GMT/job-run-report/assessments.json", []
        )
        manifest = prepare_context(self.root, self.inventory, self.output)
        self.assertEqual(manifest["coverage"], "limited")
        self.assertEqual(len(manifest["missing_evidence"]), 2)
        self.assertIn("unassessed", (self.output / "bundle.md").read_text())

    def test_mandatory_lessons_are_never_silently_truncated(self):
        """Fail visibly when accepted memory cannot fit rather than forgetting it."""
        self.settings["max_lessons_chars"] = 2
        self.write_config()
        with self.assertRaisesRegex(ValueError, "Accepted lessons"):
            prepare_context(self.root, self.inventory, self.output)
        self.settings["max_lessons_chars"] = 1000
        self.settings["max_initial_words"] = 20
        self.write_config()
        with self.assertRaisesRegex(ValueError, "Mandatory review context"):
            prepare_context(self.root, self.inventory, self.output)

    def test_invalid_settings_and_escaping_paths_are_refused(self):
        """Reject zero budgets, traversal, secret names and escaping symlinks."""
        self.settings["max_full_adverts"] = 0
        self.write_config()
        with self.assertRaisesRegex(ValueError, "positive integer"):
            load_settings(self.root)
        self.settings["max_full_adverts"] = 2
        self.write_config()
        for path in ("../outside.toml", ".env", "/tmp/other.toml"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                load_settings(self.root, path)
        (self.root / "escape.toml").symlink_to("/tmp/outside.toml")
        with self.assertRaises(ValueError):
            load_settings(self.root, "escape.toml")

    def test_missing_mandatory_lessons_fails(self):
        """An absent owner memory file must not look like no lessons exist."""
        (self.root / "config.weekly-review.toml").write_text(
            (self.root / "config.weekly-review.toml")
            .read_text()
            .replace("docs/lessons.md", "docs/absent.md")
        )
        with self.assertRaises(FileNotFoundError):
            prepare_context(self.root, self.inventory, self.output)


if __name__ == "__main__":
    unittest.main()
