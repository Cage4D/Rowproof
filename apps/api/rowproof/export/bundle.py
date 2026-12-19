"""Build the evidence ZIP. Identical inputs give identical bytes."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from ..canonical import digest, sha256_hex
from ..engine import ENGINE_VERSION
from ..engine.checks import Analysis, analyze, computation_digest, rational, resolve_scenario
from ..errors import unsupported
from ..registry import REGISTRY_REVISION, Dataset
from ..schemas import OBSERVED, Plan, ScenarioSpec
from . import replay
from .templates import README, report

REPLAY_SOURCE = Path(replay.__file__).read_bytes()


def _json(value: object) -> bytes:
    return (json.dumps(value, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def editorial_digest(revision: int, clauses: list[dict]) -> str:
    """Covers the typed meaning of checked wording, separately from the arithmetic."""
    bindings = [{"kind": c["kind"], "template_id": c["template_id"], "plan": c["plan"]} for c in clauses]
    return digest({"revision": revision, "clauses": bindings})


@dataclass(frozen=True)
class Bundle:
    filename: str
    files: dict[str, bytes]

    def zip_bytes(self) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(self.files):
                info = zipfile.ZipInfo(f"{self.filename.removesuffix('.zip')}/{name}", date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, self.files[name])
        return buffer.getvalue()


def build_bundle(dataset: Dataset, plan: Plan, spec: ScenarioSpec = OBSERVED, *, revision: int = 1,
                 clauses: list[dict] | None = None, trace: list[dict] | None = None, analysis: Analysis | None = None) -> Bundle:
    clauses = clauses or []
    resolved = resolve_scenario(dataset, plan, spec)
    an = analysis or analyze(dataset, plan, spec)
    if an.baseline_gap is None:
        raise unsupported("There is no overall result to export for this selection.", "baseline_undefined")
    digests = {
        "manifest_digest": dataset.manifest_digest,
        "analysis_digest": an.analysis_digest(),
        "computation_digest": computation_digest(dataset, plan, spec),
        "editorial_digest": editorial_digest(revision, clauses),
    }
    core = an.core()
    log = sorted(an.queries.log.values(), key=lambda q: q.query_id)
    files = {
        "manifest.json": _json({
            "bundle_version": replay.BUNDLE_VERSION, "engine_version": ENGINE_VERSION, "registry_revision": REGISTRY_REVISION,
            "revision": revision, "dataset": dataset.manifest.dump(), **digests,
        }),
        "data.csv": dataset.csv_bytes,
        "plan.json": _json(plan.canonical()),
        "scenario.json": _json({"spec": spec.model_dump(mode="json"), "effective_plan": resolved.plan.canonical(),
                                "floor": rational(an.floor or Fraction(0)), "view": resolved.view}),
        "facts.json": _json([f.dump() for f in an.facts]),
        # Only what the verifier rebuilds. The readable wording is in report.md.
        "checks.json": _json({"checks": core["checks"], "verdict": core["verdict"]}),
        "bounds.json": _json({"applicable": core["bounds"] is not None, "bounds": core["bounds"]}),
        "clauses.json": _json({"revision": revision, "clauses": clauses}),
        "queries.sql": "\n\n".join(f"-- {q.query_id}\n{q.sql};" for q in log).encode() + b"\n",
        "parameters.json": _json({q.query_id: list(q.params) for q in log}),
        "trace.json": _json(trace or []),
        "replay.py": REPLAY_SOURCE,
        "report.md": report(dataset, plan, spec, resolved, an, clauses, digests).encode("utf-8"),
        "README.txt": README.encode("utf-8"),
    }
    files["checksums.sha256"] = "".join(f"{sha256_hex(files[n])}  {n}\n" for n in sorted(files)).encode()
    return Bundle(f"rowproof-{dataset.id}-{digests['analysis_digest'][:12]}.zip", files)
