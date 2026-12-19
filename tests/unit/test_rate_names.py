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
