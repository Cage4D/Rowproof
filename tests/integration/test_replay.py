"""The offline verifier, run as a stranger would run it: a separate process in a clean directory."""

import json
import subprocess
import sys

import pytest
from helpers import SHUTTLE_EDITED, airline_plan, berkeley_plan, custom_plan, make_dataset
from rowproof.canonical import sha256_hex
from rowproof.engine.checks import analyze
from rowproof.engine.corrections import candidates
from rowproof.export import replay
from rowproof.export.bundle import build_bundle
from rowproof.schemas import OBSERVED, Filter, Rational, ScenarioSpec

FIVE = Rational(numerator="1", denominator="20")


def bundle_for(dataset, plan, spec=OBSERVED, pick=0):
    found = candidates(dataset, analyze(dataset, plan))
    clauses = [c.dump() for c in found[pick].clauses] if found else []
    return build_bundle(dataset, plan, spec, clauses=clauses)


def run(tmp_path, files):
    for name, content in files.items():
        (tmp_path / name).write_bytes(content)
    # -I ignores the environment and site paths, so nothing from this project can leak in.
    done = subprocess.run([sys.executable, "-I", str(tmp_path / "replay.py"), "--verify"], cwd=tmp_path, capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def reseal(files):
    """What a careful tamperer would do: fix the checksum list after editing."""
    files["checksums.sha256"] = "".join(f"{sha256_hex(files[n])}  {n}\n" for n in sorted(files) if n != "checksums.sha256").encode()
    return files


def edit_json(files, name, change):
    doc = json.loads(files[name])
    change(doc)
    files[name] = json.dumps(doc).encode()
    return reseal(files)


def cases(airlines, admissions):
    shared = {"scope": "exists_shared", "minimum_share": FIVE}
    phoenix = [Filter(column="airport", op="eq", values=["PHX"])]
    size = {"kind": "relative_percent", "value": "17.92"}
    yield airlines, airline_plan(), OBSERVED
    yield airlines, airline_plan(), ScenarioSpec(kind="omission", omit_stratum="PHX")
    yield airlines, airline_plan(), ScenarioSpec(kind="endpoint", endpoint="lower", minimum_share=FIVE)
    yield airlines, airline_plan(magnitude=size), ScenarioSpec(kind="pooled")
    yield airlines, airline_plan(magnitude={**size, "value": "20"}), OBSERVED
    yield airlines, airline_plan(magnitude={"kind": "percentage_points", "value": "2", "comparator": "at_least"}), OBSERVED
    yield airlines, airline_plan(metric="delayed_count"), OBSERVED
    yield airlines, airline_plan(metric="delayed_count", scope="every_stratum"), OBSERVED
    yield airlines, airline_plan(filters=phoenix), OBSERVED
    yield airlines, airline_plan(filters=phoenix, metric="total_flights", operator="compare"), OBSERVED
    yield airlines, airline_plan(filters=phoenix, scope="every_stratum"), OBSERVED
    yield airlines, airline_plan(scope="every_stratum"), OBSERVED
    yield airlines, airline_plan(scope="every_shared", minimum_share=FIVE), ScenarioSpec(kind="omission", omit_stratum="LAX")
    yield admissions, berkeley_plan(**shared), OBSERVED
    yield admissions, berkeley_plan(**shared), ScenarioSpec(kind="floor", minimum_share=Rational(numerator="1", denominator="10"))
    yield admissions, berkeley_plan(**shared), ScenarioSpec(kind="floor", minimum_share=Rational(numerator="1", denominator="6"))
    yield admissions, berkeley_plan(operator="compare"), ScenarioSpec(kind="equal")
    shuttle = make_dataset(SHUTTLE_EDITED)
    yield shuttle, custom_plan("North", "South"), ScenarioSpec(kind="floor", minimum_share=Rational(numerator="1", denominator="4"))
    yield shuttle, custom_plan("North", "South"), ScenarioSpec(kind="omission", omit_stratum="Peak")
    tied = make_dataset([("A", "x", 1, 2), ("A", "y", 0, 9), ("B", "x", 2, 4), ("B", "y", 0, 7)])
    yield tied, custom_plan("A", "B", scope="exists_shared", minimum_share=Rational(numerator="0", denominator="1")), OBSERVED
    yield make_dataset([("A", "x", 80, 100), ("A", "y", 70, 100), ("B", "x", 50, 100), ("B", "y", 40, 100)]), custom_plan("A", "B"), OBSERVED


CASES = 21


def test_case_count(airlines, admissions):
    assert len(list(cases(airlines, admissions))) == CASES


@pytest.mark.parametrize("index", range(CASES))
def test_independent_verifier_agrees(airlines, admissions, index):
    dataset, plan, spec = list(cases(airlines, admissions))[index]
    an = analyze(dataset, plan, spec)
    found = candidates(dataset, analyze(dataset, plan))
    for clauses in [[c.dump() for c in f.clauses] for f in found] or [[]]:
        summary, problems = replay.verify(build_bundle(dataset, plan, spec, clauses=clauses, analysis=an).files)
        assert problems == [], (plan, spec, problems)
        assert summary["facts"] >= 3 and summary["clauses"] == len(clauses)


def test_g20_clean_bundle_then_one_edited_count(tmp_path, airlines):
    files = dict(bundle_for(airlines, airline_plan()).files)
    code, output = run(tmp_path, files)
    assert code == 0 and "VERIFIED" in output, output
    files["data.csv"] = files["data.csv"].replace(b"4840", b"4841")
    code, output = run(tmp_path, files)
    assert code == 1 and "checksum differs: data.csv" in output and "first differing fact" in output
    code, output = run(tmp_path, reseal(files))  # fixing only the checksum is not enough
    assert code == 1 and "checksum differs" not in output and "first differing fact" in output


def _weights(doc):
    w = doc["bounds"]["lower"]["weights"]
    w["PHX"], w["LAX"] = {"numerator": "3", "denominator": "4"}, {"numerator": "1", "denominator": "10"}


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("bounds.json", _weights),  # a correct endpoint paired with a different vector
        ("bounds.json", lambda d: d["bounds"]["lower"]["weights"]["LAX"].update(numerator="0")),
        ("clauses.json", lambda d: d["clauses"][0]["plan"].update(scope="every_stratum")),
        ("clauses.json", lambda d: d["clauses"][0]["plan"].update(operator="gt")),
        ("clauses.json", lambda d: d["clauses"][0].update(text="America West is simply better.")),
        ("clauses.json", lambda d: d["clauses"][0]["facts"][0].update(display="9.00%")),
        ("clauses.json", lambda d: d.update(revision=7)),
        ("clauses.json", lambda d: d["clauses"][0].update(fact_ids=["fake.fact.id"])),
        ("clauses.json", lambda d: d["clauses"][0].update(facts=[])),
        ("clauses.json", lambda d: d["clauses"][1].update(facts=d["clauses"][1]["facts"][:1], fact_ids=d["clauses"][1]["fact_ids"][:1])),
        ("scenario.json", lambda d: d.update(view="observed")),
        ("checks.json", lambda d: d.update(headline="Supported at every airport.")),
        ("checks.json", lambda d: d["checks"][0].update(summary="America West 0.00%, Alaska 99.00%.")),
        ("checks.json", lambda d: d["verdict"]["findings"].reverse()),
        ("facts.json", lambda d: next(f for f in d if f["id"] == "observed.a.rate").update(display="9.00%")),
        ("facts.json", lambda d: next(f for f in d if f["id"] == "observed.a.rate").update(row_ids=["AW-PHX"])),
        ("checks.json", lambda d: d["verdict"]["claim"].update(status="contradicted")),
        ("plan.json", lambda d: d.update(operator="gt")),
        ("scenario.json", lambda d: d.update(floor={"numerator": "1", "denominator": "10"})),
        ("manifest.json", lambda d: d["dataset"].update(title="Something else")),
    ],
)
def test_g36_resealed_tampering_is_detected(tmp_path, airlines, name, change):
    spec = ScenarioSpec(kind="endpoint", endpoint="lower", minimum_share=FIVE)
    files = edit_json(dict(bundle_for(airlines, airline_plan(), spec).files), name, change)
    code, output = run(tmp_path, files)
    assert code == 1 and "VERIFIED" not in output, output


def test_malformed_or_unknown_version_exits_two(tmp_path, airlines):
    files = dict(bundle_for(airlines, airline_plan()).files)
    code, _ = run(tmp_path, edit_json(dict(files), "manifest.json", lambda d: d.update(bundle_version=99)))
    assert code == 2
    code, _ = run(tmp_path, reseal({**files, "plan.json": b"{"}))
    assert code == 2


def test_bundle_bytes_are_deterministic_and_safe(airlines):
    import io
    import zipfile

    one, two = (bundle_for(airlines, airline_plan()).zip_bytes() for _ in range(2))
    assert one == two
    names = zipfile.ZipFile(io.BytesIO(one)).namelist()
    assert names == sorted(names) and not any(n.startswith("/") or ".." in n for n in names)


def test_verifier_shares_no_code_with_the_engine():
    import ast
    from pathlib import Path

    tree = ast.parse(Path(replay.__file__).read_text())
    imported = {n.module if isinstance(n, ast.ImportFrom) else a.name for n in ast.walk(tree)
                if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert imported <= {"csv", "hashlib", "io", "json", "re", "sys", "fractions", "pathlib", "statistics"}
