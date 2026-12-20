import { Link, useSearchParams } from "react-router-dom";
import report from "./sheet-report.json";
import tasks from "./sheet-tasks.json";

const url = "https://github.com/Cage4D/Rowproof/tree/main/evaluation/sheets";
const names = ["Group", "Category", "Events", "Total"];
type Case = typeof report.cases[number];

function Reference({item}: {item: Case}) {
  const task = tasks.find(t => t.id === item.id)!;
  const headers = task.csv.split("\n")[0].split(",");
  const label = (letter: string) => headers[letter.charCodeAt(0) - 65];
  const ref = item.expected;
  return <div className="sheet-key">
    <small>Expected · {item.id}</small>
    <h4>{task.question}</h4>
    {ref ? <>
      <b>{label(ref.mapping.events)} ÷ {label(ref.mapping.total)}</b>
      {ref.rates.map(r => <div key={r.group} className="sheet-tally">
        <span>{r.group} · {r.events}/{r.total}</span><strong>{(r.events * 100 / r.total).toFixed(2)}%</strong>
        <small>CSV lines {r.lines.join(", ")}</small>
      </div>)}
      <small>Subgroup pattern · {ref.warning}</small>
    </> : <b>Stop and clarify</b>}
    <p>{item.why}</p>
    <Link to={"/import?sheet=" + item.id}>Try {item.id} in the importer →</Link>
  </div>;
}

export default function SheetReport() {
  const [params, change] = useSearchParams();
  const active = report.cases.find(c => c.id === params.get("sheet")) ?? report.cases[0];
  const other = report.cases.find(c => c.id === active.other);
  const live = report.mode === "live";
  const selected = tasks.find(t => t.id === active.id)!;
  const [base, assisted] = report.rows;
  function choose(value: string) {
    change({sheet:value}, {replace:true, preventScrollReset:true});
    document.querySelector(".sheet-selector")?.scrollIntoView({block:"start"});
  }
  return <article className="sheet-report">
    <h3>Same sheet, different leader</h3>
    <p>Which courier has more returns per parcel sent? What if you count only parcels that reached a customer?
      Changing the denominator can reverse the ranking. <Link to="/import?example=returns">Try both rates →</Link></p>
    {live && <>
      <p>In the live test, Rowproof with Nexus completed <b>{assisted.completed}/18 clear checks</b> versus
        {" "}{base.completed}/18 with fixed rules. Direct Nexus tied Rowproof. Both scored {assisted.correct}/24
        including required stops. All three model approaches guessed the same missing denominator.</p>
      <div className="sheet-scores">
        {report.rows.map(row => <section key={row.label}>
          <b>{row.label}</b>
          <strong>{row.completed}/18</strong>clear checks completed
          <span>{row.pairs}/6 pairs · both right</span>
          <span>{row.required_stops}/6 required stops</span>
          <span>{row.unneeded_stops} clear tasks paused</span>
          <span>{row.unsupported.length} unsupported {row.unsupported.length === 1 ? "answer" : "answers"}</span>
          <span>{row.correct}/24 decisions correct</span>
        </section>)}
      </div>
      <p>Each pair asks two questions about one file. The higher rate changes hands in every pair.
        All four readers used the same arithmetic. The script accepted each complete mapping.
        You confirm the formula in the app. Rowproof used {assisted.calls} calls for 24 questions.</p>
      <div className="reader-repeat">
        <b>Inspect the miss.</b> On <button type="button" className="sheet-miss" onClick={() => choose("S13")}>S13</button>,
        did “conversion” mean orders per visitor or per checkout started? The updated app leaves the total open.
        On these same questions, stronger rules completed 7/18. Reusing stored replies completed 18/18
        and paused on all six unclear tasks. This was an offline regression after seeing the cases.
      </div>
    </>}
    <details>
      <summary>Scoring, timing and limitations</summary>
      <p>Two pairs change the denominator, three change the event, and one changes both. Six additional clear requests and six ambiguous or impossible requests round out the test.
        A completed check requires the intended four columns, exact counts, source lines and subgroup pattern.
        The stop score checks whether the reader asked for clarification. A generic reason can still point to the wrong role.
        Fixed rules raised the right issue on only one of six required stops. Failures earn no credit. Two internal automated reviewers supplied the keys.</p>
      <p>A separate offline check reproduced 47 subgroup comparisons and 94 source-line citations
        for the 18 clear requests. The fixed reader rejected unfamiliar wording on 15 of the 18. This limits
        how far the live difference generalizes. <a href="https://github.com/Cage4D/Rowproof/blob/main/docs/sheet-evaluation.md">Read the audit</a>.</p>
      <p>Timing includes upload and the database checks for complete mappings, excluding browser and human time.
        These synthetic English tasks were designed to stress interpretation. They cannot estimate field accuracy.</p>
      {report.rows.map(r => <p key={r.label}>
        <b>{r.label}</b> · {r.mapped}/18 mappings · {r.unneeded_stops} unnecessary pauses · median {r.median_ms} ms · p95 {r.p95_ms} ms
        {r.calls > 0 && <> · {r.calls} calls · {r.reported_tokens.toLocaleString("en-US")} reported tokens ·
          {" "}${r.list_usd.toFixed(4)} at uncached list rates · {r.unpriced} unpriced · actual billing unavailable</>}
      </p>)}
      <a href={url}>Inspect prompts, raw records and scoring code</a>
    </details>
    <label className="sheet-selector">Inspect a spreadsheet question
      <select value={active.id} onChange={e => choose(e.target.value)}>
        {tasks.map(t => <option key={t.id} value={t.id}>{t.id} · {t.question}</option>)}
      </select>
    </label>
    <div className="reader-case">
      <div className={other ? "reader-pair" : ""}>
        <Reference item={active} />
        {other && <Reference item={other} />}
      </div>
      <div className="sheet-observed">
        <b>Recorded result · {active.id}</b>
        {other && <button type="button" className="secondary" onClick={() => choose(other.id)}>Switch to {other.id}</button>}
      </div>
      {active.parts.map(part => <div key={part.label} className="trial-part">
        <b>{part.label}</b>
        <span className={part.correct ? "reader-ok" : "reader-miss"}>{part.result}</span>
        <small>{part.ms} ms · {part.model}</small>
      </div>)}
      <details className="sheet-csv">
        <summary>Source rows and column letters</summary>
        {active.expected && <p>{names.map((n, i) => n + " " + Object.values(active.expected!.mapping)[i]).join(" · ")}</p>}
        <pre>{selected.csv.trim()}</pre>
      </details>
    </div>
    <p><a href={url}>Reproduce with <code>make sheets</code> · no key needed</a></p>
  </article>;
}
