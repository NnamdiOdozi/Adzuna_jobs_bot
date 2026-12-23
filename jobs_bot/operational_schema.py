"""Define the public operational-evidence schema shared by capture and archiving.

The collector and archive writer use these allowlists to exclude free text,
credentials and raw responses. The weekly reader validates the same schema.
This module performs no I/O, starts no commands and never reads credentials.
"""

import re
from datetime import datetime

PHASES = {"code_gate", "recovery", "recovery_persist", "search", "history_persist"}
_EVENTS = {
    "search",
    "gmail",
    "ranking",
    "ranking_receipt",
    "delivery_receipt",
    "jsearch_salary",
    "qwen_request",
    "jsearch_request",
    "jsearch_vacancy",
    "adzuna_request",
    "jev_request",
    "exa",
    "email",
    "delivery",
    "history",
    "delivery_history",
    "delivery_recovery",
    "failed",
    "provider",
    "shortlist",
    "run_report",
    "code_check",
    "snapshot",
    "title_filter",
    "relevance_filter",
}
_STATES = {
    "local",
    "published",
    "push_failed",
    "completed",
    "assessed",
    "candidates",
    "written",
    "not_submitted",
    "archive_failed",
    "fetched",
    "ready",
    "requested",
    "received",
    "failed",
    "waiting",
    "empty",
    "exhausted",
    "rejected",
    "split",
    "pending",
    "accepted",
    "unsent",
    "saved",
    "loaded",
    "unchanged",
    "skipped",
    "authenticating",
    "unverified",
    "blocked",
    "verified",
    "missing",
    "restored",
    "updated",
    "fallback",
    "target",
    "enriched",
    "excluded",
    "adzuna",
    "jsearch",
    "top_up",
    "limited",
    "override",
    "unknown",
    "checked",
}
_REASONS = {
    "empty_response",
    "no_unseen_matches",
    "search_failure_notice",
    "test_send",
    "already_sent",
    "non_send_day",
    "service_or_configuration",
    "title_term",
    "no_finance_title_match",
    "max_tokens_exceeded",
    "invalid_request",
    "authentication_failed",
    "request_body_too_large",
    "request_validation_failed",
    "rate_limited",
    "provider_overloaded",
    "provider_http_error",
    "provider_http_error_details_unavailable",
    "request_or_response_failed",
    "app_password_or_account",
    "invalid_url",
    "incomplete_vacancy",
    "invalid_vacancy_link",
    "invalid_vacancy_text",
    "configuration_or_service",
    "timeout",
    "request_budget_exceeded",
    "checks_failed",
    "checks_pending_timeout",
    "checks_missing",
}
_NUMBERS = {
    "attempt",
    "attempts",
    "pages",
    "delay_seconds",
    "http_status",
    "retry",
    "batch",
    "questions",
    "request_bytes",
    "description_characters",
    "fetched",
    "selected",
    "history_keys",
    "keys",
    "recipients",
    "returned",
    "rejected",
    "jobs",
    "results_requested",
    "results_returned",
    "count",
    "left",
    "right",
    "retry_in_seconds",
}
_TYPES = {
    "HTTPError",
    "URLError",
    "TimeoutError",
    "ConnectionResetError",
    "IncompleteRead",
    "JSONDecodeError",
    "ValueError",
    "RuntimeError",
    "OSError",
    "KeyError",
    "RankingFailure",
    "SMTPAuthenticationError",
    "FileNotFoundError",
}


def safe_fields(text):
    """Keep only finite schema values, never free text, URLs or exception bodies."""
    if not text.startswith("event="):
        return {}
    fields = {}
    for key, value in re.findall(r"(?:^|\s)([a-z_]+)=([^\s]+)", text):
        fields.setdefault(key, value)
    event = fields.get("event")
    if event not in _EVENTS:
        return {}
    result = {"event": event}
    for key, value in fields.items():
        if key in _NUMBERS:
            try:
                number = int(value)
            except ValueError:
                continue
            if 0 <= number <= 1_000_000_000 and (
                key != "http_status" or 100 <= number <= 599
            ):
                result[key] = number
        elif (
            key == "state"
            and 1 <= len(value.split("->")) <= 2
            and all(part in _STATES for part in value.split("->"))
        ):
            result[key] = value
        elif key == "reason":
            result[key] = value if value in _REASONS else "unrecognized_redacted"
        elif key in {"type", "error_type"}:
            result[key] = value if value in _TYPES else "unrecognized_redacted"
    return result


def validate(data):
    """Reject malformed archived evidence rather than treating it as a clean run."""
    if (
        not isinstance(data, dict)
        or data.get("schema_version") != 1
        or set(data) != {"schema_version", "events", "steps", "discarded_events"}
        or not isinstance(data.get("events"), list)
        or not isinstance(data.get("steps"), list)
        or type(data.get("discarded_events")) is not int
        or data["discarded_events"] < 0
    ):
        raise ValueError("Invalid operational evidence")
    for row in data["events"]:
        if (
            not isinstance(row, dict)
            or row.get("phase") not in PHASES
            or row.get("level") not in {"INFO", "WARNING", "ERROR", "CRITICAL"}
            or not isinstance(row.get("at"), str)
        ):
            raise ValueError("Invalid operational event")
        if datetime.fromisoformat(row["at"]).tzinfo is None:
            raise ValueError("Operational timestamp needs a timezone")
        fields = {
            key: value
            for key, value in row.items()
            if key not in {"at", "level", "phase"}
        }
        # Reconstruct with event first; downloaded dictionary order is not authority.
        text = (
            "event="
            + str(fields.get("event"))
            + " "
            + " ".join(
                f"{key}={value}" for key, value in fields.items() if key != "event"
            )
        )
        if safe_fields(text) != fields:
            raise ValueError("Unsafe operational fields")
    for step in data["steps"]:
        if (
            not isinstance(step, dict)
            or step.get("phase") not in PHASES
            or not set(step)
            <= {"phase", "status", "started_at", "finished_at", "returncode"}
            or step.get("status") not in {"running", "completed", "start_failed"}
            or (
                "returncode" in step
                and (
                    type(step["returncode"]) is not int
                    or not -128 <= step["returncode"] <= 255
                )
            )
        ):
            raise ValueError("Invalid operational step")
        if datetime.fromisoformat(step["started_at"]).tzinfo is None:
            raise ValueError("Step timestamp needs a timezone")
        if step["status"] == "running":
            if "finished_at" in step or "returncode" in step:
                raise ValueError("Unfinished step has a completion result")
        else:
            if (
                "returncode" not in step
                or not isinstance(step.get("finished_at"), str)
                or datetime.fromisoformat(step["finished_at"]).tzinfo is None
            ):
                raise ValueError("Finished step needs a result and timestamp")
    return data
