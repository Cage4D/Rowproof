import { useEffect, useRef, useState } from "react";
import { request, useTask, type Schema } from "../client";
import type { State } from "./Study";

type Check = {
  headline: string;
  wording: string;
  comparison: Schema["ComparisonOut"];
  observed: Schema["VerdictOut"]["observed"];
  decision: "publish" | "revise";
};

const ratePattern = "[0-9]{1,2}[.,][0-9]{2}|100[.,]00";
const validRate = new RegExp(`^(?:${ratePattern})$`);
const percent = (text: string) => Math.round(100 * Number(text.replace(",", ".")));

const recommendation = { publish: "Publish as written", revise: "Revise before publishing" };

function CheckResult({ check, draft, categories }: { check: Check; draft: string; categories: string[] }) {
  const { a, strata } = check.comparison;
  const result = useRef<HTMLElement>(null);
  // The engine can return strata in a different order from the supplied CSV.
  const ordered = [...strata].sort((x, y) => categories.indexOf(x.label) - categories.indexOf(y.label));
  const exceptions = ordered.filter((row) => row.direction !== "higher").map((row) => row.label);
  useEffect(() => {
    result.current?.focus({ preventScroll: true });
    result.current?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <section className="study-check" tabIndex={-1} ref={result} aria-label="Rowproof check">
      <h2>{recommendation[check.decision]}</h2>
      <div className="study-review">
        <div>
          <strong>Original draft</strong>
          <p className="study-draft">“{draft}”</p>
          <p>
            {check.headline}{" "}
            {exceptions.length > 0 && (
              <strong>
                {a.label} does not lead in {exceptions.join(", ")}.
              </strong>
            )}
          </p>
        </div>
        <div>
          <strong>{check.decision === "publish" ? "Checked wording" : "Suggested revision"}</strong>
          <p>{check.wording}</p>
        </div>
      </div>
    </section>
  );
}

function CheckedRates({ check, categories }: { check: Check; categories: string[] }) {
  const { a, b, strata } = check.comparison;
  const leaders = { higher: a.label, lower: b.label, tied: "Tie", undefined: "Unavailable" };
  return (
    <section>
      <h2>Checked rates</h2>
      <table aria-label="Checked rates by category">
        <thead>
          <tr>
            <th scope="col">Rate</th>
            <th scope="col">{a.label}</th>
            <th scope="col">{b.label}</th>
            <th scope="col">Leader</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Overall</th>
            <td>{a.value?.display}</td>
            <td>{b.value?.display}</td>
            <td>{leaders[check.observed]}</td>
          </tr>
          {categories.map((name) => {
            const row = strata.find((entry) => entry.label === name);
            if (!row) return null;
            const leader = leaders[row.direction];
            return (
              <tr key={row.key} className={row.direction === "higher" ? undefined : "study-exception"}>
                <th scope="row">{row.label}</th>
                <td>{row.a.value?.display}</td>
                <td>{row.b.value?.display}</td>
                <td>{leader}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {check.decision === "revise" && <p>Highlighted rows contradict the draft.</p>}
    </section>
  );
}

export function Exercise({
  state,
  disabled,
  suffix,
  onSubmit,
}: {
  state: State;
  disabled: boolean;
  suffix: string;
  onSubmit: (answer: object) => void;
}) {
  const { task, order } = state;
  const { error, execute, busy } = useTask();
  const [check, setCheck] = useState<Check>();
  const [decision, setDecision] = useState("");
  const [override, setOverride] = useState(false);
  const [applied, setApplied] = useState(false);
  const conflict = !!check && !!decision && decision !== check.decision;
  const reviewDecision = conflict && !override;
  const [copy, setCopy] = useState("");
  const [table, setTable] = useState("");
  const [rates, setRates] = useState(["", ""]);
  const [leaders, setLeaders] = useState(["", "", ""]);
  const [source, setSource] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [time, setTime] = useState(Math.ceil(state.remaining_ms / 1000));
  useEffect(() => {
    const until = performance.now() + state.remaining_ms;
    const interval = window.setInterval(() => {
      const left = Math.max(0, Math.ceil((until - performance.now()) / 1000));
      setTime(left);
      if (!left) {
        clearInterval(interval);
        // Only the server can establish a timeout, including when a tab was backgrounded.
        location.reload();
      }
    }, 200);
    return () => clearInterval(interval);
  }, [state.remaining_ms]);
  const rows = task.csv
    .trim()
    .split("\n")
    .slice(1)
    .map((row) => row.split(","));
  const groups = [rows[0][0], rows[3][0]];
  const categories = rows.slice(0, 3).map((row) => row[1]);
  const assisted = state.tool === "rowproof";
  const same = table.trim().replaceAll("\r", "") === task.csv.trim();
  const Source = check ? "details" : "section";
  const filename = task.source.split(" ")[1];
  async function copyTable() {
    try {
      await navigator.clipboard.writeText(task.csv);
      setCopy("CSV copied");
    } catch {
      setCopy("Copy unavailable. Download CSV instead.");
    }
  }
  function investigate() {
    if (!same) return;
    void execute(async (signal) => {
      const result = await request<Check>("/study/assist" + suffix, { order }, signal);
      if (!signal.aborted) {
        setCheck(result);
        setConfirmed(false);
      }
    });
  }
  const comparison = check?.comparison;
  const checkedRates =
    comparison &&
    comparison.a.label === groups[0] &&
    comparison.b.label === groups[1] &&
    comparison.a.value &&
    comparison.b.value
      ? [comparison.a.value.display, comparison.b.value.display].map((v) => v.replace(/%$/, ""))
      : null;
  const categoryRows = categories.map((name) => comparison?.strata.find((row) => row.label === name));
  const mismatchedRates = groups.filter(
    (_, i) => checkedRates && validRate.test(rates[i]) && percent(rates[i]) !== percent(checkedRates[i]),
  );
  const mismatchedLeaders = categories.filter((_, i) => {
    const direction = categoryRows[i]?.direction;
    if (!checkedRates || !leaders[i] || !direction || direction === "undefined") return false;
    return leaders[i] !== ({ higher: "a", lower: "b", tied: "tie" } as const)[direction];
  });
  const missingCitation = source === "draft" || source === "none";
  const reviewFields = missingCitation || mismatchedRates.length > 0 || mismatchedLeaders.length > 0;
  const needsReview = reviewDecision || (reviewFields && !confirmed);
  const canPreview = decision && rates.every((v) => validRate.test(v)) && leaders.every(Boolean) && source;
  const clauses = categories.map((category, i) =>
    leaders[i] === "tie"
      ? `a tie for ${category}`
      : `${leaders[i] === "a" ? groups[0] : groups[1]} ahead for ${category}`,
  );
  const citation = source === "table" ? ` (${task.source})` : source === "draft" ? " (draft headline)" : "";
  const preview = canPreview
    ? `In the sample week, the overall ${task.rate_label} was ${(percent(rates[0]) / 100).toFixed(2)}% for ${groups[0]} and ${(percent(rates[1]) / 100).toFixed(2)}% for ${groups[1]}, with ${clauses[0]}, ${clauses[1]} and ${clauses[2]}${citation}.`
    : "";
  function applyRates() {
    if (!checkedRates) return;
    setRates(checkedRates);
    setSource("table");
    setApplied(true);
    setConfirmed(false);
  }
  return (
    <>
      <div className="study-timer">
        <span>Time left</span>
        <strong role="timer">
          {Math.floor(time / 60)}:{String(time % 60).padStart(2, "0")}
        </strong>
        <span role="status" className="study-sr">
          {time === 60 ? "One minute left" : time === 15 ? "15 seconds left" : ""}
        </span>
      </div>
      {check && <CheckResult check={check} draft={task.draft} categories={categories} />}
      <div className="study-columns">
        <section>
          {check && <CheckedRates check={check} categories={categories} />}
          <Source className="study-source">
            {check ? (
              <summary>Inspect original counts</summary>
            ) : (
              <p className="study-draft">“{task.draft}”</p>
            )}
            <p>
              Each row shows {task.event_label} out of all {task.total_label} for the sample week.
            </p>
            <table aria-label={task.source}>
              <thead>
                <tr>
                  {["Group", task.stratum_label, "Events", "Total"].map((c) => (
                    <th key={c} scope="col">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(([group, cat, x, n]) => (
                  <tr key={group + cat}>
                    <th scope="row">{group}</th>
                    <td>{cat}</td>
                    <td>{x}</td>
                    <td>{n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="study-row">
              <a download={filename} href={"data:text/csv;charset=utf-8," + encodeURIComponent(task.csv)}>
                {task.source}
              </a>
              <button className="study-link" onClick={copyTable}>
                Copy CSV
              </button>
              <span role="status">{copy}</span>
            </div>
          </Source>
          {assisted && !check && (
            <div className="study-transfer">
              <h2>Check with Rowproof</h2>
              <label>
                Paste this CSV only
                <textarea
                  value={table}
                  rows={3}
                  spellCheck={false}
                  onChange={(e) => setTable(e.target.value)}
                  placeholder="group,stratum,events,total"
                />
              </label>
              {table && !same && (
                <p role="alert">This differs from the supplied table. Use the original CSV.</p>
              )}
              <div className="study-row">
                {!same && (
                  <button className="study-minor" onClick={() => setTable(task.csv)}>
                    Insert supplied CSV
                  </button>
                )}
                <button disabled={!same || busy} onClick={investigate}>
                  {busy ? "Checking…" : "Investigate"}
                </button>
              </div>
              {error && <p role="alert">{error}</p>}
            </div>
          )}
        </section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (canPreview && !needsReview && (!assisted || check)) {
              onSubmit({ decision, first: percent(rates[0]), second: percent(rates[1]), leaders, source });
            }
          }}
        >
          <h2>Build your sentence</h2>
          <p className="study-instruction" id="study-scope">
            Check the original draft. It says {groups[0]} leads in all three {task.stratum_label}s. Compare
            each one separately.
          </p>
          <label>
            Can the draft run as written?
            <select
              required
              name="decision"
              value={decision}
              aria-describedby={conflict ? "study-scope study-conflict" : "study-scope"}
              onChange={(e) => {
                setDecision(e.target.value);
                setConfirmed(false);
                setOverride(false);
              }}
            >
              <option value="" disabled>
                Choose a decision
              </option>
              <option value="publish">Yes, publish it</option>
              <option value="revise">No, revise it</option>
            </select>
          </label>
          {check && conflict && (
            <div className="study-conflict">
              <p id="study-conflict" role="alert">
                Your choice conflicts with the check. Rowproof recommends “{recommendation[check.decision]}”.
              </p>
              <label className="study-tick">
                <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} />I
                reviewed the evidence and want to keep my choice.
              </label>
            </div>
          )}
          {checkedRates && (
            <div className="study-row">
              <button type="button" className="study-minor" disabled={disabled} onClick={applyRates}>
                Apply rates and source
              </button>
              <span role="status">{applied && "Both rates and the CSV source applied."}</span>
            </div>
          )}
          <fieldset>
            <legend>Overall rates · two decimal places</legend>
            <div className="study-pair">
              {groups.map((group, i) => (
                <label key={group}>
                  {group} (%)
                  <input
                    required
                    inputMode="decimal"
                    maxLength={6}
                    pattern={ratePattern}
                    placeholder="0.00"
                    value={rates[i]}
                    onChange={(e) => {
                      setRates(rates.map((v, j) => (i === j ? e.target.value : v)));
                      setApplied(false);
                      setConfirmed(false);
                    }}
                    title="Use a percentage from 0.00 to 100.00 with two decimal places"
                    name={i ? "second" : "first"}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend>Who has the higher {task.rate_label}?</legend>
            <div className={checkedRates ? "study-leaders" : "study-three"}>
              {categories.map((cat, i) => {
                const row = categoryRows[i];
                const showRates = checkedRates && row?.a.value && row.b.value;
                return (
                  <div key={cat}>
                    <label htmlFor={`study-leader-${i}`}>{cat}</label>
                    {showRates && (
                      <span id={`study-basis-${i}`} className="study-basis">
                        <span>
                          {groups[0]} {row.a.value?.display}
                        </span>{" "}
                        <span>
                          {groups[1]} {row.b.value?.display}
                        </span>
                      </span>
                    )}
                    <select
                      id={`study-leader-${i}`}
                      aria-describedby={showRates ? `study-basis-${i}` : undefined}
                      name={"lead" + i}
                      value={leaders[i]}
                      required
                      onChange={(e) => {
                        setLeaders(leaders.map((v, j) => (i === j ? e.target.value : v)));
                        setConfirmed(false);
                      }}
                    >
                      <option value="" disabled>
                        Choose
                      </option>
                      <option value="a">{groups[0]}</option>
                      <option value="b">{groups[1]}</option>
                      <option value="tie">Tie</option>
                    </select>
                  </div>
                );
              })}
            </div>
          </fieldset>
          <div className="study-citation">
            <label htmlFor="study-source-choice">Source for the numbers</label>
            <p id="study-source-help" className="study-instruction">
              Cite the file a reader can open to check your figures. The draft is the claim being tested.
            </p>
            <select
              name="source"
              id="study-source-choice"
              value={source}
              required
              aria-describedby="study-source-help"
              onChange={(e) => {
                setSource(e.target.value);
                setApplied(false);
                setConfirmed(false);
              }}
            >
              <option value="" disabled>
                Choose a source
              </option>
              <option value="table">{task.source}</option>
              <option value="draft">Draft headline</option>
              <option value="none">Leave out the source</option>
            </select>
          </div>
          {reviewFields && (
            <div className="study-conflict">
              <div role="alert" id="study-answer-warning">
                {missingCitation && (
                  <p>
                    {source === "draft"
                      ? "The headline does not show the counts."
                      : "Your sentence has no source."}{" "}
                    Choose the CSV to cite the data.
                  </p>
                )}
                {mismatchedRates.length > 0 && (
                  <p>Compare {mismatchedRates.join(" and ")} with the Overall row. The rates differ.</p>
                )}
                {mismatchedLeaders.length > 0 && (
                  <p>
                    Check who leads for {mismatchedLeaders.join(", ")}. Your choices differ from the checked
                    rates.
                  </p>
                )}
              </div>
              <div className="study-row">
                {missingCitation && (
                  <button
                    className="study-link"
                    type="button"
                    onClick={() => {
                      setSource("table");
                      setConfirmed(false);
                    }}
                  >
                    Cite {filename}
                  </button>
                )}
                {mismatchedRates.length > 0 && (
                  <button className="study-link" type="button" onClick={applyRates}>
                    Restore rates and source
                  </button>
                )}
              </div>
              <label className="study-tick">
                <input
                  type="checkbox"
                  checked={confirmed}
                  aria-describedby="study-answer-warning"
                  onChange={(e) => setConfirmed(e.target.checked)}
                />
                I reviewed these differences and want to keep my entries.
              </label>
            </div>
          )}
          {preview && (
            <p className="study-note" aria-live="polite">
              {preview}
            </p>
          )}
          {reviewDecision && (
            <p className="study-instruction">Review your publication decision above before submitting.</p>
          )}
          {assisted && !check && <p>Investigate the table before submitting.</p>}
          <div className="study-row">
            <button disabled={disabled || needsReview || (assisted && !check)}>Submit sentence</button>
            <button
              type="button"
              className="study-link"
              disabled={disabled}
              onClick={() => onSubmit({ reason: "stopped" })}
            >
              Stop this task
            </button>
            <button
              type="button"
              className="study-link"
              disabled={disabled}
              onClick={() => onSubmit({ reason: "tool_failure" })}
            >
              End due to tool failure
            </button>
          </div>
        </form>
      </div>
    </>
  );
}
