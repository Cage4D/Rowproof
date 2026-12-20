"""Scoring and disclosure rules for the paired editorial exercise."""

from collections import Counter
from statistics import median

LIMIT = 300
THRESHOLD = 5
# Independent, pre-checked key from docs/study/scoring-key.md, in hundredths of a percent.
KEY = {
    "A": ((5887, 4944), ("b", "b", "b"), "revise"),
    "B": ((6987, 6000), ("b", "a", "b"), "revise"),
    "C": ((5673, 4714), ("a", "a", "a"), "publish"),
    "D": ((5100, 4267), ("a", "a", "a"), "publish"),
}


def score(task, response):
    """The sentence template fixes population, period and measure. Never retain answer fields."""
    (first, second), leaders, expected = KEY[task]
    decision = response.decision == expected
    scope = response.leaders == leaders
    rates = (response.first, response.second) == (first, second)
    sourced = response.source == "table"
    if not decision:
        error = "false_reassurance" if expected == "revise" else "needless_revision"
    elif not scope:
        error = "wrong_subgroup"
    elif not rates:
        error = "wrong_rates"
    elif not sourced:
        error = "source_error"
    else:
        error = ""
    return dict(completed=True, correct=not error, source_resolves=sourced, error_code=error,
                decision=decision, scope=scope, rates=rates)


def close_attempt(trial, now, answer=None, reason="timeout"):
    elapsed = max(0, now - trial.pop("started"))
    trial["seconds"] = round(min(elapsed, LIMIT), 2)
    if elapsed >= LIMIT:
        reason, answer = "timeout", None
    if answer:
        trial.update(score(trial["task"], answer))
    else:
        trial.update(completed=False, correct=False, source_resolves=False, error_code=reason)


def expire(person, now):
    if person["stage"] == "task" and now - person["trials"][-1]["started"] >= LIMIT:
        close_attempt(person["trials"][-1], now)
        person["stage"] = "reflect"


def _time(values):
    return round(median(values), 1) if len(values) >= THRESHOLD else None


def _condition(people, tool):
    trials = [t for p in people for t in p["trials"] if t["tool"] == tool]
    if len(trials) < THRESHOLD:
        return {"attempts": len(trials)}
    successes = [t for t in trials if t.get("correct")]
    return {
        "attempts": len(trials),
        "submitted": sum(bool(t.get("completed")) for t in trials),
        "active": sum("started" in t for t in trials),
        "correct": len(successes),
        "decisions": sum(bool(t.get("decision")) for t in trials),
        "qualifications": sum(bool(t.get("scope")) for t in trials),
        "assistance_reported": sum(t.get("assisted") is True for t in trials),
        "timeouts": sum(t.get("error_code") == "timeout" for t in trials),
        "median_correct_seconds": _time([t["seconds"] for t in successes]),
    }


def public_report(records, build, now):
    """Only coarse aggregates leave the server. Includes interrupted and timed-out trials."""
    people = [p for p in records if p["trials"]]
    for person in people:
        expire(person, now)
    pairs = [p for p in people if len(p["trials"]) == 2]
    deltas = []
    for person in pairs:
        times = {t["tool"]: t["seconds"] for t in person["trials"] if t.get("correct")}
        if len(times) == 2:
            deltas.append(times["usual"] - times["rowproof"])
    answers = [p["comprehension"] for p in people if p.get("comprehension") is not None]
    feedback = Counter(p["difficulty"] for p in people if p.get("difficulty"))
    intentions = Counter(p["use_again"] for p in people if p.get("use_again"))
    return {
        "build": build,
        "seconds_per_task": LIMIT,
        "minimum_cell_size": THRESHOLD,
        "participants": len(people),
        "attempted_both": len(pairs),
        "correct_both": len(deltas) if len(pairs) >= THRESHOLD else None,
        "paired_usual_minus_rowproof_seconds": _time(deltas),
        "usual": _condition(people, "usual"),
        "rowproof": _condition(people, "rowproof"),
        "comprehension_answered": len(answers),
        "comprehension_correct": sum(answers) if len(answers) >= THRESHOLD else None,
        "feedback": {key: n for key, n in feedback.items() if n >= THRESHOLD},
        "use_again_answered": intentions.total() if intentions.total() >= THRESHOLD else None,
        "use_again": {key: n for key, n in intentions.items() if n >= THRESHOLD},
        "scope": "Counts cover all started tasks in self-selected browser sessions. A person may use more than one session. "
                 "Structured sentence builder, timed from server issue to receipt, including network delay and table transfer. "
                 "Paired difference uses only participants correct with both tools. Small samples are exploratory."
                 + (" Some sessions in this enrollment group continued after a deployment."
                    if any(p.get("continued_after_upgrade") for p in people) else ""),
    }
