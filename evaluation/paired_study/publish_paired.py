"""Verify or refresh the answer-free Playwright data bundled with the results page."""

import argparse
import json

from paired_report import HERE, TOOLS, audit, require, summarize

PUBLIC = HERE.parents[1] / "apps/web/src/study/paired-report.json"


def project(data):
    rows = audit(data)
    summary = summarize(rows)
    require(summary["workflow_failures"] == 0 and summary["correct_pairs"] == len(rows),
            "The recorded comparison expects complete paired grades. Review changed outcomes before publishing.")
    # Never bundle the task key, codes, answers, enrollment cookies or individual study data.
    sessions = []
    for i, row in enumerate(rows, 1):
        session = {"run": i, **{key: row[key] for key in ("engine", "version", "width", "height", "path")}}
        for step in row["steps"]:
            session[step["tool"]] = {k: step[k] for k in ("correct", "sentence_ms", "end_ms")}
        sessions.append(session)
    for tool in TOOLS:
        # Each passed submission necessarily satisfies all four scoring checks.
        grade = summary[tool]
        grade["all_categories_correct"] = grade["correct_and_sourced"]
        grade["both_rates_correct"] = grade["correct_and_sourced"]
    return {
        "automated": True, "method": "Playwright, local API, scripted calculation versus Rowproof UI",
        "build": rows[0]["build"], "date": data["started"][:10], "summary": summary, "runs": sessions,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    report = project(json.loads((HERE / "results.json").read_text()))
    if parser.parse_args().write:
        PUBLIC.write_text(json.dumps(report, indent=2) + "\n")
    require(json.loads(PUBLIC.read_text()) == report, "Bundled browser report differs from the measured runs")
    print(len(report["runs"]), "paired browser sessions verified")
