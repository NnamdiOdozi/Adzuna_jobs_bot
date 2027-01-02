"""Check bounded retrieval against saved adverts without APIs or credentials."""

import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from jobs_bot.weekly_context_read import main, read_case, write_deep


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
                for key, value in (("C001", "a"), ("C002", "b"), ("P01", "b"))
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

    def test_protected_examples_are_read_after_follow_up_cap(self):
        """A used-up follow-up allowance must not block a protected example."""
        read_case(self.root, self.directory, "C001")
        self.assertEqual(
            read_case(self.root, self.directory, "C002")["status"], "budget_exhausted"
        )
        self.assertEqual(read_case(self.root, self.directory, "P01")["title"], "Analyst")
        usage = json.loads((self.directory / "context_usage.json").read_text())
        self.assertEqual(usage["protected_adverts"], ["P01"])
        self.assertEqual(usage["adverts"], ["archive/day/candidates.json#a"])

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

    def test_command_reads_several_references_in_one_call(self):
        """One call returns each advert so the deep tier fits the turn limit."""
        argv = ["read", "C001", "C001", "--directory", str(self.directory)]
        with patch.object(sys, "argv", argv), patch("builtins.print") as shown:
            with patch("jobs_bot.weekly_context_read.Path.cwd", return_value=self.root):
                main()
        self.assertEqual(shown.call_count, 2)

    def test_deep_file_holds_adverts_and_that_days_screening_rules(self):
        """One command writes the deep tier with each run's exclusions and cap."""
        self.index["investigation"] = {"C001": "close_call", "C002": "random_control"}
        for case in self.index["cases"].values():
            case["run_directory"] = "day"
        self.index["settings"]["max_full_adverts"] = 1
        self.save_index()
        config = (
            '[search]\nexclude_role_title_keywords = ["sales"]\n'
            "max_salary_gbp = 50000\n"
        )
        (self.directory / "inventory.json").write_text(
            json.dumps(
                {
                    "days": {
                        "2026-12-07": [
                            {
                                "directory": "day",
                                "source_policies": {"config.toml": config},
                            }
                        ]
                    }
                }
            )
        )
        output = self.directory / "deep_adverts.md"
        count, refused = write_deep(self.root, self.directory, output)
        text = output.read_text()
        self.assertEqual((count, refused), (2, []))
        usage = json.loads((self.directory / "context_usage.json").read_text())
        self.assertEqual(usage["adverts"], [])
        self.assertEqual(len(usage["deep_adverts"]), 2)
        with self.assertRaises(ValueError):
            read_case(self.root, self.directory, "C999", deep=True)
        self.assertIn("## C001 (close_call): Graduate", text)
        self.assertIn('"exclude_role_title_keywords": ["sales"]', text)
        self.assertIn('"max_salary_gbp": 50000', text)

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


class WeeklyAdvertFetchTests(WeeklyContextReadTests):
    """Check fresh retrieval with fake Exa responses and isolated accounting."""

    def setUp(self):
        """Reuse the indexed archive fixture, adding only fresh-fetch settings."""
        super().setUp()
        source = self.root / "archive/day/candidates.json"
        jobs = json.loads(source.read_text())
        for row in jobs:
            row["redirect_url"] = "https://example.com/job/" + row["id"]
        source.write_text(json.dumps(jobs))
        (self.root / "config.weekly-review.toml").write_text(
            "[web]\nenabled=true\nmax_pages=20\nmax_advert_chars=100\n"
            "max_total_chars=2000\ntimeout_seconds=30\n"
        )

    def fetch(self, reference="C001"):
        """Call the same interface Copilot will use for a targeted question."""
        from jobs_bot.weekly_advert_fetch import fetch_case

        return fetch_case(
            self.root, self.directory, reference, "Does it require French?"
        )

    @patch("jobs_bot.weekly_advert_fetch.fetch_contents")
    def test_fresh_text_is_saved_with_question_and_date(self, request):
        """Keep today's text separate from the original archived description."""
        request.return_value = {
            "results": [
                {"url": "https://example.com/job/a", "text": "French required. " * 20}
            ]
        }
        result = self.fetch()
        self.assertEqual(result["status"], "retrieved")
        self.assertEqual(len(result["description"]), 100)
        self.assertTrue(result["truncated"])
        self.assertIn("retrieved_at", result)
        self.assertEqual(result["question"], "Does it require French?")
        saved = json.loads((self.directory / "web_retrieval.json").read_text())
        self.assertEqual(saved["attempts"][0], result)
        original = json.loads((self.root / "archive/day/candidates.json").read_text())
        self.assertEqual(original[0]["description"], "abc" * 100)
        self.assertEqual(request.call_args.args[0], ["https://example.com/job/a"])

    @patch("jobs_bot.weekly_advert_fetch.fetch_contents", side_effect=TimeoutError)
    def test_failed_calls_count_toward_twenty_page_budget(self, request):
        """Failures cannot cause endless retries or unrecorded spending."""
        for _ in range(20):
            self.assertEqual(self.fetch()["status"], "unavailable")
        self.assertEqual(self.fetch()["status"], "budget_exhausted")
        self.assertEqual(request.call_count, 20)
        saved = json.loads((self.directory / "web_retrieval.json").read_text())
        self.assertEqual(len(saved["attempts"]), 20)
        self.assertEqual(saved["attempts"][0]["error_type"], "TimeoutError")

    @patch("jobs_bot.weekly_advert_fetch.fetch_contents")
    def test_parallel_budget_and_total_characters(self, request):
        """A lock prevents concurrent commands exceeding the configured budget."""
        request.return_value = {
            "results": [{"url": "https://example.com/job/a", "text": "x" * 500}]
        }
        config = self.root / "config.weekly-review.toml"
        config.write_text(
            config.read_text().replace("max_total_chars=2000", "max_total_chars=150")
        )
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.fetch(), range(4)))
        self.assertEqual(sum(r["status"] == "retrieved" for r in results), 2)
        self.assertEqual(request.call_count, 2)
        saved = json.loads((self.directory / "web_retrieval.json").read_text())
        self.assertEqual(saved["characters"], 150)

    @patch("jobs_bot.weekly_advert_fetch.fetch_contents")
    def test_disabled_missing_and_unsafe_urls_do_not_request(self, request):
        """Only public HTTPS links from indexed adverts may be requested."""
        source = self.root / "archive/day/candidates.json"
        jobs = json.loads(source.read_text())
        for url in (
            "http://example.com/job",
            "https://127.0.0.1/job",
            "https://metadata.internal/job",
            "https://user:pass@example.com/job",
            "",
        ):
            jobs[0]["redirect_url"] = url
            source.write_text(json.dumps(jobs))
            self.assertEqual(self.fetch()["status"], "invalid_url")
        config = self.root / "config.weekly-review.toml"
        config.write_text(config.read_text().replace("enabled=true", "enabled=false"))
        self.assertEqual(self.fetch()["status"], "disabled")
        request.assert_not_called()

    @patch("jobs_bot.weekly_advert_fetch.fetch_contents")
    def test_unrelated_or_missing_text_is_not_evidence(self, request):
        """An unrelated result or empty page cannot answer the review question."""
        request.return_value = {
            "results": [{"url": "https://example.com/other", "text": "French required"}]
        }
        self.assertEqual(self.fetch()["status"], "unavailable")
        request.return_value = {
            "results": [{"url": "https://example.com/job/a", "text": ""}]
        }
        self.assertEqual(self.fetch()["status"], "unavailable")

    def test_workflow_keeps_secret_in_tool_and_uploads_after_failure(self):
        """Protect the wiring that keeps paid lookup evidence after agent failure."""
        workflow = Path(".github/workflows/weekly-review-agent.md").read_text()
        tool = workflow.split("mcp-scripts:", 1)[1].split("jobs:", 1)[0]
        self.assertIn("EXA_API_KEY: ${{ secrets.EXA_API_KEY }}", tool)
        self.assertIn("weekly-advert-tools", tool)
        upload = workflow.split(
            "name: Save review and proposal for independent verification", 1
        )[1].split("---", 1)[0]
        self.assertIn("if: always()", upload)
        self.assertIn("artifacts/weekly/web_retrieval.json", upload)
        publisher = Path(".github/workflows/weekly-review.yml").read_text()
        self.assertIn("python -m jobs_bot.weekly_report", publisher)
        report = Path("jobs_bot/weekly_report.py").read_text()
        self.assertIn('"web_retrieval": web', report)
