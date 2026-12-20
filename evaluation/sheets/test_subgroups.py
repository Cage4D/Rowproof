"""Mutation tests for the additional product-vs-CSV audit."""

import sys
from copy import deepcopy
from pathlib import Path

import httpx
import pytest
from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from evaluation.sheets.subgroups import HERE, audit, compare, execute, expected, read
finally:
    sys.path.pop(0)


CSV = (
    "Queue,Picked,Desk,Offered,Notes\n"
    'East,3,Moon,9,"ice, rain"\n'
    "West,4,Day,7,sun\n"
    "\n"
    "East,2,Day,6,sun\n"
    "West,18,Moon,75,snow\n"
)
MAPPING = {"stratum": "A", "events": "B", "group": "C", "total": "D"}


@pytest.fixture(scope="module")
def product(tmp_path_factory):
    settings = Settings(live_enabled=False, daily_call_limit=0, state_dir=tmp_path_factory.mktemp("audit"))

    def forbid(_):
        pytest.fail("Unexpected inference")

    with TestClient(
        create_app(settings, transport=httpx.MockTransport(forbid)), base_url="https://localhost"
    ) as client:
        return execute(client, CSV, MAPPING)


def test_tie_exact_gap_and_source_order(product):
    rows = expected(CSV, MAPPING)
    assert rows[0]["direction"] == "tied" and rows[0]["higher_group"] is None
    assert rows[0]["rates"] == [
        {"group": "Day", "events": 2, "total": 6, "line": 5},
        {"group": "Moon", "events": 3, "total": 9, "line": 2},
    ]
    assert rows[1]["higher_group"] == "Day" and rows[1]["gap"] == "58/175"
    compare(rows, MAPPING, *product)


@pytest.mark.parametrize(
    "fault",
    ["events", "eligible", "value", "direction", "row_id", "cell", "original_line", "scale", "missing"],
)
def test_tampered_evidence_must_fail(product, fault):
    snapshot, result, details = deepcopy(product)
    level = result["comparison"]["strata"][0]
    event_fact = result["facts"][level["a"]["events"]["fact_id"]]
    if fault in ("events", "eligible", "value"):
        result["facts"][level["a"][fault]["fact_id"]]["numerator"] = "919"
    elif fault == "direction":
        level["direction"] = "higher"
    elif fault == "row_id":
        event_fact["row_ids"] = result["facts"][level["b"]["events"]["fact_id"]]["row_ids"]
    elif fault == "cell":
        snapshot["imported"]["cells"][event_fact["row_ids"][0]]["events"] = "Z5"
    elif fault == "original_line":
        details[level["gap"]["fact_id"]]["rows"]["included"][0]["original_line"] = 999
    elif fault == "scale":
        result["facts"][level["a"]["value"]["fact_id"]]["scale"] = "1"
    elif fault == "missing":
        result["comparison"]["strata"].pop()
    with pytest.raises(ValueError):
        compare(expected(CSV, MAPPING), MAPPING, snapshot, result, details)


def test_reproduces_stored_posthoc_evidence():
    data = audit()
    assert data == read(HERE / "subgroups.json")
    assert data["clear_questions"] == 18 and data["subgroup_comparisons"] == 47
    assert data["provider_calls"] == 0
