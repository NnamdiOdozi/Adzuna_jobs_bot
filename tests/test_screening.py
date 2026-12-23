"""Check exact salary exclusions before ranking without network or email."""

import unittest
from unittest.mock import patch

from jobs_bot.__main__ import _select
from jobs_bot.screening import salary_details, screen_jobs
from jobs_bot.services import _salary_line


class ScreeningTests(unittest.TestCase):
    """Keep unknown pay eligible and use a salary band's lower boundary."""

    def test_annual_cap_includes_estimates_and_overlapping_ranges(self):
        """Keep overlapping ranges; exclude only known lower bounds above cap."""
        jobs = [
            {"id": "boundary", "salary_max": 50000},
            {"id": "range", "salary_min": 45000, "salary_max": 55000},
            {
                "id": "estimate",
                "salary_min": 51000,
                "salary_max": 60000,
                "salary_is_predicted": "1",
            },
            {"id": "upper-only", "salary_max": 65000},
            {"id": "missing"},
        ]
        result = screen_jobs(jobs, {"max_salary_gbp": 50000}, "adzuna")
        self.assertEqual(
            [j["id"] for j in result], ["boundary", "range", "upper-only", "missing"]
        )

    def test_jsearch_requires_annual_gbp_and_numeric_pay(self):
        """Never compare dollars, day rates or missing units to annual pounds."""
        jobs = [
            {"id": "annual", "salary_currency": "GBP", "salary_period": "YEAR"},
            {"id": "usd", "salary_currency": "USD", "salary_period": "YEAR"},
            {"id": "daily", "salary_currency": "GBP", "salary_period": "DAY"},
            {"id": "unknown"},
        ]
        for job in jobs:
            job["salary_min"] = 60000
            job["salary_max"] = 60000
        result = screen_jobs(jobs, {"max_salary_gbp": 50000}, "jsearch")
        self.assertEqual([j["id"] for j in result], ["usd", "daily", "unknown"])
        self.assertEqual(screen_jobs(jobs, {}, "jsearch"), jobs)
        with self.assertRaises(ValueError):
            screen_jobs(jobs, {"max_salary_gbp": -1}, "jsearch")

    def test_removed_vacancies_are_recorded_with_reason(self):
        """Archive why each vacancy was screened out before any model call."""
        jobs = [
            {"id": "r", "title": "Graduate Recruitment Associate"},
            {"id": "pay", "title": "Analyst", "salary_min": 60000, "salary_max": 60000},
            {"id": "kept", "title": "Analyst"},
        ]
        settings = {
            "exclude_role_title_keywords": ["recruitment"],
            "max_salary_gbp": 50000,
        }
        exclusions = []
        kept = screen_jobs(jobs, settings, "adzuna", exclusions)
        self.assertEqual([job["id"] for job in kept], ["kept"])
        self.assertEqual(
            [(row["id"], row["reason"]) for row in exclusions],
            [("r", "role_title"), ("pay", "above_salary_cap")],
        )
        self.assertEqual(exclusions[0]["term"], "recruitment")
        self.assertEqual(exclusions[1]["limit_gbp"], 50000)

    @patch("jobs_bot.__main__.rank_jev")
    def test_sales_ledger_phrase_is_not_a_sales_occupation(self, ranker):
        """Preserve original accounting titles and still exclude actual selling."""
        jobs = [
            {
                "id": "ledger",
                "title": "Finance Sales Ledger and Credit Control Administrator",
            },
            {"id": "hyphen", "title": "Finance SALES-LEDGER Assistant"},
            {"id": "sales", "title": "Finance Sales Launchpad"},
            {"id": "both", "title": "Sales Ledger Clerk and Sales Executive"},
        ]
        original = dict(jobs[0])
        kept = screen_jobs(
            jobs,
            {"exclude_role_title_keywords": ["finance sales", "sales executive"]},
            "adzuna",
        )
        self.assertEqual([job["id"] for job in kept], ["ledger", "hyphen"])
        self.assertEqual(kept[0], original)
        ranker.assert_not_called()

    @patch("jobs_bot.__main__.rank_jev")
    def test_selector_attaches_screen_exclusions_to_the_receipt(self, ranker):
        """The saved receipt carries removals so run_reports can archive them."""
        ranker.return_value = ([], {"calls": 0, "model": "test", "assessments": []})
        config = {
            "search": {"max_salary_gbp": 50000},
            "ranking": {"method": "jev", "model": "test"},
        }
        records = []
        _select(
            [{"id": "x", "salary_min": 60000, "salary_max": 60000}],
            set(),
            config,
            "adzuna",
            records,
        )
        self.assertEqual(
            [row["reason"] for row in records[0]["receipt"]["exclusions"]],
            ["above_salary_cap"],
        )
        self.assertIs(
            ranker.call_args.kwargs["exclusions"],
            records[0]["receipt"]["exclusions"],
        )

    @patch("jobs_bot.__main__.rank_jev")
    def test_daily_coordinator_screens_before_model_call(self, ranker):
        """A model cannot re-admit a vacancy removed by the salary cap."""
        ranker.return_value = ([], {"calls": 0, "model": "test", "assessments": []})
        config = {
            "search": {"max_salary_gbp": 50000},
            "ranking": {"method": "jev", "model": "test"},
        }
        _select(
            [{"id": "expensive", "salary_min": 60000, "salary_max": 60000}],
            set(),
            config,
            "adzuna",
        )
        self.assertEqual(ranker.call_args.args[0], [])

    def test_description_salary_figures_are_copied_not_estimated(self):
        """Expose explicit ranges, preserve open lower bounds and unknown pay."""
        row = {"salary_category": "within_cap", "salary_probabilities": {}}
        for text, low, high in (
            ("Annual starting salary ranging from £36,000 to £50,000", 36000, 50000),
            ("Starting salary of GBP 30k–35k plus bonus", 30000, 35000),
            ("Basic salary: up to £65k", None, 65000),
        ):
            with self.subTest(text=text):
                detail = salary_details({"description": text}, row)
                self.assertEqual((detail["min"], detail["max"]), (low, high))
                self.assertEqual(detail["source"], "advert_description")
        unknown = salary_details(
            {"description": "Potential earnings £85,000 including commission"},
            {**row, "salary_category": "unknown"},
        )
        self.assertIsNone(unknown["max"])
        self.assertEqual(unknown["source"], "not_established")

    def test_supplied_salary_estimate_is_copied_and_labelled(self):
        """Keep third-party estimates usable without presenting them as employer pay."""
        row = {"salary_category": "above_cap", "salary_probabilities": {}}
        for text in (
            "The predicted salary is between 63000 - 77000 £ per year.",
            "Estimated salary: £63,000 to £77,000 per year.",
            "Salary: £63,000 to £77,000 per year (est.).",
        ):
            with self.subTest(text=text):
                detail = salary_details({"description": text}, row)
                self.assertEqual((detail["min"], detail["max"]), (63000, 77000))
                self.assertEqual(detail["source"], "third_party_estimate")
                self.assertEqual(detail["period"], "YEAR")
                self.assertIn(
                    "third-party estimate", _salary_line({"salary_assessment": detail})
                )

    def test_employer_salary_takes_precedence_over_third_party_estimate(self):
        """An earlier estimate must not replace explicit employer base pay."""
        text = (
            "Predicted salary: £60,000 to £70,000 per year.\n"
            "Employer base salary: £30,000 to £35,000 per year."
        )
        detail = salary_details(
            {"description": text},
            {"salary_category": "within_cap", "salary_probabilities": {}},
        )
        self.assertEqual((detail["min"], detail["max"]), (30000, 35000))
        self.assertEqual(detail["source"], "advert_description")
