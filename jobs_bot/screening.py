"""Apply exact occupation-title and salary limits before choosing a ranker.

The coordinator passes fetched records and search settings to ``screen_jobs``.
It returns the retained original records, so rules, Jev and Qwen share the same
occupation exclusions and salary cap. Raw snapshots are saved before this step.
Unknown pay information
remains eligible; model suitability must not depend on invented annual salaries.
When the caller supplies an ``exclusions`` list, each removed vacancy is also
recorded there, so the archived run report can explain why it never reached Jev.
"""

import logging
import math
import re

from jobs_bot.shortlist import _matching_terms


def screen_jobs(jobs, settings, provider, exclusions=None):
    """Exclude unwanted occupations and annual GBP lower bounds above the cap.

    The occupation list is separate from rules-only seniority heuristics, so
    Jev receives the agreed exclusions without losing junior credit collection.
    Employer names and description keywords never trigger this exact title gate.
    ``exclusions``, when given, receives one record per removed vacancy.
    """
    exclusions = [] if exclusions is None else exclusions
    terms = settings.get("exclude_role_title_keywords", [])
    if terms:
        retained = []
        for job in jobs:
            # Sales Ledger is accounts work. Remove only this phrase from the
            # temporary matching text, while retaining other sales exclusions.
            title = re.sub(
                r"\bsales[\s-]+ledger\b", " ", job.get("title", ""), flags=re.I
            )
            matches = _matching_terms(title, terms)
            if matches:
                logging.info(
                    "event=role_screen state=fetched->excluded reason=role_title "
                    "job_id=%s term=%r",
                    job.get("id", "unknown"),
                    matches[0],
                )
                exclusions.append(
                    excluded_record(job, "screen", "role_title", term=matches[0])
                )
            else:
                retained.append(job)
        jobs = retained
    limit = settings.get("max_salary_gbp")
    if limit is None:
        return jobs
    if type(limit) not in (int, float) or not math.isfinite(limit) or limit <= 0:
        raise ValueError("max_salary_gbp must be a positive finite number")
    retained = []
    for job in jobs:
        # Adzuna's GBP search salaries are annual even without explicit units.
        adzuna = job.get("source", provider).lower() == "adzuna"
        currency = job.get("salary_currency") or ("GBP" if adzuna else "")
        period = job.get("salary_period") or ("YEAR" if adzuna else "")
        values = [
            value
            for name in ("salary_min", "salary_max")
            if type(value := job.get(name)) in (int, float)
            and math.isfinite(value)
            and value > 0
        ]
        comparable = currency.upper() == "GBP" and period.upper() in {
            "YEAR",
            "ANNUAL",
            "YEARLY",
            "ANNUALLY",
        }
        lower = job.get("salary_min")
        lower_known = type(lower) in (int, float) and math.isfinite(lower) and lower > 0
        # A wide band is eligible if its lower end fits. An upper bound alone
        # cannot establish that every available salary exceeds the cap.
        excluded = comparable and lower_known and lower > limit
        logging.info(
            "event=salary_screen state=fetched->%s job_id=%s limit_gbp=%s "
            "currency=%s period=%s reason=%s",
            "excluded" if excluded else "retained",
            job.get("id", "unknown"),
            limit,
            currency,
            period,
            "above_cap"
            if excluded
            else "within_cap"
            if comparable and values and min(values) <= limit
            else "lower_salary_bound_unknown"
            if comparable and values
            else "pay_not_comparable",
        )
        if excluded:
            exclusions.append(
                excluded_record(job, "screen", "above_salary_cap", limit_gbp=limit)
            )
        else:
            retained.append(job)
    return retained


def excluded_record(job, stage, reason, **detail):
    """Describe one vacancy removed before assessment, for the run report."""
    return {
        "id": str(job.get("id", "unknown")),
        "stage": stage,
        "reason": reason,
        **detail,
    }


def salary_details(job, assessment):
    """Attach copied advert pay and Jev's category without estimating a salary.

    Copy explicit employer pay or a supplied estimate when Jev found usable pay.
    Unknown or commission-only pay stays null. Numeric provider fields remain
    untouched; these separate fields show exactly what the extra check added.
    """
    category = assessment["salary_category"]
    result = {
        "category": category,
        "probabilities": assessment["salary_probabilities"],
        "min": None,
        "max": None,
        "currency": None,
        "period": None,
        "source": "not_established",
        "evidence": None,
    }
    if category == "unknown":
        return result
    number = r"\d[\d,]*(?:\.\d+)?[kK]?"
    prefix = (
        r"(?P<predicted>predicted\s+|estimated\s+)?salary"
        r"(?:\s+(?:ranging from|of|is))?\s*:?\s*(?:between\s+)?"
        r"(?P<upper>up to\s+)?"
    )
    patterns = (
        prefix + rf"(?:£|GBP\s*)\s*(?P<first>{number})"
        rf"(?:\s*(?:to|[-–—])\s*(?:£|GBP\s*)?\s*(?P<last>{number}))?",
        prefix + rf"(?P<first>{number})"
        rf"(?:\s*(?:to|[-–—])\s*(?P<last>{number}))?\s*(?:£|GBP\b)",
    )
    text = job.get("description", "")
    matches = []
    for pattern in patterns:
        for candidate in re.finditer(pattern, text, re.I):
            suffix = text[candidate.end() : candidate.end() + 35].split("\n")[0]
            predicted = bool(candidate["predicted"]) or bool(
                re.search(r"\best\.|\bestimated\b|\bpredicted\b", suffix, re.I)
            )
            matches.append((predicted, candidate))
    if not matches:
        return result
    # Employer-stated pay takes precedence even if an estimate appears first.
    predicted, match = min(matches, key=lambda pair: (pair[0], pair[1].start()))

    def amount(value):
        multiplier = 1000 if value.lower().endswith("k") else 1
        return float(value.lower().removesuffix("k").replace(",", "")) * multiplier

    first = amount(match["first"])
    last = amount(match["last"]) if match["last"] else first
    context = job["description"][max(0, match.start() - 30) : match.end() + 30]
    result.update(
        min=None if match["upper"] else first,
        max=last,
        currency="GBP",
        period="YEAR"
        if re.search(r"annual|per annum|per year|p\.a\.", context, re.I)
        else None,
        source="third_party_estimate" if predicted else "advert_description",
        evidence=match.group(0),
    )
    return result
