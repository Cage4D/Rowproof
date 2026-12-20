import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  base,
  draftFor,
  saveDraft,
  viewKey,
  editContext,
  providerMessage,
  remember,
  request,
  title,
  useTask,
  type Dataset,
  type Run,
  type Schema,
  type Snapshot,
} from "../client";
import { Source, Statistics } from "./Dashboard";
import { Evidence, FactDialog, Wording } from "./Evidence";
import { DeleteTable } from "./ImportTable";
import { Mix } from "./Mix";

const stages: Record<string, string> = {
  accepted: "Starting investigation…",
  interpreting: "Reading the claim…",
  computing: "Checking the evidence…",
  "model.started": "Interpreting the comparison…",
  "plan.ready": "Checking the plan…",
  "baseline.ready": "Comparing the groups…",
  "check.completed": "Testing the comparison…",
  "narrative.ready": "Preparing the result…",
};

export function Investigation({
  catalog,
  snapshot,
  onDelete,
}: {
  catalog: Schema["DatasetList"];
  snapshot?: Snapshot;
  onDelete: (id: string) => void;
}) {
  const { id } = useParams();
  const [saved, setSaved] = useState<Schema["ScenarioOut"]>();
  const [oldTable, setOldTable] = useState<Snapshot>();
  const [baseline, setBaseline] = useState("");
  const [warning, setWarning] = useState("");
  const [run, setRun] = useState<Run>();
  const [revision, setRevision] = useState(0);
  const [stage, setStage] = useState("");
  const [problem, setProblem] = useState("");
  const { execute, busy, error } = useTask();
  const path = "/runs/" + encodeURIComponent(id!);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let stream: EventSource | undefined;
    let timer: number;
    let reconnects = 0;
    let lastSeen = 0;
    const started = performance.now();
    const clock = window.setInterval(
      () =>
        setStage((prev) => prev.split(" · ")[0] + " · " + Math.floor((performance.now() - started) / 1000) + "s"),
      1000,
    );
    async function read(poll = false) {
      try {
        const next = await request<Run>(path, undefined, signal);
        if (signal.aborted) return;
        if (!(next.state in stages)) {
          clearInterval(clock);
          const key = viewKey(next.run_id);
          const code = sessionStorage.getItem(key);
          if (next.snapshot_id && next.snapshot_id !== snapshot?.snapshot_id) {
            const table = await request<Schema["SnapshotDetails"]>(
              "/snapshots/" + next.snapshot_id,
              undefined,
              signal,
            );
            if (!signal.aborted) setOldTable(table);
          }
          if (code && next.result) {
            try {
              const saved = await request<Schema["ScenarioOut"]>(
                path + "/scenarios/" + encodeURIComponent(code),
                undefined,
                signal,
              );
              if (!signal.aborted) setSaved(saved);
            } catch {
              if (!signal.aborted)
                setWarning(
                  "Saved comparison unavailable. Showing the original figures. Verify the evidence before use.",
                );
            }
          }
        }
        if (signal.aborted) return;
        setRun(next);
        remember(next);
        if (!(next.state in stages)) return;
        setStage((prev) => prev || stages[next.state]);
        if (poll || !window.EventSource) {
          timer = window.setTimeout(() => read(true), 800);
          return;
        }
        stream = new EventSource(base + path + "/events?after=" + lastSeen);
        for (const key of Object.keys(stages))
          stream.addEventListener(key, (event) => {
            const seq = Number((event as MessageEvent).lastEventId);
            if (seq > lastSeen && !signal.aborted) {
              lastSeen = seq;
              setStage(stages[key]);
            }
          });
        stream.addEventListener("baseline.ready", (event) => {
          const summary = JSON.parse((event as MessageEvent).data).payload.summary;
          if (!signal.aborted) setBaseline(summary);
        });
        const finish = () => {
          stream?.close();
          if (!signal.aborted) void read(true);
        };
        stream.addEventListener("choice.required", (event) => {
          if (Number((event as MessageEvent).lastEventId) > next.last_seq) finish();
        });
        stream.addEventListener("run.finished", finish);
        stream.onerror = () => {
          stream?.close();
          if (!signal.aborted) void read(++reconnects > 1);
        };
      } catch (e) {
        clearInterval(clock);
        if (!signal.aborted) setProblem((e as Error).message);
      }
    }
    void read();
    return () => {
      controller.abort();
      stream?.close();
      clearTimeout(timer);
      clearInterval(clock);
    };
  }, [path, revision, snapshot?.snapshot_id]);

  function update(action: string, body: object) {
    void execute(async (signal) => {
      await request(path + "/" + action, body, signal);
      setRevision((v) => v + 1);
    });
  }
  if (problem)
    return (
      <section>
        <p role="alert" className="error">
          {problem}
        </p>
        <div className="actions">
          <button
            onClick={() => {
              setProblem("");
              setRevision((v) => v + 1);
            }}
          >
            Retry
          </button>
          <Link to="/check">Start a new check</Link>
        </div>
      </section>
    );
  if (!run) return <p role="status">Opening investigation…</p>;
  const data = run.snapshot_id
    ? snapshot?.snapshot_id === run.snapshot_id
      ? snapshot.dataset
      : oldTable?.dataset
    : catalog.datasets.find((d) => d.id === run.dataset_id);
  const draft = draftFor(run.run_id);
  const claim = run.normalized_claim ?? draft ?? "";
  const edit = run.superseded_by ? (
    <Link to={"/runs/" + run.superseded_by}>Open latest edit</Link>
  ) : run.table_current ? (
    <Link
      to={"/check?data=" + encodeURIComponent(run.dataset_id)}
      state={{ parent: run.run_id }}
      onClick={() => {
        editContext.clear();
        editContext.set(run.run_id, {
          plan: run.plan,
          normalized_claim: run.normalized_claim,
          dataset_id: run.dataset_id,
          snapshot_id: run.snapshot_id,
        });
      }}
    >
      Edit claim
    </Link>
  ) : (
    <Link to="/check?data=custom">Open current table</Link>
  );
  if (!run.result)
    return (
      <section>
        <h2>
          {run.state === "awaiting_choice"
            ? "Clarify the claim"
            : run.state === "cancelled"
              ? "Investigation cancelled"
              : run.state === "failed"
                ? "Investigation failed"
                : "Checking the headline"}
        </h2>
        <p>{claim}</p>
        {run.state in stages && <p role="status">{stage || stages[run.state]}</p>}
        {baseline && <p role="status">{baseline} Remaining checks are still running.</p>}
        {run.reason === "interrupted" ? (
          <p className="warn">The server restarted before this check finished. Reopen the editor and check the wording again.</p>
        ) : run.reason && <p className="warn">{run.reason}</p>}
        {run.issues.map((item) => (
          <p key={item.code}>{item.message || item.code}</p>
        ))}
        {run.state === "awaiting_choice" && (
          <>
            {run.provider.status === "degraded" && (
              <p className="warn">{providerMessage(run.provider.reason)} Rowproof used fixed rules.</p>
            )}
            {run.choices.length > 0 && (
              <p>Check the groups, filters and direction before choosing. Selecting a reading starts the calculation.</p>
            )}
            {run.parent_claim && <p>Previous comparison · {run.parent_claim}</p>}
            <ReaderImpact run={run} />
            <details>
              <summary>Reading details · {run.provider.status === "live" ? "Nexus assisted" : "Fixed rules"}</summary>
              {run.trace.length ? <ReaderTrace run={run} /> : <p>No model call for this reading.</p>}
              <Link to="/evaluation">Compare the readers</Link>
            </details>
          </>
        )}
        <div className="actions">
          {run.choices.map((choice) => (
            <button key={choice.id} disabled={busy} onClick={() => update("resolve", { choice_id: choice.id })}>
              {choice.label}
            </button>
          ))}
          {run.state in stages ? (
            <button className="secondary" disabled={busy} onClick={() => update("cancel", {})}>
              Cancel
            </button>
          ) : (
            <>
              {edit}
              {run.state === "awaiting_choice" && (
                <button className="secondary" disabled={busy} onClick={() => update("cancel", {})}>
                  Cancel
                </button>
              )}
            </>
          )}
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </section>
    );
  return (
    <>
      {warning && (
        <p role="alert" className="warn">
          {warning}
        </p>
      )}
      <Results live={catalog.live_available} run={run} data={data} edit={edit} claim={claim} draft={draft} saved={saved} onDelete={onDelete} />
    </>
  );
}

type Cell = Schema["Cell"];
type Inspect = { id: string; scenario?: string };
function Results({
  live,
  run,
  data,
  edit,
  claim,
  draft,
  saved,
  onDelete,
}: {
  live: boolean;
  run: Run;
  data?: Dataset;
  edit: React.ReactNode;
  claim: string;
  draft?: string;
  saved?: Schema["ScenarioOut"];
  onDelete: (id: string) => void;
}) {
  const [scenario, setScenario] = useState(saved);
  const [changing, setChanging] = useState(false);
  const [recheck, setRecheck] = useState(0);
  const locked = !!run.superseded_by || !run.table_current;
  const [blocked, setBlocked] = useState(run.result!.stress_test.some((r) => r.status === "Does not match"));
  const [fact, setFact] = useState<Inspect>();
  const [consult, setConsult] = useState(run.mode === "live" && live);
  const [objection, setObjection] = useState(data?.suggested_objection ?? "");
  const [replay, setReplay] = useState<Schema["ReplayOut"]>();
  const { execute, busy, error } = useTask();
  const navigate = useNavigate();
  const path = "/runs/" + run.run_id;
  const { comparison, verdict } = run.result!;
  const consistent = run.plan?.scope === "overall" && verdict.claim.status === "supported"
    && comparison.metric.kind === "rate" && comparison.strata.length > 1
    && (verdict.observed === "lower" || verdict.observed === "higher")
    && comparison.strata.every(row => row.direction === verdict.observed);
  const current = scenario?.result ?? run.result!;
  const code = scenario?.scenario_id;
  const show = (cell: Cell | null, original = false) =>
    cell ? (
      <button
        type="button"
        className="number"
        title={"Inspect " + cell.display}
        onClick={() => setFact({ id: cell.fact_id, scenario: original ? undefined : code })}
      >
        {cell.display}
      </button>
    ) : (
      "Unavailable"
    );

  function challenge(omit?: string) {
    void execute(async (signal) => {
      const child = await request<Schema["RunAccepted"]>(
        path + "/challenge",
        {
          expected_revision: run.revision,
          ...(omit ? { change: { omit_stratum: omit } } : { objection }),
          mode: !omit && consult ? "live" : "structured",
          client_request_id: crypto.randomUUID(),
        },
        signal,
      );
      if (!omit) saveDraft(child.run_id, objection);
      navigate("/runs/" + child.run_id);
    });
  }
  return (
    <section className="results">
      <div className="investigation-body">
        <div className="title-row">
          <span className="muted">{data ? title(data) : "User-supplied table (unverified)"}</span>
          {run.snapshot_id && run.table_current && <Link to="/import?edit=1">Edit table</Link>}
          {edit}
        </div>
        {locked && (
          <p className="warn">
            Read-only result. {run.superseded_by ? "The claim has a newer edit." : "The table has been replaced."}
          </p>
        )}
        {run.parent_claim && (
          <div className="prior">
            <Link to={"/runs/" + run.parent_id}>Original investigation</Link> · {run.parent_claim}
            <br />
            Changed {run.changes.map((c) => c.field.replaceAll("_", " ")).join(", ") || "wording only"}
          </div>
        )}
        <h2>{verdict.headline}</h2>
        <p className="claim">“{claim || verdict.normalized_claim}”</p>
        <div className="key-finding">
          {verdict.qualification && <p className="qualification">{verdict.qualification}</p>}
          {!verdict.qualification && consistent && (
            <p className="qualification">
              {comparison.a.label} also had the {verdict.observed} {comparison.metric.label} in all {comparison.strata.length} selected {data?.stratum.noun_plural ?? "categories"}.
            </p>
          )}
          {!locked && (
            <div className="next-actions">
              <a href="#wording">Review correction</a>
              <a href="#challenge">Challenge this result</a>
            </div>
          )}
        </div>
        {verdict.claim.counterexample && (
          <p className="warn">
            Counterexample ·{" "}
            {comparison.strata.find((row) => row.key === verdict.claim.counterexample)?.label ??
              verdict.claim.counterexample}{" "}
            · {verdict.claim.reason}
          </p>
        )}
        {run.plan?.scope.endsWith("_shared") && !verdict.claim.counterexample && <p>{verdict.claim.reason}</p>}
        {verdict.claim.magnitude && (
          <p>
            {verdict.claim.reason} Actual difference · {verdict.claim.magnitude.actual_display}
          </p>
        )}
        {run.state === "partial" && (
          <p className="warn">Some checks are incomplete. See the claim stress test below.</p>
        )}
        {run.provider.status === "degraded" && (
          <p className="warn" role="status">{providerMessage(run.provider.reason)} Rowproof used fixed rules.</p>
        )}
        <Statistics
          items={[
            ...[comparison.a, comparison.b].map((group): [string, React.ReactNode] => [
              group.label,
              <>
                {show(group.value, true)}
                {group.events && group.eligible && (
                  <small>
                    {show(group.events, true)} / {show(group.eligible, true)}
                  </small>
                )}
              </>,
            ]),
            ["Observed gap", show(comparison.gap, true)],
          ]}
        />
        <p className="muted measure">
          {comparison.metric.label} · {comparison.a.label} minus {comparison.b.label}
          {comparison.metric.kind === "rate" && " · pp means percentage points"}
        </p>
        <ReaderImpact run={run} />
        {draft && draft !== claim && (
          <details className="draft">
            <summary>Original wording · only the comparison above was checked</summary>
            <p>{draft}</p>
            {run.bindings.map((b, i) => (
              <span className="binding" key={i}>
                {b.field} · {b.text}
              </span>
            ))}
          </details>
        )}
        {data && (
          <p className="muted credit">
            {data.sources[0]?.url ? (
              <a target="_blank" rel="noreferrer" href={data.sources[0].url}>
                {data.sources[0].label}
              </a>
            ) : (
              data.sources[0]?.label
            )}{" "}
            <span> · {data.source_period}</span>
          </p>
        )}
        <Mix
          setChanging={setChanging}
          download={
            changing ? (
              <span>Updating evidence…</span>
            ) : (
              <a
                href={base + path + "/bundle" + (code ? "?scenario_id=" + encodeURIComponent(code) : "")}
                download
              >
                Download evidence
              </a>
            )
          }
          locked={locked}
          keepOmission={challenge}
          run={run}
          scenario={scenario}
          onChange={(next) => {
            if (next) sessionStorage.setItem(viewKey(run.run_id), next.scenario_id);
            else sessionStorage.removeItem(viewKey(run.run_id));
            setScenario(next);
            setReplay(undefined);
          }}
          show={show}
        />
        {!locked && (
          <>
            <Wording
              scenario={code}
              changing={changing}
              run={run}
              mismatch={blocked || current.stress_test.some((r) => r.status === "Does not match")}
              invalidate={() => {
                setReplay(undefined);
                setRecheck((r) => r + 1);
              }}
            />
            {scenario && (
              <p className="muted">
                Wording and objections use the original selection. The download also includes your selected
                scenario.
              </p>
            )}
            <h3 id="challenge">Challenge the comparison</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                challenge();
              }}
            >
              <label>
                What would you change?
                <textarea
                  rows={2}
                  value={objection}
                  maxLength={500}
                  onChange={(e) => setObjection(e.target.value)}
                />
              </label>
              {live && (!run.snapshot_id || run.mode === "live") && (
                <label className="opt-in consult-reader">
                  <input type="checkbox" checked={consult} onChange={(e) => setConsult(e.target.checked)} />
                  <span><b>Ask Nexus to interpret this follow-up</b>
                    <small>Send the question, comparison and labels. Rowproof calculates the answer from the table.
                      A later wording review on this result can send correction options.</small>
                  </span>
                </label>
              )}
              <div className="actions">
                <button disabled={busy || !objection.trim()}>{busy ? "Testing…" : "Test objection"}</button>
              </div>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
            </form>
          </>
        )}
      </div>
      <div className="support">
        <h3 id="stress">Claim stress test</h3>
        <p>
          {current.verdict.coverage.completed} of {current.verdict.coverage.eligible} eligible checks completed ·{" "}
          {current.verdict.coverage.skipped} skipped · {current.verdict.coverage.failed} failed
        </p>
        {Array.from(new Set(current.checks.flatMap((c) => c.notices))).map((n) => (
          <p key={n} className="warn">
            {n}
          </p>
        ))}
        {current.verdict.findings.length > 1 && (
          <details>
            <summary>Other findings</summary>
            {current.verdict.findings.slice(1).map((f) => (
              <p key={f.id}>{f.title}</p>
            ))}
          </details>
        )}
        {current.stress_test.map((item) => {
          const verified = item.id === "evidence_replay" && replay;
          return (
            <details key={item.id}>
              <summary>
                {item.question}{" "}
                <b>
                  {verified
                    ? replay.matched
                      ? "Verified"
                      : "Does not match"
                    : item.id === "evidence_replay" && recheck
                      ? "Not yet verified"
                      : item.status}
                </b>
              </summary>
              <p>
                {verified
                  ? `${replay.facts_checked} facts checked.`
                  : item.id === "evidence_replay" && recheck
                    ? "Run verification for the revised evidence."
                    : item.detail}
              </p>
              <p>{item.assumption}</p>
              {data && <p className="muted">Source · {data.sources[0]?.label}</p>}
              <p>
                <code>{item.formula}</code>
              </p>
              <div className="actions">
                {item.fact_ids.map((id) => (
                  <button className="secondary" key={id} onClick={() => setFact({ id, scenario: code })}>
                    {id} · {current.facts[id]?.display}
                  </button>
                ))}
              </div>
            </details>
          );
        })}
        <Evidence
          changing={changing}
          key={(code ?? "base") + recheck}
          path={path}
          scenario={code}
          replay={replay}
          onReplay={(v) => {
            setReplay(v);
            setBlocked(!v.matched);
          }}
        />
        {data && <Source data={data} />}
        <Link to="/method#testing">How we tested this</Link> · <Link to="/evaluation">Compare the readers</Link>
        <details>
          <summary>Calculation and model details</summary>
          <p>{verdict.normalized_claim}</p>
          {scenario && (
            <p>
              {scenario.cached ? "Reused a saved calculation" : "Recomputed the comparison"} · No model call for
              this adjustment
            </p>
          )}
          <pre>{JSON.stringify(scenario?.effective_plan ?? run.plan, null, 2)}</pre>
          {run.changes.length > 0 && <pre>{JSON.stringify(run.changes, null, 2)}</pre>}
          <p>{verdict.claim.reason}</p>
          <p>
            {run.provider.status === "live" ? "Nexus" : "Fixed rules"} · {verdict.coverage.completed} of{" "}
            {verdict.coverage.eligible} eligible checks completed
          </p>
          <ReaderTrace run={run} />
          {current.checks.map((check) => (
            <p key={check.check_id}>
              {check.title} · {check.status} · {check.summary}
            </p>
          ))}
        </details>
        {run.snapshot_id && <DeleteTable id={run.snapshot_id} onDelete={onDelete} />}
      </div>
      {fact && <FactDialog path={path} inspect={fact} onClose={() => setFact(undefined)} />}
    </section>
  );
}

function ReaderTrace({ run }: { run: Run }) {
  return run.trace.map((trace, i) => (
    <p key={i}>
      {trace.stage} · attempt {trace.attempt} · {trace.detail.label} · {trace.status} ·{" "}
      {trace.detail.reasons.join(", ")} · Requested {trace.requested} · Returned{" "}
      {trace.returned ?? "unavailable"} · {trace.duration_ms} ms
      {trace.usage?.total_tokens != null && ` · ${trace.usage.total_tokens} tokens`}
    </p>
  ));
}

const evidenceLabel = {
  same: "Both readers put the same interpretation first.",
  added_option: "Nexus added an interpretation the fixed rules missed.",
  reordered: "Nexus moved another interpretation to the top.",
  confirmation: "Nexus asked you to confirm a reading the fixed rules accepted.",
  withheld: "The assisted reader returned no usable interpretation.",
};

function ReaderImpact({ run }: { run: Run }) {
  const comparison = run.reader_comparison;
  const calls = run.trace.filter((t) => t.stage === "interpret" || t.stage === "challenge");
  const served = calls.find((t) => t.status === "validated");
  if (!comparison || !served) return null;
  const time = calls.reduce((total, t) => total + t.duration_ms, 0);
  return (
    <div className="reader-impact">
      <b>{evidenceLabel[comparison.effect]}</b>
      <small>Nexus Auto · {served.returned ?? "Model undisclosed"} · {time} ms{calls.length > 1 && ` across ${calls.length} attempts`}</small>
      <details>
        <summary>Compare interpretations</summary>
        <p><b>Fixed rules</b> · {comparison.fixed_first ?? "No suggestion"}</p>
        <p><b>With Nexus</b> · {comparison.assisted_first ?? "No suggestion"}</p>
        <p>These are the first readings of the same words. Only your selected comparison determines the calculation.</p>
        <Link to="/evaluation">See the reader evaluation</Link>
      </details>
    </div>
  );
}
