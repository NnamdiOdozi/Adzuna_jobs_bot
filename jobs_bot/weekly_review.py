"""Prepare weekly review evidence and validate the agent's proposed patch.

The scheduled/manual workflow runs this command before Copilot to inventory
archives and historical policies. Separate verification/publication jobs use
``--check-outcome`` to restrict which files an agent proposal can change.
This module neither runs inference nor changes daily delivery history.
"""

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from jobs_bot.weekly_context import prepare_context

POLICIES = ("config.toml", "prompts/jev_suitability.json", "prompts/jev_salary.json")
REPORT_FILES = (
    "report.json",
    "candidates.json",
    "assessments.json",
    "shortlist.json",
    "email.txt",
)


ALLOWED_PATCH_PATHS = (
    re.compile(r"config\.toml"),
    re.compile(r"prompts/[A-Za-z0-9_.-]+\.(?:json|md)"),
    # The reviewer may never edit any weekly-review module or its tests, so it
    # cannot change how its own sample, checks or report header are produced.
    re.compile(r"jobs_bot/(?!weekly_)[A-Za-z0-9_]+\.py"),
    re.compile(r"tests/test_(?!weekly_)[A-Za-z0-9_]+\.py"),
)
MAX_PATCH_BYTES = 60_000
MAX_PATCH_FILES = 12
_REJECTED_PATCH_LINES = re.compile(
    r"^(?:rename |copy |deleted file mode|old mode|new mode|similarity index|"
    r"new file mode 120000|GIT binary patch|Binary files )",
    re.MULTILINE,
)


def week_start(today):
    """Return Monday of the most recently completed Monday–Friday."""
    days = today.weekday() + (7 if today.weekday() < 5 else 0)
    return today - timedelta(days=days)


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _source_policies(root, commit):
    result = {}
    for path in POLICIES:
        process = subprocess.run(
            ["git", "show", f"{commit}:{path}"],
            capture_output=True,
            text=True,
            check=False,
            cwd=root,
        )
        result[path] = process.stdout if process.returncode == 0 else None
    return result


def collect(root, today):
    """Return a structured inventory, keeping separate attempts separate."""
    start = week_start(today)
    days = {str(start + timedelta(days=n)): [] for n in range(5)}
    for folder in sorted((root / "archive").iterdir()):
        if not folder.is_dir():
            continue
        day = folder.name[:10]
        if day not in days:
            continue
        relative = folder.relative_to(root).as_posix()
        errors = []
        manifest_path = folder / "manifest.json"
        if not manifest_path.is_file():
            days[day].append(
                {"directory": relative, "errors": ["manifest.json missing"]}
            )
            continue
        try:
            manifest = _read_json(manifest_path)
            if not isinstance(manifest, dict):
                raise ValueError("expected an object")
        except (OSError, ValueError) as error:
            days[day].append(
                {"directory": relative, "errors": [f"invalid manifest.json: {error}"]}
            )
            continue
        if manifest.get("workflow") != ".github/workflows/daily-jobs.yml":
            continue
        local_date = manifest.get("source_local_time", "")[:10]
        if local_date != day:
            errors.append(f"manifest date {local_date!r} differs from directory")
        fingerprints = manifest.get("sha256")
        if not isinstance(fingerprints, dict) or not fingerprints:
            errors.append("manifest fingerprints missing")
            fingerprints = {}
        for name, expected in fingerprints.items():
            path = folder / name
            if (
                not isinstance(name, str)
                or Path(name).is_absolute()
                or ".." in Path(name).parts
                or not path.resolve().is_relative_to(folder.resolve())
            ):
                errors.append(f"invalid manifest path: {name}")
            elif not path.is_file():
                errors.append(f"manifest file missing: {name}")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                errors.append(f"manifest fingerprint mismatch: {name}")
        report_dir = folder / "job-run-report"
        report = None
        if (report_dir / "report.json").is_file():
            try:
                report = _read_json(report_dir / "report.json")
                if not isinstance(report, dict):
                    raise ValueError("expected an object")
            except (OSError, ValueError) as error:
                errors.append(f"invalid report.json: {error}")
                report = None
        intentional_skip = (report or {}).get("state") in {
            "skipped_already_sent",
            "skipped_non_send_day",
        }
        required_files = (
            name
            for name in REPORT_FILES
            if not (intentional_skip and name == "email.txt")
        )
        for name in required_files:
            path = report_dir / name
            if not path.is_file():
                errors.append(f"job-run-report/{name} missing")
            elif f"job-run-report/{name}" not in fingerprints:
                errors.append(f"job-run-report/{name} not fingerprinted")
        candidates = sorted((folder / "job-candidates").glob("*.json"))
        receipts = sorted((folder / "job-ranking-receipts").glob("*.json"))
        if not candidates and not intentional_skip:
            errors.append("candidate snapshots missing")
        if not receipts and not intentional_skip:
            errors.append("ranking receipts missing")
        for path in candidates + receipts:
            name = path.relative_to(folder).as_posix()
            if name not in fingerprints:
                errors.append(f"{name} not fingerprinted")
            try:
                _read_json(path)
            except (OSError, ValueError) as error:
                errors.append(f"invalid {name}: {error}")
        for name, count in (
            ("candidates.json", "fetched"),
            ("assessments.json", "assessed"),
            ("shortlist.json", "selected"),
        ):
            path = report_dir / name
            if not path.is_file():
                continue
            try:
                data = _read_json(path)
                if not isinstance(data, list):
                    raise ValueError("expected an array")
                if isinstance(report, dict) and report.get(count) != len(data):
                    errors.append(f"{name} count differs from report.json")
            except (OSError, ValueError) as error:
                errors.append(f"invalid {name}: {error}")
        commit = manifest.get("source_commit")
        policies = (
            _source_policies(root, commit)
            if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit)
            else {}
        )
        if not policies.get("config.toml") or not policies.get(
            "prompts/jev_suitability.json"
        ):
            errors.append("source configuration or suitability policy unavailable")
        elif policies["config.toml"]:
            try:
                config = tomllib.loads(policies["config.toml"])
                if config.get("jev", {}).get("salary_policy_path") and not policies.get(
                    "prompts/jev_salary.json"
                ):
                    errors.append("source salary policy unavailable")
            except tomllib.TOMLDecodeError:
                errors.append("source configuration invalid")
        days[day].append(
            {
                "directory": relative,
                "manifest": manifest,
                "report": report,
                "candidate_files": [p.relative_to(root).as_posix() for p in candidates],
                "receipt_files": [p.relative_to(root).as_posix() for p in receipts],
                "source_policies": policies,
                "errors": errors,
            }
        )
    for runs in days.values():
        _explain_legacy_extras(runs)
        if runs and all(
            (run.get("report") or {}).get("state")
            in {"skipped_already_sent", "skipped_non_send_day"}
            for run in runs
        ):
            runs[0]["errors"].append(
                "Only skipped attempts saved; original bulletin evidence unavailable"
            )
    return {
        "monday": str(start),
        "friday": str(start + timedelta(days=4)),
        "complete": all(
            runs and all(not run["errors"] for run in runs) for runs in days.values()
        ),
        "days": days,
    }


def _explain_legacy_extras(runs):
    """Separate missing bulletin evidence from a later empty legacy attempt."""
    earlier_bulletin = False
    expected_absences = {
        "job-run-report/email.txt missing",
        "candidate snapshots missing",
        "ranking receipts missing",
    }
    for run in runs:
        report = run.get("report") or {}
        if (
            earlier_bulletin
            and report.get("state") == "no_new_report"
            and all(
                type(report.get(key)) is int and report[key] == 0
                for key in ("fetched", "assessed", "selected")
            )
        ):
            # Only these expected absences are waived. Hash, count and policy
            # failures remain errors, even when the daily bulletin exists.
            run["errors"] = [
                error for error in run["errors"] if error not in expected_absences
            ]
            run["warnings"] = [
                "An earlier bulletin is saved for this date. This additional "
                "attempt records no new search, assessment or email, but its "
                "legacy record does not explain the reason. The earlier "
                "bulletin remains available for review."
            ]
        if (
            not run["errors"]
            and report.get("state") == "accepted_history_saved"
            and report.get("mode") == "send"
            and run.get("manifest", {}).get("conclusion") == "success"
        ):
            earlier_bulletin = True


def _evidence_problem(error):
    """Translate common archive failures into what cannot be checked."""
    if "email.txt" in error:
        return (
            "The prepared email text is missing or invalid, "
            "so its wording cannot be checked."
        )
    if "candidate snapshots missing" == error:
        return (
            "The original search response was not saved, "
            "so the fetched wording cannot be checked."
        )
    if "ranking receipts missing" == error:
        return (
            "The original ranking response was not saved, "
            "so its decisions cannot be checked."
        )
    if "Only skipped attempts" in error:
        return (
            "Only attempts that sent no email were saved; "
            "the actual daily bulletin cannot be checked."
        )
    return (
        f"The saved evidence failed a file or policy check ({error}); "
        "the full record cannot be verified."
    )


# Plain-English outcome for each saved daily run state.
_STATE_WORDS = {
    "accepted_history_saved": "Gmail accepted the email and the sent-job history was saved",
    "skipped_already_sent": "Skipped: that day's email had already been sent",
    "skipped_non_send_day": "Skipped: not a sending day",
}


def markdown(inventory):
    """Render a deterministic inventory that cannot be hidden by model output."""
    lines = [
        f"# Weekly review: {inventory['monday']} to {inventory['friday']}",
        "",
        "**Evidence: "
        + ("complete.**" if inventory["complete"] else "review incomplete.**"),
        "",
    ]
    saved_days = sum(
        any(
            (r.get("report") or {}).get("state") == "accepted_history_saved"
            and not r["errors"]
            for r in runs
        )
        for runs in inventory["days"].values()
    )
    lines.extend(
        [
            f"Daily emails saved: {saved_days} of 5 weekdays. Python checked that "
            "each day's files exist and are intact; it does not judge the jobs. "
            "Copilot's review follows.",
            "",
        ]
    )
    if not inventory["complete"]:
        lines.extend(
            ["The review cannot check all saved evidence for these reasons:", ""]
        )
        for day, runs in inventory["days"].items():
            if not runs:
                lines.append(
                    f"- {day}: No daily evidence was archived, so that day's "
                    "email and decisions cannot be checked."
                )
            for run in runs:
                for error in run["errors"]:
                    lines.append(
                        f"- {day} ({run['directory']}): {_evidence_problem(error)}"
                    )
        lines.append("")
    else:
        lines.extend(
            [
                "Every expected file passed these checks.",
                "",
            ]
        )
    lines.extend(["## Evidence inventory", ""])
    for day, runs in inventory["days"].items():
        lines.append(f"### {day}")
        lines.append("")
        if not runs:
            lines.extend(["No archived daily runs found; evidence missing.", ""])
            continue
        for run in runs:
            report = run.get("report") or {}
            manifest = run.get("manifest") or {}
            lines.append(
                f"- [{run['directory']}](../../{run['directory']}/): "
                f"GitHub run {manifest.get('source_run_id', 'unknown')} "
                f"({manifest.get('conclusion', 'unknown')}). "
                f"{_STATE_WORDS.get(report.get('state'), f"Outcome code {report.get('state', 'unknown')}")}. "
                f"Jobs found {report.get('fetched', '?')}, judged by Jev "
                f"{report.get('assessed', '?')}, emailed {report.get('selected', '?')}."
                + (" Test run: no real email." if report.get("mode") == "test" else "")
            )
            state = report.get("state")
            if state == "skipped_already_sent":
                lines.append(
                    "  - No new email was prepared because an email "
                    "had already been sent that day."
                )
            elif state == "skipped_non_send_day":
                lines.append(
                    "  - No email was prepared because this date is outside "
                    "the configured sending days."
                )
            for warning in run.get("warnings", []):
                lines.append(f"  - {warning}")
            for error in run["errors"]:
                lines.append(f"  - Missing or invalid: {error}")
        lines.append("")
    lines.extend(
        [
            "A day with several attempts lists each one but still counts as one "
            "daily email. Gmail accepting an email does not prove it reached the "
            "inbox. This list covers saved evidence only.",
            "",
        ]
    )
    return "\n".join(lines)


def patch_paths(patch):
    """Return changed paths of a proposed patch or raise ValueError if unsafe."""
    if len(patch.encode("utf-8")) > MAX_PATCH_BYTES:
        raise ValueError("Patch is oversized")
    if _REJECTED_PATCH_LINES.search(patch):
        raise ValueError("Patch contains a rename, delete, mode or binary change")
    paths = []
    headers, in_hunk, new_file = 0, False, False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            if paths and headers != 2:
                raise ValueError("Patch file headers missing")
            match = re.fullmatch(r"diff --git a/(\S+) b/(\S+)", line)
            if not match or match[1] != match[2]:
                raise ValueError("Unsupported patch header")
            paths.append(match[1])
            headers, in_hunk, new_file = 0, False, False
        elif not in_hunk and line == "new file mode 100644":
            new_file = True
        elif line.startswith("@@"):
            if headers != 2:
                raise ValueError("Patch file headers missing before hunk")
            in_hunk = True
        elif not in_hunk and line.startswith(("--- ", "+++ ")):
            # Git applies these headers, not just the diff --git path above.
            # Require exact agreement before any proposal reaches publication.
            if not paths or headers >= 2:
                raise ValueError("Unexpected patch file header")
            expected = (
                ("--- /dev/null" if new_file else f"--- a/{paths[-1]}")
                if headers == 0
                else f"+++ b/{paths[-1]}"
            )
            if line != expected:
                raise ValueError("Patch file headers do not match declared path")
            headers += 1
    if paths and headers != 2:
        raise ValueError("Patch file headers missing")
    if len(paths) > MAX_PATCH_FILES or len(set(paths)) != len(paths):
        raise ValueError("Too many or repeated patch files")
    for path in paths:
        if not any(pattern.fullmatch(path) for pattern in ALLOWED_PATCH_PATHS):
            raise ValueError(f"Patch path is not allowed: {path}")
    return paths


def check_outcome(review, patch, *, require_operations=False):
    """Require a declared finding status; material findings need a safe patch."""
    if require_operations:
        section = re.search(
            r"^## Operational errors and recovery\s*\n(.*?)(?=^## |\Z)",
            review,
            re.MULTILINE | re.DOTALL,
        )
        if not section or not section[1].strip():
            raise ValueError(
                "Weekly report must discuss operational errors and recovery"
            )
    found = re.findall(r"^Material findings: (yes|no)[ \t]*$", review, re.MULTILINE)
    if len(found) != 1:
        raise ValueError("Review must declare exactly one 'Material findings: yes|no'")
    paths = patch_paths(patch) if patch.strip() else []
    if found[0] == "yes" and not paths:
        raise ValueError("Material findings require a proposed change; none supplied")
    if found[0] == "no" and paths:
        raise ValueError(
            "A change was proposed although no material finding was declared"
        )
    return paths


def main():
    """Build the inventory or check a proposed report/patch outcome."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-outcome", nargs=2, metavar=("REVIEW", "PATCH"), type=Path
    )
    parser.add_argument("--today", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path("artifacts/weekly"))
    args = parser.parse_args()
    if args.check_outcome:
        review, patch = args.check_outcome
        patch_text = patch.read_text(encoding="utf-8") if patch.exists() else ""
        manifest_path = review.parent / "context_manifest.json"
        required = (
            manifest_path.exists()
            and _read_json(manifest_path).get("operations_review_required") is True
        )
        for path in check_outcome(
            review.read_text(encoding="utf-8"), patch_text, require_operations=required
        ):
            print(path)
        return
    root = Path.cwd()
    today = args.today or datetime.now(ZoneInfo("Europe/London")).date()
    inventory = collect(root, today)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "inventory.md").write_text(markdown(inventory), encoding="utf-8")
    context = prepare_context(root, inventory, args.output)
    print("Context coverage:", context.get("coverage", "unknown"))
    print(f"Review period: {inventory['monday']} to {inventory['friday']}")
    print("Evidence complete:", inventory["complete"])


if __name__ == "__main__":
    main()
