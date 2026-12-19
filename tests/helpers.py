from pathlib import Path

from rowproof.schemas import Plan

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def airline_plan(**changes) -> Plan:
    base = Plan(
        dataset_id="airlines", dimension="airline", group_a="America West", group_b="Alaska",
        metric="delay_rate", operator="lt", stratify_by="airport",
    )
    return base.replace(**changes) if changes else base


def berkeley_plan(**changes) -> Plan:
    base = Plan(
        dataset_id="admissions", dimension="group", group_a="Male", group_b="Female",
        metric="admission_rate", operator="gt", stratify_by="department",
    )
    return base.replace(**changes) if changes else base
