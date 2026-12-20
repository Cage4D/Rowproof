"""Independent hand checks. Run with python3 -B evaluation/blind/test_oracle.py."""

import unittest
from fractions import Fraction as F

from oracle import check

AIR = {"group_a": "America West", "group_b": "Alaska", "metric": "delay_rate", "operator": "lt", "scope": "overall"}
BUS = {"group_a": "WN", "group_b": "DL", "metric": "late_rate", "operator": "gt", "scope": "overall"}
ADM = {"group_a": "Male", "group_b": "Female", "metric": "admission_rate", "operator": "gt", "scope": "exists_shared"}
CAM = {"group_a": "A", "group_b": "B", "metric": "conversion_rate", "operator": "gt", "scope": "overall"}


def minimum(value):
    return {"kind": "percentage_points", "comparator": "at_least", "value": value, "reference": "group_b"}


class RawCountCheck(unittest.TestCase):
    def test_observed_pool_and_precise_thresholds(self):
        out = check("carriers", {**BUS, "magnitude": minimum("19.25")})
        self.assertEqual(F(out["gap"]), F(14574, 46322) - F(3394, 27792))
        self.assertEqual(out["verdict"], "supported")
        self.assertEqual(len(out["row_ids"]), 16)
        self.assertEqual(out["row_ids"], sorted(out["row_ids"]))
        self.assertIn("19.25022", out["detail"])
        self.assertEqual(check("carriers", {**BUS, "magnitude": minimum("19.2503")})["verdict"], "contradicted")
        self.assertEqual(check("campaign", {**CAM, "magnitude": minimum("48.4")})["verdict"], "contradicted")
        self.assertEqual(check("airlines", {**AIR, "magnitude": minimum("2.38")})["verdict"], "contradicted")
        self.assertEqual(check("airlines", {**AIR, "magnitude": minimum("2.37")})["verdict"], "supported")

    def test_threshold_equality_includes_endpoint(self):
        plan = {**CAM, "operator": "lt", "filters": [{"column": "audience", "op": "eq", "values": ["New"]}]}
        self.assertEqual(check("campaign", {**plan, "magnitude": minimum("5.00")})["verdict"], "supported")
        self.assertEqual(check("campaign", {**plan, "magnitude": minimum("5.0001")})["verdict"], "contradicted")

    def test_all_scopes_keep_separate_observed_populations(self):
        for scope in ("overall", "every_stratum", "exists_shared", "every_shared"):
            for op in ("gt", "lt"):
                result = check("campaign", {**CAM, "operator": op, "scope": scope})
                self.assertEqual(result["gap"], "29/60")
                self.assertEqual(result["verdict"] == "supported", (scope == "overall") == (op == "gt"))
                if "shared" in scope:
                    self.assertIn("-5 pp", result["detail"])
        self.assertEqual(check("airlines", {**AIR, "scope": "every_stratum", "operator": "gt"})["verdict"], "supported")
        self.assertEqual(check("admissions", {**ADM, "scope": "every_stratum", "operator": "lt"})["verdict"], "contradicted")
        self.assertEqual(check("carriers", {**BUS, "scope": "every_shared"})["verdict"], "supported")

    def test_complements_and_swapped_groups(self):
        for name, plan, complement in (("admissions", ADM, "rejection_rate"), ("campaign", CAM, "non_conversion_rate"),
                                       ("carriers", BUS, "on_time_rate"), ("airlines", AIR, "on_time_rate")):
            first = check(name, plan)
            op = "lt" if plan["operator"] == "gt" else "gt"
            for other in ({"metric": complement}, {"group_a": plan["group_b"], "group_b": plan["group_a"]}):
                second = check(name, {**plan, **other, "operator": op})
                self.assertEqual(F(first["gap"]), -F(second["gap"]))
                self.assertEqual(first["row_ids"], second["row_ids"])
                self.assertEqual(first["verdict"], second["verdict"])

    def test_omission_and_full_api_filter_agree(self):
        kept = ["SFO", "SAN", "PHX", "LAX"]
        api_plan = {**AIR, "schema_version": 2, "dimension": "airline", "dataset_id": "airlines", "stratify_by": "airport",
                    "minimum_share": None, "magnitude": None,
                    "filters": [{"column": "airport", "op": "in", "values": kept, "exclusion": "single_omission"}]}
        result = check("airlines", api_plan)
        self.assertEqual(result, check("airlines", {**AIR, "omit": "SEA"}))
        self.assertEqual(result["row_ids"], sorted(f"{airline}-{airport}" for airline in ["AK", "AW"] for airport in kept))
        self.assertEqual(F(result["gap"]), F(726, 6963) - F(196, 1629))
        carriers = check("carriers", {**BUS, "omit": "ATL"})
        self.assertEqual(F(carriers["gap"]), F(14574 - 390, 46322 - 1376) - F(3394 - 2530, 27792 - 21217))
        self.assertEqual(len(carriers["row_ids"]), 14)

    def test_two_minimum_shares_straddle_sign_change(self):
        lower = check("admissions", {**ADM, "floor": "0.08"})
        higher = check("admissions", {**ADM, "minimum_share": {"numerator": "9", "denominator": "100"}})
        self.assertEqual(lower["verdict"], "supported")
        self.assertEqual(higher["verdict"], "contradicted")
        self.assertEqual(lower["gap"], higher["gap"])
        self.assertEqual(higher, check("admissions", {**ADM, "floor": "9/100"}))
        self.assertEqual(check("airlines", {**AIR, "scope": "exists_shared", "floor": "3/25"})["verdict"], "contradicted")

    def test_boundary_tie_never_passes_a_strict_direction(self):
        # On a two-department slice the possible positive gap is largest when B receives exactly its floor.
        b, c = F(353, 560) - F(17, 25), F(120, 325) - F(202, 593)
        tie = c / (c - b)
        plan = {**ADM, "filters": [{"column": "department", "op": "in", "values": ["B", "C"]}]}
        for offset, expected in [(-1, "supported"), (0, "contradicted"), (1, "contradicted")]:
            result = check("admissions", {**plan, "floor": str(tie + F(offset, 10**28))})
            self.assertEqual(result["verdict"], expected)
            self.assertEqual(result["row_ids"], ["B-F", "B-M", "C-F", "C-M"])
        same = check("campaign", {**CAM, "scope": "every_shared", "operator": "lt", "floor": "1/2"})
        self.assertEqual(same["verdict"], "supported")

    def test_unknown_or_incoherent_plans_fail(self):
        for change in ({"metric": "total_flights"}, {"scope": "any"}, {"operator": "compare"}, {"group_b": "America West"},
                       {"group_a": "Other"}, {"dataset_id": "carriers"}, {"dimension": "airport"}, {"omit": "ATL"},
                       {"filters": [{"column": "airport", "op": "in", "values": []}]},
                       {"filters": [{"column": "airport", "op": "in", "values": ["SEA", "SEA"]}]},
                       {"filters": [{"column": "airport", "op": "in", "values": ["SEA"]}], "omit": "PHX"},
                       {"floor": "0.1"}, {"scope": "every_shared", "floor": "0.201"}, {"scope": "exists_shared", "floor": "-1/10"},
                       {"scope": "exists_shared", "minimum_share": {"numerator": "1", "denominator": "0"}},
                       {"scope": "every_stratum", "magnitude": minimum("2.5")}, {"magnitude": minimum("-0.01")},
                       {"magnitude": minimum(True)}, {"magnitude": {**minimum("0.2"), "reference": "group_a"}},
                       {"magnitude": {**minimum("0.5"), "kind": "relative_percent"}}, {"answer": "supported"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check("airlines", {**AIR, **change})
        with self.assertRaises(ValueError):
            check("../airlines", AIR)
        with self.assertRaises(ValueError):
            check("airlines", {})


if __name__ == "__main__":
    unittest.main()
