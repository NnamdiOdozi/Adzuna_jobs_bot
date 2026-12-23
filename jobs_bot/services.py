"""Provide the Adzuna request, shared email layout and Gmail submission boundary.

The daily coordinator calls ``fetch_jobs`` for the primary search, then passes
its ranked original records to ``build_message``. That builder is shared by all
daily ranking methods, so switching between rules, Jev and Qwen does not give
the model control over salary text, vacancy links or email layout.

``send_message`` submits the prepared email to Gmail. The coordinator owns the
subsequent history update; Gmail acceptance is not proof of inbox delivery.
JSearch fetching and field normalization live separately in ``jobs_bot.jsearch``.
"""

import json
import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


def fetch_jobs(config, app_id, app_key):
    """Fetch one combined finance search, reducing a rejected page size once.

    Parameters
    ----------
    config : dict
        Search endpoint, query terms and request limits.
    app_id, app_key : str
        Adzuna credentials, used only for the Adzuna request.

    Returns
    -------
    list of dict
        First-page results; duplicates are retained for later filtering.
    """
    endpoint = urlsplit(config["base_url"])
    if endpoint.scheme != "https" or endpoint.hostname != "api.adzuna.com":
        raise ValueError("Search endpoint must be the HTTPS Adzuna API")
    requested = config["results_per_page"]
    fallback = config["fallback_results_per_page"]
    if fallback > requested:
        raise ValueError("Fallback page size must not exceed the requested size")
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what_or": " ".join(config["query_terms"]),
        "where": config["location"],
        "category": config["category"],
        "distance": config["distance_miles"],
        "max_days_old": config["days_old"],
        "sort_by": "date",
    }
    for attempt, limit in enumerate(dict.fromkeys((requested, fallback)), 1):
        params["results_per_page"] = limit
        request = Request(
            f"{config['base_url']}/1?{urlencode(params)}",
            headers={"Accept": "application/json"},
        )
        logging.info(
            "event=adzuna_request state=ready->requested attempt=%d "
            "results_requested=%d",
            attempt,
            limit,
        )
        try:
            # Never log URLs or response bodies: they may contain credentials.
            with urlopen(request, timeout=config["timeout_seconds"]) as response:
                rows = json.load(response)["results"]
        except HTTPError as error:
            retry = error.code == 400 and limit > fallback
            logging.warning(
                "event=adzuna_request state=requested->%s attempt=%d "
                "http_status=%d results_requested=%d",
                "fallback" if retry else "failed",
                attempt,
                error.code,
                limit,
            )
            if not retry:
                raise
            error.close()
            continue
        break
    if not isinstance(rows, list):
        raise ValueError("Adzuna results must be a list")
    for job in rows:
        for field in ("id", "title", "created", "company", "location", "redirect_url"):
            if field not in job:
                raise ValueError("Adzuna returned an incomplete vacancy")
        link = urlsplit(job["redirect_url"])
        if link.scheme not in {"http", "https"} or not link.hostname:
            raise ValueError("Adzuna returned an invalid vacancy link")
    logging.info(
        "event=adzuna_request state=requested->received attempt=%d "
        "results_requested=%d results_returned=%d",
        attempt,
        limit,
        len(rows),
    )
    return rows


def _salary_line(job):
    """Prefer supplied salary fields, then clearly labelled advert extraction."""
    known = any(
        type(job.get(key)) in (int, float) for key in ("salary_min", "salary_max")
    )
    detail = job.get("salary_assessment", {})
    if not known:
        high, low = detail.get("max"), detail.get("min")
        if high is None:
            return "Salary: not established from supplied data"
        amount = f"{low:,g} to {high:,g}" if low is not None else f"up to {high:,g}"
        period = (
            "per year" if detail.get("period") == "YEAR" else "pay period not stated"
        )
        source = (
            "third-party estimate"
            if detail.get("source") == "third_party_estimate"
            else "extracted from advert"
        )
        return f"Salary: {amount} {detail['currency']} ({period}; {source})"
    return (
        f"Salary: {job.get('salary_min', 'not supplied')} to "
        f"{job.get('salary_max', 'not supplied')} {job.get('salary_currency', 'GBP')}"
        + (f" ({job['salary_period']})" if job.get("salary_period") else "")
        + (" (Adzuna estimate)" if str(job.get("salary_is_predicted")) == "1" else "")
    )


def build_message(jobs, config, recipients, date):
    """Build a readable shortlist with both recipients visible.

    Parameters
    ----------
    jobs : list of dict
        Previously unseen, ranked vacancies.
    config : dict
        Sender and subject settings.
    recipients : list of str
        Email addresses included in the To field.
    date : str
        London calendar date shown in the subject.

    Returns
    -------
    email.message.EmailMessage
        Plain-text message, without remote images or HTML.
    """
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = ", ".join(recipients)
    source = config.get("source", "Adzuna")
    subject = config["subject"].replace("{source}", source)
    if config.get("search_failed"):
        message["Subject"] = f"{subject} — {date} (JSearch API failed)"
        message.set_content(
            "Today's job shortlist could not be prepared because the JSearch API "
            "failed. This is a search failure, not a confirmation that no matching "
            "jobs are available. We will try again at the next regular morning run."
        )
        return message
    message["Subject"] = f"{subject} — {date} ({len(jobs)} new)"
    lines = [f"Previously unseen London-area finance jobs, sourced from {source}.", ""]
    if not jobs:
        detail = (
            f"{source} returned zero vacancies, so none were available to assess."
            if config.get("fetched_count") == 0
            else "No new vacancies passed the filters."
        )
        lines.append(f"No matching jobs found today. {detail}")
    for index, job in enumerate(jobs, 1):
        lines.extend(
            [
                f"{index}. {job['title']}",
                f"{job['company'].get('display_name', 'Employer unspecified')} | "
                f"{job['location'].get('display_name', 'Location unspecified')}",
                f"Listed: {job['created'] or 'not supplied'}",
                _salary_line(job),
                job["redirect_url"],
                "",
            ]
        )
    lines.append(
        "Selected for graduate/junior finance and accounting suitability. "
        "Check experience, location and eligibility "
        "in each full advert."
    )
    message.set_content("\n".join(lines))
    return message


def send_message(message, config, password):
    """Submit the email using Gmail's encrypted SMTP connection.

    Parameters
    ----------
    message : email.message.EmailMessage
        Prepared shortlist.
    config : dict
        Gmail sender, host, port and timeout.
    password : str
        Gmail app password, never written to logs.

    Raises
    ------
    RuntimeError
        Gmail refuses any recipient; history must remain unchanged.
    """
    with smtplib.SMTP_SSL(
        config["smtp_host"],
        config["smtp_port"],
        timeout=config["timeout_seconds"],
        context=ssl.create_default_context(),
    ) as server:
        server.login(config["sender"], password)
        if server.send_message(message):
            raise RuntimeError("Gmail refused at least one recipient")
