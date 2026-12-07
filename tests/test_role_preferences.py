"""Check exact occupation exclusions and the policy sent to Jev, entirely offline.

These checks establish request content and deterministic title boundaries. They
cannot prove that the live model interprets every sales/recruitment advert well.
"""

import json
import tomllib
import unittest
from pathlib import Path

from jobs_bot.screening import screen_jobs


class RolePreferenceTests(unittest.TestCase):
    """Exclude unwanted occupations without confusing agency or client contact."""

    def setUp(self):
        """Load the deployed configuration and suitability policy."""
        self.config = tomllib.loads(Path("config.toml").read_text())
        self.policy = json.loads(Path("prompts/jev_suitability.json").read_text())

    def test_shared_title_rules_reject_recruitment_and_explicit_sales_roles(self):
        """Exact role phrases apply before rules or a model gets the candidates."""
        titles = [
            "Finance Recruitment Consultant",
            "Recruitment Operations Assistant",
            "Graduate Recruiting Associate",
            "Staffing Consultant",
            "HR Candidate Sourcing Researcher",
            "Graduate Recruitment Assistant",
            "Graduate Executive-Search Consultant",
            "Financial Headhunter",
            "Graduate Head-Hunting Consultant",
            "Finance Talent Acquisition Assistant",
            "Candidate Selection Consultant - Banking",
            "Financial Sales Executive",
            "Investment Sales Representative",
            "Finance Sales Development Representative",
            "Finance Cold-Calling Representative",
        ]
        jobs = [{"id": str(i), "title": title} for i, title in enumerate(titles)]
        self.assertEqual(screen_jobs(jobs, self.config["search"], "jsearch"), [])

    def test_generic_search_selection_and_sales_ledger_are_retained(self):
        """Research, portfolio selection and agency-advertised accounts work survive."""
        jobs = [
            {"id": "hr_finance", "title": "HR Finance Assistant"},
            {"id": "hr_accounts", "title": "Human Resources Accounts Assistant"},
            {"id": "research", "title": "Graduate Investment Research Analyst"},
            {"id": "selection", "title": "Junior Portfolio Selection Analyst"},
            {"id": "ledger", "title": "Sales Ledger Assistant"},
            {"id": "client", "title": "Junior Finance Client Services Assistant"},
            {
                "id": "agency",
                "title": "Accounts Assistant",
                "company": {"display_name": "Example Recruitment and Executive Search"},
            },
        ]
        self.assertEqual(screen_jobs(jobs, self.config["search"], "jsearch"), jobs)

    def test_active_jev_policy_contains_explicit_occupation_boundary(self):
        """The actual configured Jev policy expresses the agreed distinction."""
        self.assertEqual(
            self.config["jev"]["policy_path"], "prompts/jev_suitability.json"
        )
        text = self.policy["context"] + " " + self.policy["criteria"]["unlikely_fit"]
        for phrase in (
            "recruitment",
            "executive search",
            "candidate selection",
            "headhunting",
            "talent acquisition",
            "cold-calling",
            "primarily selling",
            "finance sales",
        ):
            self.assertIn(phrase.casefold(), text.casefold())
        self.assertIn("recruiting agency", text)
        self.assertIn("ordinary client contact", text)
        self.assertIn("Sales Ledger Assistant", text)
