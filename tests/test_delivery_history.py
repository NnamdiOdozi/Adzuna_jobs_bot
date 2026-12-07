"""Check delivery receipt recovery without Gmail, GitHub or real Git commands."""

import io
import json
import tempfile
import unittest
import zipfile
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

from jobs_bot.delivery_history import (
    _download,
    _SafeRedirect,
    main,
    persist,
    recover,
    save_accepted_history,
    write_receipt,
)


class DeliveryHistoryTests(unittest.TestCase):
    """Preserve accepted deliveries and refuse uncertain resubmission."""

    def setUp(self):
        """Use isolated state files and invented run metadata."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = {
            "email": {"timezone": "Europe/London"},
            "history": {
                "path": str(self.root / "seen.json"),
                "delivery_path": str(self.root / "delivery.json"),
            },
            "delivery_recovery": {
                "receipt_directory": str(self.root / "receipts"),
                "artifact_name": "delivery-receipt",
                "workflow": "daily-jobs.yml",
                "max_runs": 20,
                "timeout_seconds": 15,
                "max_archive_bytes": 100000,
                "max_receipt_bytes": 50000,
                "push_retry_delays_seconds": [0, 0],
            },
        }
        self.run = {
            "id": 10,
            "head_sha": "a" * 40,
            "head_branch": "main",
            "event": "workflow_dispatch",
            "status": "completed",
            "created_at": "2026-12-07T06:30:00Z",
            "head_repository": {"full_name": "owner/repo"},
        }
        self.receipt = {
            "schema_version": 1,
            "run_id": "10",
            "commit": "a" * 40,
            "date": "2026-12-07",
            "status": "accepted",
            "seen_keys": ["id:one"],
        }

    def api(self, value):
        """Return one in-memory JSON response."""
        return io.BytesIO(json.dumps(value).encode())

    def archive(self, receipt=None):
        """Build the expected immutable receipt artifact."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("receipt.json", json.dumps(receipt or self.receipt))
        return buffer.getvalue()

    def invoke(self, receipt=None, *, missing=False, allow_unknown=False):
        """Supply trusted metadata and a selected receipt without network access."""
        artifacts = (
            []
            if missing
            else [{"id": 20, "name": "delivery-receipt", "expired": False}]
        )
        with (
            patch(
                "jobs_bot.delivery_history._json",
                side_effect=[
                    {"workflow_runs": [self.run]},
                    {"artifacts": artifacts},
                    {"jobs": []},
                ],
            ),
            patch(
                "jobs_bot.delivery_history._download",
                return_value=self.archive(receipt),
            ),
        ):
            return recover(
                self.config,
                "2026-12-07",
                "owner/repo",
                "main",
                "11",
                "synthetic",
                allow_unknown=allow_unknown,
            )

    def test_accepted_receipt_restores_dates_and_seen_keys(self):
        """Recover an accepted send even when its original history push failed."""
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(
            json.loads(Path(self.config["history"]["delivery_path"]).read_text()),
            ["2026-12-07"],
        )
        self.assertEqual(
            json.loads(Path(self.config["history"]["path"]).read_text()), ["id:one"]
        )

    def test_missing_receipt_with_unexecuted_search_is_not_unknown_submission(self):
        """A test gate failure before searching must not block a later fixed run."""
        with patch(
            "jobs_bot.delivery_history._json",
            side_effect=[
                {"workflow_runs": [self.run]},
                {"artifacts": []},
                {
                    "jobs": [
                        {
                            "steps": [
                                {
                                    "name": "Search and optionally send",
                                    "conclusion": "skipped",
                                }
                            ]
                        }
                    ]
                },
            ],
        ):
            self.assertEqual(
                recover(
                    self.config, "2026-12-07", "owner/repo", "main", "11", "synthetic"
                ),
                0,
            )

    def test_existing_date_needs_no_remote_lookup(self):
        """Already-recorded successful delivery avoids new recovery requests."""
        Path(self.config["history"]["delivery_path"]).write_text('["2026-12-07"]')
        with patch("jobs_bot.delivery_history._json") as request:
            self.assertEqual(
                recover(
                    self.config, "2026-12-07", "owner/repo", "main", "11", "synthetic"
                ),
                0,
            )
        request.assert_not_called()

    def test_uncertain_and_missing_receipts_block_unless_explicitly_overridden(self):
        """Absence of evidence must not cause an automatic duplicate send."""
        with self.assertRaisesRegex(RuntimeError, "unknown"):
            self.invoke(missing=True)
        self.assertEqual(self.invoke(missing=True, allow_unknown=True), 0)
        self.receipt["status"] = "submission_unknown"
        with self.assertRaisesRegex(RuntimeError, "unknown"):
            self.invoke()
        self.assertEqual(self.invoke(allow_unknown=True), 0)

    def test_pre_submission_and_failure_notices_do_not_consume_a_send_date(self):
        """Recoverable provider failures must allow another normal bulletin."""
        for status in ("not_submitted", "failure_notice_accepted"):
            self.receipt["status"] = status
            self.assertEqual(self.invoke(), 0)
            self.assertFalse(Path(self.config["history"]["delivery_path"]).exists())

    def test_bad_provenance_and_oversized_receipts_are_rejected(self):
        """An unrelated run or malformed artifact cannot authorize skipping mail."""
        for key, value in (
            ("run_id", "other"),
            ("commit", "b" * 40),
            ("date", "2026-12-06"),
            ("status", "invented"),
        ):
            bad = {**self.receipt, key: value}
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.invoke(bad)
        self.config["delivery_recovery"]["max_receipt_bytes"] = 10
        with self.assertRaises(ValueError):
            self.invoke()

    def test_receipt_writer_has_no_recipient_information(self):
        """Save only delivery status, run provenance and deduplication keys."""
        with patch.dict("os.environ", {"GITHUB_RUN_ID": "10", "GITHUB_SHA": "a" * 40}):
            write_receipt(self.config, "2026-12-07", [], status="not_submitted")
        data = json.loads((self.root / "receipts/receipt.json").read_text())
        self.assertEqual(data["status"], "not_submitted")
        self.assertEqual(data["seen_keys"], [])
        self.assertNotIn("recipient", data)

    def test_nonfastforward_push_fetches_and_rebases_without_force(self):
        """Retain commits which reached main while Gmail submission was running."""
        self.config["history"] = {
            "path": "state/seen.json",
            "delivery_path": "state/delivery.json",
        }
        results = [
            Namespace(returncode=0, stdout="", stderr=""),
            Namespace(returncode=1, stdout="", stderr=""),
            Namespace(returncode=0, stdout="", stderr=""),
            Namespace(returncode=1, stdout="", stderr="non-fast-forward"),
            Namespace(returncode=0, stdout="", stderr=""),
            Namespace(
                returncode=0,
                stdout="state/delivery.json\0reports/weekly/2026-11-30.context.json\0",
                stderr="",
            ),
            Namespace(returncode=0, stdout="", stderr=""),
            Namespace(returncode=0, stdout="", stderr=""),
        ]
        with (
            patch("jobs_bot.delivery_history._git", side_effect=results) as git,
            patch("jobs_bot.delivery_history.time.sleep"),
        ):
            persist(self.config, "main")
        commands = [call.args[0] for call in git.call_args_list]
        self.assertIn(["fetch", "origin", "main"], commands)
        self.assertIn(["rebase", "FETCH_HEAD"], commands)
        self.assertEqual(sum(cmd[0] == "push" for cmd in commands), 2)
        self.assertFalse(any("--force" in cmd for cmd in commands))

    def test_artifact_redirect_drops_auth_and_rejects_private_hosts(self):
        """Never forward the GitHub credential to signed artifact storage."""
        handler = _SafeRedirect()
        request = Request(
            "https://api.github.com/artifact",
            headers={"Authorization": "Bearer synthetic"},
        )
        redirected = handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://example.blob.core.windows.net/file",
        )
        self.assertIsNone(redirected.get_header("Authorization"))
        self.assertEqual(request.get_header("Authorization"), "Bearer synthetic")
        for url in (
            "http://example.blob.core.windows.net/file",
            "https://127.0.0.1/file",
            "https://example.internal/file",
        ):
            with self.assertRaises(ValueError):
                handler.redirect_request(request, None, 302, "Found", {}, url)

    def test_download_honours_compressed_byte_limit(self):
        """Reject an oversized response before attempting decompression."""
        self.config["delivery_recovery"]["max_archive_bytes"] = 2
        with patch("jobs_bot.delivery_history.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"oversize")
            with self.assertRaisesRegex(ValueError, "archive exceeds"):
                _download(
                    "https://api.github.com/artifact",
                    "synthetic",
                    self.config["delivery_recovery"],
                )

    def test_accepted_history_saves_seen_before_date(self):
        """A seen-key failure must never publish a date with incomplete keys."""
        with patch("jobs_bot.delivery_history._save") as save:
            save_accepted_history(self.config, "2026-12-07", [])
        self.assertEqual(
            save.call_args_list[0].args[0], Path(self.config["history"]["path"])
        )
        self.assertEqual(
            save.call_args_list[1].args[0],
            Path(self.config["history"]["delivery_path"]),
        )
        with patch(
            "jobs_bot.delivery_history._save", side_effect=OSError("disk")
        ) as save:
            with self.assertRaises(OSError):
                save_accepted_history(self.config, "2026-12-07", [])
        self.assertEqual(save.call_count, 1)

    def test_untrusted_run_and_exhausted_scan_are_blocked(self):
        """Never accept a fork's artifact or silently stop before all today's runs."""
        self.run["head_repository"]["full_name"] = "other/repo"
        with self.assertRaisesRegex(RuntimeError, "trusted"):
            self.invoke()
        self.run["head_repository"]["full_name"] = "owner/repo"
        self.config["delivery_recovery"]["max_runs"] = 1
        with self.assertRaisesRegex(RuntimeError, "scan limit"):
            self.invoke()

    def test_invalid_limits_and_state_paths_are_blocked(self):
        """Configuration errors cannot become unbounded requests or git staging."""
        for value in (0, -1, 101):
            self.config["delivery_recovery"]["max_runs"] = value
            with self.assertRaises(ValueError):
                self.invoke()
        self.config["history"]["path"] = "../outside.json"
        with self.assertRaisesRegex(ValueError, "state JSON"):
            persist(self.config, "main")

    def test_conflicted_rebase_aborts_and_exhausted_push_fails(self):
        """Never force-push or erase newer records to recover from rejection."""
        self.config["history"] = {
            "path": "state/seen.json",
            "delivery_path": "state/delivery.json",
        }
        ok = Namespace(returncode=0, stdout="", stderr="")
        bad = Namespace(returncode=1, stdout="", stderr="non-fast-forward")
        with (
            patch(
                "jobs_bot.delivery_history._git",
                side_effect=[ok, bad, ok, bad, ok, ok, bad, ok],
            ) as git,
            patch("jobs_bot.delivery_history.time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "conflicted"):
                persist(self.config, "main")
        self.assertEqual(git.call_args.args[0], ["rebase", "--abort"])
        self.config["delivery_recovery"]["push_retry_delays_seconds"] = []
        with patch("jobs_bot.delivery_history._git", side_effect=[ok, bad, ok, bad]):
            with self.assertRaisesRegex(RuntimeError, "not published"):
                persist(self.config, "main")

    def test_history_rebase_rejects_incoming_untested_code(self):
        """Recovery must not introduce source changes after the code gate passed."""
        self.config["history"] = {
            "path": "state/seen.json",
            "delivery_path": "state/delivery.json",
        }
        ok = Namespace(returncode=0, stdout="", stderr="")
        bad = Namespace(returncode=1, stdout="", stderr="non-fast-forward")
        for path in ("jobs_bot/__main__.py", "config.toml", "prompts/jev_salary.json"):
            incoming = Namespace(returncode=0, stdout=path + "\0", stderr="")
            with (
                patch(
                    "jobs_bot.delivery_history._git",
                    side_effect=[ok, bad, ok, bad, ok, incoming],
                ) as git,
                patch("jobs_bot.delivery_history.time.sleep"),
            ):
                with self.assertRaisesRegex(RuntimeError, "Application code changed"):
                    persist(self.config, "main")
            commands = [call.args[0] for call in git.call_args_list]
            self.assertNotIn(["rebase", "FETCH_HEAD"], commands)
            self.assertEqual(sum(command[0] == "push" for command in commands), 1)

    def test_cli_recovery_and_publication_show_safe_failure(self):
        """Exercise both entry points without loading credentials or doing I/O."""
        dummy = self.root / "settings.toml"
        dummy.write_text("")
        environment = {
            "DEFAULT_BRANCH": "main",
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_RUN_ID": "11",
            "GITHUB_TOKEN": "synthetic",
        }
        for mode, failure, attempt in (
            ("--recover", False, "1"),
            ("--persist", False, "1"),
            ("--persist", True, "1"),
            ("--recover", True, "2"),
        ):
            environment["GITHUB_RUN_ATTEMPT"] = attempt
            output = io.StringIO()
            with (
                patch("sys.argv", ["delivery_history", mode, "--config", str(dummy)]),
                patch("jobs_bot.delivery_history.os.environ", environment),
                patch(
                    "jobs_bot.delivery_history.tomllib.load", return_value=self.config
                ),
                patch("jobs_bot.delivery_history.recover") as recovery,
                patch(
                    "jobs_bot.delivery_history.persist",
                    side_effect=OSError("private credential data") if failure else None,
                ) as publication,
                redirect_stdout(output),
            ):
                self.assertEqual(main(), 1 if failure else 0)
            if attempt == "2":
                recovery.assert_not_called()
                publication.assert_not_called()
                self.assertIn("fresh Run workflow", output.getvalue())
            elif mode == "--recover":
                recovery.assert_called_once()
                publication.assert_not_called()
            else:
                publication.assert_called_once_with(self.config, "main")
                recovery.assert_not_called()
            self.assertNotIn("private credential data", output.getvalue())
            if failure:
                self.assertIn("::error::Delivery history failed", output.getvalue())


if __name__ == "__main__":
    unittest.main()
