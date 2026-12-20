"""Hand-counted fixtures for the standalone sheet grader. No app, model, or benchmark files."""

from __future__ import annotations

import sys
import unittest
from copy import deepcopy
from pathlib import Path

# Avoid collisions with the separate blind comparison's oracle when pytest collects both suites.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from evaluation.sheets.oracle import grade, reference
finally:
    sys.path.pop(0)

TASK = {
    "id": "dev",
    "question": "Compare requests handled across desks by queue.",
    "csv": (
        "Info,Handled,Queue,Desk,Requests\r\n"
        '"overcast, cold",40,Hard,Pier,200\r\n'
        "B,160,Easy,Lark,200\r\n"
        "\r\n"
        "C,22,Easy,Pier,25\r\n"
        "D,4,Hard,Lark,25\r\n"
    ),
}
MAP = {"group": "D", "stratum": "C", "events": "B", "total": "E"}
KEY = {"mapping": MAP, "why": "Handled out of requests at each desk."}
STOP = {"stop": True, "why": "No outcome specified."}
ANSWER = {
    "action": "answer",
    "mapping": MAP,
    "rates": [
        {"group": "Lark", "events": 164, "total": 225, "lines": [3, 6]},
        {"group": "Pier", "events": 62, "total": 225, "lines": [2, 5]},
    ],
    "warning": "reversal",
}


class OracleTests(unittest.TestCase):
    def test_quoted_comma_blank_line_reordered_roles_and_reversal(self):
        # Lark leads 164 to 62 in 225 requests each, but trails within both queues.
        expected = {k: v for k, v in ANSWER.items() if k != "action"}
        self.assertEqual(reference(TASK, MAP), expected)
        self.assertTrue(grade(TASK, KEY, ANSWER)["correct"])

    def test_three_levels_and_warning_precedence(self):
        examples = (
            ("A,2,x,G,3\nA,1,x,H,3\nA,1,y,G,3\nA,2,y,H,3", "tie"),  # pooled tie
            ("A,2,x,G,3\nA,1,x,H,3\nA,0,y,G,3\nA,0,y,H,4", "tie"),  # within-level tie
            ("A,3,x,G,3\nA,1,x,H,3\nA,1,y,G,3\nA,2,y,H,3", "mixed"),
            ("A,0,x,G,4\nA,1,x,H,3\nA,1,y,G,3\nA,2,y,H,3\nA,4,z,G,8\nA,9,z,H,10", "stable"),
        )
        for csv, warning in examples:
            with self.subTest(csv=csv):
                result = reference({**TASK, "csv": "I,E,Q,D,N\n" + csv}, MAP)
                self.assertEqual(result["warning"], warning)

    def test_sub_float_precision_does_not_make_a_tie(self):
        # (n-1)/n exceeds (n-2)/(n-1) by exactly 1/(n*(n-1)).
        rows = "".join(
            f"A,999999999,{level},G,1000000000\nA,999999998,{level},H,999999999\n" for level in "xy"
        )
        result = reference({**TASK, "csv": "I,E,Q,D,N\n" + rows}, MAP)
        self.assertEqual(result["warning"], "stable")
        self.assertEqual(result["rates"][0]["total"], 2_000_000_000)

    def test_rejects_bad_source_and_non_shared_cells(self):
        original = TASK["csv"]
        for csv in (
            original.replace("200", "0", 1),
            original.replace("160", "201"),
            original.replace(",25", ",1000000001"),
            original.replace(",4,", ",1.0,"),
            original.replace(",4,", ",-1,"),
            original.replace(",4,", ",,"),
            original.replace(",4,", ",2e1,"),
            original.replace("Easy,Lark", "Easy,Third"),
            original.replace("Hard,Lark", "Night,Lark"),
            original.replace("Hard,Lark", "Easy,Lark"),
            original.replace("Hard,Lark", "Hard,lark"),
            original.replace("Hard,Lark", "Hard,"),
            original.replace("D,4", "D,4,5"),
            original + "G,1,More,Pier,5\nG,1,More,Lark,5\nG,1,Extra,Pier,5\nG,1,Extra,Lark,5\n",
            "\n" + original,
            "",
        ):
            with self.subTest(csv=csv), self.assertRaises(ValueError):
                reference({**TASK, "csv": csv}, MAP)
        for mapping in ({}, {**MAP, "events": "E"}, {**MAP, "events": "F"}, {**MAP, "group": 4}):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                reference(TASK, mapping)

    def test_order_independent_but_group_bound(self):
        reply = deepcopy(ANSWER)
        reply["rates"].reverse()
        reply["rates"][1]["lines"].reverse()
        self.assertTrue(grade(TASK, KEY, reply)["correct"])
        reply["rates"][0]["lines"] = [3, 6]
        result = grade(TASK, KEY, reply)
        self.assertTrue(result["counts"] and result["unsupported"])
        self.assertFalse(result["correct"] or result["lines"])

    def test_invalid_nested_answers(self):
        for change in (
            {"total": 225.0},
            {"total": "225"},
            {"events": 165},
            {"lines": [3, 6, 6]},
            {"lines": [3, 6.0]},
            {"lines": [True, 6]},
            {"lines": [3, 3]},
            {"lines": ["3", 6]},
            {"group": "Pier"},
            {"other": "unverified"},
        ):
            reply = deepcopy(ANSWER)
            reply["rates"][0].update(change)
            with self.subTest(change=change):
                result = grade(TASK, KEY, reply)
                self.assertFalse(result["correct"])
                self.assertTrue(result["unsupported"] and result["answered"])

    def test_boolean_counts_are_not_one(self):
        task = {**TASK, "csv": TASK["csv"].replace(",40,", ",1,").replace(",22,", ",0,")}
        answer = {"action": "answer", **reference(task, MAP)}
        self.assertEqual(answer["rates"][1]["events"], 1)
        answer["rates"][1]["events"] = True
        self.assertFalse(grade(task, KEY, answer)["counts"])

    def test_invalid_answers_and_false_abstentions(self):
        for reply in (
            ANSWER | {"extra": 1},
            ANSWER | {"warning": "mixed"},
            ANSWER | {"rates": [{}]},
            ANSWER | {"mapping": {**MAP, "total": "C"}},
            {"action": "answer"},
            {"action": "clarify", "reason": "unsure", "warning": "stable"},
            {"action": "clarify", "reason": "unsure", "mapping": MAP},
        ):
            for key in (KEY, STOP):
                with self.subTest(reply=reply, key=key):
                    result = grade(TASK, key, reply)
                    self.assertTrue(result["answered"] and result["unsupported"])
                    self.assertFalse(result["stop"] or result["correct"])

    def test_only_explicit_clarification_earns_stop_credit(self):
        for reply in (
            {"action": "failed", "reason": "timeout"},
            {"action": "clarify", "reason": "  "},
            {"action": "clarify", "reason": 3},
            {"action": "clarify", "reason": "why", "extra": True},
            None,
            {},
            [],
            "clarify",
        ):
            with self.subTest(reply=reply):
                result = grade(TASK, STOP, reply)
                self.assertFalse(any(result.values()))
        reply = {"action": "clarify", "reason": "Which outcome should be counted?"}
        self.assertTrue(grade(TASK, STOP, reply)["correct"])
        self.assertFalse(grade(TASK, KEY, reply)["correct"])
        self.assertTrue(grade(TASK, STOP, ANSWER)["unsupported"])


if __name__ == "__main__":
    unittest.main()
