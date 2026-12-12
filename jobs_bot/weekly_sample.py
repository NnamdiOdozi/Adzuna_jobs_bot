"""Choose which weekly vacancies Copilot reads in full and summarise the rest.

The weekly review has two tiers. Every distinct advert gets a light verdict from
an expanded summary line; a deterministic sample of up to ``deep_sample_size``
adverts is read in full. ``weekly_context.prepare_context`` calls these pure
functions while building the reading pack; ``weekly_context_check`` later
checks that Copilot returned a verdict for each advert. ``summarise`` counts
facts (Exa text status, unassessed reasons) that the report states as given.

The deep sample targets where the daily bot was most likely to err:
- ``title_rule``: removed by an excluded title word, which may be too broad
  (drawn at random, because these have no Jev margin to rank by);
- ``incomplete_evidence``: no Exa text (``exa_status`` missing/unavailable),
  Jev-assessed first by margin, then unassessed ones at random for spare places;
- ``salary_close_call``: Jev's salary decision had a small probability margin;
- ``random_control``: a reproducible random draw, because Jev can be confidently
  wrong and close calls alone would never reveal that;
- ``close_call``: the remaining places go to the smallest suitability margins;
- ``remaining``: any spare places, when too few saved probabilities exist.
A margin is the gap between Jev's two most likely labels: 0.02 means it nearly
chose the other label, 0.98 means it was nearly certain.
"""

import random
from collections import Counter

VERDICTS = ("supported", "possible_mistake", "insufficient_evidence")


def margin(probabilities):
    """Return the gap between the two largest probabilities, or None."""
    values = sorted(
        (v for v in (probabilities or {}).values() if isinstance(v, (int, float))),
        reverse=True,
    )
    return round(values[0] - values[1], 4) if len(values) >= 2 else None


def extracts(text, keywords, window, limit):
    """Quote short passages around requirement words such as "experience".

    Light verdicts rely on these; a requirement stated without any keyword
    stays invisible, which is why the deep tier still exists.
    """
    lower, spans = (text or "").lower(), []
    for keyword in keywords:
        start = lower.find(keyword.lower())
        if start >= 0:
            spans.append(
                (max(0, start - window), min(len(text), start + len(keyword) + window))
            )
        if len(spans) >= limit:
            break
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return " … ".join(" ".join(text[start:end].split()) for start, end in merged)


def group(cases):
    """Map each representative reference to every reference of the same listing.

    Listings with the same title, employer, location and daily decision share
    one verdict, so 45 identical reposts need one judgement. Different
    decisions stay separate because a verdict judges the decision. The latest
    listing represents the group because its evidence is the newest.
    """
    by_key = {}
    for reference, row in cases.items():
        key = tuple(
            str(row.get(name) or "").strip().lower()
            for name in (
                "title",
                "employer",
                "location",
                "selected",
                "suitability",
                "not_assessed_because",
            )
        )
        by_key.setdefault(key, []).append(reference)
    return {references[-1]: references for references in by_key.values()}


def choose_deep(cases, representatives, review, seed):
    """Return {reference: reason} for the adverts Copilot must read in full."""
    size, chosen = review["deep_sample_size"], {}

    def add(reason, ordered, count):
        for reference in ordered:
            if count <= 0 or len(chosen) >= size:
                return
            if reference not in chosen:
                chosen[reference] = reason
                count -= 1

    def shuffled(references, label):
        # Groups with no margin to rank by are drawn at random, not in date
        # order; seeding with the week and group keeps each draw repeatable.
        ordered = sorted(references)
        return random.Random(f"{seed}:{label}").sample(ordered, len(ordered))

    def by_margin(field):
        rows = [r for r in representatives if cases[r].get(field) is not None]
        return sorted(rows, key=lambda r: (cases[r][field], r))

    add(
        "title_rule",
        shuffled(
            [
                r
                for r in representatives
                if str(cases[r].get("not_assessed_because", "")).startswith(
                    "role_title"
                )
            ],
            "title_rule",
        ),
        review["deep_title_rule_removals"],
    )
    add(
        "incomplete_evidence",
        # Jev decisions made on partial text come first (closest calls first);
        # unassessed listings without full text fill any places left over.
        [
            r
            for r in by_margin("margin") + shuffled(representatives, "incomplete")
            if cases[r].get("exa_status") in (None, "unavailable")
        ],
        review["deep_incomplete_evidence"],
    )
    add(
        "salary_close_call",
        by_margin("salary_margin"),
        review["deep_salary_close_calls"],
    )
    # Seeding with the review week makes the draw repeatable for audit.
    remaining = sorted(r for r in representatives if r not in chosen)
    count = min(review["deep_random_controls"], len(remaining))
    add("random_control", random.Random(seed).sample(remaining, count), count)
    add("close_call", by_margin("margin"), size)
    # Without enough saved probabilities, use any spare places in reference order.
    add("remaining", sorted(representatives), size)
    return chosen


def summarise(cases, unrecorded):
    """Count Exa text status and unassessed reasons so Copilot need not.

    ``runs_without_skip_reasons`` lists runs saved before skip reasons were
    recorded (2026-12-12), so their "reason not recorded" is expected, not a gap.
    """
    exa, unassessed = Counter(), Counter()
    for row in cases.values():
        exa[row.get("exa_status") or "none"] += 1
        reason = row.get("not_assessed_because") or ""
        if reason.startswith("reason not recorded"):
            unassessed["not_recorded"] += 1
        elif reason:
            unassessed[reason.split(" ")[0]] += 1
    return {
        "vacancies": len(cases),
        "exa_status": dict(sorted(exa.items())),
        "unassessed_by_reason": dict(sorted(unassessed.items())),
        "runs_without_skip_reasons": unrecorded,
    }
