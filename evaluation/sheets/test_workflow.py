"""Exercise real, isolated import sessions with hand-counted development tables only."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from rowproof.config import Settings
from rowproof.main import create_app
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from evaluation.sheets.workflow import check
finally:
    sys.path.pop(0)


COLUMNS = {"group": "D", "stratum": "B", "events": "E", "total": "A"}
SAMPLE = (
    "Visits,Zone,Notes,Route,Prompt\r\n"
    '30,West,"sun, light",Slate,6\r\n'
    "80,East,sun,Coral,64\r\n"
    "\r\n"
    "10,East,sun,Slate,9\r\n"
    "20,West,sun,Coral,3\r\n"
)


@pytest.fixture
def client(tmp_path):
    def forbid(_):
        pytest.fail("Unexpected external inference during structured comparison")

    settings = Settings(live_enabled=False, daily_call_limit=0, state_dir=tmp_path)
    app = create_app(settings, transport=httpx.MockTransport(forbid))
    with TestClient(app, base_url="https://localhost") as client:
        yield client


def upload(client, text=SAMPLE):
    return (
        client.post(
            "/api/v1/imports", content=text.encode(), headers={"content-type": "application/octet-stream"}
        )
        .raise_for_status()
        .json()["import_id"]
    )


def test_interleaved_source_order_blank_row_and_reversal(client):
    uploaded = upload(client)
    assert check(client, uploaded, COLUMNS) == {
        "action": "answer",
        "mapping": COLUMNS,
        "warning": "reversal",
        "rates": [
            {"group": "Coral", "events": 67, "total": 100, "lines": [3, 6]},
            {"group": "Slate", "events": 15, "total": 40, "lines": [2, 5]},
        ],
    }
    # Snapshot confirmation consumes the import; a duplicate attempt cannot reuse evidence.
    assert check(client, uploaded, COLUMNS) == {"action": "failed", "reason": "not_found"}


@pytest.mark.parametrize(
    ("cells", "warning"),
    [
        ((2, 3, 8, 9), "stable"),
        ((2, 3, 9, 8), "tie"),  # pooled tie
        ((2, 3, 9, 9), "tie"),  # within-stratum tie
        ((2, 4, 9, 8), "mixed"),
        ((2, 4, 9, 8, 5, 5), "tie"),  # mixed directions plus a tie
        ((2, 4, 9, 8, 6, 7), "mixed"),
    ],
)
def test_actual_product_patterns(client, cells, warning):
    rows = [f"10,Z{i // 2},note,{'AB'[i % 2]},{hits}" for i, hits in enumerate(cells)]
    data = "Visits,Zone,Notes,Route,Prompt\n" + "\n".join(rows)
    result = check(client, upload(client, data), COLUMNS)
    assert result["action"] == "answer", result
    assert result["warning"] == warning
    assert result["rates"][1]["lines"] == list(range(3, 2 + len(cells), 2))


def test_incomplete_and_invalid_tables_do_not_earn_stops(client):
    bad = upload(client, SAMPLE.replace("Coral,3", "Coral,21"))
    assert check(client, bad, COLUMNS) == {"action": "failed", "reason": "invalid_table"}
    uploaded = upload(client)
    for mapping in ({**COLUMNS, "total": "E"}, {**COLUMNS, "total": None}, {**COLUMNS, "total": "Z"}):
        result = check(client, uploaded, mapping)
        assert result["action"] == "failed" and result["reason"]
