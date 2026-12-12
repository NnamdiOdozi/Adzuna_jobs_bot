"""Check the weekly deep-sample choice and light-tier extracts offline."""

import unittest

from jobs_bot.weekly_sample import choose_deep, extracts, group, margin

REVIEW = {
    "deep_sample_size": 4,
    "deep_title_rule_removals": 1,
    "deep_incomplete_evidence": 1,
    "deep_salary_close_calls": 1,
    "deep_random_controls": 1,
}


def _case(title, employer="E", **fields):
    return {"title": title, "employer": employer, **fields}


class WeeklySampleTests(unittest.TestCase):
    """Choose likely daily-bot errors reproducibly, with random controls."""

    def test_margin_is_gap_between_two_most_likely_labels(self):
        """A small gap means Jev nearly chose the other label."""
        self.assertEqual(margin({"a": 0.55, "b": 0.4, "c": 0.05}), 0.15)
        self.assertIsNone(margin({"a": 1.0}))
        self.assertIsNone(margin(None))

    def test_extracts_quote_merged_windows_around_keywords(self):
        """Overlapping passages merge; empty text yields no extract."""
        text = "Role. Requires 3 years experience. Fluent French. Other."
        quoted = extracts(text, ["years", "experience", "fluent"], 5, 3)
        self.assertIn("3 years experience", quoted)
        self.assertIn("Fluent", quoted)
        self.assertEqual(extracts("", ["years"], 5, 3), "")

    def test_group_uses_latest_listing_as_representative(self):
        """Only identical listings with the same decision share a verdict."""
        cases = {
            "C001": _case("Analyst"),
            "C002": _case(" analyst "),
            "C003": _case("Analyst", "Other"),
        }
        self.assertEqual(group(cases), {"C002": ["C001", "C002"], "C003": ["C003"]})

    def test_buckets_fill_in_order_and_close_calls_take_the_rest(self):
        """Each targeted group gets its quota and the draw is repeatable."""
        cases = {
            "C001": _case("A", not_assessed_because='role_title "sales"'),
            "C002": _case("B", margin=0.5, exa_status="unavailable"),
            "C003": _case("C", margin=0.9, salary_margin=0.01, exa_status="enriched"),
            "C004": _case("D", margin=0.05, exa_status="enriched"),
            "C005": _case("E", margin=0.02, exa_status="enriched"),
            "C006": _case("F", margin=0.8, exa_status="enriched"),
        }
        chosen = choose_deep(cases, list(cases), REVIEW, "2026-12-07")
        self.assertEqual(len(chosen), 4)
        self.assertEqual(chosen["C001"], "title_rule")
        self.assertEqual(chosen["C002"], "incomplete_evidence")
        self.assertEqual(chosen["C003"], "salary_close_call")
        self.assertEqual(list(chosen.values()).count("random_control"), 1)
        self.assertEqual(chosen, choose_deep(cases, list(cases), REVIEW, "2026-12-07"))

    def test_unassessed_missing_text_fills_spare_incomplete_places(self):
        """A listing with no Jev margin and no Exa text is not skipped."""
        cases = {
            "C001": _case("A", margin=0.4, exa_status="none_saved"),
            "C002": _case("B", exa_status="unavailable"),
            "C003": _case("C", margin=0.1, exa_status="enriched"),
        }
        review = {**REVIEW, "deep_sample_size": 1, "deep_title_rule_removals": 0}
        chosen = choose_deep(cases, list(cases), review, "2026-12-07")
        self.assertEqual(chosen, {"C002": "incomplete_evidence"})

    def test_title_rule_removals_are_drawn_at_random_not_by_date(self):
        """Later weekdays can be chosen; the same week gives the same draw."""
        cases = {
            f"C{n:03}": _case(f"T{n}", not_assessed_because="role_title")
            for n in range(1, 21)
        }
        review = {**REVIEW, "deep_sample_size": 5, "deep_title_rule_removals": 5}
        chosen = choose_deep(cases, list(cases), review, "2026-12-07")
        self.assertNotEqual(sorted(chosen), [f"C{n:03}" for n in range(1, 6)])
        self.assertEqual(chosen, choose_deep(cases, list(cases), review, "2026-12-07"))


if __name__ == "__main__":
    unittest.main()
