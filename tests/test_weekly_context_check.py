"""Require source-linked acknowledgements without claiming comprehension."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from jobs_bot.weekly_context_check import check_reading


class ContextCheckTests(unittest.TestCase):
    """Block publication when accepted lessons or older reviews are skipped."""

    def test_required_sources_hash_quotes_and_explanations(self):
        """Require each source, the current bundle and a content-linked answer."""
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            original = "Protect junior roles and do not assume specialist experience."
            reading = {
                "docs/lessons.md": original.replace("and do", "and\n do"),
                "reports/weekly/old.md": original,
            }
            digest = hashlib.sha256(b"bundle").hexdigest()
            (directory / "bundle.md").write_text("bundle")
            (directory / "context_manifest.json").write_text(
                json.dumps({"sha256": digest})
            )
            (directory / "context_index.json").write_text(
                json.dumps(
                    {"required_reading": reading, "settings": {"min_quote_chars": 10}}
                )
            )
            good = {
                "bundle_sha256": digest,
                "sources": {
                    path: {
                        "quote": original,
                        "application": "I will check actual requirements.",
                    }
                    for path in reading
                },
            }
            path = directory / "context_ack.json"
            path.write_text(json.dumps(good))
            self.assertEqual(check_reading(directory), 2)
            for variant in ("missing", "stale", "fabricated", "unexplained"):
                bad = json.loads(json.dumps(good))
                if variant == "missing":
                    bad["sources"].pop("reports/weekly/old.md")
                elif variant == "stale":
                    bad["bundle_sha256"] = "old"
                elif variant == "fabricated":
                    bad["sources"]["docs/lessons.md"]["quote"] = "Made up source text"
                else:
                    bad["sources"]["docs/lessons.md"]["application"] = ""
                path.write_text(json.dumps(bad))
                with self.subTest(variant=variant), self.assertRaises(ValueError):
                    check_reading(directory)
