import { useState } from "react";
import { Link } from "react-router-dom";
import trials from "./comparison-results.json";

const evidence = "https://github.com/Cage4D/Rowproof/blob/main/docs/four-way.md";

export default function Comparison() {
  const [index, select] = useState(1);
  const [selected, pick] = useState("Q23");
  const data = trials[index];
  const item = data.cases.find((c) => c.id === selected) ?? data.cases[0];
  return (
    <article className="comparison">
      <p>
        Nexus helped match unfamiliar spreadsheet headings. Given just headings and cell types, Rowproof
        with Nexus found all three clear mappings in the first test. Fixed rules found one. On a new set of
        headings, all three model approaches matched all four roles.
      </p>
      <Link to="/import?example=dispatch">Try a synthetic dispatch log</Link>
      <div className="trial-switch" role="group" aria-label="Choose a recorded comparison">
        {["First test · 20 tasks", "After changes · 10 new tasks"].map((s, i) => (
          <button key={s} type="button" aria-pressed={i === index} className={i === index ? "" : "secondary"}
            onClick={() => { select(i); pick(i ? "Q23" : "Q08"); }}>{s}</button>
        ))}
      </div>
      <p><b>Tasks completed with up to one selection</b></p>
      <div className="trial-grid">
        {data.rows.map((row) => (
          <div key={row.label} className="trial-reader">
            <b>{row.label}</b>
            <strong>{row.completed}/{data.n}</strong>
            <div className="reader-track" aria-hidden="true">
              {Array.from({ length: data.n }, (_, i) => <i key={i} className={i < row.completed ? "hit" : ""} />)}
            </div>
            <div>{row.first}/{data.n} before selection</div>
            <div>{row.clear}/{data.clear} clear tasks</div>
            <div>{row.stops}/{data.stops} required stops</div>
            <div className={row.unsupported ? "unsupported" : ""}>{row.unsupported} unsupported</div>
            <div className="muted">{row.failed} unusable {row.failed === 1 ? "reply" : "replies"}</div>
          </div>
        ))}
      </div>
      <p aria-live="polite">
        {index ? <>Three approaches tied at 8/10. On clear tasks, Rowproof with Nexus needed four first-choice
          confirmations to reach 5/7. Both prompts reached 6/7. On Q28 all three models guessed the same
          denominator. Rowproof blocked it because the sample had 24 damaged parcels but only 21 shipped.
          Grading the headings alone would put Rowproof with Nexus at 7/10.</>
          : <>Direct prompting led with 15/20. Rowproof with Nexus handled all five required stops but
          left eight clear tasks unresolved. Both prompts gave two unsupported answers.</>}
      </p>
      <p className="muted">
        A script confirmed the first suggestion at most once. A correct pause counts only when the task
        called for one. Rowproof with Nexus still offered suggestions on {index ? "1 of 3" : "3 of 5"} required
        stops. Those suggestions could change the question. No person was timed.
      </p>
      <details>
        <summary>First responses, timing and estimated cost</summary>
        <div className="trial-stats">
          {data.rows.map((row) => (
            <div key={row.label}>
              <b>{row.label}</b>
              <div>{row.first}/{data.n} correct before selection · {row.clarifications}/{data.clear} clear tasks needed clarification</div>
              <div>Median {row.ms} ms · p95 {row.p95} ms · {row.calls} calls · {row.fallbacks} fallbacks</div>
              <div>{row.calls ? `$${row.estimated.toFixed(4)} list-price estimate · ${row.unpriced} unpriced calls` : "No provider cost"}</div>
            </div>
          ))}
        </div>
        <p>Time ends at the initial response. Prices assume uncached usage for known model rates. The provider bill is unavailable.</p>
      </details>
      <h3>Check a task</h3>
      <select aria-label="Recorded task" value={item.id} onChange={(event) => pick(event.target.value)}>
        {data.cases.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.task} · {c.prompt}</option>)}
      </select>
      <div className="reader-case trial-case">
        <div className="reader-question" aria-live="polite">
          <small>{item.id} · {item.task}</small>
          {item.previous && <p>Previous comparison · {item.previous.group_a} vs {item.previous.group_b} · {item.previous.metric.replaceAll("_"," ")} · {item.previous.scope.replaceAll("_"," ")}</p>}
          <h4>{item.prompt}</h4>
          <p>{item.rationale}</p>
          {item.roles && <b>Group {item.roles.group} · Category {item.roles.stratum} · Events {item.roles.events} · Total {item.roles.total}</b>}
        </div>
        {item.parts.map((r) => (
          <div className="trial-part" key={r.label}>
            <b>{r.label}</b>
            <span className={r.success ? "reader-ok" : "reader-miss"}>{r.result}</span>
            <small>{r.ms} ms · {r.called ? r.model ?? "Model undisclosed" : "No model call"}{r.fallback && " · Fallback"}</small>
          </div>
        ))}
      </div>
      <p>
        These are separate samples with different questions. Later fixes addressed two misses on the second
        sample. The scores above preserve the original live runs. Two automated reviewers within the project
        labeled the tasks separately.
      </p>
      <a href={evidence}>Inspect both runs, failures and scoring code</a>
    </article>
  );
}
