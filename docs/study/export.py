"""Local operator export. No network and no changes to the study database."""

import argparse
import csv
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from rowproof.config import Settings
from rowproof.study import DAYS, database
from rowproof.study_reports import expire

TEMPLATE = Path(__file__).with_name("user-study.csv")


def _yes(value):
    return "" if value is None else "yes" if value else "no"


def rows(state_dir, build):
    if not re.fullmatch("[0-9a-f]{16}", build):
        raise ValueError("Use the 16-character build fingerprint on the results page")
    uri = database(state_dir).resolve().as_uri() + "?mode=ro"
    people = []
    now = time.time()
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for record, in db.execute("SELECT record FROM study WHERE build=? AND joined>? ORDER BY owner",
                                  (build, now - DAYS * 86400)):
            person = json.loads(record)
            expire(person, now)
            if any("started" in trial for trial in person["trials"]):
                raise ValueError("A timed task is still open. Export when it ends.")
            if person["trials"]:
                people.append(person)
    if not people:
        raise ValueError("This build has no unexpired, consented attempts. Check the build and state directory.")
    for number, person in enumerate(people, start=1):
        for trial in person["trials"]:
            yield [number, person["role"], build, trial["task"], trial["tool"], trial["order"], trial["seconds"],
                   _yes(trial["completed"]), _yes(trial["correct"]), _yes(trial["source_resolves"]),
                   trial["error_code"], trial.get("confidence"), _yes(trial.get("assisted"))]


def export(state_dir, build, output):
    attempts = list(rows(state_dir, build))
    with output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(TEMPLATE.read_text(encoding="utf-8").strip().split(","))
        writer.writerows(attempts)
    return len(attempts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Settings.from_env().state_dir)
    parser.add_argument("--build", required=True, help="Fingerprint displayed by /study/results")
    parser.add_argument("--out", required=True, type=Path, help="New private CSV file outside version control")
    args = parser.parse_args()
    try:
        print(f"Wrote {export(args.state_dir, args.build, args.out)} private attempt rows.")
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))
