"""Coordinate the daily job search, ranking, email and delivery history.

Both local ``python -m jobs_bot`` commands and the Daily London job shortlist
GitHub workflow enter here. Cloudflare triggers that workflow; it does not
fetch or rank vacancies itself.

The run checks delivery dates, loads sent-job keys, fetches Adzuna/JSearch jobs
and records candidate snapshots before choosing the configured ranking method.
Rules, Jev and direct Qwen all return original job records to the same email
builder, preserving their provider links and salary information.

Normal sends update delivery dates and sent-job keys only after Gmail accepts
the message. Preview and sender-only test modes preserve that history. Candidate
snapshots and model assessment records are separate evidence files; Actions
uploads them as artifacts. The independent agentic comparison enters through
``jobs_bot.experiments`` instead and does not perform normal daily delivery.
"""

import argparse
import json
import logging
import os
import sys
import tomllib
from datetime import date, datetime
from pathlib import Path
from smtplib import SMTPAuthenticationError
from urllib.error import HTTPError
from uuid import uuid4
from zoneinfo import ZoneInfo

from jobs_bot.delivery_history import save_accepted_history, write_receipt
from jobs_bot.exa_contents import enrich_jobs
from jobs_bot.jev_ranking import rank_jobs as rank_jev
from jobs_bot.jsearch import fetch_jsearch
from jobs_bot.model_ranking import RankingFailure, rank_jobs
from jobs_bot.operational_logs import install as install_operational_log
from jobs_bot.qwen_ranking import rank_jobs as rank_qwen
from jobs_bot.run_reports import record_run, save_skipped
from jobs_bot.screening import screen_jobs
from jobs_bot.services import build_message, fetch_jobs, send_message
from jobs_bot.shortlist import job_keys, select_jobs
from jobs_bot.snapshots import record_snapshot


def _select(jobs, seen, config, provider, records=None):
    """Select original vacancies through rules or the configured model adapter.

    Model adapters return both a shortlist and an assessment record, which this
    function saves for later inspection. Email formatting and sent-job history
    remain the caller's responsibility, whichever ranking method is selected.
    """
    # One list per attempt collects every vacancy removed before assessment;
    # it travels inside the receipt so run_reports can archive the reasons.
    exclusions = []
    jobs = screen_jobs(jobs, config.get("search", {}), provider, exclusions)
    method = config.get("ranking", {}).get("method", "rules")
    if method == "rules":
        return select_jobs(jobs, seen, {**config["search"], "provider": provider})
    rankers = {"nebius_llm": rank_jobs, "jev": rank_jev, "qwen": rank_qwen}
    if method not in rankers:
        raise ValueError(
            "Ranking method must be rules, jev or qwen (legacy: nebius_llm)"
        )
    ranker = rankers[method]
    try:
        selected, receipt = ranker(jobs, seen, config, exclusions=exclusions)
    except RankingFailure as error:
        partial = {**_with_vacancies(error.receipt, jobs), "exclusions": exclusions}
        if records is not None:
            records.append({"method": method, "receipt": partial})
        _record_ranking(
            {
                "status": "failed",
                "diagnostics": error.diagnostics,
                "partial_receipt": partial,
            },
            config,
        )
        raise
    receipt = {**_with_vacancies(receipt, jobs), "exclusions": exclusions}
    if records is not None:
        records.append({"method": method, "receipt": receipt})
    _record_ranking({"status": "success", "method": method, "receipt": receipt}, config)
    logging.info(
        "event=ranking state=candidates->assessed method=%s model=%s calls=%d",
        method,
        receipt.get("model", config["ranking"]["model"]),
        receipt["calls"],
    )
    return selected


def _with_vacancies(receipt, jobs):
    """Attach provider titles and descriptions using the assessment's job ID.

    Copy rows after model validation: this is report context, not extra model
    output, and must not change the response object or its input fingerprints.
    """
    if receipt is None:
        return None
    vacancies = {}
    for job in jobs:
        vacancies.setdefault(
            str(job["id"]),
            {
                "title": job.get("title", ""),
                "vacancy": job.get("description", ""),
            },
        )
    return {
        **receipt,
        "assessments": [
            {**row, **vacancies.get(str(row["id"]), {"title": "", "vacancy": ""})}
            for row in receipt.get("assessments", [])
        ],
    }


def _record_ranking(record, config):
    """Save assessment evidence for artifact upload without marking jobs sent."""
    directory = config["ranking"].get("receipt_directory")
    if directory:
        path = Path(directory) / f"ranking-{uuid4().hex}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2) + "\n")
        logging.info("event=ranking_receipt state=assessed->saved path=%s", path)


def _jsearch_result(config):
    """Return backup vacancies or a failure for the explicit notice-email path."""
    try:
        return fetch_jsearch(config["jsearch"], os.environ["JSEARCH_API_KEY"]), None
    except Exception as error:
        # Only our fixed validation messages are safe to retain; provider bodies
        # and arbitrary exception text must never reach public workflow logs.
        reasons = {
            "JSearch returned an invalid response": "invalid_response_shape",
            "JSearch jobs must be a list": "invalid_jobs_list",
            "JSearch returned an incomplete vacancy": "incomplete_vacancy",
            "JSearch returned no usable vacancies": "no_usable_vacancies",
            "JSearch returned an invalid vacancy link": "invalid_vacancy_link",
            "JSearch returned invalid vacancy text": "invalid_vacancy_text",
        }
        logging.error(
            "event=search state=jsearch->failed type=%s reason=%s details=redacted",
            type(error).__name__,
            reasons.get(str(error), "service_or_configuration"),
        )
        return [], error


def _run():
    """Execute one configured preview, sender-only test or normal delivery.

    The order matters: enforce the send-day limit before spending API credits,
    archive fetched candidates before ranking, and persist delivery state only
    after email submission. Model selection cannot bypass those controls.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    delivery = parser.add_mutually_exclusive_group()
    delivery.add_argument(
        "--send", action="store_true", help="Send email and update history"
    )
    delivery.add_argument(
        "--test-send",
        action="store_true",
        help="Email only the sender; preserve history",
    )
    parser.add_argument(
        "--force-send",
        action="store_true",
        help="Bypass today’s delivery limit; still exclude sent jobs",
    )
    parser.add_argument("--config", default="config.toml")
    args = parser.parse_args()
    with Path(args.config).open("rb") as stream:
        config = tomllib.load(stream)
    local_date = datetime.now(ZoneInfo(config["email"]["timezone"])).date()
    today = local_date.isoformat()
    # Even preview/test attempts leave explicit evidence that no normal bulletin
    # was submitted, so they cannot block a later legitimate daily send.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        write_receipt(config, today, (), status="not_submitted")
    weekdays = config["email"]["send_weekdays"]
    if not isinstance(weekdays, list) or any(
        type(day) is not int or day not in range(7) for day in weekdays
    ):
        raise ValueError("send_weekdays must be a list of integers from 0 to 6")
    # Apply the London delivery days even when Cloudflare still triggers Saturdays.
    if args.send and local_date.weekday() not in weekdays:
        logging.info(
            "event=email state=requested->skipped reason=non_send_day "
            "date=%s weekday=%d timezone=%s",
            today,
            local_date.weekday(),
            config["email"]["timezone"],
        )
        save_skipped(config, "non_send_day", today)
        return
    force_send = config["email"]["force_send"]
    if not isinstance(force_send, bool):
        raise ValueError("force_send must be a TOML boolean")
    delivery_path = Path(config["history"]["delivery_path"])
    sent_dates = json.loads(delivery_path.read_text()) if delivery_path.exists() else []
    if not isinstance(sent_dates, list) or not all(
        isinstance(day, str) and date.fromisoformat(day).isoformat() == day
        for day in sent_dates
    ):
        raise ValueError("Delivery history must contain ISO calendar dates")
    # Check before credentials or API calls; previews never consume a send date.
    force_send = force_send or args.force_send
    if args.send and today in sent_dates and not force_send:
        logging.info(
            "event=email state=requested->skipped reason=already_sent "
            "date=%s timezone=%s",
            today,
            config["email"]["timezone"],
        )
        save_skipped(config, "already_sent", today)
        return

    def receipt(status, selected=()):
        # Actions uploads this independent record even when history publication fails.
        # Local runs and sender-only tests do not participate in remote recovery.
        if args.send and os.environ.get("GITHUB_ACTIONS") == "true":
            write_receipt(config, today, selected, status=status)

    if args.send and force_send:
        logging.warning("event=email state=limited->override date=%s", today)
    search = config["search"]
    provider = search.get("provider", "adzuna")
    if provider not in {"adzuna", "jsearch"}:
        raise ValueError("Search provider must be adzuna or jsearch")
    fallback = search.get("fallback_provider", "")
    if fallback not in {"", "jsearch"}:
        raise ValueError("Fallback provider must be empty or jsearch")
    top_up_threshold = search.get("jsearch_top_up_threshold", 0)
    if type(top_up_threshold) is not int or top_up_threshold < 0:
        raise ValueError("JSearch top-up threshold must be a nonnegative integer")
    for name in (
        "results_per_page",
        "fallback_results_per_page",
        "shortlist_size",
        "days_old",
    ):
        if not isinstance(search[name], int) or search[name] <= 0:
            raise ValueError("Search limits must be positive integers")
    history_path = Path(config["history"]["path"])
    history = json.loads(history_path.read_text()) if history_path.exists() else []
    if not isinstance(history, list) or not all(
        isinstance(key, str) for key in history
    ):
        raise ValueError("Sent-job history must be a list of keys")
    seen = set(history)
    password = os.environ["gmail_app_password"] if args.send or args.test_send else None
    # Addresses come from runtime settings, never the public configuration file.
    config["email"]["sender"] = os.environ["GMAIL_SENDER"].strip()
    if args.test_send:
        # Test delivery must never use the normal recipients, even via an alias.
        addresses = (config["email"]["sender"],)
    else:
        if not os.environ["email_user"].strip():
            raise ValueError("The main recipient address is required")
        addresses = (os.environ["email_user"], os.environ.get("email_friend", ""))
    recipients = list(
        dict.fromkeys(address.strip() for address in addresses if address.strip())
    )
    if not recipients or any(
        "@" not in address or "\n" in address or "\r" in address or "," in address
        for address in [config["email"]["sender"], *recipients]
    ):
        raise ValueError("Each recipient setting must contain one email address")
    # Provider fallback belongs here so every successful batch can be archived
    # before ranking, including both sources when JSearch tops up Adzuna.
    jobs = []
    records = []
    search_error = None
    jsearch_attempted = False
    if provider == "adzuna":
        try:
            jobs = fetch_jobs(
                search, os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_API_KEY"]
            )
            record_snapshot(jobs, provider, config, seen)
        except HTTPError as error:
            if fallback != "jsearch":
                raise
            error.close()
            logging.warning(
                "event=provider state=adzuna->jsearch http_status=%d", error.code
            )
            provider = "jsearch"
        if provider == "adzuna" and not jobs and fallback == "jsearch":
            logging.warning(
                "event=provider state=adzuna->jsearch reason=empty_response"
            )
            provider = "jsearch"
    if provider == "jsearch":
        jsearch_attempted = True
        jobs, search_error = _jsearch_result(config)
        if search_error is None:
            record_snapshot(jobs, provider, config, seen)
    if (
        provider == "adzuna"
        and fallback == "jsearch"
        and top_up_threshold
        and 0 < len(jobs) <= top_up_threshold
    ):
        jsearch_attempted = True
        logging.info(
            "event=provider state=adzuna->top_up fetched=%d threshold=%d",
            len(jobs),
            top_up_threshold,
        )
        extra, search_error = _jsearch_result(config)
        if search_error is None:
            record_snapshot(extra, "jsearch", config, seen)
            if extra:
                jobs = [*jobs, *extra]
                provider = "combined"
                record_snapshot(jobs, provider, config, seen)
    if search_error is None:
        jobs = enrich_jobs(jobs, seen, config)
    # Rank the merged pool once, retaining each provider's evidence rules.
    selected = (
        []
        if search_error is not None
        else _select(jobs, seen, config, provider, records)
    )
    if (
        not selected
        and provider == "adzuna"
        and fallback == "jsearch"
        and not jsearch_attempted
    ):
        logging.warning("event=provider state=adzuna->jsearch reason=no_unseen_matches")
        provider = "jsearch"
        jobs, search_error = _jsearch_result(config)
        if search_error is None:
            record_snapshot(jobs, provider, config, seen)
        jobs = enrich_jobs(jobs, seen, config)
        selected = _select(jobs, seen, config, provider, records)
    config["email"]["source"] = {
        "adzuna": "Adzuna",
        "jsearch": "JSearch",
        "combined": "Adzuna + JSearch",
    }[provider]
    config["email"]["search_failed"] = search_error is not None
    config["email"]["fetched_count"] = len(jobs)
    if search_error is not None:
        # Search retries have finished. Technical notices go only to the owner;
        # no delivery date is consumed, so a later recovery remains possible.
        recipients = [config["email"]["sender"]]
    logging.info(
        "event=shortlist fetched=%d selected=%d history_keys=%d mode=%s",
        len(jobs),
        len(selected),
        len(seen),
        "test" if args.test_send else "send" if args.send else "preview",
    )
    # Rankers choose records; this shared builder owns the visible email format.
    message = build_message(selected, config["email"], recipients, today)
    if args.test_send:
        message.replace_header("Subject", f"[TEST] {message['Subject']}")

    def report(state):
        # Only the public body and vacancy data are recorded, never recipients
        # or credentials. A reporting error must not trigger another email.
        record_run(
            jobs,
            selected,
            config,
            records,
            date=today,
            mode="test" if args.test_send else "send" if args.send else "preview",
            state=state,
            message=message,
        )

    report("prepared" if args.send or args.test_send else "preview")
    if not args.send and not args.test_send:
        # Preview only the body so recipient addresses stay out of Actions logs.
        print(message.get_content())
        if search_error is not None:
            raise RuntimeError("JSearch API failed; preview only") from None
        return
    receipt("submission_unknown")
    try:
        send_message(message, config["email"], password)
    except SMTPAuthenticationError:
        # Authentication rejection happens before submission; retrying after
        # replacing a revoked app password cannot duplicate an accepted message.
        receipt("not_submitted")
        report("authentication_rejected")
        logging.error(
            "event=gmail state=authenticating->rejected reason=app_password_or_account"
        )
        print(
            "::error::Gmail rejected authentication. Check the GMAIL_SENDER account "
            "and replace its revoked/invalid GMAIL_APP_PASSWORD repository secret. "
            "Changing the Google Account password revokes app passwords. "
            "No email was submitted."
        )
        raise
    except Exception:
        report("submission_failed_or_unknown")
        raise
    logging.info("event=email state=pending->accepted recipients=%d", len(recipients))
    report("accepted")
    if args.test_send:
        logging.info("event=history state=unchanged reason=test_send")
        if search_error is not None:
            raise RuntimeError("JSearch API failed; test notice accepted") from None
        return
    if search_error is not None:
        receipt("failure_notice_accepted")
        # A failure notice is not a successful bulletin and must allow recovery.
        logging.warning("event=delivery state=unchanged reason=search_failure_notice")
        raise RuntimeError("JSearch API failed; failure notice accepted") from None
    receipt("accepted", selected)
    save_accepted_history(config, today, selected)
    logging.info("event=delivery state=unsent->saved date=%s", today)
    logging.info(
        "event=history state=loaded->saved keys=%d",
        len(seen | {key for job in selected for key in job_keys(job)}),
    )
    report("accepted_history_saved")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format=f"%(asctime)s run={uuid4().hex} %(message)s"
    )
    install_operational_log()
    try:
        _run()
    except Exception as error:
        # HTTP and SMTP exceptions can embed credentials, URLs or recipient addresses.
        logging.error(
            "event=failed type=%s details=redacted check=configuration_or_service",
            type(error).__name__,
        )
        sys.exit(1)
