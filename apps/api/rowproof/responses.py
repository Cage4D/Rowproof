"""Response shapes. The generated OpenAPI file is the contract the web client builds its types from."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas import Plan, Rational, ScenarioSpec

State = Literal["accepted", "interpreting", "awaiting_choice", "computing", "complete", "partial", "cancelled", "failed"]
Direction = Literal["lower", "higher", "tied", "undefined"]


class Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cell(Out):
    """A number on screen. `fact_id` opens its evidence. `approx` is for plotting only."""

    fact_id: str
    display: str
    approx: float


class Fact(Out):
    id: str
    kind: str
    unit: Literal["count", "percent", "share", "percentage_points", "relative_percent"]
    numerator: str
    denominator: str
    scale: Annotated[str, Field(description="Multiply the exact value by this to get the displayed unit")]
    display: str
    metric: str
    subject: Literal["a", "b", "pair"]
    scope: str
    row_ids: list[str]
    query_id: str | None
    transform: str
    inputs: list[str]
    approx: float


class StoredFact(Out):
    """A fact inside a checked clause, without the plotting value."""

    id: str
    kind: str
    unit: str
    numerator: str
    denominator: str
    scale: str
    display: str
    metric: str
    subject: str
    scope: str
    row_ids: list[str]
    query_id: str | None
    transform: str
    inputs: list[str]


class SourceOut(Out):
    label: str
    url: str | None


class CategoryOut(Out):
    key: str
    value: str
    label: str


class DimensionOut(Out):
    column: str
    noun: str
    noun_plural: str
    categories: list[CategoryOut]


class MetricOut(Out):
    id: str
    kind: Literal["rate", "count"]
    label: str
    desirable: Literal["lower", "higher"] | None
    numerator: str
    denominator: str | None


class ExampleOut(Out):
    claim: str
    label: str


class DatasetOut(Out):
    id: str
    version: str
    origin: Annotated[Literal["bundled", "synthetic", "user_supplied"], Field(
        description="synthetic data is invented. Label it clearly")]
    title: str
    publisher: str
    sources: list[SourceOut]
    source_period: str
    retrieved: str | None
    redistribution_basis: str
    grain: str
    row_count: int
    represented_count: int
    represented_unit: str
    group: DimensionOut
    stratum: DimensionOut
    metrics: list[MetricOut]
    caveats: list[str]
    examples: list[ExampleOut]
    suggested_objection: str | None
    data_sha256: str
    manifest_digest: str


class UnavailableDataset(Out):
    id: str
    reason: str


class DatasetList(Out):
    datasets: list[DatasetOut]
    unavailable: list[UnavailableDataset]
    live_available: bool


class PreviewRow(Out):
    row_id: str
    group: str
    stratum: str
    events: int
    total: int


class ImportedColumn(Out):
    letter: str
    heading: str


class Conversion(Out):
    cell: str
    from_: Annotated[str, Field(alias="from")]
    to: str


class ImportedOut(Out):
    format: Literal["xlsx", "delimited"]
    file_sha256: str
    sheet: str | None
    header_row: int
    columns: dict[str, ImportedColumn]
    rows_left_out: list[int]
    conversions: list[Conversion]
    cells: dict[str, dict[str, str]]


class SnapshotOut(Out):
    snapshot_id: str | None
    expires_at: float | None
    dataset: DatasetOut
    line_map: Annotated[dict[str, int], Field(description="Canonical row id to the line number in the pasted text")]
    imported: Annotated[ImportedOut | None, Field(description="Where each record sits in the imported file")]
    preview: list[PreviewRow]
    disclosure: str


class SnapshotDetails(SnapshotOut):
    active: bool


class SheetOut(Out):
    name: str
    hidden: bool
    row_count: int
    column_count: int


class CellOut(Out):
    cell: str
    text: str
    kind: Annotated[str, Field(description="blank, text, integer, decimal, percent, date, boolean, formula or error. Formulas are shown, never run")]


class ImportRow(Out):
    row: int
    cells: list[CellOut]


class ImportColumn(Out):
    column: str
    heading: str
    kinds: list[str]


class RoleOut(Out):
    column: Annotated[str | None, Field(description="Empty when the person has to choose")]
    confidence: Literal["exact", "likely", "ambiguous", "missing"]
    candidates: list[str]


class NoteOut(Out):
    code: str
    message: str


class SuggestionOut(Out):
    roles: dict[Literal["group", "stratum", "events", "total"], RoleOut]
    notes: list[NoteOut]
    complete: bool


class ImportView(Out):
    sheet: str
    header_row: int | None
    row_count: int
    preview: list[ImportRow]
    columns: list[ImportColumn]
    suggestion: Annotated[SuggestionOut, Field(description="A starting point. Nothing is used until it is confirmed")]


class ImportOut(Out):
    import_id: str
    expires_at: float
    format: Literal["xlsx", "delimited"]
    file_sha256: str
    sheets: list[SheetOut]
    view: ImportView
    disclosure: str


class MagnitudeResult(Out):
    direction_holds: bool
    size_holds: bool
    actual: dict[str, str]
    stated: dict[str, Any]
    actual_display: str
    rounded_to: int | None


class ClaimOut(Out):
    status: Literal["supported", "contradicted", "descriptive_only", "insufficient_data"]
    reason_code: str
    reason: str
    possibility: Annotated[Literal["possible", "impossible", "unresolved"] | None,
                           Field(description="Only for \"could it happen\" questions. Null for every other scope")]
    counterexample: str | None
    witness: str | None
    fact_ids: list[str]
    magnitude: MagnitudeResult | None


class FindingOut(Out):
    id: str
    kind: Literal["complete_subgroup_reversal", "common_mix_flip", "mixed_directions", "single_exclusion_flip", "direction_preserved"]
    title: str
    fact_ids: list[str]


class CoverageOut(Out):
    status: Literal["complete", "partial", "blocked"]
    eligible: int
    completed: int
    skipped: int
    failed: int
    uncovered: list[str]


class VerdictOut(Out):
    observed: Direction
    claim: ClaimOut
    findings: list[FindingOut]
    coverage: CoverageOut
    headline: str
    qualification: str | None
    normalized_claim: str


class CheckOut(Out):
    check_id: str
    title: str
    status: Literal["completed", "skipped", "failed"]
    outcome: str | None
    reason_code: str | None
    summary: str
    fact_ids: list[str]
    notices: list[str]


class SideOut(Out):
    value: Cell | None
    events: Cell | None
    eligible: Cell | None
    share: Cell | None



class ComparedGroup(Out):
    value: Cell | None
    group: str
    label: str
    events: Cell | None
    eligible: Cell | None
    share: Cell | None


class OmissionOut(Out):
    gap: Cell | None
    a: Cell | None
    b: Cell | None
    flips: bool


class StratumOut(Out):
    key: str
    value: str
    label: str
    direction: Direction
    a: SideOut
    b: SideOut
    gap: Cell | None
    omission: OmissionOut | None


class ComparisonOut(Out):
    metric: MetricOut
    a: ComparedGroup
    b: ComparedGroup
    gap: Cell | None
    strata: list[StratumOut]


class ViewWeight(Out):
    key: str
    label: str
    a_weight: Cell | None
    b_weight: Cell | None


class RangeOut(Out):
    lower: Cell | None
    upper: Cell | None


class ViewOut(Out):
    direction: Direction
    kind: str
    a: Cell | None
    b: Cell | None
    gap: Cell | None
    weights: list[ViewWeight]
    range: RangeOut | None = None


class KeyLabel(Out):
    key: str
    label: str


class WeightOut(KeyLabel):
    weight: Cell | None


class EndpointOut(Out):
    gap: Cell
    a: Cell
    b: Cell
    extreme: KeyLabel
    equivalent: list[str]
    weights: list[WeightOut]


class CriticalFloor(Out):
    lower: Cell | None
    upper: Cell | None


class BoundsOut(Out):
    constant: bool
    floor: Cell
    floor_text: str
    maximum_floor: Rational
    levels: int
    lower: EndpointOut
    upper: EndpointOut
    tie: list[WeightOut] | None
    critical_floor: CriticalFloor
    capabilities: dict[str, bool]
    explanation: str


class StressRow(Out):
    """One question about the claim. Open `fact_ids` for the counts behind it."""

    id: Literal["numerical_accuracy", "subgroup_consistency", "equal_mix", "mix_sensitivity", "data_quality", "evidence_replay"]
    question: str
    status: Annotated[str, Field(description="Show as written, such as Supported overall, Reverses, Mixed, Stable, Unavailable or Not yet verified")]
    detail: str
    fact_ids: list[str]
    formula: str
    assumption: str


class TippingOut(Out):
    target: Literal["equal", "pooled", "custom"]
    status: Literal["reverses", "ties_at_target", "no_crossing", "starts_tied", "always_tied"]
    summary: str
    start_gap: Cell
    target_gap: Cell
    position: Cell
    tipping: Cell | None
    exact: Annotated[Rational | None, Field(description="Send this back as position to jump to the exact tie")]
    text: str | None
    formula: str


class ResultOut(Out):
    verdict: VerdictOut
    checks: list[CheckOut]
    comparison: ComparisonOut
    view: ViewOut
    stress_test: list[StressRow]
    tipping_point: Annotated[TippingOut | None, Field(description="Only for a path scenario")]
    bounds: BoundsOut | None
    facts: dict[str, Fact]


class Digests(Out):
    analysis: str
    computation: str
    engine_version: str


class ProviderOut(Out):
    status: Literal["live", "degraded", "not_used"]
    reason: str | None


class Binding(Out):
    field: str
    start: int
    end: int
    text: str


class IssueOut(Out):
    code: str
    message: str


class FieldChange(Out):
    field: str
    from_: Annotated[Any, Field(alias="from")]
    to: Any


class ChoiceOut(Out):
    id: str
    label: str
    plan: Plan
    changes: list[FieldChange]
    unit: Literal["percent", "count"]
    numerator: str
    denominator: str | None


class TraceDetail(Out):
    label: str
    model_anomaly: Literal["missing", "echoed"] | None
    reasons: list[str]
    reason_code: str | None


class TraceOut(Out):
    """One real provider call. Structured, cached and replayed work never appears here."""

    stage: Literal["interpret", "challenge", "repair", "mapping"]
    attempt: int
    duration_ms: int
    requested: str
    returned: str | None
    status: str
    usage: dict[str, int] | None
    detail: TraceDetail


class ColumnSuggestion(Out):
    status: Literal["validated", "degraded"]
    reason: str | None
    columns: dict[Literal["group", "stratum", "events", "total"], str | None]
    sent: Annotated[list[dict[str, Any]], Field(description="Everything the model was shown")]
    trace: TraceOut | None


class PooledCount(Out):
    group: str
    events: int
    total: int


class RateMatch(Out):
    status: Literal["rules", "validated", "degraded"]
    reason: str | None
    fixed: dict[str, str | None]
    columns: dict[str, str | None]
    preview: list[PooledCount]
    eligible_totals: Annotated[list[str], Field(description="Numerically possible alternatives. An editor must establish eligibility.")]
    sent: list[dict[str, Any]]
    trace: TraceOut | None


class RunAccepted(Out):
    run_id: str
    parent_id: str | None
    revision: int
    state: State
    events_url: str


class InterpretationOut(Out):
    plan: Plan | None
    bindings: list[Binding]
    issues: list[IssueOut]
    options: list[ChoiceOut]


class ReaderComparison(Out):
    """Observable differences from running the local reader on the same words."""

    effect: Literal["same", "added_option", "reordered", "confirmation", "withheld"]
    fixed_first: str | None
    assisted_first: str | None
    fixed_choices: int
    assisted_choices: int


class RunOut(Out):
    reader_comparison: ReaderComparison | None = None
    checked_candidate_id: str | None
    parent_claim: str | None
    changes: list[FieldChange]
    table_current: bool
    run_id: str
    parent_id: str | None
    revision: int
    state: State
    reason: str | None
    mode: Literal["live", "structured"]
    provider: ProviderOut
    superseded_by: str | None
    dataset_id: str
    snapshot_id: str | None
    data_sha256: str
    created_at: float
    expires_at: float
    last_seq: int
    plan: Plan | None
    normalized_claim: str | None
    bindings: Annotated[list[Binding], Field(description="Spans of the submitted text behind each field. Held in memory only")]
    issues: list[IssueOut]
    choices: list[ChoiceOut]
    trace: list[TraceOut]
    result: ResultOut | None
    digests: Digests | None


class ScenarioOut(Out):
    cached: bool
    run_id: str
    revision: int
    scenario_id: str
    scenario: ScenarioSpec
    effective_plan: Plan
    result: ResultOut
    digests: Digests


class ClauseOut(Out):
    kind: Literal["assertion", "breakdown"]
    template_id: str
    plan: Plan
    text: str
    fact_ids: list[str]
    facts: list[StoredFact]


class CandidateOut(Out):
    id: str
    edit: str
    text: str
    clauses: list[ClauseOut]
    changed_fields: list[FieldChange]
    scope_change: Annotated[bool, Field(description="Show this clearly. Submitting the candidate approves the scope change")]
    adds_qualification: bool


class SelectionOut(Out):
    source: Literal["nexus", "deterministic"]
    status: Literal["not_used", "validated", "degraded"]
    reason: str | None
    trace: TraceOut | None


class RepairsOut(Out):
    run_id: str
    revision: int
    original: str
    candidates: list[CandidateOut]
    suggested_id: str | None
    selection: SelectionOut


class RecheckOut(Out):
    run_id: str
    revision: int
    candidate_id: str
    checked: bool
    reason: str | None
    text: str | None
    sourced_text: Annotated[str | None, Field(description="The checked sentence with its figures and source, ready to copy")]
    clauses: list[ClauseOut]


class QueryOut(Out):
    query_id: str
    sql: str
    parameters: list[str]


class RowsOut(Out):
    columns: list[str]
    included: list[dict[str, str | int | None]]
    excluded: list[dict[str, str | int | None]]


class SnapshotRef(Out):
    data_sha256: str
    manifest_digest: str
    verified_source: bool
    sources: list[SourceOut]


class TreeNode(Out):
    id: str
    display: str
    transform: str
    inputs: list[TreeNode]


class FactDetail(Out):
    fact: Fact
    tree: TreeNode
    inputs: list[Fact]
    rows: RowsOut
    queries: list[QueryOut]
    snapshot: SnapshotRef
    units: dict[str, str]


class FactDiff(Out):
    fact_id: str
    stored: dict[str, Any] | None
    recomputed: dict[str, Any] | None


class IndependentOut(Out):
    matched: bool
    problems: list[str]


class ReplayOut(Out):
    matched: bool
    original_digest: str
    replay_digest: str
    diff: list[FactDiff]
    independent: IndependentOut
    facts_checked: int


class ErrorBody(Out):
    code: str
    message: str
    retryable: bool
    choices: list[Any] | None = None
    details: Any | None = None


class ErrorOut(Out):
    error: ErrorBody


class Health(Out):
    status: Literal["ok", "degraded", "unavailable"]
    engine_version: str
    datasets: dict[str, Literal["ready", "unavailable"]]
    live: Literal["available", "unavailable"]
