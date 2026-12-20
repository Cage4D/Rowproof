"""Score a second, single-key fixed-rule sample after fixes. No model calls."""

import hashlib
import json
import sys
from pathlib import Path

from score import HERE, check, fields, grade, load, summary


def inputs():
    path = HERE / "transfer.json"
    if hashlib.sha256(path.read_bytes()).hexdigest() != "81528003466f7c119db01e5875cd7aec3e29f65cfb5292dbd00933d5f41b52f7":
        raise ValueError("Changed requests")
    questions = load(path)
    for case in questions:
        key = fields(case["expected"])
        if "action" not in key:
            calc = check(case["dataset"], {k: v for k, v in key.items() if k != "verdict"})
            if calc["verdict"] != key["verdict"]:
                raise ValueError("Disputed verdict " + case["id"])
            case["calculation"] = calc
    return questions


def score(report):
    questions = inputs()
    roles = {c["id"]: "stop" if "action" in c["expected"] else "follow_up" if "base" in c else "initial" for c in questions}
    if report["mode"] != "fixed" or report["sent"] or report["fixture"] != "transfer.json":
        raise ValueError("Expected fixed-rule observations")
    for c, row in zip(questions, report["records"], strict=True):
        if c["id"] != row["id"] or row["arm"] != "fixed":
            raise ValueError("Wrong request")
        row["grade"] = grade(c, row)
    return summary(report["records"], roles)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        from capture import Settings, capture

        out = Path(sys.argv[1])
        queries = [{k: v for k, v in c.items() if k not in ("expected", "calculation")} for c in inputs()]
        result = capture(Settings(live_enabled=False), queries, out)
        result.update(fixture="transfer.json")
        out.write_text(json.dumps(result, indent=1) + "\n")
    else:
        result = load(HERE / "transfer-results.json")
    print(json.dumps(score(result), indent=2))
