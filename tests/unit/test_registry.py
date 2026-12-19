import json
import shutil

import pytest
from helpers import DATA, airline_plan
from pydantic import ValidationError

from rowproof.errors import RowproofError
from rowproof.registry import Catalog, apply_change, validate_plan
from rowproof.schemas import Change, Filter, Plan, Rational


def test_bundled_datasets_load(catalog):
    assert catalog.unavailable == {}
    assert catalog.datasets["airlines"].manifest.represented_count == 11_000
    assert catalog.datasets["admissions"].manifest.represented_count == 4_526


@pytest.mark.parametrize("damage", ["csv", "manifest", "missing"])
def test_damaged_dataset_is_isolated(tmp_path, damage):
    shutil.copytree(DATA, tmp_path / "data")
    target = tmp_path / "data" / "airlines"
    if damage == "csv":
        text = (target / "data.csv").read_text()
        (target / "data.csv").write_text(text.replace("4840", "4848"))
    elif damage == "manifest":
        manifest = json.loads((target / "manifest.json").read_text())
        manifest["caveats"] = []
        (target / "manifest.json").write_text(json.dumps(manifest))
    else:
        (target / "data.csv").unlink()
    catalog = Catalog.load(tmp_path / "data")
    assert "airlines" in catalog.unavailable and "admissions" in catalog.datasets


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"group_b": "Delta"}, "unknown_group"),
        ({"metric": "profit"}, "unknown_metric"),
        ({"dimension": "airport"}, "unknown_column"),
        ({"metric": "delayed_count", "scope": "exists_shared", "minimum_share": Rational(numerator="0", denominator="1")}, "counts_not_weighted"),
        ({"filters": [Filter(column="airport", op="eq", values=["JFK"])]}, "unknown_category"),
        ({"filters": [Filter(column="airline", op="eq", values=["Alaska"])]}, "unknown_filter"),
        ({"scope": "exists_shared", "minimum_share": Rational(numerator="1", denominator="4")}, "infeasible_floor"),
    ],
)
def test_plan_rejected(airlines, changes, code):
    with pytest.raises(RowproofError) as caught:
        validate_plan(airline_plan(**changes), airlines)
    assert caught.value.code == code


@pytest.mark.parametrize(
    "raw",
    [
        {"scope": "exists_shared"},
        {"minimum_share": {"numerator": "1", "denominator": "20"}},
        {"group_b": "America West"},
        {"sql": "DROP TABLE airlines"},
        {"operator": "lte"},
        {"scope": "exists_shared", "minimum_share": {"numerator": "-1", "denominator": "20"}},
        {"magnitude": {"kind": "relative_percent", "value": "20"}, "scope": "every_stratum"},
    ],
)
def test_malformed_plan_never_validates(raw):
    with pytest.raises(ValidationError):
        Plan.model_validate({**airline_plan().canonical(), **raw})


def test_selecting_every_level_is_no_filter(airlines):
    every = [c.value for c in airlines.manifest.stratum.categories]
    plan = validate_plan(airline_plan(filters=[Filter(column="airport", op="in", values=every[::-1])]), airlines)
    assert plan == airline_plan()


def test_change_will_not_silently_drop_a_magnitude(airlines):
    plan = airline_plan(magnitude={"kind": "relative_percent", "value": "20"})
    with pytest.raises(RowproofError) as caught:
        apply_change(airlines, plan, Change(scope="exists_shared"))
    assert caught.value.code == "magnitude_would_be_dropped"
    assert apply_change(airlines, plan, Change(scope="exists_shared", drop_magnitude=True)).magnitude is None


def test_floor_change_needs_a_shared_question(airlines):
    with pytest.raises(RowproofError) as caught:
        apply_change(airlines, airline_plan(), Change(minimum_share=Rational(numerator="1", denominator="10")))
    assert caught.value.code == "floor_without_mix"
