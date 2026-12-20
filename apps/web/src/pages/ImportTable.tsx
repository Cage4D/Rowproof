import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { base, forgetTable, providerMessage, request, useTask, type Schema, type Snapshot } from "../client";
import { ColumnMapping, headerKey, roles, skippedRows, SpreadsheetPreview } from "./SpreadsheetPreview";
import "./import-table.css";
import tasks from "./sheet-tasks.json";
import returns from "./returns.csv?raw";
import RateQuestion, { heading, sentQuestion } from "./RateQuestion";
import dispatch from "./dispatch.csv?raw";

const sample = "group,stratum,events,total\nA,Returning,90,100\nA,New,2,20\nB,Returning,19,20\nB,New,15,100";
const defaults = {
  group_label: "group",
  event_label: "events",
  total_label: "records",
  stratum_label: "category",
  period: "Unspecified",
  source_note: "User-supplied table",
  rate_label: "event rate",
  higher_is_better: null as boolean | null,
};
const dispatchTemplate = {
  ...defaults, group_label: "courier", event_label: "late deliveries", total_label: "parcels",
  stratum_label: "zone", rate_label: "late delivery rate", higher_is_better: false,
  source_note: "Synthetic dispatch log for practice",
};
const returnsTemplate = { ...defaults, group_label: "courier", stratum_label: "area", source_note: "Synthetic parcel returns for practice" };
const passengerTemplate = {
  group_label: "age group",
  event_label: "survivors",
  total_label: "passengers",
  stratum_label: "ticket class",
  period: "1912",
  source_note: "R datasets, Titanic. Passengers only, excluding crew",
  rate_label: "survival rate",
  higher_is_better: true,
};

// A count correction keeps the editor's labels. A replacement table must not
// inherit the source or column choices of a previous example.
function correctingCounts(current: string, next: string, mapping?: Pick<Schema["ColumnChoice"], "events" | "total">) {
  if (!current || !next || !mapping?.events || !mapping.total) return false;
  const lines = (value: string) => value.split(/\r?\n/).filter((line) => line.trim());
  const before = lines(current), after = lines(next);
  if (before.length < 2 || before.length !== after.length || before[0] !== after[0]) return false;
  const separator = before[0].includes("\t") ? "\t" : ",";
  const counts = [mapping.events, mapping.total].map((letter) => letter.charCodeAt(0) - 65);
  if ([mapping.events, mapping.total].some((column) => !/^[A-Z]$/.test(column))) return false;
  const width = before[0].split(separator).length;
  // Treat a quoted delimiter or multiline field as a fresh import. Only the server parses CSV.
  const simple = (value: string) => /^(?:[^"]*|"(?:[^"]|"")*")$/.test(value);
  if (!before[0].split(separator).every(simple)) return false;
  return before.slice(1).every((line, i) => {
    const old = line.split(separator), updated = after[i + 1].split(separator);
    return old.length === width && updated.length === width && old.every((value, j) =>
      simple(value) && (value === updated[j] || (counts.includes(j) && /^\d*$/.test(updated[j].trim()))));
  });
}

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
  const example = params.get("example") === "dispatch";
  const fixture = edit ? undefined : tasks.find(t => t.id === params.get("sheet"));
  const parcelExample = !edit && params.get("example") === "returns";
  const [question, setQuestion] = useState("");
  const [rate, setRate] = useState<Schema["RateMatch"]>();
  const [priorRate, setPriorRate] = useState<Schema["RateMatch"]>();
  const [matching, setMatching] = useState(false);
  const [table, setTable] = useState(() => (edit ? editable(edit) : example ? dispatch.trim() : parcelExample ? returns.trim() : fixture?.csv.trim() ?? ""));
  const [beforeAdvice, setBeforeAdvice] = useState<Schema["ColumnChoice"]>();
  const [advice, setAdvice] = useState<Schema["ColumnSuggestion"]>();
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File>();
  const isFixture = !file && fixture && table === fixture.csv.trim();
  const isParcelSheet = !file && table === returns.trim();
  const previewTitle = useRef<HTMLHeadingElement>(null);
  const source = useRef<HTMLTextAreaElement>(null);
  const alert = useRef<HTMLDivElement>(null);
  const previous = useRef<{ header: string; mapping: Schema["ColumnChoice"] } | undefined>(undefined);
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
    if (fixture) return { ...defaults, source_note: "Synthetic spreadsheet task " + fixture.id };
    if (!edit) return example ? dispatchTemplate : parcelExample ? returnsTemplate : defaults;
    const d = edit.dataset,
      m = d.metrics.find((x) => x.kind === "rate")!;
    return {
      group_label: d.group.noun,
      event_label: m.numerator,
      total_label: d.represented_unit,
      stratum_label: d.stratum.noun,
      period: d.source_period,
      source_note: d.sources[0]?.label || defaults.source_note,
      rate_label: m.label,
      higher_is_better: m.desirable === null ? null : m.desirable === "higher",
    };
  });
  const [skip, setSkip] = useState("");
  const { execute, busy, error, setError } = useTask();
  const navigate = useNavigate();
  const url = "/imports/" + opened?.import_id;
  const headerChanged = !!view && header !== view.header_row;
  const errorLine = Number(error.match(/(?:\b[A-Z]+|Line )(\d+) —/)?.[1]);

  useEffect(() => {
    if (opened) {
      previewTitle.current?.focus({ preventScroll: true });
      previewTitle.current?.scrollIntoView({ block: "start" });
    }
  }, [opened]);

  useEffect(() => {
    if (error) alert.current?.focus();
  }, [error]);

  function clearQuestion() {
    setRate(undefined);
    setPriorRate(undefined);
    setQuestion("");
  }
  function reset(keepMapping = false) {
    clearQuestion();
    setAdvice(undefined);
    setBeforeAdvice(undefined);
    if (!keepMapping) previous.current = undefined;
    else if (view?.header_row) previous.current = { header: headerKey(view), mapping: columns };
    if (opened) void fetch(base + url, { method: "DELETE" }).catch(() => {});
    setView(undefined);
    setOpened(undefined);
    setError("");
    setSkip("");
  }
  function selectFile(selected: File, metadata = defaults) {
    if (!/\.(csv|tsv|xlsx)$/i.test(selected.name) || !selected.size || selected.size > 1024 * 1024) {
      setError("Choose a nonempty CSV, TSV or XLSX file up to 1 MB." + (table || file ? " Your current draft is unchanged." : ""));
      return;
    }
    reset();
    setTable("");
    setMeta(metadata);
    setFile(selected);
  }
  function tryPassengers() {
    void execute(async (signal) => {
      const res = await fetch("/examples/passengers.xlsx", { signal });
      if (!res.ok) throw new Error("Could not open the passenger workbook. Try again or use the download link.");
      const workbook = await res.blob();
      if (!signal.aborted) selectFile(new File([workbook], "passengers.xlsx"), passengerTemplate);
    });
  }
  function mapSheet(next: Schema["ImportView"]) {
    clearQuestion();
    if (isParcelSheet) setQuestion(sentQuestion);
    if (isFixture) setQuestion(fixture.question);
    setAdvice(undefined);
    setBeforeAdvice(undefined);
    setView(next);
    setHeader(next.header_row || 1);
    setColumns(
      previous.current?.header === headerKey(next) ? previous.current.mapping : Object.fromEntries(
        roles.map((role) => [role, next.suggestion.roles[role].column ?? ""]),
      ) as Schema["ColumnChoice"],
    );
    previous.current = undefined;
    setSkip("");
  }
  function preview() {
    void execute(async (signal) => {
      const content = file ?? new Blob([table]);
      if (content.size > 1024 * 1024) throw new Error("Choose a file under 1 MB.");
      const next = await request<Schema["ImportOut"]>("/imports", content, signal);
      // Refresh an expired preview without changing the editor's chosen sheet,
      // header, mapping or exclusions. Reuse choices only on the same file.
      let nextView = next.view;
      const retry = view && opened?.file_sha256 === next.file_sha256;
      if (retry && (view.sheet !== next.view.sheet || view.header_row !== next.view.header_row)) {
        nextView = await request<Schema["ImportView"]>("/imports/" + next.import_id + "/view",
          { sheet: view.sheet, header_row: view.header_row }, signal);
      }
      if (retry) previous.current = { header: headerKey(view), mapping: columns };
      setOpened(next);
      mapSheet(nextView);
      if (retry) setSkip(skip);
    });
  }
  function changeView(sheet: string, row?: number) {
    void execute(async (signal) =>
      mapSheet(await request<Schema["ImportView"]>(url + "/view", { sheet, header_row: row }, signal)),
    );
  }
  function correctPaste() {
    const area = source.current;
    if (!area) return;
    area.focus();
    if (errorLine) {
      const lines = table.split("\n");
      const start = lines.slice(0, errorLine - 1).reduce((total, line) => total + line.length + 1, 0);
      area.setSelectionRange(start, start + (lines[errorLine - 1]?.length ?? 0));
    }
    area.scrollIntoView({ block: "center" });
  }
  function editQuestion(text: string) {
    if (text === question) return;
    if (rate?.preview.length === 2) setPriorRate(rate);
    setRate(undefined);
    setQuestion(text);
    setError("");
    setAdvice(undefined);
    setBeforeAdvice(undefined);
    // A changed question must not inherit a previous answer.
    setColumns({ group: "", stratum: "", events: "", total: "" });
    if (rate) setMeta({ ...defaults, period: meta.period, source_note: meta.source_note });
  }
  function applyRateLabels(choice: Schema["RateMatch"]["columns"]) {
    if (!view) return;
    const label = (r: keyof Schema["ColumnChoice"]) => heading(view, choice[r]).toLowerCase();
    const name = "rate of " + label("events") + " among " + label("total");
    setMeta({ ...meta, event_label: label("events"), total_label: label("total"), group_label: label("group"),
      stratum_label: label("stratum"), rate_label: name.length <= 60 ? name : defaults.rate_label, higher_is_better: null });
  }
  function chooseTotal(letter: string) {
    if (!rate?.eligible_totals.includes(letter)) return;
    const next = { ...columns, total: letter };
    setColumns(next);
    applyRateLabels(next);
    setError("");
  }
  function matchRate(consent: boolean) {
    if (!view) return;
    setMatching(true);
    void execute(async (signal) => {
      const next = await request<Schema["RateMatch"]>(url + "/match", {
        sheet: view.sheet, header_row: header, question, send_question_to_nexus: consent,
      } satisfies Schema["MatchRequest"], signal);
      if (signal.aborted) return;
      setAdvice(undefined);
      setBeforeAdvice(undefined);
      setRate(next);
      setColumns(Object.fromEntries(roles.map(r => [r, next.columns[r] ?? ""])) as Schema["ColumnChoice"]);
      if (next.preview.length) applyRateLabels(next.columns);
      else if (rate?.preview.length) setMeta({ ...defaults, period: meta.period, source_note: meta.source_note });
    }).finally(() => setMatching(false));
  }
  function save() {
    void execute(async (signal) => {
      if (new Set(Object.values(columns)).size !== 4) throw new Error("Choose a different column for each role.");
      const skipRows = skippedRows(skip);
      if (skipRows.some((n) => !Number.isSafeInteger(n) || n <= header)) {
        throw new Error("Skip rows by entering row numbers below the header, separated by commas.");
      }
      const body: Schema["ConfirmRequest"] = {
        columns,
        sheet: view?.sheet,
        header_row: header,
        metadata: meta,
        confirmed: true,
        skip_rows: [...new Set(skipRows)],
        validate_only: false,
      };
      const snapshot = await request<Snapshot>(url + "/snapshot", body, signal);
      onSave(snapshot);
      navigate("/check?data=custom", { state: { confirmedRate: !!rate } });
    });
  }
  return (
    <section className="table-upload">
      <h2>Paste a table</h2>
      <p>
        Compare two groups across 2–12 shared categories. Use one row per group and category,
        with whole counts for events and totals. For example, enter 8 delays out of 100 flights.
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
        <div
          className={"drop-zone" + (dragging ? " dropping" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            if (!busy) setDragging(true);
          }}
          onDragLeave={(e) => {
            if (!(e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget))) setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (busy) return;
            if (e.dataTransfer.files.length !== 1) return setError("Drop one spreadsheet at a time.");
            selectFile(e.dataTransfer.files[0]);
          }}
        >
          <label className="file-input">
            Open file
            <input
              type="file"
              accept=".csv,.tsv,.xlsx"
              onChange={(e) => {
                const selected = e.target.files?.[0];
                if (selected) selectFile(selected);
                e.target.value = "";
              }}
            />
          </label>
          <span role="status">{file?.name ?? "or drop a CSV, TSV or XLSX here · up to 1 MB"}</span>
          {file && (
            <button type="button" className="secondary" onClick={() => {
              reset();
              setFile(undefined);
              setMeta(defaults);
            }}>Remove file</button>
          )}
        </div>
        {!file && (
          <label>
            CSV or TSV
            <textarea
              ref={source}
              aria-label="CSV or TSV"
              rows={5}
              placeholder={sample}
              spellCheck={false}
              value={table}
              onChange={(e) => {
                const text = e.target.value;
                const canonical = edit && table.startsWith("group,stratum,events,total\n") ? { events: "C", total: "D" } : undefined;
                const mapping = view ? (view.header_row === 1 ? columns : undefined) : previous.current?.mapping ?? canonical;
                const correcting = correctingCounts(table, text, mapping);
                reset(correcting);
                setTable(text);
                if (!correcting) setMeta(defaults);
              }}
            />
          </label>
        )}
        {!view && (
          <>
            <p className="muted import-privacy">
              Use non-sensitive data. Preview sends the table to this server for 15 minutes.
              Confirmed data stays for up to 24 hours.
            </p>
            {isFixture && <p className="review"><b>Synthetic task {fixture.id}</b> · {fixture.question}</p>}
            {isParcelSheet && <p className="review"><b>Synthetic returns log</b> · Which courier has the higher return rate? Preview the table to try two definitions.</p>}
            {table === dispatch.trim() && !file && (
              <p className="review"><b>Synthetic dispatch log</b> · Which courier has fewer late deliveries per parcel?
                Preview the table, then {live ? "ask Nexus about the four headings or choose the columns yourself" : "match each heading to its role"}.</p>
            )}
            <div className="actions">
              <button disabled={!file && !table.trim()} onClick={preview}>
                {busy && (file || table) ? "Reading…" : "Preview table"}
              </button>
              {!file && !table.trim() && (
                <>
                  <button className="secondary" onClick={() => {
                    reset();
                    setTable(sample);
                    setMeta({ ...defaults, source_note: "Synthetic practice data" });
                  }}>
                    Use synthetic example
                  </button>
                  <button className="secondary" onClick={() => {
                    reset();
                    setTable(dispatch.trim());
                    setMeta(dispatchTemplate);
                  }}>Try dispatch log</button>
                  <button className="secondary" onClick={() => {
                    reset();
                    setTable(returns.trim());
                    setMeta(returnsTemplate);
                  }}>Try two return rates</button>
                  <button className="secondary" onClick={tryPassengers}>
                    {busy ? "Opening workbook…" : "Try passenger workbook"}
                  </button>
                </>
              )}
            </div>
            {!file && !table.trim() && (
              <details>
                <summary>Need a template? Try a real passenger table</summary>
                <p>
                  <a download href="/examples/passengers.xlsx">Download the Excel workbook</a> or select
                  “Try passenger workbook” above. The R datasets Titanic table compares adult and child
                  survival by ticket class in 1912. The workbook excludes crew.
                  {" "}<a target="_blank" rel="noreferrer"
                    href="https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/Titanic.html">View source</a>
                </p>
              </details>
            )}
          </>
        )}
        {view && opened && (
          <>
            <h3 tabIndex={-1} ref={previewTitle}>Check the columns</h3>
            <p className="muted import-privacy">{opened.disclosure}</p>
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
                  value={header || ""}
                  onChange={(e) => setHeader(Number(e.target.value))}
                />
              </label>
              <button className="secondary" disabled={!headerChanged || !Number.isSafeInteger(header) || header < 1} onClick={() => changeView(view.sheet, header)}>
                Update preview
              </button>
            </div>
            {view.header_row && headerChanged && (
              <p role="status" className="warn">Update the preview to use row {header || "…"} as the column headings.</p>
            )}
            {!view.header_row && opened.sheets.length > 1 && (
              <p className="warn">This sheet may contain notes. Choose the sheet with your counts, or enter the header row and update the preview.</p>
            )}
            {view.header_row && !headerChanged && !skip.trim() && <RateQuestion view={view} live={live} sample={isParcelSheet} expanded={!!isFixture}
              question={question} edit={editQuestion} match={matchRate} chooseTotal={chooseTotal} total={columns.total} result={rate} previous={priorRate} busy={matching} />}
            <SpreadsheetPreview view={view} columns={columns} skip={skip} onSkip={(next) => {
              clearQuestion();
              setSkip(next);
              setError("");
            }} />
            {view.suggestion.notes.map((n) => (
              <p key={n.code + n.message} className="muted">
                {n.message}
              </p>
            ))}
            {live && view.header_row !== null && (
              <details>
                <summary>Ask Nexus about unfamiliar headings</summary>
                <p>Only the headings and cell types go to Nexus. Review every suggestion before confirming.</p>
                <details>
                  <summary>Preview the headings to send</summary>
                  {view.columns.filter((c) => c.heading).map((c) => (
                    <p key={c.column}>{c.column} · {c.heading.slice(0, 60)} · {c.kinds.join(", ")}</p>
                  ))}
                </details>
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
                      if (signal.aborted) return;
                      if (rate) setMeta({ ...defaults, source_note: meta.source_note, period: meta.period });
                      clearQuestion();
                      setBeforeAdvice(columns);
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
                      {advice.trace && <>Nexus Auto · {advice.trace.returned ?? "Model undisclosed"} · {advice.trace.duration_ms} ms</>}
                    </p>
                    {advice.reason === "competing_counts" && (
                      <p className="warn">Several columns count the same kind of item. Choose which event and
                        population your rate should use before continuing.</p>
                    )}
                    {advice.reason === "inconsistent_counts" && (
                      <p className="warn">We cleared the two count columns. At least one row has a negative count,
                        a nonpositive total or more events than eligible records. Check the counts before continuing.</p>
                    )}
                    {advice.status === "validated" && beforeAdvice && (
                      <div className="mapping-diff">
                        <b>Column suggestions</b>
                        {roles.map((r) => <div key={r}>
                          <span>{r === "stratum" ? "category" : r}</span>
                          <span>{beforeAdvice[r] || "Unassigned"} → {advice.columns[r] ?? "Choose manually"}</span>
                        </div>)}
                        <button className="secondary" type="button" onClick={() => {
                          setColumns(beforeAdvice);
                          setAdvice(undefined);
                          setBeforeAdvice(undefined);
                          setError("");
                        }}>Restore my choices</button>
                      </div>
                    )}
                    <details><summary>What Nexus received</summary><pre>{JSON.stringify(advice.sent, null, 2)}</pre></details>
                  </>
                )}
              </details>
            )}
            {view.header_row !== null && (
              <>
                <ColumnMapping view={view} columns={columns} advice={advice} rate={rate} update={(next) => {
                  if (rate) setMeta({ ...defaults, source_note: meta.source_note, period: meta.period });
                  clearQuestion();
                  setColumns(next);
                  setError("");
                }} />
                <h3>Label the comparison</h3>
                <p className="muted">These names and the source note appear in the evidence. Uploaded data is marked unverified.</p>
                <div className="grid">
                  {(["rate_label", "stratum_label", "source_note"] as const).map((k, i) => (
                    <label key={k}>
                      {["Rate name", "Category name", "Source note"][i]}
                      <input maxLength={k === "source_note" ? 300 : 60}
                        value={meta[k]} onChange={(e) => setMeta({ ...meta, [k]: e.target.value })} />
                    </label>
                  ))}
                </div>
                <details>
                  <summary>Labels, source and rows to skip</summary>
                  <div className="grid">
                    {(["event_label", "total_label", "group_label", "period"] as const).map((key, i) => (
                      <label key={key}>
                        {["Event name", "Total name", "Group name", "Period"][i]}
                        <input maxLength={60} value={meta[key]} onChange={(e) => setMeta({ ...meta, [key]: e.target.value })} />
                      </label>
                    ))}
                    <label>
                      Preferred direction
                      <select
                        aria-label="Preferred direction"
                        value={meta.higher_is_better === null ? "" : meta.higher_is_better ? "higher" : "lower"}
                        onChange={(e) => setMeta({ ...meta, higher_is_better: e.target.value ? e.target.value === "higher" : null })}
                      >
                        <option value="">No preference</option>
                        <option value="higher">Higher rates are better</option>
                        <option value="lower">Lower rates are better</option>
                      </select>
                    </label>
                    <label>
                      Skip rows
                      <input placeholder="For example, 7, 8" value={skip} onChange={(e) => {
                        clearQuestion();
                        setSkip(e.target.value);
                        setError("");
                      }} />
                    </label>
                  </div>
                </details>
                {skip.trim() && <p className="warn">Rows to leave out · {skip}</p>}
                {snapshot?.snapshot_id && (
                  <p className="muted">
                    Confirming replaces the previous table. Its earlier checks become read-only.
                  </p>
                )}
                <button onClick={save} disabled={headerChanged || !Object.values(columns).every(Boolean)}>
                  {busy ? "Checking…" : "Confirm and use table"}
                </button>
              </>
            )}
          </>
        )}
      </fieldset>
      {error && (
        <div ref={alert} role="alert" tabIndex={-1} className="error import-error">
          <p>{error.replace(/^([A-Z]+\d+) — \1 /gm, "$1 ")}</p>
          {view && (
            <div className="actions">
              {!file && <button className="secondary" disabled={busy} onClick={correctPaste}>
                {errorLine ? "Edit line " + errorLine : "Edit pasted table"}
              </button>}
              <button className="secondary" disabled={busy} onClick={preview}>Preview again</button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
