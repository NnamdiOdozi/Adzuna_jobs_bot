"""Inventory the preceding London Monday–Friday's archived daily evidence."""

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


POLICIES = ("config.toml", "prompts/jev_suitability.json", "prompts/jev_salary.json")
REPORT_FILES = (
    "report.json",
    "candidates.json",
    "assessments.json",
    "shortlist.json",
    "email.txt",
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
            days[day].append({"directory": relative, "errors": ["manifest.json missing"]})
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
        for name in REPORT_FILES:
            path = report_dir / name
            if not path.is_file():
                errors.append(f"job-run-report/{name} missing")
            elif f"job-run-report/{name}" not in fingerprints:
                errors.append(f"job-run-report/{name} not fingerprinted")
        candidates = sorted((folder / "job-candidates").glob("*.json"))
        receipts = sorted((folder / "job-ranking-receipts").glob("*.json"))
        if not candidates:
            errors.append("candidate snapshots missing")
        if not receipts:
            errors.append("ranking receipts missing")
        for path in candidates + receipts:
            name = path.relative_to(folder).as_posix()
            if name not in fingerprints:
                errors.append(f"{name} not fingerprinted")
            try:
                _read_json(path)
            except (OSError, ValueError) as error:
                errors.append(f"invalid {name}: {error}")
        report = None
        if (report_dir / "report.json").is_file():
            try:
                report = _read_json(report_dir / "report.json")
                if not isinstance(report, dict):
                    raise ValueError("expected an object")
            except (OSError, ValueError) as error:
                errors.append(f"invalid report.json: {error}")
                report = None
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
    return {
        "monday": str(start),
        "friday": str(start + timedelta(days=4)),
        "complete": all(
            runs and all(not run["errors"] for run in runs) for runs in days.values()
        ),
        "days": days,
    }


def markdown(inventory):
    """Render a deterministic inventory that cannot be hidden by model output."""
    lines = [
        f"# Weekly review: {inventory['monday']} to {inventory['friday']}",
        "",
        "**Evidence status: "
        + ("complete**" if inventory["complete"] else "review incomplete**"),
        "",
        "## Evidence inventory",
        "",
    ]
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
                f"run {manifest.get('source_run_id', 'unknown')}, "
                f"conclusion {manifest.get('conclusion', 'unknown')}, "
                f"mode {report.get('mode', 'unknown')}, "
                f"delivery {report.get('state', 'unknown')}; "
                f"fetched / assessed / selected: {report.get('fetched', '?')} / "
                f"{report.get('assessed', '?')} / {report.get('selected', '?')}."
            )
            for error in run["errors"]:
                lines.append(f"  - Missing or invalid: {error}")
        lines.append("")
    lines.extend(
        [
            "Attempts are listed separately, not counted as separate daily bulletins. "
            "Gmail acceptance does not prove inbox delivery. This inventory covers "
            "saved archives only; it cannot establish that no runs were unarchived.",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, default=Path("artifacts/weekly"))
    args = parser.parse_args()
    root = Path.cwd()
    today = args.today or datetime.now(ZoneInfo("Europe/London")).date()
    inventory = collect(root, today)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "inventory.md").write_text(markdown(inventory), encoding="utf-8")
    print(f"Review period: {inventory['monday']} to {inventory['friday']}")
    print("Evidence complete:", inventory["complete"])


if __name__ == "__main__":
    main()
