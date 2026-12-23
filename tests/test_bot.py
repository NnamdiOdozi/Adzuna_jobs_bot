"""Verify shortlist delivery without live credentials, requests or email."""

import io
import json
import os
import re
import tomllib
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from smtplib import SMTPAuthenticationError
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from jobs_bot.__main__ import _run, _select
from jobs_bot.delivery_history import recover
from jobs_bot.shortlist import job_keys, select_jobs


def _job(identifier="one", title="Finance Analyst", company="Example Bank"):
    return {
        "id": identifier,
        "title": title,
        "company": {"display_name": company},
        "location": {"display_name": "London"},
        "category": {"tag": "accounting-finance-jobs"},
        "created": "2026-10-24T10:00:00Z",
        "redirect_url": "https://example.com/vacancy",
    }


class BotTests(unittest.TestCase):
    """Exercise the command's delivery and sent-history boundaries."""

    def setUp(self):
        """Give each test an independent configuration and history path."""
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.history = Path(temporary.name) / "seen.json"
        self.delivery = Path(temporary.name) / "delivery.json"
        self.archive = Path(temporary.name) / "candidates"
        self.report = Path(temporary.name) / "run-report"
        self.now = datetime(2026, 10, 26, 7, 32)
        self.config = Path(temporary.name) / "config.toml"
        source = (
            Path("config.toml")
            .read_text()
            .replace("[exa]\nenabled = true", "[exa]\nenabled = false")
        )
        source = source.replace('provider = "jsearch"', 'provider = "adzuna"', 1)
        source = source.replace(
            'fallback_provider = ""', 'fallback_provider = "jsearch"', 1
        )
        # Isolate delivery tests from the user's selected paid-model mode/top-up.
        source = re.sub(r'(?m)^method\s*=\s*"[^"]*"', 'method = "rules"', source)
        source = source.replace(
            "jsearch_top_up_threshold = 25", "jsearch_top_up_threshold = 0"
        )
        self.config.write_text(
            source.replace('"artifacts/candidates"', json.dumps(str(self.archive)))
            .replace('"artifacts/run-report"', json.dumps(str(self.report)))
            .replace('"state/seen.json"', json.dumps(str(self.history)))
            .replace('"state/delivery.json"', json.dumps(str(self.delivery)))
        )
        self.credentials = {
            "ADZUNA_APP_ID": "synthetic-app-id",
            "ADZUNA_API_KEY": "synthetic-api-key",
            "gmail_app_password": "synthetic-password",
            "GMAIL_SENDER": "sender@example.com",
            "email_user": "user@example.com",
            "email_friend": "friend@example.com",
        }

    def _invoke(
        self,
        jobs,
        send=False,
        failure=None,
        test_send=False,
        search_failure=None,
        force_send=False,
    ):
        argv = ["jobs_bot", "--config", str(self.config)]
        if force_send:
            argv.append("--force-send")
        if send:
            argv.append("--send")
        if test_send:
            argv.append("--test-send")
        output = io.StringIO()
        with (
            patch.dict(os.environ, self.credentials, clear=True),
            patch("sys.argv", argv),
            patch("jobs_bot.__main__.datetime") as clock,
            patch(
                "jobs_bot.__main__.fetch_jobs",
                return_value=jobs,
                side_effect=search_failure,
            ) as fetch,
            patch("jobs_bot.__main__.send_message", side_effect=failure) as deliver,
            redirect_stdout(output),
        ):
            clock.now.return_value = self.now
            _run()
        return fetch, deliver, output.getvalue()

    def test_preview_uses_uppercase_credentials_without_sending(self):
        """Accept the configured names and leave mail and history untouched."""
        self.credentials.pop("gmail_app_password")
        fetch, deliver, output = self._invoke([_job()])
        self.assertEqual(
            fetch.call_args.args[1:], ("synthetic-app-id", "synthetic-api-key")
        )
        deliver.assert_not_called()
        self.assertFalse(self.history.exists())
        self.assertFalse(self.delivery.exists())
        self.assertIn("Finance Analyst", output)
        self.assertNotIn("user@example.com", output)

    def test_jsearch_selection_uses_only_its_key_and_preserves_delivery_rules(self):
        """Preview safely, then save provider-prefixed IDs only after mock delivery."""
        self.config.write_text(
            self.config.read_text().replace(
                'provider = "adzuna"', 'provider = "jsearch"'
            )
        )
        self.credentials.pop("ADZUNA_APP_ID")
        self.credentials.pop("ADZUNA_API_KEY")
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        job = _job("jsearch:one", "Graduate Business Analyst")
        job.pop("category")
        job["description"] = "Analyse finance operations."
        unrelated = _job("jsearch:other", "Graduate Gardener")
        with patch(
            "jobs_bot.__main__.fetch_jsearch", return_value=[job, unrelated]
        ) as fetch:
            adzuna, deliver, output = self._invoke([])
            adzuna.assert_not_called()
            deliver.assert_not_called()
            self.assertIn("sourced from JSearch", output)
            self.assertIn(job["title"], output)
            self.assertNotIn(unrelated["title"], output)
            self.assertFalse(self.history.exists())
            _, deliver, _ = self._invoke([], send=True)
            self.assertIn("JSearch", deliver.call_args.args[0]["Subject"])
            self.assertEqual(set(json.loads(self.history.read_text())), job_keys(job))
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args.args[1], "synthetic-jsearch-key")

    def _enable_top_up(self):
        """Enable the configured small-result top-up in this isolated fixture."""
        self.config.write_text(
            self.config.read_text().replace(
                "jsearch_top_up_threshold = 0", "jsearch_top_up_threshold = 25"
            )
        )
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"

    def test_top_up_at_twenty_five_merges_and_ranks_once_with_shared_history(self):
        """Retain primary jobs and backup evidence, suppressing shared duplicates."""
        self._enable_top_up()
        primary_jobs = [_job(str(i), company=f"Company {i}") for i in range(25)]
        duplicate = {**primary_jobs[0], "id": "jsearch:duplicate"}
        extra = _job("jsearch:extra", "Graduate Business Analyst", "Backup employer")
        extra.pop("category")
        extra["description"] = "Entry-level finance operations."
        with (
            patch(
                "jobs_bot.__main__.fetch_jsearch", return_value=[duplicate, extra]
            ) as backup,
            patch("jobs_bot.__main__._select", wraps=_select) as ranker,
        ):
            primary, deliver, output = self._invoke(primary_jobs)
        primary.assert_called_once()
        backup.assert_called_once()
        ranker.assert_called_once()
        self.assertEqual(len(ranker.call_args.args[0]), 27)
        self.assertEqual(ranker.call_args.args[3], "combined")
        self.assertIn(extra["title"], output)
        self.assertEqual(output.count("Finance Analyst"), 19)
        deliver.assert_not_called()
        snapshots = [
            json.loads(path.read_text()) for path in self.archive.glob("*.json")
        ]
        self.assertTrue(
            any(s["provider"] == "combined" and len(s["jobs"]) == 27 for s in snapshots)
        )

    def test_top_up_empty_backup_is_not_requested_again(self):
        """Do not spend a second backup request when the merged pool has no match."""
        self._enable_top_up()
        with patch("jobs_bot.__main__.fetch_jsearch", return_value=[]) as backup:
            self._invoke([_job(title="Senior Finance Manager")])
        backup.assert_called_once()

    def test_top_up_above_threshold_does_not_call_jsearch(self):
        """Keep a healthy primary pool on the single-provider request budget."""
        self._enable_top_up()
        with patch("jobs_bot.__main__.fetch_jsearch") as backup:
            self._invoke([_job(str(i), company=f"Company {i}") for i in range(26)])
        backup.assert_not_called()

    def test_top_up_failure_sends_notice_without_marking_primary_jobs_seen(self):
        """A backup failure must not claim that unsent primary listings were emailed."""
        self._enable_top_up()
        with patch(
            "jobs_bot.__main__.fetch_jsearch", side_effect=RuntimeError("unavailable")
        ) as backup:
            with self.assertRaises(RuntimeError):
                self._invoke([_job()], send=True)
        backup.assert_called_once()
        self.assertFalse(self.history.exists())
        self.assertFalse(self.delivery.exists())

    def test_adzuna_http_error_uses_jsearch_filtering_and_delivery(self):
        """Record the backup's jobs after delivery, without logging HTTP details."""
        job = _job("jsearch:backup", "Graduate Business Analyst")
        job.pop("category")
        job["description"] = "Finance operations."
        error = HTTPError("https://example.com/private", 429, "private", {}, None)
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        with (
            patch("jobs_bot.__main__.fetch_jsearch", return_value=[job]) as backup,
            self.assertLogs(level="WARNING") as logs,
        ):
            primary, deliver, _ = self._invoke([], send=True, search_failure=error)
        primary.assert_called_once()
        backup.assert_called_once()
        self.assertIn("JSearch", deliver.call_args.args[0]["Subject"])
        self.assertEqual(set(json.loads(self.history.read_text())), job_keys(job))
        self.assertIn("http_status=429", " ".join(logs.output))
        self.assertNotIn("private", " ".join(logs.output))

    def test_empty_adzuna_response_uses_backup_once(self):
        """An empty primary response can be filled by the backup, even in preview."""
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        with patch("jobs_bot.__main__.fetch_jsearch", return_value=[]) as backup:
            primary, deliver, output = self._invoke([])
        primary.assert_called_once()
        backup.assert_called_once()
        deliver.assert_not_called()
        self.assertIn("sourced from JSearch", output)
        self.assertFalse(self.history.exists())

    def test_seen_or_filtered_primary_jobs_trigger_backup(self):
        """Search the backup when the primary has nothing worth emailing."""
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        self.history.write_text(json.dumps(sorted(job_keys(_job()))))
        for jobs in ([_job()], [_job("senior", "Senior Finance Manager")]):
            with patch("jobs_bot.__main__.fetch_jsearch", return_value=[]) as backup:
                self._invoke(jobs)
                backup.assert_called_once()

    def test_backup_does_not_mask_non_http_failures(self):
        """Do not hide malformed responses or unrelated runtime failures."""
        with patch("jobs_bot.__main__.fetch_jsearch") as backup:
            for error in (URLError("network"), ValueError("invalid data")):
                with self.assertRaises(type(error)):
                    self._invoke([], search_failure=error)
            backup.assert_not_called()

    def test_no_matches_sends_informative_email_and_records_delivery(self):
        """A completed empty search still informs recipients and the watchdog."""
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        with patch("jobs_bot.__main__.fetch_jsearch", return_value=[]) as backup:
            _, deliver, _ = self._invoke([], send=True)
            backup.assert_called_once()
        deliver.assert_called_once()
        message = deliver.call_args.args[0]
        self.assertIn("No matching jobs found today", message.get_content())
        self.assertIn("JSearch returned zero vacancies", message.get_content())
        self.assertNotIn("passed the filters", message.get_content())
        self.assertIn("JSearch", message["Subject"])
        self.assertEqual(json.loads(self.history.read_text()), [])
        self.assertEqual(json.loads(self.delivery.read_text()), ["2026-10-26"])

    def test_failed_backup_sends_failure_notice_without_changing_seen_jobs(self):
        """Record accepted failure notification, but keep the search visibly failed."""
        original = ["id:older"]
        self.history.write_text(json.dumps(original))
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        messages = []

        def accept(message, config, password):
            messages.append(message)

        for mode in ("preview", "test", "send"):
            with patch(
                "jobs_bot.__main__.fetch_jsearch",
                side_effect=HTTPError(
                    "https://example.com/private-key", 500, "private error", {}, None
                ),
            ) as backup:
                with self.assertRaisesRegex(RuntimeError, "JSearch API failed"):
                    self._invoke(
                        [],
                        send=mode == "send",
                        test_send=mode == "test",
                        failure=accept,
                    )
                backup.assert_called_once()
            if mode != "send":
                self.assertFalse(self.delivery.exists())
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["To"], "sender@example.com")
        self.assertEqual(messages[1]["To"], "sender@example.com")
        for message in messages:
            self.assertIn("JSearch API failed", message["Subject"])
            self.assertNotIn("No matching jobs found today", message.get_content())
            self.assertNotIn("private", message.get_content())
        self.assertFalse(self.delivery.exists())
        self.assertEqual(json.loads(self.history.read_text()), original)
        primary, deliver, _ = self._invoke([_job()], send=True)
        primary.assert_called_once()
        deliver.assert_called_once()
        self.assertEqual(json.loads(self.delivery.read_text()), ["2026-10-26"])

    def test_failure_notice_rejected_by_gmail_does_not_record_delivery(self):
        """A notification is not complete until Gmail accepts it."""
        self.credentials["JSEARCH_API_KEY"] = "synthetic-jsearch-key"
        with patch("jobs_bot.__main__.fetch_jsearch", side_effect=TimeoutError()):
            with self.assertRaises(ConnectionError):
                self._invoke([], send=True, failure=ConnectionError("mail failed"))
        self.assertFalse(self.delivery.exists())
        self.assertFalse(self.history.exists())

    def test_disabled_backup_does_not_contact_jsearch(self):
        """Retain deliberate Adzuna-only operation when the fallback is disabled."""
        with patch("jobs_bot.__main__.fetch_jsearch") as backup:
            self.config.write_text(
                self.config.read_text().replace(
                    'fallback_provider = "jsearch"', 'fallback_provider = ""'
                )
            )
            self._invoke([])
            with self.assertRaises(HTTPError):
                self._invoke(
                    [],
                    search_failure=HTTPError(
                        "https://example.com", 401, "failed", {}, None
                    ),
                )
            backup.assert_not_called()

    def test_weekend_normal_sends_skip_before_credentials_or_search(self):
        """Keep Saturday Cloudflare triggers harmless, including forced sends."""
        self.config.write_text(
            self.config.read_text().replace("force_send = false", "force_send = true")
        )
        self.credentials.clear()
        for day in (7, 8):
            with self.subTest(day=day), self.assertLogs(level="INFO") as logs:
                self.now = datetime(2026, 11, day, 6, 30)
                fetch, deliver, _ = self._invoke([_job()], send=True)
                fetch.assert_not_called()
                deliver.assert_not_called()
                self.assertFalse(self.history.exists())
                self.assertFalse(self.delivery.exists())
                self.assertIn("reason=non_send_day", "\n".join(logs.output))

    def test_weekend_preview_and_sender_only_test_remain_available(self):
        """Restrict ordinary delivery without preventing safe weekend testing."""
        self.now = datetime(2026, 11, 7, 6, 30)
        fetch, deliver, _ = self._invoke([_job()])
        fetch.assert_called_once()
        deliver.assert_not_called()
        _, deliver, _ = self._invoke([_job()], test_send=True)
        self.assertEqual(deliver.call_args.args[0]["To"], "sender@example.com")
        self.assertFalse(self.history.exists())
        self.assertFalse(self.delivery.exists())

    def test_friday_and_monday_normal_sends_are_allowed(self):
        """Allow the last weekday and the first weekday after a weekend."""
        for day in (6, 9):
            with self.subTest(day=day):
                self.now = datetime(2026, 11, day, 6, 30)
                _, deliver, _ = self._invoke(
                    [_job(str(day), company=f"Example Bank {day}")], send=True
                )
                deliver.assert_called_once()

    def test_send_saves_history_only_after_gmail_accepts(self):
        """Persist the delivered listing keys after Gmail submission succeeds."""
        job = _job()

        def _accept(message, config, password):
            self.assertFalse(self.history.exists())
            prepared = json.loads((self.report / "report.json").read_text())
            self.assertEqual(prepared["state"], "prepared")
            self.assertEqual(
                (self.report / "email.txt").read_text(), message.get_content()
            )
            self.assertEqual(password, "synthetic-password")
            self.assertIn("user@example.com", str(message["To"]))
            self.assertIn("friend@example.com", str(message["To"]))
            self.assertEqual(message["From"], "sender@example.com")
            self.assertIsNone(message["Bcc"])

        self._invoke([job], send=True, failure=_accept)
        self.assertEqual(set(json.loads(self.history.read_text())), job_keys(job))
        self.assertEqual(json.loads(self.delivery.read_text()), ["2026-10-26"])
        report = json.loads((self.report / "report.json").read_text())
        self.assertEqual(report["state"], "accepted_history_saved")
        selected = json.loads((self.report / "shortlist.json").read_text())
        self.assertEqual(
            (selected[0]["email_index"], selected[0]["fetched_index"]), (1, 1)
        )
        self.assertNotIn("user@example.com", (self.report / "email.txt").read_text())

    def test_failed_send_preserves_previous_history(self):
        """Keep earlier sent records unchanged when delivery raises."""
        original = ["id:already-sent"]
        self.history.write_text(json.dumps(original))
        with self.assertRaises(ConnectionError):
            self._invoke([_job()], send=True, failure=ConnectionError("unavailable"))
        self.assertEqual(json.loads(self.history.read_text()), original)
        self.assertFalse(self.delivery.exists())
        report = json.loads((self.report / "report.json").read_text())
        self.assertEqual(report["state"], "submission_failed_or_unknown")
        _, deliver, _ = self._invoke([_job()], send=True)
        deliver.assert_called_once()

    def test_second_send_skips_search_and_delivery(self):
        """A delayed scheduled send must skip after a manual send that day."""
        self._invoke([_job()], send=True)
        original = self.history.read_text()
        self.credentials.clear()
        with self.assertLogs(level="INFO") as logs:
            fetch, deliver, _ = self._invoke([_job("new")], send=True)
        fetch.assert_not_called()
        deliver.assert_not_called()
        self.assertEqual(self.history.read_text(), original)
        self.assertIn("reason=already_sent", "\n".join(logs.output))
        report = json.loads((self.report / "report.json").read_text())
        self.assertEqual(report["state"], "skipped_already_sent")
        self.assertIn(
            "Email already sent today", (self.report / "summary.md").read_text()
        )

    def test_actions_receipt_tracks_acceptance_and_uncertain_submission(self):
        """Record acceptance separately without claiming an unknown send passed."""
        self.credentials["GITHUB_ACTIONS"] = "true"
        with patch("jobs_bot.__main__.write_receipt") as receipt:
            self._invoke([_job()], send=True)
        self.assertEqual(
            [c.kwargs["status"] for c in receipt.call_args_list],
            ["not_submitted", "submission_unknown", "accepted"],
        )
        self.delivery.write_text("[]")
        with patch("jobs_bot.__main__.write_receipt") as receipt:
            with self.assertRaises(TimeoutError):
                self._invoke([_job("new")], send=True, failure=TimeoutError())
        self.assertEqual(
            [c.kwargs["status"] for c in receipt.call_args_list],
            ["not_submitted", "submission_unknown"],
        )

    def test_receipt_recovers_lost_remote_history_and_prevents_resend(self):
        """An accepted receipt must stop a second email after a failed state push."""
        receipt_dir = self.delivery.parent / "receipt"
        self.config.write_text(
            self.config.read_text().replace(
                '"artifacts/delivery-receipt"', json.dumps(str(receipt_dir))
            )
        )
        self.credentials.update(
            GITHUB_ACTIONS="true", GITHUB_RUN_ID="1", GITHUB_SHA="a" * 40
        )
        self._invoke([_job()], send=True)
        receipt = (receipt_dir / "receipt.json").read_bytes()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("receipt.json", receipt)
        # A new checkout still has the old state because the first push failed.
        self.delivery.write_text("[]")
        self.history.write_text("[]")
        run = {
            "id": 1,
            "head_sha": "a" * 40,
            "head_branch": "main",
            "head_repository": {"full_name": "owner/repo"},
            "event": "workflow_dispatch",
            "status": "completed",
            "created_at": "2026-10-26T07:32:00Z",
        }
        config = tomllib.loads(self.config.read_text())
        artifact = {"id": 3, "name": "delivery-receipt", "expired": False}
        with (
            patch(
                "jobs_bot.delivery_history._json",
                side_effect=[{"workflow_runs": [run]}, {"artifacts": [artifact]}],
            ),
            patch(
                "jobs_bot.delivery_history._download", return_value=buffer.getvalue()
            ),
        ):
            self.assertEqual(
                recover(config, "2026-10-26", "owner/repo", "main", "2", "synthetic"), 1
            )
        fetch, deliver, output = self._invoke([_job("new")], send=True)
        fetch.assert_not_called()
        deliver.assert_not_called()
        self.assertIn("Email already sent today", output)
        self.assertEqual(json.loads(self.delivery.read_text()), ["2026-10-26"])
        self.assertTrue(job_keys(_job()) <= set(json.loads(self.history.read_text())))

    def test_preview_and_sender_only_test_leave_non_delivery_receipts(self):
        """Non-delivery modes cannot masquerade as unknown normal submissions."""
        self.credentials["GITHUB_ACTIONS"] = "true"
        for mode in ("preview", "test"):
            with (
                self.subTest(mode=mode),
                patch("jobs_bot.__main__.write_receipt") as receipt,
            ):
                self._invoke([_job()], test_send=mode == "test")
            self.assertEqual(
                [c.kwargs["status"] for c in receipt.call_args_list], ["not_submitted"]
            )

    def test_gmail_authentication_rejection_is_prominent_and_not_submitted(self):
        """Explain a revoked password without exposing Google's private response."""
        self.credentials["GITHUB_ACTIONS"] = "true"
        with patch("jobs_bot.__main__.write_receipt") as receipt:
            with self.assertLogs(level="ERROR") as logs:
                with self.assertRaises(SMTPAuthenticationError):
                    self._invoke(
                        [_job()],
                        send=True,
                        failure=SMTPAuthenticationError(535, b"private response"),
                    )
        self.assertEqual(
            [c.kwargs["status"] for c in receipt.call_args_list],
            ["not_submitted", "submission_unknown", "not_submitted"],
        )
        self.assertIn("authenticating->rejected", " ".join(logs.output))
        self.assertEqual(
            json.loads((self.report / "report.json").read_text())["state"],
            "authentication_rejected",
        )
        self.assertNotIn("private response", " ".join(logs.output))

    def test_preview_after_send_still_searches(self):
        """Inspect new jobs without sending or changing the day's record."""
        self._invoke([_job()], send=True)
        original = self.delivery.read_text()
        fetch, deliver, output = self._invoke([_job("new", company="Other Bank")])
        fetch.assert_called_once()
        deliver.assert_not_called()
        self.assertIn("Other Bank", output)
        self.assertEqual(self.delivery.read_text(), original)

    def test_force_send_bypasses_date_but_preserves_vacancy_filter(self):
        """An explicit override permits a test email containing only unseen jobs."""
        self._invoke([_job()], send=True)
        self.config.write_text(
            self.config.read_text().replace("force_send = false", "force_send = true")
        )
        _, deliver, _ = self._invoke(
            [_job(), _job("new", company="Other Bank")], send=True
        )
        deliver.assert_called_once()
        body = deliver.call_args.args[0].get_content()
        self.assertIn("Other Bank", body)
        self.assertNotIn("Example Bank", body)
        self.assertEqual(json.loads(self.delivery.read_text()), ["2026-10-26"])

    def test_test_send_uses_sender_only_after_normal_delivery(self):
        """Testing after a real send cannot contact the friend or consume jobs."""
        self._invoke([_job()], send=True)
        before = (self.history.read_text(), self.delivery.read_text())
        self.credentials.pop("email_user")
        self.credentials.pop("email_friend")
        _, deliver, _ = self._invoke(
            [_job("new", company="Other Bank")], test_send=True
        )
        deliver.assert_called_once()
        message = deliver.call_args.args[0]
        self.assertEqual(message["To"], "sender@example.com")
        self.assertIsNone(message["Cc"])
        self.assertIsNone(message["Bcc"])
        self.assertTrue(message["Subject"].startswith("[TEST]"))
        self.assertIn("Other Bank", message.get_content())
        self.assertEqual((self.history.read_text(), self.delivery.read_text()), before)

    def test_test_send_never_creates_normal_history(self):
        """A test on a fresh checkout leaves both normal history files absent."""
        self._invoke([_job()], test_send=True)
        self.assertFalse(self.history.exists())
        self.assertFalse(self.delivery.exists())

    def test_invalid_delivery_history_blocks_search(self):
        """Do not silently discard a damaged daily-send record."""
        self.delivery.write_text('["invalid-date"]')
        with self.assertRaises(ValueError):
            self._invoke([_job()], send=True)

    def test_empty_recipient_list_prevents_delivery(self):
        """Reject an empty recipient list before searching or sending."""
        self.credentials["email_user"] = ""
        self.credentials["email_friend"] = ""
        with self.assertRaisesRegex(ValueError, "recipient"):
            self._invoke([_job()], send=True)

    def test_next_run_filters_sent_ids_and_probable_reposts(self):
        """Suppress both a delivered ID and a new ID for the same role."""
        self._invoke([_job()], send=True)
        self.now = datetime(2026, 10, 27, 2, 30)
        _, deliver, _ = self._invoke(
            [_job(), _job("repost"), _job("different", company="Other Bank")], send=True
        )
        message = deliver.call_args.args[0]
        self.assertIn("Other Bank", message.get_content())
        self.assertNotIn("Example Bank", message.get_content())
        self.assertEqual(
            json.loads(self.delivery.read_text()), ["2026-10-26", "2026-10-27"]
        )

    def test_recruiter_title_is_excluded_but_other_employer_is_retained(self):
        """Reject recruiter titles without collapsing roles at different firms."""
        config = {
            "category": "accounting-finance-jobs",
            "title_keywords": ["finance"],
            "exclude_title_keywords": ["recruiter"],
            "shortlist_size": 20,
        }
        jobs = [
            _job(),
            _job("two", company="Other Bank"),
            _job("three", title="Finance RECRUITER"),
        ]
        selected = select_jobs(jobs, set(), config)
        self.assertEqual({job["id"] for job in selected}, {"one", "two"})

    def test_send_filters_irrelevant_and_senior_roles_before_email_and_history(self):
        """Only finance roles surviving seniority rules reach delivery/history."""
        junior = _job("junior", "Junior Finance Analyst")
        _, deliver, _ = self._invoke(
            [
                _job("senior", "Senior Finance Analyst"),
                _job("recruitment", "Entry-Level Executive Search Consultant"),
                _job("barista", "Bank Barista"),
                junior,
            ],
            send=True,
        )
        body = deliver.call_args.args[0].get_content()
        self.assertIn("Junior Finance Analyst", body)
        self.assertNotIn("Senior Finance Analyst", body)
        self.assertNotIn("Executive Search", body)
        self.assertNotIn("Barista", body)
        self.assertEqual(set(json.loads(self.history.read_text())), job_keys(junior))

    def test_explicit_send_again_preserves_duplicate_filter(self):
        """Allow a second bulletin without resending already delivered vacancies."""
        self.delivery.write_text(json.dumps(["2026-10-26"]))
        old = _job("old")
        self.history.write_text(json.dumps(sorted(job_keys(old))))
        fresh = _job("fresh", title="Graduate Accountant")
        fetch, deliver, _ = self._invoke([old, fresh], send=True, force_send=True)
        fetch.assert_called_once()
        message = deliver.call_args.args[0]
        self.assertIn("Graduate Accountant", message.get_content())
        self.assertNotIn("Finance Analyst", message.get_content())


if __name__ == "__main__":
    unittest.main()
