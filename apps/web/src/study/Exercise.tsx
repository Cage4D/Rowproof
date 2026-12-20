import { useEffect, useRef, useState, type FormEvent } from "react";
import { request, useTask, type Schema } from "../client";
import type { State } from "./Study";

type Check = { headline: string; wording: string; comparison: Schema["ComparisonOut"] };

function CheckResult({ check }: { check: Check }) {
  const { a, b, strata } = check.comparison;
  const result = useRef<HTMLElement>(null);
  useEffect(() => {
    result.current?.scrollIntoView({ block: "nearest" });
    result.current?.focus({ preventScroll: true });
  }, []);
  return (
    <section className="study-check" tabIndex={-1} ref={result} aria-label="Rowproof check">
      <h2>{check.headline}</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Rate</th>
            <th scope="col">{a.label}</th>
            <th scope="col">{b.label}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Overall</th>
            <td>{a.value?.display}</td>
            <td>{b.value?.display}</td>
          </tr>
          {strata.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td>{row.a.value?.display}</td>
              <td>{row.b.value?.display}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <strong>Rechecked sentence</strong>
      <p>{check.wording}</p>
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
  const [copy, setCopy] = useState("");
  const [table, setTable] = useState("");
  const [preview, setPreview] = useState("");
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
      if (!signal.aborted) setCheck(result);
    });
  }
  function fields(form: HTMLFormElement) {
    const data = new FormData(form);
    const read = (key: string) => String(data.get(key) || "");
    const percent = (key: string) => Math.round(100 * Number(read(key).replace(",", ".")));
    return {
      decision: read("decision"),
      first: percent("first"),
      second: percent("second"),
      leaders: categories.map((_, i) => read("lead" + i)),
      source: read("source"),
    };
  }
  function compose(e: FormEvent<HTMLFormElement>) {
    const form = e.currentTarget;
    if (form.querySelector(":invalid")) {
      setPreview("");
      return;
    }
    const { first, second, leaders, source } = fields(form);
    const clauses = categories.map((category, i) =>
      leaders[i] === "tie"
        ? `a tie for ${category}`
        : `${leaders[i] === "a" ? groups[0] : groups[1]} ahead for ${category}`,
    );
    const citation = source === "table" ? ` (${task.source})` : source === "draft" ? " (draft headline)" : "";
    setPreview(
      `In the sample week, the overall ${task.rate_label} was ${(first / 100).toFixed(2)}% for ${groups[0]} and ${(second / 100).toFixed(2)}% for ${groups[1]}, with ${clauses[0]}, ${clauses[1]} and ${clauses[2]}${citation}.`,
    );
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
      <div className="study-columns">
        <section>
          <p className="study-draft">“{task.draft}”</p>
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
          {assisted &&
            (check ? (
              <CheckResult check={check} />
            ) : (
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
            ))}
        </section>
        <form
          onChange={compose}
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit(fields(e.currentTarget));
          }}
        >
          <h2>Build your sentence</h2>
          <label>
            Can the draft run as written?
            <select required name="decision" defaultValue="">
              <option value="" disabled>
                Choose a decision
              </option>
              <option value="publish">Yes, publish it</option>
              <option value="revise">No, revise it</option>
            </select>
          </label>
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
                    pattern="[0-9]{1,2}[.,][0-9]{2}|100[.,]00"
                    title="Use a percentage from 0.00 to 100.00 with two decimal places"
                    name={i ? "second" : "first"}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend>Who has the higher {task.rate_label}?</legend>
            <div className="study-three">
              {categories.map((cat, i) => (
                <label key={cat}>
                  {cat}
                  <select name={"lead" + i} defaultValue="" required>
                    <option value="" disabled>
                      Choose
                    </option>
                    <option value="a">{groups[0]}</option>
                    <option value="b">{groups[1]}</option>
                    <option value="tie">Tie</option>
                  </select>
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            Source
            <select name="source" required defaultValue="">
              <option value="" disabled>
                Choose a source
              </option>
              <option value="draft">Draft headline</option>
              <option value="table">{task.source}</option>
              <option value="none">Leave out the source</option>
            </select>
          </label>
          {preview && (
            <p className="study-note" aria-live="polite">
              {preview}
            </p>
          )}
          {assisted && !check && <p>Investigate the table before submitting.</p>}
          <div className="study-row">
            <button disabled={disabled || (assisted && !check)}>Submit sentence</button>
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
