"""Natural names for a rate on a table Rowproof has never seen. Near misses must still become questions."""

import pytest
from app_helpers import META
from rowproof.language import interpret, read
from rowproof.snapshots import SnapshotMetadata, custom_dataset


def reading(event, claim, table="group,stratum,events,total\nA,x,1,10\nA,y,2,10\nB,x,3,10\nB,y,4,10\n", **meta):
    ds = custom_dataset(table, SnapshotMetadata(**{**META, "event_label": event, **meta}))
    return interpret(read(claim, ds), ds)


@pytest.mark.parametrize(("event", "claim"), [
    ("cancelled bookings", "B had a higher cancellation rate than A overall."),
    ("repairs completed", "B had a higher repair completion rate than A overall."),
    ("vaccinated patients", "B had a higher vaccination rate than A overall."),
])
def test_rate_names_follow_the_event_label(event, claim):
    got = reading(event, claim)
    assert got.plan and (got.plan.group_a, got.plan.operator, got.plan.metric) == ("B", "gt", "event_rate"), got.issues


def test_a_named_rate_is_understood():
    assert reading("signed contracts", "B had a higher win rate than A overall.").plan is None
    assert reading("signed contracts", "B had a higher win rate than A overall.", rate_label="win rate").plan


@pytest.mark.parametrize("claim", [
    "B had a higher morning cancellation rate than A overall.",
    "B had a higher refund rate than A overall.",
    "B had a higher repeat cancellation rate than A overall.",
])
def test_extra_words_are_still_questions(claim):
    assert reading("cancelled bookings", claim).plan is None


def test_a_group_called_a_is_not_the_article():
    got = reading("wins", "B had a higher win rate than A overall.")
    assert (got.plan.group_a, got.plan.group_b) == ("B", "A")


@pytest.mark.parametrize(("event", "total", "claim"), [
    ("late deliveries", "deliveries", "B had a higher on-time delivery rate than A."),  # the opposite measure
    ("late deliveries", "deliveries", "B had a higher on-time rate than A."),
    ("late deliveries", "deliveries", "B had a higher delivery rate than A."),
    ("returned orders", "orders", "B had a higher order rate than A."),
    ("failed logins", "logins", "B had a higher successful login rate than A."),
    ("failed logins", "logins", "B had a higher login rate than A."),
    ("not renewed", "accounts", "B had a higher renewal rate than A."),
    ("no-shows", "appointments", "B had a higher show rate than A."),
    ("undelivered parcels", "parcels", "B had a higher delivery rate than A."),
    ("incomplete forms", "forms", "B had a higher completion rate than A."),
])
def test_a_different_or_opposite_measure_is_never_answered(event, total, claim):
    got = reading(event, claim, total_label=total)
    assert got.plan is None and got.issues


@pytest.mark.parametrize("claim", ["B had a higher late delivery rate than A.", "B had a higher late rate than A.", "B had a higher rate than A.",
                                   "B had more late deliveries proportionally than A.", "B's rate was higher than A's."])
def test_the_measure_itself_is_answered(claim):
    got = reading("late deliveries", claim, total_label="deliveries")
    assert got.plan and got.plan.metric == "event_rate" and got.plan.group_a == "B", got.issues
