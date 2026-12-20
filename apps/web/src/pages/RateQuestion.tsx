import { providerMessage, type Schema } from "../client";
import { roles } from "./SpreadsheetPreview";

type Match = Schema["RateMatch"];
type View = Schema["ImportView"];
export const sentQuestion = "Compare dispatch partners on items returned per parcels sent by drop-off area.";
export const receivedQuestion = "Which courier gets more returns among packages that reached the customer, split by area?";
export const literalReceived = "Compare dispatch partners on items returned per parcels delivered by drop-off area.";

const reasons: Record<string, string> = {
  events: "Which outcome should count? Name the event or choose its column below.",
  total: "Out of which population? Name the eligible records or choose Total below.",
  group: "Name the two-way comparison and the breakdown, or choose the columns below.",
  stratum: "Which category should both groups be split by?",
  unavailable: "Check that the headings describe two counts, two groups and a shared breakdown. This tool cannot add filters or infer causes.",
  inconsistent_counts: "Those counts cannot form a rate on every row. Check Events and Total below.",
  invalid_table: "This selection could not be pooled. Check for missing categories or duplicate rows before confirming.",
};

export function heading(view: View, letter?: string | null) {
  return view.columns.find(c => c.column === letter)?.heading || "Unresolved";
}

function leader(result: Match) {
  const [a, b] = result.preview;
  const diff = BigInt(a.events) * BigInt(b.total) - BigInt(b.events) * BigInt(a.total);
  return diff > 0n ? a.group : diff < 0n ? b.group : "";
}

function Formula({ view, result, previous }: {view: View; result: Match; previous: boolean}) {
  return <div className="formula">
    <small>{previous ? "Previous" : "Selected"} · {result.trace ? "Nexus Auto" : "Fixed rules"}</small>
    <b>{heading(view, result.columns.events)} ÷ {heading(view, result.columns.total)}</b>
    {result.preview.map(row => <div key={row.group} className="pool">
      <span>{row.group}</span><span>{row.events} / {row.total}</span>
      <strong>{(100 * row.events / row.total).toFixed(2)}%</strong>
    </div>)}
  </div>;
}

export default function RateQuestion({ view, live, sample, expanded, question, edit, match, chooseTotal, total, result, previous, busy }: {
  view: View; live: boolean; sample: boolean; expanded: boolean; question: string; edit: (text: string) => void;
  chooseTotal: (letter: string) => void; total: string;
  match: (consent: boolean) => void; result?: Match; previous?: Match; busy: boolean;
}) {
  const ready = question.trim().length >= 3;
  const trace = result?.trace;
  const before = previous?.preview.length === 2 && result?.preview.length === 2 &&
    previous.columns.group === result.columns.group && previous.columns.stratum === result.columns.stratum &&
    (previous.columns.total !== result.columns.total || previous.columns.events !== result.columns.events) ? previous : undefined;
  const changed = before && result && leader(before) && leader(result) && leader(before) !== leader(result);
  return (
    <details className="rate-question" open={sample || expanded || undefined}>
      <summary>{sample ? "Same sheet, two different rates" : "Match columns to a question"}</summary>
      {sample && <>
        <p>Try both definitions of a return. Start with all parcels sent, then count only those that reached a customer.</p>
        <div className="actions">
          <button className="secondary" type="button" aria-pressed={question === sentQuestion}
            onClick={() => edit(sentQuestion)}>All parcels sent</button>
          <button className="secondary" type="button" aria-pressed={question === receivedQuestion || question === literalReceived}
            onClick={() => edit(live ? receivedQuestion : literalReceived)}>Only delivered parcels</button>
        </div>
      </>}
      <label>Which rate do you want to compare?
        <textarea value={question} onChange={e => edit(e.target.value)} rows={2} maxLength={240}
          placeholder="Compare refunds per completed order by store, split by region." />
      </label>
      {live && <details>
        <summary>Preview what Nexus can see</summary>
        <p>{question.trim() || "Enter a question first."}</p>
        {view.columns.filter(c => c.heading).map(c =>
          <div key={c.column}>{c.column} · {c.heading.slice(0,60)} · {c.kinds.join(", ")}</div>)}
      </details>}
      <p className="muted">{live
        ? "Fixed rules run first. Ask Nexus shares your question, headings and cell types only if rules need help. Keep sensitive details out."
        : "Fixed rules work without a model. Try using the exact column names."}</p>
      <div className="actions">
        <button type="button" className={live ? "secondary" : ""} disabled={!ready} onClick={() => match(false)}>Try fixed rules</button>
        {live && <button type="button" disabled={!ready || !!result?.eligible_totals?.length || !!trace && result.status === "validated" && !!result.preview.length}
          onClick={() => match(true)}>Ask Nexus if needed</button>}
        {sample && question === receivedQuestion && <button className="secondary" type="button" onClick={() => edit(literalReceived)}>Use exact headings</button>}
      </div>
      <div role="status" aria-live="polite">
        {busy && <p>Checking the column choices…</p>}
        {!busy && result && <>
          {trace ? <p><b>Nexus Auto</b> · {trace.returned ?? "Model undisclosed"} · {trace.duration_ms} ms · {trace.status}
            <br />Fixed rules left {roles.filter(r => !result.fixed[r]).map(r => r === "stratum" ? "category" : r).join(", ")} open.</p>
            : <p><b>Fixed rules</b> · No model request</p>}
          {!!result.eligible_totals?.length && <div className="base-choice">
            <b>{heading(view, result.columns.events)} out of what?</b>
            <p>More than one total fits the counts. Choose the population you meant. Check that each event belongs to it.</p>
            <div className="actions">
              {result.eligible_totals.map(letter => <button type="button" key={letter} className="secondary"
                aria-pressed={total === letter} onClick={() => chooseTotal(letter)}>Use {heading(view, letter)}</button>)}
            </div>
            {total && <p>You chose {heading(view, total)}. Review all four columns below.</p>}
          </div>}
          {result.reason && !result.eligible_totals?.length && <p className="warn">{result.status === "degraded" ?
            providerMessage(result.reason) + " Choose the columns below or use the exact headings." : reasons[result.reason]}</p>}
          {result.preview.length === 2 && <>
            <div className="formula-grid">
              {before && <Formula view={view} result={before} previous />}
              <Formula view={view} result={result} previous={false} />
            </div>
            {changed && <p className="changed-leader">The higher rate shifts from <b>{leader(before)}</b> to <b>{leader(result)}</b>.</p>}
            <p className="muted">Preview from all rows. Rowproof calculated both rates. Check the formula and all four columns before confirming.</p>
          </>}
        </>}
      </div>
    </details>
  );
}
