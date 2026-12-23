"""Preserve safe operational events for the archive and weekly Copilot review.

The daily workflow runs existing commands through this module. Their logger
sends approved metadata through a separate pipe, so vacancy/email text on stdout
cannot become evidence. This module alone writes operations.json. It preserves
child exit status and records unfinished steps before launching them. The weekly
context builder reads the same schema without exposing raw messages or secrets.
"""

import argparse
import hashlib
import json
import logging
import os
import subprocess
import sys
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from jobs_bot.operational_schema import PHASES, safe_fields, validate


def install():
    """Attach to a wrapped child only; ordinary local commands remain unchanged."""
    descriptor = os.environ.get("JOBS_BOT_OPERATIONS_FD")
    if descriptor is None:
        return

    class EventHandler(logging.Handler):
        def emit(self, record):
            try:
                fields = safe_fields(record.getMessage())
                if fields:
                    row = {
                        "at": datetime.now(UTC).isoformat(),
                        "level": record.levelname,
                        **fields,
                    }
                    os.write(int(descriptor), (json.dumps(row) + "\n").encode())
            except Exception:
                try:
                    os.write(int(descriptor), b'{"capture_failed":true}\n')
                except (OSError, ValueError):
                    pass  # A broken pipe cannot carry its own failure notification.
                print(
                    "::warning::Operational event could not be recorded.",
                    file=sys.stderr,
                )

    logging.getLogger().addHandler(EventHandler())
    logging.getLogger().setLevel(logging.INFO)


def run_command(settings, phase, command):
    """Relay a command normally while incrementally saving its safe event pipe."""
    if phase not in PHASES:
        raise ValueError("Unknown operational phase")
    for name in ("max_events", "max_event_bytes"):
        if type(settings[name]) is not int or settings[name] <= 0:
            raise ValueError("Operational limits must be positive integers")
    path = Path(settings["directory"]) / "operations.json"
    data = {"schema_version": 1, "events": [], "steps": [], "discarded_events": 0}
    writable = True
    if path.exists():
        try:
            data = validate(json.loads(path.read_text()))
        except (OSError, ValueError, KeyError, TypeError):
            writable = False
            print(
                "::warning::Existing operational evidence is unreadable; preserving it."
            )

    def save():
        nonlocal writable
        if writable:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_suffix(".tmp")
                temporary.write_text(json.dumps(data, indent=2) + "\n")
                temporary.replace(path)
            except OSError:
                writable = False
                print(
                    "::warning::Operational evidence could not be saved; "
                    "work continues."
                )

    step = {
        "phase": phase,
        "status": "running",
        "started_at": datetime.now(UTC).isoformat(),
    }
    data["steps"].append(step)
    save()
    reader, writer = os.pipe()
    previous = os.environ.get("JOBS_BOT_OPERATIONS_FD")
    os.environ["JOBS_BOT_OPERATIONS_FD"] = str(writer)
    try:
        child = subprocess.Popen(command, pass_fds=(writer,))
    except OSError:
        os.close(reader)
        step.update(
            status="start_failed",
            returncode=1,
            finished_at=datetime.now(UTC).isoformat(),
        )
        save()
        print(f"::error::Operational phase {phase} could not start.")
        return 1
    finally:
        os.close(writer)
        if previous is None:
            del os.environ["JOBS_BOT_OPERATIONS_FD"]
        else:
            os.environ["JOBS_BOT_OPERATIONS_FD"] = previous
    with os.fdopen(reader, "rb") as stream:
        while line := stream.readline(settings["max_event_bytes"] + 1):
            if len(line) > settings["max_event_bytes"]:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(settings["max_event_bytes"] + 1)
                data["discarded_events"] += 1
            elif len(data["events"]) >= settings["max_events"]:
                data["discarded_events"] += 1
            else:
                try:
                    row = json.loads(line)
                    row = {"phase": phase, **row}
                    validate(
                        {
                            "schema_version": 1,
                            "events": [row],
                            "steps": [],
                            "discarded_events": 0,
                        }
                    )
                    data["events"].append(row)
                except (ValueError, TypeError, KeyError):
                    data["discarded_events"] += 1
            save()
    code = child.wait()
    step.update(
        status="completed", returncode=code, finished_at=datetime.now(UTC).isoformat()
    )
    save()
    return code if code >= 0 else 128 - code


def weekly_summary(root, inventory):
    """Read fingerprinted operational records; missing legacy logs mean unknown."""
    summaries = []
    for runs in inventory["days"].values():
        for run in runs:
            name = "job-operations/operations.json"
            reference = f"{run['directory']}/{name}"
            path = (root / reference).resolve()
            try:
                if not path.is_relative_to(root.resolve()):
                    raise ValueError("Outside archive")
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != run.get("manifest", {}).get(
                    "sha256", {}
                ).get(name):
                    raise ValueError("Unverified evidence")
                data = validate(json.loads(raw))
                counts = Counter()
                attempts = {}
                for row in data["events"]:
                    safe = {
                        key: value
                        for key, value in row.items()
                        if key not in {"at", "level", "phase"}
                    }
                    if safe and row.get("level") in {"WARNING", "ERROR", "CRITICAL"}:
                        attempt = safe.pop("attempt", None)
                        key = json.dumps(
                            {"phase": row["phase"], "level": row["level"], **safe},
                            sort_keys=True,
                        )
                        counts[key] += 1
                        if attempt is not None:
                            attempts.setdefault(key, set()).add(attempt)
                steps = [
                    {key: step.get(key) for key in ("phase", "status", "returncode")}
                    for step in data["steps"]
                    if step.get("phase") in PHASES
                ]
                summaries.append(
                    {
                        "evidence": reference,
                        "steps": steps,
                        "warnings_and_errors": [
                            {
                                "fields": json.loads(key),
                                "count": count,
                                "attempts": sorted(attempts.get(key, [])),
                            }
                            for key, count in counts.items()
                        ],
                        "discarded_events": data["discarded_events"],
                    }
                )
            except (OSError, ValueError, KeyError, TypeError):
                summaries.append(
                    {
                        "evidence": reference,
                        "status": (
                            "not recorded or invalid; operational behaviour unknown"
                        ),
                    }
                )
    return json.dumps(summaries, ensure_ascii=False)


def main():
    """Run one wrapped phase from local shells or the thin GitHub workflow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=sorted(PHASES))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("A command is required")
    settings = tomllib.loads(Path("config.toml").read_text())["operations"]
    return run_command(settings, args.phase, command)


if __name__ == "__main__":
    raise SystemExit(main())
