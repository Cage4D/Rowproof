import { useLayoutEffect, useRef, useState } from "react";
import { Revision } from "./Revision";
import { base, providerMessage, request, useTask, type Run, type Schema } from "../client";

export function Evidence({
  path,
  scenario,
  changing,
  replay,
  onReplay,
}: {
  path: string;
  scenario?: string;
  changing: boolean;
  replay?: Schema["ReplayOut"];
  onReplay: (result: Schema["ReplayOut"]) => void;
}) {
  const { busy, error, execute } = useTask();

  return (
    <>
      <div className="actions">
        <button
          disabled={busy || changing}
          className="secondary"
          onClick={() =>
            execute(async (signal) => {
              const result = await request<Schema["ReplayOut"]>(
                path + "/replay",
                { scenario_id: scenario },
                signal,
              );
              if (!signal.aborted) onReplay(result);
            })
          }
        >
          {busy ? "Verifying…" : "Verify evidence"}
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {replay && (
        <p role="status" className={replay.matched ? "success" : "error"}>
          {replay.matched
            ? `Verified ${replay.facts_checked} facts. The calculations match the table.`
            : "Verification failed. Check the evidence before publishing."}{" "}
          {replay.independent.problems.join(" ")} {replay.diff.map((d) => d.fact_id).join(", ")}
          <br />
          Replay checks the calculations. Confirm the source separately.
        </p>
      )}
    </>
  );
}

export function Wording({
  run,
  mismatch,
  invalidate,
  scenario,
  changing,
}: {
  run: Run;
  mismatch: boolean;
  invalidate: () => void;
  scenario?: string;
  changing: boolean;
}) {
  const [options, setOptions] = useState<Schema["RepairsOut"]>();
  const [checked, setChecked] = useState<Schema["RecheckOut"]>();
  const [copied, setCopied] = useState(false);
  const [approved, setApproved] = useState("");
  const [manual, setManual] = useState(false);
  const { busy, error, execute } = useTask();
  const path = "/runs/" + run.run_id;
  const revision = { expected_revision: run.revision };
  return (
    <section id="wording">
      <h3>Copy corrected sentence</h3>
      <p>Review a correction to the original comparison, then check it against the counts.</p>
      {mismatch && (
        <p role="alert" className="error">
          Evidence mismatch. Copy is disabled until verification succeeds.
        </p>
      )}
      {options && (
        <p className="muted">
          {options.selection.source === "nexus" ? "Nexus selected a validated suggestion" : "Fixed rules"}{" "}
          {options.selection.reason && providerMessage(options.selection.reason)}{" "}
          {options.selection.trace && (
            <span>
              {" "}
              · {options.selection.trace.requested} → {options.selection.trace.returned ?? "unavailable"} ·{" "}
              {options.selection.trace.duration_ms} ms
            </span>
          )}
        </p>
      )}
      {!options && (
        <button
          disabled={busy}
          onClick={() =>
            execute(async (signal) => {
              setOptions(await request(path + "/repairs", { ...revision, mode: run.mode }, signal));
            })
          }
        >
          {busy ? "Checking wording…" : "Review wording"}
        </button>
      )}
      {options && !options.candidates.length && (
        <p>No checked alternative is available. Edit the claim to try a narrower comparison.</p>
      )}
      {options?.candidates.map((option) => (
        <div className="review" key={option.id}>
          {checked?.candidate_id === option.id && checked.checked ? (
            <strong>Checked against the source rows</strong>
          ) : (
            option.id === options.suggested_id && <strong>Suggested wording</strong>
          )}
          <Revision
            original={options.original}
            option={option}
            checked={checked?.candidate_id === option.id && checked.checked ? checked.text : undefined}
          />
          {option.scope_change && checked?.candidate_id !== option.id && (
            <label className="opt-in">
              <input
                type="checkbox"
                checked={approved === option.id}
                onChange={(e) => setApproved(e.target.checked ? option.id : "")}
              />
              Approve this change of scope
            </label>
          )}
          {option.scope_change && <p className="warn">This revision changes the scope of your claim.</p>}
          {checked?.candidate_id === option.id && checked.checked && checked.sourced_text ? (
            <>
              <p className="checked-copy">{checked.sourced_text}</p>
              {checked.clauses.map((c, i) => (
                <details key={i}>
                  <summary>Clause {i + 1} · checked evidence</summary>
                  <p>{c.text}</p>
                  {c.facts.map((f) => (
                    <p key={f.id}>
                      <code>{f.id}</code> · {f.display} · {f.transform}
                      <br />
                      {f.row_ids.join(", ")}
                    </p>
                  ))}
                </details>
              ))}
              {manual && !mismatch && (
                <label>
                  Select and copy this checked sentence
                  <textarea
                    readOnly
                    onFocus={(e) => e.currentTarget.select()}
                    value={checked.sourced_text}
                    rows={5}
                  />
                </label>
              )}
              <div className="actions">
                <button
                  disabled={busy || mismatch}
                  onClick={() =>
                    execute(async () => {
                      const latest = await request<Run>(path);
                      if (
                        latest.superseded_by ||
                        !latest.table_current ||
                        latest.revision !== run.revision ||
                        latest.checked_candidate_id !== checked.candidate_id
                      )
                        throw new Error("This check is out of date. Reopen the latest investigation.");
                      if (latest.result?.stress_test.some((r) => r.status === "Does not match"))
                        throw new Error("Verify the evidence before copying.");
                      try {
                        await navigator.clipboard.writeText(checked.sourced_text!);
                        setCopied(true);
                      } catch {
                        setManual(true);
                      }
                    })
                  }
                >
                  {copied ? "Copied" : "Copy sourced sentence"}
                </button>
                <button
                  className="secondary"
                  disabled={busy || mismatch || changing}
                  onClick={() =>
                    execute(async (signal) => {
                      const response = await fetch(base + path + "/report", {
                        method: "POST",
                        signal,
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                          ...revision,
                          candidate_id: option.id,
                          scenario_id: scenario,
                        } satisfies Schema["EditorialReportRequest"]),
                      });
                      if (!response.ok || response.headers.get("content-type") !== "application/pdf") {
                        const failure = await response.json().catch(() => ({}));
                        throw new Error(failure.error?.message ?? "Couldn’t export the report. Try again.");
                      }
                      const blob = await response.blob();
                      if (signal.aborted) return;
                      const link = document.createElement("a");
                      link.download = "rowproof-report.pdf";
                      link.href = URL.createObjectURL(blob);
                      link.click();
                      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
                    })
                  }
                >
                  Download PDF
                </button>
                {!changing && !mismatch && (
                  <a
                    download
                    href={
                      base +
                      path +
                      "/bundle" +
                      (scenario ? "?scenario_id=" + encodeURIComponent(scenario) : "")
                    }
                  >
                    Save evidence ZIP
                  </a>
                )}
              </div>
              <p className="muted share-note">
                Send both files privately. Your editor can{" "}
                <a href="/verify" target="_blank" rel="noreferrer">
                  verify the ZIP in a browser
                </a>{" "}
                and compare all three codes on the PDF. The ZIP includes the source rows.
              </p>
            </>
          ) : (
            <button
              disabled={busy || mismatch || (option.scope_change && approved !== option.id)}
              onClick={() =>
                execute(async (signal) => {
                  setChecked(
                    await request(path + "/recheck", { ...revision, candidate_id: option.id }, signal),
                  );
                  invalidate();
                  setManual(false);
                  setCopied(false);
                })
              }
            >
              Apply and recheck
            </button>
          )}
        </div>
      ))}
      {checked && !checked.checked && <p role="alert">{checked.reason ?? "Recheck failed."}</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

export function FactDialog({
  path,
  inspect,
  onClose,
}: {
  path: string;
  inspect: { id: string; scenario?: string };
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Schema["FactDetail"]>();
  const [error, setError] = useState("");
  const params = new URLSearchParams();
  if (inspect.scenario) params.set("scenario_id", inspect.scenario);
  const url = path + "/facts/" + encodeURIComponent(inspect.id) + "?" + params;
  useLayoutEffect(() => {
    const controller = new AbortController();
    const opener = document.activeElement;
    const el = dialog.current!;
    el.showModal();
    request<Schema["FactDetail"]>(url, undefined, controller.signal)
      .then(setData)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      controller.abort();
      el.close();
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true });
    };
  }, [url]);
  const columns = data
    ? [
        ...data.rows.columns,
        ...["original_cells", "original_line"].filter(
          (k) => data.rows.included.some((row) => row[k] != null) && !data.rows.columns.includes(k),
        ),
      ]
    : [];
  return (
    <dialog
      ref={dialog}
      className="fact-dialog"
      aria-label="Source evidence"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === dialog.current) onClose();
      }}
    >
      <div>
        <div className="title-row">
          <h3>Source evidence</h3>
          <button className="secondary" onClick={onClose}>
            Close
          </button>
        </div>
        {error ? (
          <p role="alert" className="error">
            {error}
          </p>
        ) : !data ? (
          <p role="status">Reading source rows…</p>
        ) : (
          <>
            <h2>{data.fact.display}</h2>
            <p>{data.fact.transform}</p>
            <p>
              Exact value{" "}
              <code>
                {data.fact.numerator} / {data.fact.denominator} × {data.fact.scale}
              </code>
            </p>
            <p className="muted">
              {data.fact.scope} · {data.fact.metric.replaceAll("_", " ")}
            </p>
            {data.inputs.length > 0 && (
              <details>
                <summary>Calculation inputs · {data.inputs.length}</summary>
                {data.inputs.map((f) => (
                  <p key={f.id}>
                    <code>{f.id}</code> · {f.display} · {f.transform}
                  </p>
                ))}
              </details>
            )}
            <h3>Included rows · {data.rows.included.length}</h3>
            <div className="scroll-table">
              <table>
                <thead>
                  <tr>
                    {columns.map((c) => (
                      <th key={c}>{c.replaceAll("_", " ")}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.rows.included.map((row, i) => (
                    <tr key={i}>
                      {columns.map((c) => (
                        <td key={c}>{row[c]}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.rows.excluded.length > 0 && (
              <details>
                <summary>Excluded rows · {data.rows.excluded.length}</summary>
                <div className="scroll-table">
                  <table>
                    <thead>
                      <tr>
                        {[...columns, "reason"].map((c) => (
                          <th key={c}>{c.replaceAll("_", " ")}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {data.rows.excluded.map((r, i) => (
                        <tr key={i}>
                          {[...columns, "reason"].map((c) => (
                            <td key={c}>{r[c]}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}
            <a href={base + url + "&format=csv"} download>
              Download source rows
            </a>
            {data.snapshot.sources.map((source) => (
              <p key={source.label}>
                {source.url && /^https?:/.test(source.url) ? (
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.label}
                  </a>
                ) : (
                  source.label
                )}
              </p>
            ))}
            <p>
              Data fingerprint <code>{data.snapshot.data_sha256}</code>
            </p>
            <p className="muted">
              Verify the complete comparison from the result, or download the evidence and run{" "}
              <code>python3 -I replay.py --verify</code> in the extracted folder.
            </p>
            {data.queries.length > 0 && (
              <details>
                <summary>Queries</summary>
                {data.queries.map((q) => (
                  <pre key={q.query_id}>
                    {q.sql} {JSON.stringify(q.parameters)}
                  </pre>
                ))}
              </details>
            )}
          </>
        )}
      </div>
    </dialog>
  );
}
