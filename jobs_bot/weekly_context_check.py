"""Check the weekly review's source acknowledgements before publication.

Verification uses the original inventory artifact, not agent-edited memory.
Exact quotations establish a link to each required reading. They do not prove
understanding or that a proposed change improves vacancy selection.
``check_verdicts`` counts Copilot's per-advert verdicts in ``verdicts.json``.
A complete count shows every advert received a judgement, not that each is right.
"""

import argparse
import hashlib
import json
from pathlib import Path

from jobs_bot.weekly_sample import VERDICTS


def check_reading(directory):
    """Reject missing, stale or unsupported acknowledgements of required sources."""
    index = json.loads((directory / "context_index.json").read_text())
    manifest = json.loads((directory / "context_manifest.json").read_text())
    acknowledgement = json.loads((directory / "context_ack.json").read_text())
    digest = hashlib.sha256((directory / "bundle.md").read_bytes()).hexdigest()
    if digest != manifest["sha256"] or acknowledgement.get("bundle_sha256") != digest:
        raise ValueError("Reading acknowledgement refers to a different bundle")
    sources = acknowledgement.get("sources", {})
    if set(sources) != set(index["required_reading"]):
        raise ValueError(
            "Acknowledge accepted lessons and every included earlier review"
        )
    minimum = index["settings"]["min_quote_chars"]
    # Markdown wraps sentences across lines; wrapping does not change the words.
    # Normalize whitespace on BOTH sides while preserving case and punctuation.
    for path, original in index["required_reading"].items():
        entry = sources[path]
        quote, application = entry.get("quote", ""), entry.get("application", "")
        if (
            not isinstance(quote, str)
            or len(quote.strip()) < minimum
            or " ".join(quote.split()) not in " ".join(original.split())
        ):
            raise ValueError(f"Missing or unsupported source quotation: {path}")
        if not isinstance(application, str) or len(application.strip()) < minimum:
            raise ValueError(
                f"Explain how the required source affects this review: {path}"
            )
    return len(sources)


def check_verdicts(directory):
    """Validate verdicts.json and report light/deep coverage with missing references.

    A malformed file or verdict blocks publication. Missing verdicts do not:
    the publisher prints them in the report, so a timed-out review still
    publishes what it did, with the gap visible rather than hidden.
    """
    index = json.loads((directory / "context_index.json").read_text())
    path = directory / "verdicts.json"
    verdicts = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(verdicts, dict):
        raise ValueError("verdicts.json must map C references to verdicts")
    deep = index["investigation"]
    # A verdict on a repeat listing is harmless; count it rather than block.
    ignored = sorted(r for r in verdicts if r not in index["groups"])
    verdicts = {r: e for r, e in verdicts.items() if r not in ignored}
    for reference, entry in verdicts.items():
        if not isinstance(entry, dict) or entry.get("verdict") not in VERDICTS:
            raise ValueError(f"Invalid verdict for {reference}")
        if not str(entry.get("evidence", "")).strip():
            raise ValueError(f"Verdict without evidence wording: {reference}")
    light = [r for r in index["groups"] if r not in deep]
    coverage = {
        "deep_done": sum(r in verdicts for r in deep),
        "deep_total": len(deep),
        "light_done": sum(r in verdicts for r in light),
        "light_total": len(light),
        "missing": [r for r in index["groups"] if r not in verdicts],
        "ignored_non_representative": ignored,
        "possible_mistakes": sorted(
            r for r, e in verdicts.items() if e["verdict"] == "possible_mistake"
        ),
    }
    return coverage


def main():
    """Validate the draft against the original bundle downloaded by verification."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("artifacts/weekly"))
    args = parser.parse_args()
    print("Required sources acknowledged:", check_reading(args.directory))
    print("Verdict coverage:", json.dumps(check_verdicts(args.directory)))


if __name__ == "__main__":
    main()
