"""Assemble the published weekly report from Python facts and Copilot's review.

The publish job in ``.github/workflows/weekly-review.yml`` runs
``python -m jobs_bot.weekly_report --monday YYYY-MM-DD`` after verification.
Inputs are the downloaded files in ``artifacts/weekly``: the inventory and
context manifest (written by ``weekly_review`` and ``weekly_context``), and
Copilot's ``review.md``, ``verdicts.json`` and usage records. Outputs are
``reports/weekly/<monday>.md`` and its ``.context.json`` companion.

Facts in the header (counts, coverage, the reading guide) are written here,
not by Copilot, so they are exact and every report explains its own terms.
Run the same command locally to preview a report from a downloaded artifact.
"""

import argparse
import json
import re
import tomllib
from pathlib import Path

from jobs_bot.weekly_context_check import check_verdicts

_MAX_REVIEW_BYTES = 100_000


def _load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# Plain words for codes that appear in the saved facts.
_TEXT_SOURCE = {
    "enriched": "fuller web page (fetched by Exa)",
    "none": "search listing only (no fetch tried)",
    "original_longer": "search listing (longer than the web page)",
    "unavailable": "search listing only (web page unavailable)",
}
_UNASSESSED = {
    "already_emailed": "already emailed earlier",
    "duplicate_in_run": "repeat listing on the same day",
    "role_title": "excluded word in the title",
    "above_salary_cap": "pay above the cap",
}


def _words(mapping, names):
    """Render code counts as plain phrases, keeping any unknown code visible."""
    return ", ".join(
        f"{names.get(name, name)} {count}" for name, count in mapping.items()
    ) or "none"


def _audited_verdicts(directory):
    """Join Copilot's judgement to the daily facts in the original reading index.

    Missing historical facts stay null; in particular they must not become a
    false claim that Jev rejected a vacancy or that it was absent from an email.
    """
    index = _load(directory / "context_index.json", {})
    cases = index.get("cases", {})
    verdicts = _load(directory / "verdicts.json", {})
    for reference, verdict in verdicts.items():
        case = cases.get(reference, {})
        verdict["title"] = case.get("title")
        verdict["daily_decision"] = {
            "suitability": case.get("suitability"),
            "selected_for_email": case.get("selected"),
            "salary_category": case.get("salary_category"),
            "suitability_margin": case.get("margin"),
            "not_assessed_because": case.get("not_assessed_because"),
        }
        verdict["deep_review_reason"] = index.get("investigation", {}).get(reference)
        verdict["evidence_path"] = case.get("path")
        verdict["job_id"] = case.get("id")
    return verdicts


def review_context(directory, guide):
    """Return the Python-written header and the data kept beside the report."""
    context = json.loads((directory / "context_manifest.json").read_text())
    usage = _load(directory / "context_usage.json", {})
    web = _load(directory / "web_retrieval.json", {"attempts": [], "characters": 0})
    tiers = check_verdicts(directory)
    facts = context.get("facts", {})
    unrecorded = facts.get("runs_without_skip_reasons", [])
    evidence = (
        "saved for every weekday; extra attempts are listed above"
        if context["archive_complete"]
        else "has gaps, explained in the inventory above"
    )
    limit = context["settings"]["max_retrieved_chars"]
    lines = [
        "## Counts behind this review",
        "",
        "Python wrote this section from saved files, so the counts are exact.",
        "",
        f"- Daily evidence: {evidence}.",
        f"- Job listings: {context['candidate_total']}, which are "
        f"{context.get('distinct_adverts', '?')} distinct adverts once repeats "
        "are grouped.",
        f"- Copilot verdicts written: read in full {tiers['deep_done']} of "
        f"{tiers['deep_total']}, judged from a summary {tiers['light_done']} of "
        f"{tiers['light_total']}. Missing: {', '.join(tiers['missing']) or 'none'}.",
        f"- Extra full adverts Copilot read: {len(usage.get('adverts', []))}, "
        f"using {usage.get('characters', 0)} of the {limit} characters allowed.",
        "- Where each day's advert text came from: "
        f"{_words(facts.get('exa_status', {}), _TEXT_SOURCE)}.",
        "- Jobs never judged by Jev, by reason: "
        f"{_words(facts.get('unassessed_by_reason', {}), _UNASSESSED)}.",
        *(
            [f"- Runs saved before skip reasons were recorded: {len(unrecorded)}."]
            if unrecorded
            else []
        ),
        f"- Live web page checks by Copilot: {len(web['attempts'])}.",
        "- These counts show what was read. They do not show that each "
        "judgement is right.",
        "",
        guide.strip(),
        "",
    ]
    kept = {
        "context": context,
        "retrieval": usage,
        "web_retrieval": web,
        "verdict_coverage": tiers,
        "verdicts": _audited_verdicts(directory),
        "reading": _load(directory / "context_ack.json", {}),
    }
    return "\n".join(lines), kept


def compose(directory, guide_path, monday, output_directory):
    """Write the dated report and its companion data; return the report path."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", monday):
        raise ValueError("Invalid report date")
    review = (directory / "review.md").read_text(encoding="utf-8")
    if not review.strip() or len(review.encode("utf-8")) > _MAX_REVIEW_BYTES:
        raise ValueError("Empty or oversized review")
    inventory = (directory / "inventory.md").read_text(encoding="utf-8")
    header, kept = review_context(directory, guide_path.read_text(encoding="utf-8"))
    output = output_directory / f"{monday}.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    # Recommendations come first for phone reading: title and evidence status,
    # then Copilot's review, then the inventory, counts and reading guide.
    title, marker, details = inventory.partition("## Evidence inventory")
    output.write_text(
        title.rstrip() + "\n\n" + review.strip() + "\n\n"
        + marker + details.rstrip() + "\n\n" + header,
        encoding="utf-8",
    )
    output.with_suffix(".context.json").write_text(json.dumps(kept, indent=2) + "\n")
    return output


def main():
    """Publish (or preview) one weekly report from downloaded artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--monday", required=True)
    parser.add_argument("--directory", type=Path, default=Path("artifacts/weekly"))
    parser.add_argument("--output-directory", type=Path, default=None)
    args = parser.parse_args()
    sources = tomllib.loads(Path("config.weekly-review.toml").read_text())["sources"]
    output_directory = args.output_directory or Path(sources["reviews_directory"])
    path = compose(
        args.directory, Path(sources["report_guide"]), args.monday, output_directory
    )
    print(f"event=weekly_report state=written path={path}")


if __name__ == "__main__":
    main()
