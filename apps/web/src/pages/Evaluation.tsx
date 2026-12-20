import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { request, type Schema, useTask } from "../client";
import SheetReport from "./SheetReport";
import Comparison from "./Comparison";
import report from "./reader-results.json";
import "./evaluation.css";

const { cases, totals, regression, transfer } = report;
const { fixed_paired: fixed, auto, nexus_changes } = totals;
const delta = nexus_changes.after_first_option;
const audit = "https://github.com/Cage4D/Rowproof/blob/main/docs/reader-audit.md";
type Case = (typeof cases)[number];
const subsets: Record<string, [string, Case[]]> = {
  all: ["All cases", cases],
  helped: ["Nexus helped", cases.filter((c) => delta.wins.includes(c.id))],
  missed: ["Both missed", cases.filter((c) => !c.fixed.success && !c.auto.success)],
  stop: ["Withhold", cases.filter((c) => c.verdict === "withhold")],
  follow: ["Follow-ups", cases.filter((c) => c.parent)],
};

function Measurement({ name, result }: { name: string; result: typeof fixed | typeof auto }) {
  const { clear, follow_up, initial, stop } = result;
  return (
    <div className="measurement">
      <b>{name}</b>
      <strong>{clear.after_first_option}<small> / {clear.n} clear requests</small></strong>
      <div className="reader-track" aria-hidden="true">
        {Array.from({ length: clear.n }, (_, i) => <i key={i} className={i < clear.after_first_option ? "hit" : ""} />)}
      </div>
      <div>{initial.after_first_option}/{initial.n} opening claims · {follow_up.after_first_option}/{follow_up.n} follow-ups</div>
      <div className="muted">{stop.first}/{stop.n} correct stops · {result.median_ms} ms median</div>
    </div>
  );
}

function Reading({ name, result, stop }: { name: string; result: Case["fixed"] | Case["auto"] | Case["repeat"]; stop: boolean }) {
  const immediate = result.state === "complete";
  const outcome = !result.success ? "Missed" : stop ? "Withheld" : immediate ? "Answered immediately" : "Matched after selection";
  return (
    <div className="reader-response">
      <b>{name}</b>
      <div className={result.success ? "reader-ok" : "reader-miss"}>{outcome}</div>
      <p>{result.label ? <>{immediate ? "Answer" : "First suggestion"} · {result.label}</> : "Asked for clarification without a suggestion."}</p>
      <small>{result.ms} ms to first response{!stop && result.selectionMs != null && ` · ${result.selectionMs} ms to calculate`}</small>
      {result.attempts.map((a, i) => (
        <small key={i}>{a.model ?? "Model undisclosed"} · {a.status} · {a.tokens == null ? "Usage unavailable" : a.tokens + " tokens"}</small>
      ))}
    </div>
  );
}

function Reference({ item }: { item: Case }) {
  const navigate = useNavigate();
  const { execute, busy, error } = useTask();
  const plan = item.plan as Schema["Plan"] | null;
  function recalculate() {
    if (!plan) return;
    execute(async (signal) => {
      const run = await request<Schema["RunAccepted"]>("/runs", {
        dataset_id: plan.dataset_id, plan, mode: "structured", interpret_with_nexus: false,
        client_request_id: crypto.randomUUID(),
      } satisfies Schema["RunRequest"], signal);
      if (!signal.aborted) navigate("/runs/" + run.run_id);
    });
  }
  return (
    <div className="reader-reference">
      <b>Reference judgment · {item.verdict}</b>
      {item.claim && <p>{item.claim}</p>}
      <p>{item.explanation}</p>
      {item.detail && <p className="muted">{item.detail}</p>}
      {plan && (
        <div className="reader-recalculate">
          <button disabled={busy} onClick={recalculate}>{busy ? "Calculating…" : "Recalculate reference plan"}</button>
          <small>Uses the saved interpretation and current data. No model call.</small>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

function Explorer() {
  const [params, change] = useSearchParams();
  const key = params.get("filter") ?? "all";
  const filter = Object.hasOwn(subsets, key) ? key : "all";
  const options = subsets[filter][1];
  const item = options.find((c) => c.id === (params.get("case") ?? "R08")) ?? options[0];
  const index = options.indexOf(item);
  const move = (id: string) => change({ case: id, filter }, { replace: true });
  const stop = item.verdict === "withhold";
  return (
    <article className="reader-browser">
      <h3>Inspect the recorded answers</h3>
      <div className="reader-controls">
        <select value={filter} aria-label="Filter cases" onChange={(e) => {
          const next = e.target.value;
          change({ filter: next, case: subsets[next][1][0].id }, { replace: true });
        }}>
          {Object.entries(subsets).map(([id, [label, entries]]) => (
            <option key={id} value={id}>{label} ({entries.length})</option>
          ))}
        </select>
        <select value={item.id} aria-label="Choose a case" onChange={(e) => move(e.target.value)}>
          {options.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.prompt}</option>)}
        </select>
        <button className="secondary" disabled={index === 0} onClick={() => move(options[index - 1].id)}>Previous</button>
        <button className="secondary" disabled={index === options.length - 1} onClick={() => move(options[index + 1].id)}>Next</button>
      </div>
      <div className="reader-case">
        <div className="reader-question" aria-live="polite">
          <small>{item.id} · {item.dataset}</small>
          {item.parent && <p>Earlier claim · {item.parent}</p>}
          <h4>“{item.prompt}”</h4>
        </div>
        <div className="reader-pair">
          <Reading name="Fixed rules" result={item.fixed} stop={stop} />
          <Reading name="Nexus Auto" result={item.auto} stop={stop} />
        </div>
        {stop && <p className="reader-stop">Only the decision to pause earned credit. Any suggestion changes the question and needs review.</p>}
        <div className="reader-update">
          <details>
            <summary>Compare the revised readers on {item.id}</summary>
            <div className="reader-pair">
              <Reading name="Revised rules" result={item.updated} stop={stop} />
              <Reading name="Revised with Nexus" result={item.repeat} stop={stop} />
            </div>
          </details>
        </div>
        <Reference key={item.id} item={item} />
      </div>
    </article>
  );
}

export default function Evaluation() {
  const [params] = useSearchParams();
  return (
    <section className="reader-report">
      <div className="reader-kicker">Four approaches · 20 Dec 2026 · Recorded results</div>
      <h2>When did Nexus help?</h2>
      <SheetReport />
      <details className="prior-comparison">
        <summary>Earlier four-way tests · 20 and 10 tasks</summary>
        <Comparison />
      </details>
      <details className="prior-comparison" open={!!params.get("case")}>
        <summary>Earlier reader comparison · {totals.paired} pairs</summary>
      <p>
        On the original reader, Nexus helped with {delta.wins.length} follow-ups. Both readers missed the same
        five opening claims. Each answered only {auto.clear.first} of {auto.clear.n} clear requests correctly without a click.
      </p>
      <div className="reader-pair reader-scores">
        <Measurement name="Fixed rules" result={fixed} />
        <Measurement name="Nexus Auto" result={auto} />
      </div>
      <p>
        We counted a correct immediate answer or a correct result after selecting the first suggestion.
        A script always picked the first option without seeing the key. Timing ends at the first response.
      </p>
      <p className="reader-repeat">
        <b>After the fixes, both readers tied.</b> On these same 16 clear requests they each answered 3 immediately
        and 16 after the first suggestion was allowed. One Nexus request timed out and used fixed rules.
      </p>
      <details>
        <summary>Scoring, model calls and limitations</summary>
        <p>
          Two internal automated reviewers labeled 24 requests separately. A separate calculator checked exact differences
          and source rows from four familiar tables. The sample was small and deliberately challenging.
          This benchmark measures reader software. The <Link to="/study/results">human editor study</Link>{" "}
          reports participant results separately. The benchmark has no external validation.
        </p>
        <p>
          Nexus had {delta.wins.length} wins, {delta.losses.length} losses and {delta.ties.length} ties.
          Both readers offered suggestions on {auto.stop.options_on_stop} of the {auto.stop.n} required stops.
          Neither made a wrong automatic decision.
        </p>
        <p>
          {auto.calls} provider calls · {auto.fallbacks} fallbacks · {auto.reported_tokens.toLocaleString("en-US")} reported tokens.
          The recorded timings include the API and exclude the browser and reading time.
        </p>
        <a href={audit}>Read the protocol and download the records</a>
      </details>
      <Explorer />
      <h3>What changed after the comparison?</h3>
      <p>
        We improved how fixed rules handle exclusions, thresholds and group comparisons. On these now familiar
        questions, the revised rules answered {regression.clear.first}/{regression.clear.n} immediately and
        {" "}{regression.clear.after_first_option}/{regression.clear.n} with the first suggestion. All {regression.stop.n} required stops held.
      </p>
      <p>
        On 12 additional requests with one internal key, fixed rules answered {transfer.clear.first}/{transfer.clear.n} immediately.
        The original scorer credited 7/8 after selection. A review of the same records found that two equivalent
        filters selected identical rows, bringing that to {transfer.clear.after_first_option}/{transfer.clear.n}.
        All {transfer.stop.n} required stops held.
      </p>
      <p>
        The repeat used {report.revisedAuto.calls} additional calls, with {report.revisedAuto.median_ms} ms median time to
        the first response. This measures performance on questions we already knew.
      </p>
      <a href={audit}>Review both scores and reproduce the calculations</a>
      </details>
    </section>
  );
}
