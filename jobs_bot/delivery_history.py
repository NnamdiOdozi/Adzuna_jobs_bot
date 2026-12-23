"""Recover Gmail-acceptance evidence before another daily submission.

The daily coordinator writes a small receipt before and after SMTP submission.
Actions uploads it independently of history publication. A later run can restore
accepted dates and vacancy keys from trusted same-day receipts if a Git push
failed. Unknown submission is deliberately blocked unless the owner explicitly
chooses the force-send workflow mode. This does not make Gmail and GitHub atomic.
"""

import argparse
import io
import json
import logging
import os
import re
import subprocess
import time
import tomllib
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zoneinfo import ZoneInfo

from jobs_bot.shortlist import job_keys
from jobs_bot.verified_code import non_code_path

_STATUSES = {
    "not_submitted",
    "submission_unknown",
    "accepted",
    "failure_notice_accepted",
}


def _settings(config):
    settings = config["delivery_recovery"]
    for name in (
        "max_runs",
        "timeout_seconds",
        "max_archive_bytes",
        "max_receipt_bytes",
    ):
        if type(settings[name]) is not int or settings[name] <= 0:
            raise ValueError(f"Invalid delivery recovery limit: {name}")
    if settings["max_runs"] > 100 or not re.fullmatch(
        r"[\w.-]+\.ya?ml", settings["workflow"]
    ):
        raise ValueError("Invalid delivery recovery workflow or run limit")
    return settings


def _read(path):
    rows = json.loads(path.read_text()) if path.exists() else []
    if not isinstance(rows, list) or any(not isinstance(row, str) for row in rows):
        raise ValueError("History must contain an array of strings")
    return set(rows)


def _save(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(sorted(values), indent=2) + "\n")
    pending.replace(path)


def write_receipt(config, date, selected, *, status="accepted"):
    """Write recoverable submission state without email addresses or credentials."""
    if status not in _STATUSES:
        raise ValueError("Invalid delivery receipt status")
    directory = Path(config["delivery_recovery"]["receipt_directory"])
    directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "date": date,
        "status": status,
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "commit": os.environ.get("GITHUB_SHA"),
        "seen_keys": sorted({key for job in selected for key in job_keys(job)}),
    }
    pending = directory / "receipt.tmp"
    pending.write_text(json.dumps(payload, indent=2) + "\n")
    pending.replace(directory / "receipt.json")
    logging.info(
        "event=delivery_receipt state=written status=%s date=%s run=%s",
        status,
        date,
        payload["run_id"],
    )


def save_accepted_history(config, today, selected):
    """Save vacancy keys before the accepted date so partial writes stay recoverable."""
    seen_path = Path(config["history"]["path"])
    seen = _read(seen_path)
    seen.update(key for job in selected for key in job_keys(job))
    _save(seen_path, seen)
    delivery_path = Path(config["history"]["delivery_path"])
    _save(delivery_path, _read(delivery_path) | {today})


def _json(url, token, timeout):
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


class _SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (
            target.scheme != "https"
            or target.username
            or not target.hostname
            or not (
                target.hostname == "api.github.com"
                or target.hostname.endswith(
                    (".blob.core.windows.net", ".githubusercontent.com")
                )
            )
        ):
            raise ValueError("Artifact redirect is not an approved HTTPS storage host")
        redirected = super().redirect_request(request, fp, code, msg, headers, newurl)
        if redirected is not None:
            # GitHub uses signed storage URLs; its token must never follow them.
            redirected.remove_header("Authorization")
        return redirected


def _download(url, token, settings):
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    with build_opener(_SafeRedirect()).open(
        request, timeout=settings["timeout_seconds"]
    ) as response:
        content = response.read(settings["max_archive_bytes"] + 1)
    if len(content) > settings["max_archive_bytes"]:
        raise ValueError("Delivery receipt archive exceeds configured limit")
    return content


def _receipt(content, run, today, settings):
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        files = [item for item in archive.infolist() if item.filename == "receipt.json"]
        if len(files) != 1 or files[0].file_size > settings["max_receipt_bytes"]:
            raise ValueError("Missing, duplicate or oversized delivery receipt")
        payload = json.loads(archive.read(files[0]))
    if (
        payload.get("schema_version") != 1
        or payload.get("run_id") != str(run["id"])
        or payload.get("commit") != run["head_sha"]
        or payload.get("date") != today
        or payload.get("status") not in _STATUSES
        or not isinstance(payload.get("seen_keys"), list)
        or any(not isinstance(key, str) for key in payload["seen_keys"])
    ):
        raise ValueError("Delivery receipt provenance or contents are invalid")
    return payload


def recover(
    config, today, repository, branch, current_run, token, *, allow_unknown=False
):
    """Restore accepted receipts, refusing an automatic send after uncertainty."""
    settings = _settings(config)
    delivery = Path(config["history"]["delivery_path"])
    dates = _read(delivery)
    if today in dates:
        logging.info(
            "event=delivery_recovery state=skipped reason=already_recorded date=%s",
            today,
        )
        return 0
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("Invalid GitHub repository")
    base = f"https://api.github.com/repos/{repository}"
    query = urlencode(
        {
            "branch": branch,
            "event": "workflow_dispatch",
            "per_page": settings["max_runs"],
        }
    )
    runs = _json(
        f"{base}/actions/workflows/{settings['workflow']}/runs?{query}",
        token,
        settings["timeout_seconds"],
    )["workflow_runs"]
    accepted, unknown, seen = 0, False, _read(Path(config["history"]["path"]))
    for run in runs:
        day = (
            datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
            .astimezone(ZoneInfo(config["email"]["timezone"]))
            .date()
            .isoformat()
        )
        if day != today or str(run["id"]) == str(current_run):
            continue
        if (
            run["head_branch"] != branch
            or run.get("head_repository", {}).get("full_name") != repository
            or run["event"] != "workflow_dispatch"
            or run["status"] != "completed"
        ):
            raise RuntimeError("Delivery evidence run is not a completed trusted run")
        artifacts = _json(
            f"{base}/actions/runs/{run['id']}/artifacts?per_page=100",
            token,
            settings["timeout_seconds"],
        )["artifacts"]
        matching = [
            a
            for a in artifacts
            if a["name"] == settings["artifact_name"] and not a["expired"]
        ]
        if len(matching) != 1:
            # A gate failure before the search step cannot have submitted mail.
            # Absence after an executed search remains unknown, never "not sent".
            jobs = _json(
                f"{base}/actions/runs/{run['id']}/jobs?per_page=100",
                token,
                settings["timeout_seconds"],
            )["jobs"]
            searches = [
                step
                for job in jobs
                for step in job.get("steps", [])
                if step.get("name") == "Search and optionally send"
            ]
            if searches and all(
                step.get("conclusion") == "skipped" for step in searches
            ):
                logging.info(
                    "event=delivery_recovery state=not_submitted "
                    "reason=search_step_skipped run=%s",
                    run["id"],
                )
                continue
            unknown = True
            continue
        payload = _receipt(
            _download(
                f"{base}/actions/artifacts/{matching[0]['id']}/zip", token, settings
            ),
            run,
            today,
            settings,
        )
        if payload["status"] == "accepted":
            seen.update(payload["seen_keys"])
            dates.add(today)
            accepted += 1
        elif payload["status"] == "submission_unknown":
            unknown = True
    if len(runs) == settings["max_runs"]:
        oldest = (
            datetime.fromisoformat(runs[-1]["created_at"].replace("Z", "+00:00"))
            .astimezone(ZoneInfo(config["email"]["timezone"]))
            .date()
            .isoformat()
        )
        if oldest >= today:
            raise RuntimeError(
                "Delivery evidence scan limit reached; cannot establish safe recovery"
            )
    if accepted:
        _save(Path(config["history"]["path"]), seen)
        _save(delivery, dates)
        logging.warning(
            "event=delivery_recovery state=missing->restored date=%s receipts=%d",
            today,
            accepted,
        )
    elif unknown:
        logging.warning(
            "event=delivery_recovery state=unknown date=%s override=%s",
            today,
            allow_unknown,
        )
        if not allow_unknown:
            raise RuntimeError(
                "Previous email submission is unknown; inspect Actions "
                "or deliberately force-send"
            )
    return accepted


def _git(arguments):
    return subprocess.run(
        ["git", *arguments], capture_output=True, text=True, check=False
    )


def persist(config, branch):
    """Push only delivery state, rebasing boundedly when main advances meanwhile."""
    if (
        not re.fullmatch(r"[\w./-]+", branch)
        or branch.startswith("-")
        or ".." in branch
    ):
        raise ValueError("Invalid history branch")
    paths = [config["history"]["path"], config["history"]["delivery_path"]]
    if any(
        Path(path).is_absolute()
        or ".." in Path(path).parts
        or not path.startswith("state/")
        or Path(path).suffix != ".json"
        for path in paths
    ):
        raise ValueError("Only repository-relative state JSON paths can be published")
    delays = config["delivery_recovery"]["push_retry_delays_seconds"]
    if (
        not isinstance(delays, list)
        or len(delays) > 2
        or any(type(delay) is not int or not 0 <= delay <= 60 for delay in delays)
    ):
        raise ValueError("Invalid state-push retry delays")
    if _git(["add", "--", *paths]).returncode:
        raise RuntimeError("Could not stage delivery history")
    difference = _git(["diff", "--cached", "--quiet"])
    if difference.returncode == 0:
        return
    if (
        difference.returncode != 1
        or _git(
            [
                "commit",
                "-m",
                "Update sent-job history [skip ci]",
                "--only",
                "--",
                *paths,
            ]
        ).returncode
    ):
        raise RuntimeError("Could not commit delivery history")
    for attempt in range(len(delays) + 1):
        result = _git(["push", "origin", f"HEAD:refs/heads/{branch}"])
        if result.returncode == 0:
            logging.info(
                "event=delivery_history state=local->published attempt=%d", attempt + 1
            )
            return
        logging.warning(
            "event=delivery_history state=push_failed attempt=%d", attempt + 1
        )
        if attempt == len(delays):
            break
        time.sleep(delays[attempt])
        if _git(["fetch", "origin", branch]).returncode:
            continue
        incoming = _git(["diff", "--name-only", "-z", "HEAD", "FETCH_HEAD", "--"])
        if incoming.returncode or any(
            not non_code_path(path) for path in incoming.stdout.split("\0") if path
        ):
            raise RuntimeError(
                "Application code changed during history publication. "
                "Receipt preserved; "
                "start a fresh verified run rather than execute rebased untested code."
            )
        if _git(["rebase", "FETCH_HEAD"]).returncode:
            _git(["rebase", "--abort"])
            raise RuntimeError(
                "Delivery-history rebase conflicted; receipt recovery is required"
            )
    raise RuntimeError(
        "Delivery history not published after retries; "
        "accepted receipt must be recovered"
    )


def main():
    """Recover before sending or publish afterwards using Actions credentials."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--recover", action="store_true")
    group.add_argument("--persist", action="store_true")
    parser.add_argument("--allow-unknown", action="store_true")
    parser.add_argument("--config", default="config.toml")
    args = parser.parse_args()
    with Path(args.config).open("rb") as stream:
        config = tomllib.load(stream)
    branch = os.environ["DEFAULT_BRANCH"]
    try:
        if args.recover and os.environ.get("GITHUB_RUN_ATTEMPT", "1") != "1":
            raise RuntimeError(
                "Daily send retries must use a fresh Run workflow dispatch, not "
                "Re-run failed jobs. The earlier attempt may already have sent mail; "
                "a fresh run can recover its accepted receipt safely."
            )
        if args.persist:
            persist(config, branch)
        else:
            today = (
                datetime.now(ZoneInfo(config["email"]["timezone"])).date().isoformat()
            )
            recover(
                config,
                today,
                os.environ["GITHUB_REPOSITORY"],
                branch,
                os.environ["GITHUB_RUN_ID"],
                os.environ["GITHUB_TOKEN"],
                allow_unknown=args.allow_unknown,
            )
    except Exception as error:
        logging.error(
            "event=delivery_history state=failed type=%s", type(error).__name__
        )
        reason = (
            str(error)
            if type(error) in (RuntimeError, ValueError)
            else type(error).__name__
        )
        print(
            f"::error::Delivery history failed: {reason}. "
            "Inspect delivery receipts before retrying email."
        )
        return 1
    return 0


if __name__ == "__main__":
    from jobs_bot.operational_logs import install

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    install()
    raise SystemExit(main())
