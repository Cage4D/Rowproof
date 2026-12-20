"""Independent regressions for inputs that produced misleading or missing results."""

import io
import json
import time
import zipfile
from fractions import Fraction

import pytest
from app_helpers import META, serve
from helpers import airline_plan, custom_plan, make_dataset
from rowproof import imports
from rowproof.canonical import sha256_hex
from rowproof.engine.checks import analyze
from rowproof.engine.corrections import candidates
from rowproof.export import replay
from rowproof.export.bundle import build_bundle
from rowproof.language import interpret, read, read_challenge
from rowproof.schemas import Rational, ScenarioSpec


@pytest.mark.parametrize("symbol", ["<", ">", "≤", "≥", "≈", "=", "~"])
def test_a_comparison_sign_cannot_turn_into_a_rounded_claim(airlines, symbol):
    reading = read(f"America West had a {symbol}17.92% lower delay rate than Alaska.", airlines)
    assert interpret(reading, airlines).plan is None
    assert any(i.code == "unsupported_comparator" for i in reading.issues)
    objection = f"Could America West win under a shared airport mix with {symbol}5% each?"
    assert read_challenge(objection, airlines, airline_plan())[1].change is None


@pytest.mark.parametrize("verb", ["omitted", "removed", "dropped", "left out", "excluded"])
def test_passive_exclusion_is_the_complement_of_that_airport(airlines, verb):
    wording = f"Alaska had a lower delay rate than America West with Los Angeles {verb}."
    plan = interpret(read(wording, airlines), airlines).plan
    assert "LAX" not in plan.filters[0].values and len(plan.filters[0].values) == 4
    result = analyze(airlines, plan)
    assert result.baseline_gap == Fraction(501 - 62, 3775 - 559) - Fraction(787 - 117, 7225 - 811)
    assert result.verdict()["claim"]["status"] == "contradicted"


@pytest.mark.parametrize("wording", [
    "America West had a lower delay rate than Alaska at Phoenix or Seattle.",
    "America West had a lower delay rate and lost to Alaska overall.",
    "America West had a lower delay rate than Alaska when an airport is omitted.",
])
def test_mixed_meanings_require_a_choice_before_checking(airlines, wording):
    result = interpret(read(wording, airlines), airlines)
    assert result.plan is None and result.issues and result.options


def test_unrepresentable_share_yields_a_choice_without_logging_the_number(tmp_path, caplog):
    marker = "3" * 260
    with serve(tmp_path, live_enabled=False) as api:
        original = api.run(plan=airline_plan().canonical(), mode="structured")
        child = api.challenge(original, objection=f"Could America West win if every airport gets at least {marker}%?")
        assert child["state"] == "awaiting_choice" and child["choices"]
        assert any(i["code"] == "unsupported_precision" for i in child["issues"])
        assert marker not in json.dumps(api.coordinator.store.events(child["run_id"])) and marker not in caplog.text


def test_abandoned_previews_expire_without_any_follow_up_request(tmp_path, monkeypatch):
    monkeypatch.setattr("rowproof.runs.IMPORT_SECONDS", 0.1)
    with serve(tmp_path, live_enabled=False) as api:
        data = b"group,stratum,events,total\nA,x,1,3\n"
        opened = api.client.post("/api/v1/imports", content=data, headers={"content-type": "application/octet-stream"})
        key = opened.json()["import_id"]
        assert key in api.coordinator._imports
        deadline = time.monotonic() + 2
        while key in api.coordinator._imports and time.monotonic() < deadline:
            time.sleep(0.01)
        assert key not in api.coordinator._imports


@pytest.mark.parametrize("separator", ["\t", ";", ","])
def test_thousands_separators_do_not_override_the_header(separator):
    rows = [["group", "stratum", "events", "total"]]
    rows.extend([g, level, '"1,001,123"', '"1,200,900"'] for g in ("A", "B") for level in ("East", "West"))
    data = "\n".join(separator.join(row) for row in rows).encode()
    book = imports.read_file(data)
    sheet = book.sheet(None)
    assert imports.find_header(sheet) == 1
    result, origin = imports.extract(book, sheet, 1, {"group": "A", "stratum": "B", "events": "C", "total": "D"}, [])
    assert len(origin["conversions"]) == 8
    assert len(result) == 4 and all(row[3:] == (1_001_123, 1_200_900) for row in result)


def test_rejected_draft_is_absent_from_a_resolved_run_export(tmp_path, caplog):
    marker = "sampledraftmarker"
    with serve(tmp_path, live_enabled=False) as api:
        pending = api.run(claim=f"America West had a lower delay rate than Alaska {marker}.", mode="structured")
        assert pending["state"] == "awaiting_choice"
        path = f"/runs/{pending['run_id']}"
        reply = api.post(path + "/resolve", {"choice_id": pending["choices"][0]["id"]})
        assert reply.status_code == 202 and api.settle(pending["run_id"])["state"] == "complete"
        assert api.other_session().get(path + "/bundle").status_code == 404
        with zipfile.ZipFile(io.BytesIO(api.get(path + "/bundle").content)) as archive:
            assert all(marker.encode() not in archive.read(name) for name in archive.namelist())
        assert marker not in json.dumps(api.events(pending["run_id"]))
        assert marker not in "\n".join(api.coordinator.store._db.iterdump())
    assert marker not in caplog.text


def test_unquoted_thousands_cannot_silently_shift_valid_looking_counts(tmp_path):
    with serve(tmp_path, live_enabled=False) as api:
        def upload(first_row):
            text = f"group,stratum,events,total\n{first_row}\nA,West,8,10\nB,East,5,100\nB,West,5,100\n"
            opened = api.client.post("/api/v1/imports", content=text.encode(), headers={"content-type": "application/octet-stream"})
            assert opened.status_code == 201
            body = opened.json()
            mapping = {"group": "A", "stratum": "B", "events": "C", "total": "D"}
            confirmed = api.post(f"/imports/{body['import_id']}/snapshot",
                                 {"header_row": 1, "columns": mapping, "metadata": META, "confirmed": True})
            return body["view"]["suggestion"]["notes"], confirmed

        notes, bad = upload("A,East,1,210,2,448")
        assert any(n["code"] == "extra_fields" for n in notes)
        assert bad.status_code == 422 and bad.json()["error"]["details"][0]["cell"] == "E2"
        notes, good = upload('A,East,"1,210","2,448"')
        assert not notes and good.status_code == 201
        run = api.run(snapshot_id=good.json()["snapshot_id"], plan=custom_plan("A", "B").canonical(), mode="structured")
        assert run["result"]["verdict"]["claim"]["status"] == "supported"
        assert run["result"]["comparison"]["a"]["events"]["display"] == "1,218"


def test_precision_for_valid_extreme_counts_and_exact_zero_claim():
    data = make_dataset([(g, s, 1, n) for g, n in (("A", 999_999_999), ("B", 1_000_000_000)) for s in ("x", "y")])
    plan = custom_plan("A", "B", magnitude={"kind": "percentage_points", "value": "0", "comparator": "exact"})
    an = analyze(data, plan)
    assert an.baseline_gap == Fraction(1, 999_999_999 * 1_000_000_000)
    for stem in ("observed", "mix.equal", "mix.pooled", "bounds.lower"):
        assert an.facts[f"{stem}.a.rate"].display != an.facts[f"{stem}.b.rate"].display
        assert an.facts[f"{stem}.gap"].display == "+0.0000000000000001 pp"
    claim = an.verdict()["claim"]
    assert claim["status"] == "contradicted"
    assert claim["magnitude"]["actual_display"] == "0.0000000000000001 percentage points"
    assert not replay.verify(build_bundle(data, plan).files)[1]


def test_large_relative_change_still_has_a_supported_correction(tmp_path):
    table = ("group,stratum,events,total\nA,x,1000000000,1000000000\nA,y,1000000000,1000000000\n"
             "B,x,1,1000000000\nB,y,1,1000000000\n")
    with serve(tmp_path, live_enabled=False) as api:
        snap = api.snapshot(table)
        plan = custom_plan("A", "B", magnitude={"kind": "relative_percent", "value": "20"})
        run = api.run(snapshot_id=snap["snapshot_id"], plan=plan.canonical(), mode="structured")
        route = f"/runs/{run['run_id']}"
        body = {"expected_revision": run["revision"]}
        reply = api.post(route + "/repairs", body)
        assert reply.status_code == 200
        candidate = reply.json()["candidates"][0]
        assert candidate["edit"] == "remove_magnitude"
        assert api.post(route + "/recheck", {**body, "candidate_id": candidate["id"]}).json()["checked"]
        assert api.post(route + "/replay").json()["matched"]


@pytest.mark.parametrize("edit", ["duplicate", "scale", "clause_scale"])
def test_conflicting_facts_or_altered_units_fail_after_checksum_update(airlines, edit):
    plan = airline_plan()
    clauses = [c.dump() for c in candidates(airlines, analyze(airlines, plan))[0].clauses]
    files = build_bundle(airlines, plan, clauses=clauses).files.copy()
    assert not replay.verify(files)[1]
    name = "clauses.json" if edit == "clause_scale" else "facts.json"
    doc = json.loads(files[name])
    facts = doc["clauses"][0]["facts"] if edit == "clause_scale" else doc
    rate = next(f for f in facts if f["id"] == "observed.a.rate")
    if edit == "duplicate":
        facts.insert(0, {**rate, "numerator": "0", "display": "0.00%"})
    else:
        rate["scale"] = "1"
    files[name] = json.dumps(doc).encode()
    files["checksums.sha256"] = "".join(f"{sha256_hex(files[n])}  {n}\n" for n in sorted(files) if n != "checksums.sha256").encode()
    assert replay.verify(files)[1]


@pytest.mark.parametrize("reverse", [True, False])
def test_independent_three_stratum_boundary_and_fractional_witnesses(reverse):
    # Artificial proportions with unequal denominators and mixed directions.
    rows = [("A", "x", 901, 1000), ("A", "y", 1, 10), ("A", "z", 1, 20),
            ("B", "x", 17, 20), ("B", "y", 2, 10), ("B", "z", 101, 1000)]
    data = make_dataset(rows)
    plan = custom_plan("B", "A") if reverse else custom_plan("A", "B")
    sign = -1 if reverse else 1
    start = sign * (Fraction(903, 1030) - Fraction(120, 1030))
    gaps = [sign * Fraction(n, 1000) for n in (51, -100, -51)]
    end = sum(gaps) / 3
    threshold = start / (start - end)
    for delta in (-1, 0, 1):
        position = threshold + Fraction(delta, 10**16)
        spec = ScenarioSpec(kind="path", target="equal", position=Rational.of(position))
        result = analyze(data, plan, spec)
        assert result.facts["path.at.gap"].value == (1 - position) * start + position * end
        assert result.path["tipping"] == threshold
        assert not replay.verify(build_bundle(data, plan, spec).files)[1]
    floor = Fraction(1, 17)
    limits = analyze(data, plan, ScenarioSpec(kind="floor", minimum_share=Rational.of(floor))).bounds
    expected = [sum((1 - 2 * floor if j == i else floor) * g for j, g in enumerate(gaps)) for i in range(3)]
    for witness, gap in ((limits.lower, min(expected)), (limits.upper, max(expected))):
        assert witness.gap == gap
        assert sum(witness.weights.values()) == 1 and min(witness.weights.values()) >= floor
        assert sum(witness.weights[f"s{i:02d}"] * g for i, g in enumerate(gaps, 1)) == gap
