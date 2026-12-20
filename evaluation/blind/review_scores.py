"""Report both the preregistered grade and the single-value filter correction."""

from __future__ import annotations

import copy
import json

from score import HERE, load, rescore
from transfer import score


def normalize(raw):
    """An equality predicate on one value selects the same rows as IN [value]."""
    result = copy.deepcopy(raw)
    converted = []
    for row in result["records"]:
        selection = row.get("selection", {})
        if selection.get("plan") and row.get("options"):
            if selection["plan"] != row["options"][0]:
                raise ValueError("Selection was not the first offer")
            # Retain exact equality between the option and its selected copy.
            row["options"][0] = selection["plan"]
        for answer in (row, selection):
            plan = answer.get("plan") or {}
            for f in plan.get("filters", []):
                if f["op"] == "eq" and len(f["values"]) == 1:
                    f["op"] = "in"
                    converted.append([row["id"], row["arm"], "automatic" if answer is row else "first option"])
    return result, converted


def review():
    output = {}
    for name, calculate in (("observations", rescore), ("regression", rescore), ("transfer-results", score)):
        raw = load(HERE / (name + ".json"))
        corrected, edits = normalize(raw)
        original, revised = calculate(raw), calculate(corrected)
        output[name] = {"edits": edits, "original": original, "corrected": revised}
    return output


if __name__ == "__main__":
    print(json.dumps(review(), indent=2))
