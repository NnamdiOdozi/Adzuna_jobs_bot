"""Exercise event capture, public-archive privacy and weekly context offline."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jobs_bot.operational_logs import run_command, safe_fields, validate, weekly_summary


class OperationalTests(unittest.TestCase):
    """Check actual child-process logging without API credentials or delivery."""

    use_fake_process = True

    def setUp(self):
        """Use a temporary output directory for every command."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = {
            "directory": str(self.root),
            "max_events": 100,
            "max_event_bytes": 4096,
        }
        self.command = [
            sys.executable,
            "-c",
            (
                "import logging; from jobs_bot.operational_logs import install; "
                "install(); "
                "print('event=jsearch_request reason=FAKE_VACANCY_TEXT'); "
                "logging.warning('event=jsearch_request state=failed->waiting "
                "attempt=1 http_status=503 delay_seconds=300'); "
                "logging.info('event=jsearch_request state=requested->received jobs=8')"
            ),
        ]
        if self.use_fake_process:
            process = patch(
                "jobs_bot.operational_logs.subprocess.Popen",
                side_effect=self.fake_process,
            )
            process.start()
            self.addCleanup(process.stop)

    def fake_process(self, command, *, pass_fds):
        """Supply fixed events through the real pipe, without starting a process."""
        import os

        if len(command) == 1:
            raise FileNotFoundError()
        code = command[-1]
        rows = []
        if "jsearch_request" in code:
            rows = [
                {
                    "event": "jsearch_request",
                    "state": "failed->waiting",
                    "level": "WARNING",
                    "attempt": 1,
                    "http_status": 503,
                    "delay_seconds": 300,
                },
                {
                    "event": "jsearch_request",
                    "state": "requested->received",
                    "level": "INFO",
                    "jobs": 8,
                },
            ]
        elif "push_failed" in code:
            rows = [
                {
                    "event": "delivery_history",
                    "state": "push_failed",
                    "level": "WARNING",
                    "attempt": 1,
                },
                {
                    "event": "delivery_history",
                    "state": "local->published",
                    "level": "INFO",
                    "attempt": 2,
                },
            ]
        for row in rows:
            os.write(
                pass_fds[0],
                (
                    json.dumps({"at": "2026-12-23T06:30:00+00:00", **row}) + "\n"
                ).encode(),
            )
        return SimpleNamespace(wait=lambda: 3 if "SystemExit(3)" in code else 0)

    def read(self):
        """Load evidence produced by the real wrapper."""
        return json.loads((self.root / "operations.json").read_text())

    def test_recovered_warning_is_saved_and_stdout_cannot_forge_events(self):
        """A green command retains the failed attempt, without email text."""
        self.assertEqual(run_command(self.settings, "search", self.command), 0)
        data = validate(self.read())
        self.assertEqual(len(data["events"]), 2)
        self.assertEqual(data["events"][0]["http_status"], 503)
        self.assertEqual(data["steps"][0]["returncode"], 0)
        self.assertNotIn("FAKE_VACANCY_TEXT", json.dumps(data))

    def test_failure_and_later_history_step_remain_distinct(self):
        """A failed search does not prevent recording the final persistence step."""
        command = self.command.copy()
        command[-1] += "; raise SystemExit(3)"
        self.assertEqual(run_command(self.settings, "search", command), 3)
        self.assertEqual(
            run_command(
                self.settings, "history_persist", [sys.executable, "-c", "pass"]
            ),
            0,
        )
        self.assertEqual([step["returncode"] for step in self.read()["steps"]], [3, 0])

    def test_event_limit_is_explicit_and_evidence_failure_does_not_block_work(self):
        """Dropped rows remain counted; disk trouble cannot suppress delivery."""
        self.settings["max_events"] = 1
        self.assertEqual(run_command(self.settings, "search", self.command), 0)
        self.assertEqual(self.read()["discarded_events"], 1)
        with patch("jobs_bot.operational_logs.Path.write_text", side_effect=OSError):
            self.assertEqual(
                run_command(
                    self.settings, "history_persist", [sys.executable, "-c", "pass"]
                ),
                0,
            )

    def test_unknown_strings_and_credential_fields_are_not_public_evidence(self):
        """Only schema labels and bounded numbers survive sanitization."""
        fields = safe_fields(
            "event=failed type=PRIVATE reason=PRIVATE token=PRIVATE "
            "url=https://secret http_status=999999"
        )
        self.assertNotIn("PRIVATE", json.dumps(fields))
        self.assertNotIn("url", fields)
        self.assertNotIn("http_status", fields)
        self.assertEqual(safe_fields("vacancy text event=failed"), {})
        with self.assertRaises(ValueError):
            validate(
                {
                    "schema_version": 1,
                    "events": [],
                    "steps": [],
                    "discarded_events": 0,
                    "token": "PRIVATE",
                }
            )

    def test_finished_timestamps_cannot_carry_unrestricted_text(self):
        """Reject unknown completion text and contradictory unfinished states."""
        step = {
            "phase": "search",
            "status": "completed",
            "returncode": 0,
            "started_at": "2026-12-23T06:30:00+00:00",
            "finished_at": "PRIVATE",
        }
        data = {
            "schema_version": 1,
            "events": [],
            "steps": [step],
            "discarded_events": 0,
        }
        for ending in ("PRIVATE", None, "2026-12-23T06:31:00"):
            step["finished_at"] = ending
            with self.assertRaises((ValueError, TypeError)):
                validate(data)
        step.update(status="running", finished_at="2026-12-23T06:31:00+00:00")
        with self.assertRaises(ValueError):
            validate(data)

    def test_history_push_recovery_keeps_state_and_phase(self):
        """A successful retry must not hide post-send persistence trouble."""
        command = [
            sys.executable,
            "-c",
            (
                "import logging; from jobs_bot.operational_logs import install; "
                "install(); "
                "logging.warning('event=delivery_history state=push_failed "
                "attempt=1'); "
                "logging.info('event=delivery_history state=local->published "
                "attempt=2')"
            ),
        ]
        run_command(self.settings, "history_persist", command)
        events = self.read()["events"]
        self.assertEqual(
            [row["state"] for row in events], ["push_failed", "local->published"]
        )
        self.assertTrue(all(row["phase"] == "history_persist" for row in events))

    def test_weekly_reader_requires_fingerprint_and_retains_recovered_warning(self):
        """Archive-to-review consumption reports missing records as unknown."""
        run_command(self.settings, "search", self.command)
        target = self.root / "archive/run/job-operations/operations.json"
        target.parent.mkdir(parents=True)
        target.write_bytes((self.root / "operations.json").read_bytes())
        run = {
            "directory": "archive/run",
            "manifest": {
                "sha256": {
                    "job-operations/operations.json": hashlib.sha256(
                        target.read_bytes()
                    ).hexdigest()
                }
            },
        }
        inventory = {"days": {"day": [run]}}
        summary = weekly_summary(self.root, inventory)
        self.assertIn('"http_status": 503', summary)
        self.assertIn('"returncode": 0', summary)
        self.assertIn('"attempts": [1]', summary)
        run["manifest"]["sha256"] = {}
        self.assertIn(
            "operational behaviour unknown", weekly_summary(self.root, inventory)
        )

    def test_unfinished_and_start_failure_evidence_are_visible(self):
        """Save start before launch, preserve nonstarted commands and interruptions."""
        self.assertEqual(
            run_command(self.settings, "search", [str(self.root / "absent")]), 1
        )
        self.assertEqual(self.read()["steps"][0]["status"], "start_failed")
        with patch(
            "jobs_bot.operational_logs.subprocess.Popen", side_effect=KeyboardInterrupt
        ):
            with self.assertRaises(KeyboardInterrupt):
                run_command(self.settings, "search", self.command)
        self.assertEqual(self.read()["steps"][-1]["status"], "running")

    def test_malformed_existing_evidence_cannot_prevent_normal_work(self):
        """Keep malformed historical bytes while still running the next command."""
        path = self.root / "operations.json"
        raw = json.dumps(
            {
                "schema_version": 1,
                "events": [],
                "discarded_events": 0,
                "steps": [{"phase": "search", "status": "running", "started_at": 42}],
            }
        )
        path.write_text(raw)
        self.assertEqual(
            run_command(
                self.settings, "history_persist", [sys.executable, "-c", "pass"]
            ),
            0,
        )
        self.assertEqual(path.read_text(), raw)
