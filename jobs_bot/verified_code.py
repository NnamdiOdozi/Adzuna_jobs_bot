"""Require tested code before the daily coordinator searches or emails jobs.

The daily Actions workflow calls this command first. It can wait briefly for
queued checks, but never treats failed or unavailable checks as permission to
send. Saved reports and delivery history may advance beyond the tested commit;
actual code, configuration and prompt changes still require passing checks.
"""

import argparse
import json
import logging
import os
import re
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from jobs_bot.archive_runs import archive_data_path


class CodeCheckBlocked(RuntimeError):
    """Carry an operator-safe reason without exposing raw service exceptions."""

    def __init__(self, reason, message):
        """Keep a fixed diagnostic separate from credential-bearing exceptions."""
        super().__init__(message)
        self.reason = reason


def _passed_run(request, timeout, wait_seconds, poll_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        with urlopen(request, timeout=timeout) as response:
            runs = json.load(response)["workflow_runs"]
        if runs and runs[0]["conclusion"] == "success":
            return runs[0]
        if runs and runs[0]["conclusion"] is not None:
            raise CodeCheckBlocked(
                "checks_failed",
                "Code checks did not pass. Fix or revert the failing change; "
                "the bot will not run untested code.",
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            reason = "checks_pending_timeout" if runs else "checks_missing"
            raise CodeCheckBlocked(
                reason,
                "Code checks are still pending or no matching run is available "
                "after the configured wait. Check Actions, then rerun delivery "
                "once Code checks passes.",
            )
        delay = min(poll_seconds, remaining)
        print(f"event=code_check state=unverified->waiting retry_in_seconds={delay:g}")
        logging.info(
            "event=code_check state=unverified->waiting retry_in_seconds=%g", delay
        )
        time.sleep(delay)


def _documentation_path(path):
    # Prompts and agent definitions also use Markdown but affect live behaviour;
    # only these documentation locations are exempt from the code-test gate.
    return (
        path
        in {
            "README.md",
            "DESIGN_CHOICES.md",
            "DEFERRED_WORK.md",
            "HANDOVER.md",
            "DOUBTS.md",
            "archive/README.md",
        }
        or (path.startswith(("docs/", "reports/")) and path.endswith(".md"))
        or bool(re.fullmatch(r"reports/weekly/\d{4}-\d{2}-\d{2}\.context\.json", path))
    )


def non_code_path(path):
    """Identify only known data/documents that may advance without new code tests."""
    return (
        path in {"state/seen.json", "state/delivery.json"}
        or archive_data_path(path)
        or _documentation_path(path)
    )


def verify(
    repository, workflow, branch, token, timeout, *, wait_seconds=0, poll_seconds=5
):
    """Accept passed code with subsequent delivery records and known evidence."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("Invalid repository")
    if not re.fullmatch(r"[\w.-]+\.ya?ml", workflow):
        raise ValueError("Invalid checks workflow")
    if timeout <= 0 or wait_seconds < 0 or poll_seconds <= 0:
        raise ValueError("Check timeout/poll limits must be positive; wait may be zero")
    query = urlencode({"branch": branch, "event": "push", "per_page": 1})
    request = Request(
        f"https://api.github.com/repos/{repository}/actions/workflows/{workflow}/runs?{query}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
    )
    run = _passed_run(request, timeout, wait_seconds, poll_seconds)
    sha = run["head_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid tested commit")
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, "HEAD"], check=False
    )
    if ancestor.returncode:
        raise RuntimeError("Tested commit is not an ancestor of checked-out code")
    # Evidence and delivery records grow independently of application code.
    # Check filenames explicitly so an executable under archive/ still blocks.
    difference = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            sha,
            "HEAD",
            "--",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if difference.returncode or any(
        not non_code_path(path) for path in difference.stdout.split("\0") if path
    ):
        raise RuntimeError("Checked-out code differs from successfully tested code")
    print(
        f"event=code_check state=unverified->verified "
        f"tested_commit={sha} run_id={run['id']}"
    )


def main():
    """Read workflow inputs and fail visibly without printing authentication data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--timeout", required=True, type=int)
    parser.add_argument("--wait-seconds", type=int, default=0)
    parser.add_argument("--poll-seconds", type=int, default=5)
    args = parser.parse_args()
    try:
        verify(
            os.environ["GITHUB_REPOSITORY"],
            args.workflow,
            args.branch,
            os.environ["GITHUB_TOKEN"],
            args.timeout,
            wait_seconds=args.wait_seconds,
            poll_seconds=args.poll_seconds,
        )
    except CodeCheckBlocked as error:
        logging.error(
            "event=code_check state=unverified->blocked reason=%s", error.reason
        )
        print(f"event=code_check state=unverified->blocked reason={error.reason}")
        print(f"::error::{error}")
        return 1
    except Exception as error:
        logging.error(
            "event=code_check state=unverified->blocked type=%s", type(error).__name__
        )
        print(f"event=code_check state=unverified->blocked type={type(error).__name__}")
        print(
            "::error::No search or email: code-check verification is unavailable. "
            "Check Code checks in Actions and GitHub access; raw service errors "
            "are withheld to protect credentials."
        )
        return 1
    return 0


if __name__ == "__main__":
    from jobs_bot.operational_logs import install

    install()
    raise SystemExit(main())
