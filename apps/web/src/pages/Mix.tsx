import { useLayoutEffect, useRef, useState } from "react";
import { percent } from "./PlanEditor";
import { request, useTask, type Run, type Schema } from "../client";

type Props = {
  run: Run;
  locked: boolean;
  setChanging: (value: boolean) => void;
  download: React.ReactNode;
  keepOmission: (value: string) => void;
  scenario?: Schema["ScenarioOut"];
  onChange: (next?: Schema["ScenarioOut"]) => void;
  show: (value: Schema["Cell"] | null, original?: boolean) => React.ReactNode;
};
type Spec = Schema["ScenarioSpec"];
const fraction = (n: number) => ({ numerator: String(n), denominator: "100" });

export function Mix({ download, setChanging, run, scenario, onChange, show, locked, keepOmission }: Props) {
  const initial = run.result!;
  const { a, b, gap, strata } = initial.comparison;
  const result = scenario?.result ?? initial;
  const { bounds, comparison, view, tipping_point: tip } = result;
  const [minimum, setMinimum] = useState(() =>
    scenario?.scenario.minimum_share
      ? String(
          (Number(scenario.scenario.minimum_share.numerator) * 100) /
            Number(scenario.scenario.minimum_share.denominator),
        )
      : "10",
  );
  const controls = useRef<HTMLDivElement>(null);
  const revealMix = useRef(false);
  useLayoutEffect(() => {
    if (!revealMix.current) return;
    revealMix.current = false;
    const panel = controls.current;
    const shares = panel?.parentElement?.querySelector(".shares");
    if (panel && shares && shares.getBoundingClientRect().bottom > window.innerHeight &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      panel.scrollIntoView({ block: "start", behavior: "instant" });
    }
  }, [scenario]);
  const breakdown = useRef<HTMLDetailsElement>(null);
  const [target, setTarget] = useState<NonNullable<Spec["target"]>>(scenario?.scenario.target ?? "equal");
  const [slider, setSlider] = useState<number>();
  const [showPath, setShowPath] = useState(!!tip);
  const [weights, setWeights] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(scenario?.scenario.weights ?? {}).map(([key, v]) => [
        key,
        String((Number(v.numerator) * 100) / Number(v.denominator)),
      ]),
    ),
  );
  const { execute, error, busy, setError } = useTask();
  const spec = scenario?.scenario;
  const omitted = strata.find((row) => row.value === spec?.omit_stratum);
  const descriptions: Record<Spec["kind"], string> = {
    equal: "Equal mix",
    pooled: "Pooled mix",
    omission: "Without " + omitted?.label,
    endpoint: spec?.endpoint === "lower" ? "Smallest gap" : "Largest gap",
    floor: "Possible gaps",
    path: "Towards " + tip?.target + " weights",
    weights: "Custom mix",
    observed: "Observed",
  };
  function change(next: Spec) {
    setChanging(true);
    void execute(async (signal) => {
      const response = await request<Schema["ScenarioOut"]>(
        "/runs/" + run.run_id + "/scenarios",
        { expected_revision: run.revision, scenario: next },
        signal,
      );
      if (!signal.aborted) {
        setSlider(undefined);
        revealMix.current = next.kind === "equal" || next.kind === "pooled";
        onChange(response);
      }
    }).finally(() => setChanging(false));
  }
  function endpoint(side: "lower" | "upper") {
    const floor = bounds!.floor;
    const fact = result.facts[floor.fact_id];
    change({
      kind: "endpoint",
      endpoint: side,
      minimum_share: { numerator: fact.numerator, denominator: fact.denominator },
    });
  }
  function customWeights() {
    const values = strata.map((row) => Number(weights[row.key] || 0));
    if (values.some((n) => !Number.isInteger(n) || n < 0) || values.reduce((a, b) => a + b, 0) !== 100) {
      setError("Use whole percentages that add up to 100.");
      return;
    }
    return Object.fromEntries(strata.map((row, i) => [row.key, fraction(values[i])]));
  }
  function custom() {
    const shares = customWeights();
    if (shares) change({ kind: "weights", weights: shares });
  }
  function path(position: Schema["Rational"], mode = target) {
    const shares = mode === "custom" ? customWeights() : undefined;
    if (mode === "custom" && !shares) return;
    setShowPath(true);
    change({ kind: "path", target: mode, position, weights: shares });
  }
  function reset() {
    setMinimum("10");
    setWeights({});
    setError("");
    setSlider(undefined);
    setTarget("equal");
    setShowPath(false);
    onChange();
  }
  function exact(cell?: Schema["Cell"] | null) {
    if (!cell) return null;
    const f = result.facts[cell.fact_id];
    return f ? (
      <small>
        {f.numerator}/{f.denominator}
      </small>
    ) : null;
  }

  // Share and gap cells are computed by the engine. The animation interpolates
  // from the observed mix to the shared mix with within-category rates fixed.
  const blend = spec?.kind === "equal" || spec?.kind === "pooled";
  const extent = Math.max(
    Math.abs(gap?.approx ?? 0),
    Math.abs(view.gap?.approx ?? 0),
    Math.abs(bounds?.lower.gap.approx ?? 0),
    Math.abs(bounds?.upper.gap.approx ?? 0),
    0.01,
  );
  const position = (cell: Schema["Cell"]) => 50 + (cell.approx / extent) * 47 + "%";
  return (
    <>
      {omitted && (
        <div className="actions">
          <p>
            Preview excludes {omitted.label}.{" "}
            {run.plan?.scope.endsWith("_shared")
              ? "This preview clears the shared mix."
              : comparison.strata.length > 1
                ? "Continue with the remaining categories to apply a new minimum."
                : "One category remains."}{" "}
            Reset restores all {strata.length} categories.
          </p>
          {!locked && !run.plan?.scope.endsWith("_shared") && comparison.strata.length > 1 && (
            <button disabled={busy} onClick={() => keepOmission(omitted.value)}>
              Continue without {omitted.label}
            </button>
          )}
          <button className="secondary" disabled={busy} onClick={reset}>
            Reset
          </button>
        </div>
      )}
      {!locked && !omitted && initial.bounds && (
        <>
          <div className="actions scenario-controls" ref={controls}>
            {(["equal", "pooled"] as const).map((kind) => (
              <button
                key={kind}
                disabled={busy}
                className={spec?.kind === kind || (!spec && kind === "equal") ? "" : "secondary"}
                aria-pressed={spec?.kind === kind}
                onClick={() => change({ kind })}
              >
                {descriptions[kind]}
              </button>
            ))}
            <button disabled={busy} className="secondary" onClick={() => path(fraction(100))}>
              Find tipping point
            </button>
            <button className="secondary" disabled={busy} onClick={reset}>
              Reset
            </button>
          </div>
        </>
      )}
      <div aria-live="polite">
        {busy && <p role="status">Updating comparison…</p>}
        {spec && (
          <div className="adjustment">
            <strong>
              {descriptions[spec.kind]}
              {gap &&
              view.gap &&
              ["lower", "higher"].includes(initial.verdict.observed) &&
              ["lower", "higher"].includes(view.direction) &&
              initial.verdict.observed !== view.direction
                ? " · Ranking reversed"
                : ""}
            </strong>
            {view.gap && (
              <div className="new-gap">
                <b>{blend && gap && <>{show(gap, true)} → </>}{show(view.gap)}</b>
                <span>
                  {view.direction === "tied"
                    ? "The groups tie"
                    : (view.direction === "lower" ? a.label : b.label) +
                      " has the lower " +
                      comparison.metric.label}
                </span>
              </div>
            )}
            {view.gap && (
              <p>
                {a.label} {show(view.a)} · {b.label} {show(view.b)}
                {spec.kind === "equal" && <> · 1/{strata.length} each</>}
              </p>
            )}
            {view.range && (
              <p>
                {show(view.range.lower)} to {show(view.range.upper)} · minimum {bounds?.floor_text}
                {run.plan?.scope.endsWith("_shared") && (
                  <>
                    {" "}
                    · {result.verdict.headline} {result.verdict.claim.reason}
                  </>
                )}
              </p>
            )}
            {omitted && (
              <p>
                {result.verdict.headline} {result.verdict.qualification}
              </p>
            )}
            {tip && (
              <p>
                {tip.summary}{" "}
                {tip.exact && (
                  <>
                    Exact threshold {tip.exact.numerator}/{tip.exact.denominator}.{" "}
                  </>
                )}
                <br />
                D(t) = D₀ + t(D₁ − D₀) · {show(tip.start_gap)} to {show(tip.target_gap)}.{" "}
                {tip.exact && "At a crossing, t = D₀ / (D₀ − D₁)."}{" "}
                {tip.exact && (
                  <button
                    className="secondary"
                    disabled={busy || locked}
                    onClick={() => {
                      setTarget(tip.target);
                      change({ ...spec, position: tip.exact });
                    }}
                  >
                    Jump to tie at {tip.text}
                  </button>
                )}
              </p>
            )}
          </div>
        )}
      </div>
      {showPath && !locked && !omitted && (
        <div className="path-options">
          <h3>How much would have to change?</h3>
          <p>
            Move each group from its own observed shares to a common target. The rates within each category stay
            fixed.
          </p>
          <div className="grid">
            <label>
              Shared target
              <select
                value={target}
                onChange={(e) => {
                  setTarget(e.target.value as typeof target);
                  setSlider(100);
                }}
              >
                <option value="equal">Equal</option>
                <option value="pooled">Pooled</option>
                <option value="custom">Custom weights</option>
              </select>
            </label>
            <label>
              Position on path ·{" "}
              {slider ??
                (spec?.position
                  ? Number(
                      ((Number(spec.position.numerator) * 100) / Number(spec.position.denominator)).toFixed(4),
                    )
                  : 100)}
              %
              <input
                type="range"
                min="0"
                max="100"
                step="0.001"
                value={
                  slider ??
                  (spec?.position
                    ? (Number(spec.position.numerator) * 100) / Number(spec.position.denominator)
                    : 100)
                }
                onChange={(e) => setSlider(Number(e.target.value))}
              />
            </label>
            <button
              disabled={busy}
              onClick={() =>
                path(
                  slider === undefined && spec?.position
                    ? spec.position
                    : { numerator: String(Math.round((slider ?? 100) * 1000)), denominator: "100000" },
                )
              }
            >
              Apply position
            </button>
          </div>
          {target === "custom" && (
            <p>Enter the target under All shared mixes → Set custom weights, then apply this position.</p>
          )}
        </div>
      )}
      {gap && initial.bounds && (
        <div className="plot">
          <div>
            <span>{a.label} lower</span>
            <span>Tie</span>
            <span>{b.label} lower</span>
          </div>
          <div className="track">
            <i className="observed" style={{ left: position(gap) }} />
            {spec && view.gap && (
              <i
                key={scenario?.scenario_id}
                className={blend ? "moving-gap" : undefined}
                style={{ left: position(view.gap), "--start": position(gap) } as React.CSSProperties}
              />
            )}
            {view.range?.lower && view.range.upper && (
              <span
                className="interval"
                style={{
                  left: position(view.range.lower),
                  right: position({ ...view.range.upper, approx: -view.range.upper.approx }),
                }}
              />
            )}
          </div>
          <p>
            ○ Observed {show(gap, true)}{" "}
            {view.range && (
              <>
                {" "}
                · Range {show(view.range.lower)} to {show(view.range.upper)}
              </>
            )}{" "}
            {spec && view.gap && (
              <>
                {" "}
                · ● {descriptions[spec.kind]} {show(view.gap)}
              </>
            )}
          </p>
          {blend && view.weights.length <= 10 && (
            <div className="shares" key={scenario?.scenario_id}>
              <strong>What changed?</strong>
              <span>Only the weights moved. The rates inside each category stayed fixed.</span>
              <div className="shares-grid">
                <span>Share of each group</span>
                <b>{a.label}</b><b>{b.label}</b>
                {view.weights.map((row) => {
                  const from = strata.find((s) => s.key === row.key);
                  return (
                    <div key={row.key} className="share-row">
                      <span>{row.label}</span>
                      {[from?.a.share, from?.b.share].map((start, i) => {
                        const end = i ? row.b_weight : row.a_weight;
                        return (
                          <div key={i} className="share-change">
                            {start && end && (
                              <>
                                <div>{show(start, true)} → {show(end)}</div>
                                <div className="share-bar" aria-hidden="true">
                                  <i style={{ "--start": start.approx + "%", width: end.approx + "%" } as React.CSSProperties} />
                                </div>
                              </>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
      {initial.bounds && !omitted && (
        <>
          {" "}
          <p className="muted">
            Equal mix gives each category the same weight. Pooled mix uses both groups’ combined counts. Each
            choice replaces the previous adjustment.
            {bounds && result.facts[bounds.floor.fact_id].numerator !== "0" && (
              <> The {bounds.floor_text} minimum applies to the range and its endpoints only.</>
            )}
          </p>
        </>
      )}
      <div className="actions jump">
        <button
          className="secondary"
          onClick={() => {
            const el = breakdown.current!;
            el.open = true;
            el.querySelector("summary")?.focus();
            el.scrollIntoView({ block: "start" });
          }}
        >
          Explore why
        </button>
        {!locked && <a href="#wording">Copy corrected sentence</a>}
        <a href="#stress">Claim stress test</a>
        {download}
      </div>
      {bounds && !omitted && (
        <details className="limits">
          <summary>
            All shared mixes{" "}
            <b>
              {bounds.lower.gap.display} to {bounds.upper.gap.display}
            </b>
          </summary>
          <p>
            Minimum share per category is {bounds.floor_text}. The largest feasible minimum is 1/{bounds.levels}.{" "}
            {bounds.explanation}
          </p>
          <p>
            {bounds.constant
              ? "The gap is constant for every allowed shared mix."
              : bounds.capabilities.must_be_higher
                ? a.label + " is always higher."
                : bounds.capabilities.must_be_lower
                  ? a.label + " is always lower."
                  : bounds.tie
                    ? "A tie is possible."
                    : "See the limits below."}
          </p>
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Minimum gap</th>
                  <th>Maximum gap</th>
                  {bounds.tie && <th>Tie</th>}
                </tr>
              </thead>
              <tbody>
                {bounds.lower.weights.map((w, i) => (
                  <tr key={w.key}>
                    <td>{w.label}</td>
                    <td>
                      {show(w.weight)} {exact(w.weight)}
                    </td>
                    <td>
                      {show(bounds.upper.weights[i].weight)} {exact(bounds.upper.weights[i].weight)}
                    </td>
                    {bounds.tie && <td>{show(bounds.tie[i].weight)}</td>}
                  </tr>
                ))}
                <tr>
                  <th>Total</th>
                  <td>100%</td>
                  <td>100%</td>
                  {bounds.tie && <td>100%</td>}
                </tr>
                <tr>
                  <th>{a.label}</th>
                  <td>{show(bounds.lower.a)}</td>
                  <td>{show(bounds.upper.a)}</td>
                </tr>
                <tr>
                  <th>{b.label}</th>
                  <td>{show(bounds.lower.b)}</td>
                  <td>{show(bounds.upper.b)}</td>
                </tr>
                <tr>
                  <th>Gap</th>
                  <td>{show(bounds.lower.gap)}</td>
                  <td>{show(bounds.upper.gap)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <details>
            <summary>How do we know?</summary>
            <p>
              Set aside the minimum share for each category. Every unit of remaining weight contributes a gap
              between the smallest and largest category gaps. Allocating all remaining weight to either extreme
              attains the limit exactly.
            </p>
            {[bounds.lower, bounds.upper].map((bound, i) => (
              <p key={i}>
                {i ? "Upper" : "Lower"} limit · {show(bound.gap)} · {bound.extreme.label}
                {bound.equivalent.length > 1 && (
                  <>
                    {" "}
                    · Equivalent categories{" "}
                    {bound.equivalent.map((k) => strata.find((s) => s.key === k)?.label ?? k).join(", ")}
                  </>
                )}
              </p>
            ))}
            {Object.entries(bounds.critical_floor).map(
              ([key, f]) =>
                f && (
                  <p key={key}>
                    A minimum of {show(f)} {exact(f)} ties the {key} endpoint. The displayed percentage is rounded.
                  </p>
                ),
            )}
          </details>
          <fieldset disabled={locked}>
            <div className="actions">
              {[0, 5, 10]
                .filter((n) => n * bounds.levels <= 100)
                .map((n) => (
                  <button
                    className="secondary"
                    key={n}
                    disabled={busy}
                    onClick={() => {
                      setMinimum(String(n));
                      change({ kind: "floor", minimum_share: fraction(n) });
                    }}
                  >
                    {n}% minimum
                  </button>
                ))}
              <button
                className="secondary"
                disabled={busy}
                onClick={() => {
                  change({ kind: "floor", minimum_share: bounds.maximum_floor });
                  setMinimum("");
                }}
              >
                Equal shares only
              </button>
            </div>
            <div className="actions">
              <button className="secondary" disabled={busy} onClick={() => endpoint("lower")}>
                Smallest gap · {bounds.lower.extreme.label}
              </button>
              <button className="secondary" disabled={busy} onClick={() => endpoint("upper")}>
                Largest gap · {bounds.upper.extreme.label}
              </button>
            </div>
            <form
              className="grid"
              onSubmit={(e) => {
                e.preventDefault();
                change({ kind: "floor", minimum_share: percent(minimum) });
              }}
            >
              <label>
                Minimum share (%)
                <input
                  required
                  type="number"
                  min="0"
                  max="100"
                  step="0.0001"
                  value={minimum}
                  onChange={(e) => setMinimum(e.target.value)}
                />
              </label>
              <button disabled={busy}>Apply minimum</button>
            </form>
            <details>
              <summary>Set custom weights</summary>
              <div className="grid">
                {strata.map((row) => (
                  <label key={row.key}>
                    {row.label} (%)
                    <input
                      type="number"
                      min="0"
                      max="100"
                      placeholder="0"
                      value={weights[row.key] || ""}
                      onChange={(e) => setWeights({ ...weights, [row.key]: e.target.value })}
                    />
                  </label>
                ))}
              </div>
              <div className="actions">
                <button disabled={busy} onClick={custom}>
                  Apply weights
                </button>
                <span>Total {Object.values(weights).reduce((sum, v) => sum + Number(v), 0)}%</span>
              </div>
            </details>
          </fieldset>
        </details>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <details ref={breakdown} className="breakdown" open={!!spec || !!result.verdict.claim.counterexample}>
        <summary>
          Inspect counts and weights <b>{comparison.strata.length} categories</b>
        </summary>
        <p>{result.checks.find((c) => c.check_id.startsWith("by_"))?.summary}</p>
        <p>
          {result.checks.find((c) => c.check_id === "omit_one")?.summary} Selecting an exclusion previews that
          population on its own.
        </p>
        {comparison.metric.kind === "rate" && (
          <p className="muted">
            Each row shows the event count divided by the eligible count. Observed shares use each group’s own
            total. Weights are shown in group order and sum to 100% before rounding.
          </p>
        )}
        <div className="scroll-table">
          <table className="stack">
            <thead>
              <tr>
                <th>Category</th>
                <th>{a.label}</th>
                <th>{b.label}</th>
                <th>Gap</th>
                {view.weights.length > 0 && <th>Weights</th>}
                <th>Change scope</th>
              </tr>
            </thead>
            <tbody>
              {comparison.strata.map((row) => {
                const weight = view.weights.find((w) => w.key === row.key);
                return (
                  <tr key={row.key}>
                    <td>
                      <b>{row.label}</b>
                    </td>
                    {[row.a, row.b].map((side, i) => (
                      <td key={i} data-label={i ? b.label : a.label}>
                        <span>
                          {show(side.value)}{" "}
                          {side.events && side.eligible && (
                            <small>
                              {show(side.events)} / {show(side.eligible)}
                              {side.share && (
                                <>
                                  <br />
                                  Share {show(side.share)}
                                </>
                              )}
                            </small>
                          )}
                        </span>
                      </td>
                    ))}
                    <td data-label="Gap">
                      {show(row.gap)}
                      <small>
                        {a.label} {row.direction}
                      </small>
                    </td>
                    {view.weights.length > 0 && (
                      <td data-label="Weights">
                        {weight && (
                          <span>
                            {show(weight.a_weight)} {exact(weight.a_weight)}
                            {weight.b_weight?.fact_id !== weight.a_weight?.fact_id && (
                              <>
                                {" "}
                                / {show(weight.b_weight)} {exact(weight.b_weight)}
                              </>
                            )}
                          </span>
                        )}
                      </td>
                    )}
                    <td>
                      {row.omission && (
                        <small>
                          Without {row.label} · {show(row.omission.gap)}{" "}
                          {row.omission.flips ? "Reverses" : "No reversal"}
                        </small>
                      )}
                      {row.omission && !omitted && !locked && !run.plan?.filters.length && (
                        <button
                          className="secondary"
                          disabled={busy}
                          onClick={() => change({ kind: "omission", omit_stratum: row.value })}
                        >
                          Exclude {row.label}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
