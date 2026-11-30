"""Check the weekly review's source acknowledgements before publication.

Verification uses the original inventory artifact, not agent-edited memory.
Exact quotations establish a link to each required reading. They do not prove
understanding or that a proposed change improves vacancy selection.
"""

import argparse
import hashlib
import json
from pathlib import Path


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


def main():
    """Validate the draft against the original bundle downloaded by verification."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("artifacts/weekly"))
    args = parser.parse_args()
    print("Required sources acknowledged:", check_reading(args.directory))


if __name__ == "__main__":
    main()
