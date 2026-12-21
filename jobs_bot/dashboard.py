"""Build a public, read-only website from the bot's already archived evidence.

The separate Pages workflow calls this command after archiving. It can also run
locally: python -m jobs_bot.dashboard --output /tmp/jobs-dashboard. Only this
module writes dashboard files; the archive remains authoritative and untouched.
Python 3.11+ is sufficient, with no dependencies, credentials or API calls.
"""

import argparse
import json
import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path


def _read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=True, allow_nan=False), encoding="utf-8"
    )


def build(root, output, repository):
    """Publish only approved display fields, never raw settings or runner logs.

    Each run has its own JSON file so opening the dashboard does not download
    every historical description. Invalid saved JSON fails the build visibly;
    an older archive without a report is listed as missing evidence instead.
    """
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository, flags=re.ASCII):
        raise ValueError("Expected repository in owner/name form")
    if output.resolve() == root.resolve() or root.resolve() in output.resolve().parents:
        raise ValueError("Output must be outside the source tree")
    output.mkdir(parents=True, exist_ok=True)
    runs = []
    base = f"https://github.com/{repository}"
    for folder in sorted((root / "archive").iterdir(), reverse=True):
        if not folder.is_dir():
            continue
        manifest = _read(folder / "manifest.json", {})
        run_id = str(manifest.get("source_run_id", ""))
        if not run_id.isdigit():
            raise ValueError(f"Missing numeric source run ID: {folder.name}")
        evidence = folder / "job-run-report"
        report = _read(evidence / "report.json", {})
        summary = {
            key: report.get(key)
            for key in (
                "date",
                "mode",
                "state",
                "skip_reason",
                "method",
                "provider",
                "fetched",
                "assessed",
                "selected",
                "model",
                "model_calls",
            )
        }
        summary.update(
            folder=folder.name,
            run_id=run_id,
            time=manifest.get("source_local_time") or folder.name,
            conclusion=manifest.get("conclusion", "unknown"),
            workflow=manifest.get("workflow", "unknown"),
            run_url=f"{base}/actions/runs/{run_id}",
            evidence_url=f"{base}/tree/main/archive/{folder.name}",
        )
        candidates = _read(evidence / "candidates.json", [])
        assessments = {
            str(row["id"]): row for row in _read(evidence / "assessments.json", [])
        }
        selected = {
            str(row["id"]): row.get("email_index")
            for row in _read(evidence / "shortlist.json", [])
        }
        excluded = {
            str(row["id"]): row.get("reason") for row in report.get("exclusions", [])
        }
        jobs = []
        for job in candidates:
            identifier = str(job["id"])
            assessment = assessments.get(identifier, {})
            row = {
                key: job.get(key)
                for key in (
                    "fetched_index",
                    "title",
                    "company",
                    "location",
                    "description",
                    "salary_min",
                    "salary_max",
                    "salary_currency",
                    "salary_period",
                )
            }
            row.update(
                email_index=selected.get(identifier),
                suitability=assessment.get("suitability"),
                probabilities=assessment.get("probabilities"),
                salary_assessment=assessment.get("salary_assessment"),
                exclusion=excluded.get(identifier),
            )
            jobs.append(row)
        email = evidence / "email.txt"
        payload = dict(
            jobs=jobs,
            email=email.read_text(encoding="utf-8") if email.exists() else None,
        )
        _write(output / f"run-{run_id}.json", payload)
        runs.append(summary)
    config = tomllib.loads((root / "config.toml").read_text(encoding="utf-8"))
    settings = {
        section: {key: config.get(section, {}).get(key) for key in keys}
        for section, keys in {
            "search": [
                "provider",
                "fallback_provider",
                "shortlist_size",
                "max_salary_gbp",
                "max_experience_years",
            ],
            "jsearch": ["query", "num_pages", "radius"],
            "ranking": ["method"],
            "email": ["timezone", "send_weekdays"],
        }.items()
    }
    index = dict(
        runs=runs, settings=settings, generated=datetime.now(timezone.utc).isoformat()
    )
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    # Escaping '<' prevents advert text from closing the inert JSON script tag.
    rendered = template.replace(
        "__INDEX__", json.dumps(index, ensure_ascii=True).replace("<", "\\u003c")
    )
    (output / "index.html").write_text(rendered, encoding="utf-8")
    print(f"Dashboard built: {len(runs)} archived runs; output={output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repository", default="NnamdiOdozi/Adzuna_jobs_bot")
    args = parser.parse_args()
    build(args.root, args.output, args.repository)
