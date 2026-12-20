import { useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import Layers02Icon from "@hugeicons/core-free-icons/Layers02Icon";
import UserGroupIcon from "@hugeicons/core-free-icons/UserGroupIcon";
import Database01Icon from "@hugeicons/core-free-icons/Database01Icon";
import Refresh01Icon from "@hugeicons/core-free-icons/Refresh01Icon";
import ArrowRight02Icon from "@hugeicons/core-free-icons/ArrowRight02Icon";
import { Arrow } from "../components/Brand";
import { Icon } from "../components/Icon";
import { startingPlan, PlanEditor } from "./PlanEditor";
import {
  draftFor,
  editContext,
  saveDraft,
  recent,
  request,
  title,
  useTask,
  type Dataset,
  type Schema,
  type Snapshot,
} from "../client";

type Catalog = { catalog: Schema["DatasetList"] };

export function Statistics({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className="statistics">
      {items.map(([label, value], index) => (
        <div key={index}>
          <dt>
            <Icon icon={[Database01Icon, UserGroupIcon, Layers02Icon][index]} size={18} />
            {label}
          </dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function example(data: Dataset) {
  const [a, b] = data.group.categories;
  return data.examples[0]?.claim ?? `${a.label} had a higher ${data.metrics[0].label} than ${b.label} overall.`;
}

type DashboardProps = Catalog & { snapshot?: Snapshot; overview: boolean };
export function Dashboard(props: DashboardProps) {
  if (!props.snapshot && !props.catalog.datasets.length)
    return (
      <section>
        <h2>No samples available</h2>
        <p>
          The sample tables could not be verified. <Link to="/import">Paste a table</Link> to check your own
          counts.
        </p>
      </section>
    );
  return <ClaimEditor {...props} />;
}
function ClaimEditor({ catalog, snapshot, overview }: DashboardProps) {
  const [query] = useSearchParams();
  const { state } = useLocation();
  const prior = editContext.get(state?.parent);
  const datasets = snapshot ? [...catalog.datasets, snapshot.dataset] : catalog.datasets;
  const [data, setData] = useState(
    datasets.find((d) => d.id === (query.get("data") || "airlines")) ?? datasets[0],
  );
  const [claim, setClaim] = useState<string>(
    () => draftFor(state?.parent) ?? prior?.normalized_claim ?? (data ? example(data) : ""),
  );
  // A confirmed rate already determines the metric. Do not parse a generated sentence again.
  const [structured, setStructured] = useState(() => !!state?.confirmedRate && data.id === "custom");
  const [plan, setPlan] = useState<Schema["Plan"]>(() => prior?.plan ?? startingPlan(data));
  const [preview, setPreview] = useState<Schema["InterpretationOut"]>();
  const [live, setLive] = useState(false);
  const { busy, error, execute, setError } = useTask();
  const navigate = useNavigate();
  if (
    !data ||
    (query.has("data") && !datasets.some((d) => d.id === query.get("data"))) ||
    (query.get("data") === "custom" &&
      (!snapshot || (prior?.snapshot_id && prior.snapshot_id !== snapshot.snapshot_id)))
  ) {
    return (
      <p>
        That table is unavailable. <Link to="/datasets">Choose another dataset</Link> or{" "}
        <Link to="/import">import a table</Link>
      </p>
    );
  }
  const custom = data.origin === "user_supplied";
  function change(next: Dataset) {
    setData(next);
    setClaim(example(next));
    setPlan(startingPlan(next));
    setPreview(undefined);
    setError("");
    setLive(false);
  }
  function previewClaim() {
    void execute(async (signal) => {
      const result = await request<Schema["InterpretationOut"]>(
        "/preview",
        { claim, ...(custom ? { snapshot_id: snapshot?.snapshot_id } : { dataset_id: data.id }) },
        signal,
      );
      setPreview(result);
      if (result.plan) {
        setPlan(result.plan);
        setStructured(true);
      }
    });
  }
  function investigate() {
    if (busy || (!structured && !claim.trim())) return;
    if (structured && plan.group_a === plan.group_b) return setError("Choose two different groups.");
    if (structured && plan.filters.some((f) => !f.values.length))
      return setError("Include at least one category.");
    void execute(async (signal) => {
      const payload: Schema["RunRequest"] = {
        ...(custom ? { snapshot_id: snapshot?.snapshot_id } : { dataset_id: data.id }),
        mode: live && !structured ? "live" : "structured",
        interpret_with_nexus: live && !structured,
        ...(structured ? { plan } : { claim }),
        parent_run_id: prior?.dataset_id === data.id ? state.parent : undefined,
        client_request_id: crypto.randomUUID(),
      };
      const run = await request<Schema["RunAccepted"]>("/runs", payload, signal);
      if (!structured) saveDraft(run.run_id, claim);
      navigate("/runs/" + run.run_id);
    });
  }
  return (
    <section className="overview">
      {overview && (
        <>
          <div className="title-row">
            <h2>Dataset overview</h2>
            <div className="refresh">
              <span>{data.origin === "synthetic" ? "Synthetic" : custom ? "Your table" : "Sample data"}</span>
              <button
                className="icon-button"
                title="Reset sample"
                aria-label="Reset sample"
                onClick={() => change(datasets[0])}
              >
                <Icon icon={Refresh01Icon} size={18} />
              </button>
            </div>
          </div>
          <Statistics
            items={[
              [data.represented_unit, data.represented_count.toLocaleString("en-US")],
              [data.group.noun_plural, data.group.categories.length],
              [data.stratum.noun_plural, data.stratum.categories.length],
            ]}
          />
          <div className="shortcuts">
            <Link to="/check?data=airlines">
              <img alt="" src="/art/orbit-small.webp" width="480" height="320" />
              <strong>Airline delays</strong>
              <span>Compare delays at five airports.</span>
              <span className="shortcut-link">
                Try sample <Arrow />
              </span>
            </Link>
            <Link to="/import">
              <img alt="" src="/art/rows-small.webp" width="480" height="320" />
              <strong>Your own data</strong>
              <span>Check counts from a spreadsheet.</span>
              <span className="shortcut-link">
                Import table <Arrow />
              </span>
            </Link>
          </div>
        </>
      )}
      {!overview && (
        <div className="editor-art">
          <img alt="" src="/art/orbit-small.webp" width="480" height="320" />
          <strong>Rowproof</strong>
          <span>Check a comparison against the counts.</span>
        </div>
      )}
      <div className="title-row">
        {overview ? <h3>Does the headline hold up?</h3> : <h2>Does the headline hold up?</h2>}
        <Link to="/datasets">
          View datasets <Icon icon={ArrowRight02Icon} />
        </Link>
      </div>
      <form
        className="editor"
        onSubmit={(event) => {
          event.preventDefault();
          investigate();
        }}
      >
        <fieldset disabled={busy}>
          <label>
            Dataset
            <select value={data.id} onChange={(e) => change(datasets.find((d) => d.id === e.target.value)!)}>
              {datasets.map((d) => (
                <option value={d.id} key={d.id}>
                  {title(d)}
                </option>
              ))}
            </select>
          </label>
          {custom && (
            <div>
              <strong>{data.sources[0]?.label}</strong> · <Link to="/import?edit=1">Edit table</Link>
            </div>
          )}
          <div className="switcher">
            <button
              className={structured ? "secondary" : ""}
              type="button"
              aria-pressed={!structured}
              onClick={() => {
                setStructured(false);
                setError("");
              }}
            >
              Write a claim
            </button>
            <button
              className={!structured ? "secondary" : ""}
              type="button"
              aria-pressed={structured}
              onClick={() => {
                setStructured(true);
                setError("");
              }}
            >
              Build a comparison
            </button>
          </div>
          {preview && (
            <div>
              <p className="muted">Draft · {claim}</p>
              {preview.bindings.map((b, i) => (
                <span key={i} className="binding">
                  {b.field} · {b.text}
                </span>
              ))}
              {!preview.plan && !structured && (
                <>
                  <p>{preview.issues.map((i) => i.message).join(" ")}</p>
                  <div className="actions">
                    {preview.options.map((o) => (
                      <button
                        type="button"
                        className="secondary"
                        key={o.id}
                        onClick={() => {
                          setPlan(o.plan);
                          setStructured(true);
                        }}
                      >
                        {o.label}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
          {structured ? (
            <PlanEditor data={data} plan={plan} onChange={setPlan} />
          ) : (
            <label>
              Claim
              <textarea
                required
                maxLength={500}
                value={claim}
                rows={2}
                placeholder="Compare two groups in this table"
                onChange={(e) => {
                  setPreview(undefined);
                  setClaim(e.target.value);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                    e.preventDefault();
                    investigate();
                  }
                }}
              />
            </label>
          )}
          {!structured && catalog.live_available && (
            <label className="opt-in">
              <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} />
              Interpret text with Nexus. Sends my claim, schema, category labels and follow-ups. Wording review may
              send candidate summaries.
            </label>
          )}
          <div className="actions">
            <button disabled={!structured && !claim.trim()}>{busy ? "Starting…" : "Investigate"}</button>
            {!structured && (
              <button className="secondary" type="button" disabled={!claim.trim()} onClick={previewClaim}>
                Preview interpretation
              </button>
            )}
            <Link to="/import">Paste a table</Link>
            <span className="muted">{data.publisher}</span>
          </div>
        </fieldset>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>
      {!overview && (
        <>
          <p className="muted">
            {data.grain} {data.source_period}
          </p>
          <Source data={data} />
        </>
      )}
    </section>
  );
}

export function Source({ data }: { data: Dataset }) {
  return (
    <details>
      <summary>Source and limitations</summary>
      <p>
        {title(data)} · {data.publisher} · {data.source_period}
      </p>
      {data.sources.map((s) => (
        <p key={s.label}>
          {s.url && /^https?:/.test(s.url) ? (
            <a href={s.url} target="_blank" rel="noreferrer">
              {s.label} <Arrow />
            </a>
          ) : (
            s.label
          )}
        </p>
      ))}
      <ul>
        {data.caveats.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      <p>
        Data fingerprint <code>{data.data_sha256}</code>
      </p>
    </details>
  );
}

export function DatasetList({ catalog }: Catalog) {
  return (
    <section>
      <h2>Choose a dataset</h2>
      <p>
        Start with a published comparison, try the synthetic example or{" "}
        <Link to="/import">bring your own table</Link>.
      </p>
      {catalog.datasets.map((d) => (
        <article key={d.id}>
          <div className="title-row">
            <h3>{title(d)}</h3>
            <Link to={"/check?data=" + d.id}>
              Check claim <Arrow />
            </Link>
          </div>
          <p>{d.examples[0].claim}</p>
          <p className="muted">
            {d.row_count} rows · {d.represented_count.toLocaleString("en-US")} {d.represented_unit} ·{" "}
            {d.source_period}
          </p>
          <Source data={d} />
        </article>
      ))}
      {catalog.unavailable.map((d) => (
        <p className="warn" key={d.id}>
          {d.id} unavailable. {d.reason}
        </p>
      ))}
    </section>
  );
}

export function History({ catalog }: Catalog) {
  const [items] = useState(() => recent().filter((item) => Date.now() / 1000 - item.created < 86400));
  return (
    <section>
      <h2>Recent investigations</h2>
      <p>Checks opened in this tab in the last 24 hours. Download evidence to keep a copy.</p>
      {items.length ? (
        items.map((item) => (
          <Link className="history-link" key={item.id} to={"/runs/" + item.id}>
            <span>{catalog.datasets.find((d) => d.id === item.dataset)?.title ?? "Your table"}</span>
            <time>{new Date(item.created * 1000).toLocaleString()}</time>
            <Arrow />
          </Link>
        ))
      ) : (
        <Link to="/check">
          Check your first claim <Arrow />
        </Link>
      )}
    </section>
  );
}
