import { useState } from "react";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import { base, forgetTable, providerMessage, request, useTask, type Schema, type Snapshot } from "../client";

const roles = ["group", "stratum", "events", "total"] as const;
const labels = ["Group", "Category", "Events", "Total"];
const sample = "group,stratum,events,total\nA,Returning,90,100\nA,New,2,20\nB,Returning,19,20\nB,New,15,100";
const defaults = {
  event_label: "events",
  total_label: "records",
  stratum_label: "category",
  period: "Unspecified",
  source_note: "User-supplied table",
  rate_label: "event rate",
};

function editable(snapshot: Snapshot) {
  const csv = (s: string) => '"' + s.replaceAll('"', '""') + '"';
  return [
    "group,stratum,events,total",
    ...snapshot.preview
      .slice()
      .sort((a, b) => snapshot.line_map[a.row_id] - snapshot.line_map[b.row_id])
      .map((r) => [csv(r.group), csv(r.stratum), r.events, r.total].join(",")),
  ].join("\n");
}
export function DeleteTable({ id, onDelete }: { id: string; onDelete: (id: string) => void }) {
  const navigate = useNavigate();
  const { busy, execute, error } = useTask();
  return (
    <>
      <button
        type="button"
        disabled={busy}
        className="secondary"
        onClick={() => {
          if (window.confirm("Delete this table and its investigations permanently?"))
            void execute(async (signal) => {
              const response = await fetch(base + "/snapshots/" + encodeURIComponent(id), {
                method: "DELETE",
                signal,
              });
              if (!response.ok) throw new Error("Could not delete this table. Refresh and try again.");
              forgetTable(id);
              onDelete(id);
              navigate("/import", { replace: true });
            });
        }}
      >
        Delete table
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
export function ImportTable({
  onSave,
  live,
  snapshot,
}: {
  onSave: (snapshot?: Snapshot) => void;
  live: boolean;
  snapshot?: Snapshot;
}) {
  const [params] = useSearchParams();
  const edit = params.has("edit") ? snapshot : undefined;
  const [table, setTable] = useState(() => (edit ? editable(edit) : ""));
  const [advice, setAdvice] = useState<Schema["ColumnSuggestion"]>();
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File>();
  const [opened, setOpened] = useState<Schema["ImportOut"]>();
  const [view, setView] = useState<Schema["ImportView"]>();
  const [header, setHeader] = useState(1);
  const [columns, setColumns] = useState<Schema["ColumnChoice"]>({
    group: "",
    stratum: "",
    events: "",
    total: "",
  });
  const [meta, setMeta] = useState(() => {
    if (!edit) return defaults;
    const d = edit.dataset,
      m = d.metrics.find((x) => x.kind === "rate")!;
    return {
      event_label: m.numerator,
      total_label: d.represented_unit,
      stratum_label: d.stratum.noun,
      period: d.source_period,
      source_note: d.sources[0]?.label || defaults.source_note,
      rate_label: m.label,
    };
  });
  const [skip, setSkip] = useState("");
  const { execute, busy, error, setError } = useTask();
  const navigate = useNavigate();
  const url = "/imports/" + opened?.import_id;

  function reset() {
    if (opened) void fetch(base + url, { method: "DELETE" }).catch(() => {});
    setView(undefined);
    setOpened(undefined);
    setError("");
    setSkip("");
  }
  function selectFile(selected: File) {
    reset();
    setTable("");
    setFile(undefined);
    setMeta(defaults);
    if (!/\.(csv|tsv|xlsx)$/i.test(selected.name) || !selected.size || selected.size > 1024 * 1024) {
      setError("Choose a nonempty CSV, TSV or XLSX file up to 1 MB.");
      return;
    }
    setFile(selected);
  }
  function mapSheet(next: Schema["ImportView"]) {
    setAdvice(undefined);
    setView(next);
    setHeader(next.header_row || 1);
    setColumns(
      Object.fromEntries(
        roles.map((role) => [role, next.suggestion.roles[role].column ?? ""]),
      ) as Schema["ColumnChoice"],
    );
    setSkip("");
  }
  function preview() {
    void execute(async (signal) => {
      const content = file ?? new Blob([table]);
      if (content.size > 1024 * 1024) throw new Error("Choose a file under 1 MB.");
      const next = await request<Schema["ImportOut"]>("/imports", content, signal);
      setOpened(next);
      mapSheet(next.view);
    });
  }
  function changeView(sheet: string, row?: number) {
    void execute(async (signal) =>
      mapSheet(await request<Schema["ImportView"]>(url + "/view", { sheet, header_row: row }, signal)),
    );
  }
  function save() {
    void execute(async (signal) => {
      if (new Set(Object.values(columns)).size !== 4) throw new Error("Choose a different column for each role.");
      const body: Schema["ConfirmRequest"] = {
        columns,
        sheet: view?.sheet,
        header_row: header,
        metadata: { ...meta, group_label: "group" },
        confirmed: true,
        skip_rows: skip.trim()
          ? skip
              .trim()
              .split(/[,\s]+/)
              .map(Number)
          : [],
        validate_only: false,
      };
      const snapshot = await request<Snapshot>(url + "/snapshot", body, signal);
      onSave(snapshot);
      navigate("/check?data=custom");
    });
  }
  return (
    <section>
      <h2>Paste a table</h2>
      <p>
        Use one row per group and category. Enter counts, such as delayed flights and all flights, instead of
        percentages. Leave out subtotals. Preview sends the file to this server for 15 minutes. Confirmed tables
        stay up to 24 hours. Use non-sensitive data only.
      </p>
      {snapshot?.snapshot_id && (
        <div className="actions">
          {edit ? (
            <span>
              Editing a copy of the confirmed counts. New line numbers refer to this CSV. The earlier evidence
              retains its original file references.
            </span>
          ) : (
            <Link to="/import?edit=1">Edit table</Link>
          )}
          <DeleteTable id={snapshot.snapshot_id} onDelete={() => onSave()} />
        </div>
      )}
      <fieldset disabled={busy} className="importer">
        <div className={"drop-zone" + (dragging ? " dropping" : "")}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (busy) return;
            if (e.dataTransfer.files.length !== 1) return setError("Drop one spreadsheet at a time.");
            selectFile(e.dataTransfer.files[0]);
          }}>
          <label className="file-input">
            Open file
            <input type="file" accept=".csv,.tsv,.xlsx" onChange={(e) => {
              const selected = e.target.files?.[0];
              if (selected) selectFile(selected);
              e.target.value = "";
            }} />
          </label>
          <span role="status">{file?.name ?? "or drop a CSV, TSV or XLSX here · up to 1 MB"}</span>
        </div>
        {file && <button type="button" className="secondary" onClick={() => {
          reset(); setFile(undefined); setMeta(defaults);
        }}>Remove file</button>}
        {!file && !view && (
          <details>
            <summary>Need a template? Try a real passenger table</summary>
            <p>
              <a download href="/examples/passengers.xlsx">Download the Excel workbook</a>, then open it above.
              Group is age, category is ticket class, events are survivors and total is passengers.
              Name the rate “survival rate” and credit “R datasets, Titanic, 1912”.
              The table excludes crew. <a target="_blank" rel="noreferrer"
              href="https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/Titanic.html">View source</a>
            </p>
          </details>
        )}
        <label hidden={!!file}>
          CSV or TSV
          <textarea
            rows={6}
            placeholder={sample}
            value={table}
            onChange={(e) => {
              reset();
              setTable(e.target.value);
              if (file || !edit) setMeta(defaults);
              setFile(undefined);
            }}
          />
        </label>
        <div className="actions">
          <button
            className="secondary"
            onClick={() => {
              reset();
              setFile(undefined);
              setTable(sample);
              setMeta({ ...defaults, source_note: "Synthetic practice data" });
            }}
          >
            Use synthetic example
          </button>
          {!view && (
            <button disabled={!file && !table.trim()} onClick={preview}>
              {busy ? "Reading…" : "Preview table"}
            </button>
          )}
        </div>
        {view && opened && (
          <>
            <h3>Check the columns</h3>
            <p>{opened.disclosure}</p>
            <details><summary>File fingerprint</summary>
              <p className="muted">SHA-256 <code>{opened.file_sha256}</code></p>
            </details>
            <div className="grid">
              {opened.format === "xlsx" && (
                <label>
                  Sheet
                  <select aria-label="Sheet" value={view.sheet} onChange={(e) => changeView(e.target.value)}>
                    {opened.sheets.map((s) => (
                      <option key={s.name} value={s.name}>
                        {s.name} {s.hidden && "(hidden)"}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Header row
                <input
                  type="number"
                  min="1"
                  max={view.row_count}
                  value={header || ""}
                  onChange={(e) => setHeader(Number(e.target.value))}
                />
              </label>
              <button className="secondary" disabled={!header} onClick={() => changeView(view.sheet, header)}>
                Update preview
              </button>
            </div>
            <div className="scroll-table">
              <table>
                <thead>
                  <tr>
                    <th>Row</th>
                    {view.columns.map((col) => (
                      <th key={col.column}>{col.column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {view.preview.map((row) => (
                    <tr key={row.row}>
                      <th>{row.row}</th>
                      {row.cells.map((cell) => (
                        <td key={cell.cell} title={cell.cell}>
                          {cell.text}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {view.suggestion.notes.map((n) => (
              <p key={n.code + n.message} className="muted">
                {n.message}
              </p>
            ))}
            {live && (
              <details>
                <summary>Ask Nexus about unfamiliar headings</summary>
                <p>Only the headings and cell types are sent. Check the suggestion before confirming.</p>
                <button
                  className="secondary"
                  disabled={header !== view.header_row}
                  onClick={() =>
                    execute(async (signal) => {
                      const result = await request<Schema["ColumnSuggestion"]>(
                        url + "/suggest",
                        { sheet: view.sheet, header_row: header, send_headings_to_nexus: true },
                        signal,
                      );
                      setAdvice(result);
                      if (result.status === "validated")
                        setColumns(
                          Object.fromEntries(
                            roles.map((r) => [r, result.columns[r] ?? ""]),
                          ) as Schema["ColumnChoice"],
                        );
                    })
                  }
                >
                  Send headings and suggest columns
                </button>
                {advice && (
                  <>
                    <p>
                      {advice.status === "validated"
                        ? "Nexus suggested a mapping. Review every column."
                        : providerMessage(advice.reason) + " Choose the columns manually."}{" "}
                      {advice.trace && advice.trace.duration_ms + " ms"}
                    </p>
                    <pre>{JSON.stringify(advice.sent, null, 2)}</pre>
                  </>
                )}
              </details>
            )}
            <h3>Match the four columns</h3>
            <p>Review the suggestions. Each event count must be part of the total in the same row.</p>
            <div className="grid mapping">
              {roles.map((r, i) => (
                <label key={r}>
                  {labels[i]} · {view.suggestion.roles[r].confidence}
                  <select
                    aria-label={labels[i]}
                    value={columns[r]}
                    onChange={(e) => setColumns({ ...columns, [r]: e.target.value })}
                  >
                    <option value="">Choose column</option>
                    {view.columns.map((c) => (
                      <option value={c.column} key={c.column}>
                        {c.column} · {c.heading}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <div className="grid">
              {(["rate_label", "stratum_label", "source_note"] as const).map((k, i) => (
                <label key={k}>
                  {["Rate name", "Category name", "Source note"][i]}
                  <input value={meta[k]} onChange={(e) => setMeta({ ...meta, [k]: e.target.value })} />
                </label>
              ))}
            </div>
            <details>
              <summary>Labels, source and rows to skip</summary>
              <div className="grid">
                {(["event_label", "total_label", "period"] as const).map((key, i) => (
                  <label key={key}>
                    {["Event name", "Total name", "Period"][i]}
                    <input value={meta[key]} onChange={(e) => setMeta({ ...meta, [key]: e.target.value })} />
                  </label>
                ))}
                <label>
                  Skip rows
                  <input placeholder="For example, 7, 8" value={skip} onChange={(e) => setSkip(e.target.value)} />
                </label>
              </div>
            </details>
            <p className="muted">
              Confirming replaces any previous table in this session. Its earlier checks become read-only.
            </p>
            <button onClick={save} disabled={header !== view.header_row || !Object.values(columns).every(Boolean)}>
              {busy ? "Checking…" : "Confirm and use table"}
            </button>
          </>
        )}
      </fieldset>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  );
}
