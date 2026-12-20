import type { Schema } from "../client";

type View = Schema["ImportView"];
type Mapping = Schema["ColumnChoice"];

export const roles = ["group", "stratum", "events", "total"] as const;
const names = ["Group", "Category", "Events", "Total"];
const hints = ["Who you compare", "Where you compare them", "How many had the event", "All eligible records"];

export function headerKey(view: View) {
  return JSON.stringify([view.sheet, view.header_row, view.columns.map((c) => [c.column, c.heading])]);
}

export function skippedRows(text: string) {
  return text.trim().split(/[,\s]+/).filter(Boolean).map((item) => /^\d+$/.test(item) ? Number(item) : NaN);
}

export function SpreadsheetPreview({
  view, columns, skip, onSkip,
}: {
  view: View;
  columns: Mapping;
  skip: string;
  onSkip: (text: string) => void;
}) {
  const header = view.header_row;
  const rows = skippedRows(skip);
  const width = Math.max(view.columns.length, ...view.preview.map((row) => row.cells.length));
  const letters = Array.from({ length: width }, (_, i) =>
    view.columns[i]?.column ?? view.preview.find((row) => row.cells[i])!.cells[i].cell.replace(/\d+$/, ""));
  // The server trims trailing blanks. Show the empty positions so a missing
  // denominator at the edge of a sheet gets the same warning as an interior one.
  const preview = view.preview.map(({ row, cells }) => ({
    row, cells: letters.map((letter, i) => cells[i] ?? { cell: letter + row, text: "", kind: "blank" }),
  }));
  const totals = preview.filter((row) => header && row.row > header &&
    row.cells.some((c) => /^(?:grand\s+)?(?:sub\s*)?totals?$/i.test(c.text)));
  const invalid = preview.flatMap((row) => {
    if (!header || row.row <= header || rows.includes(row.row)) return [];
    return row.cells.filter((cell) => {
      const column = cell.cell.replace(/\d+$/, "");
      if (![columns.events, columns.total].includes(column)) return false;
      return cell.kind !== "integer";
    });
  });
  const formulas = invalid.filter((cell) => cell.kind === "formula");
  return (
    <>
      {width >= 4 && (
        <small className="preview-hint">Check all {width} columns. Scroll sideways if needed.</small>
      )}
      <div className="scroll-table import-preview" role="region" tabIndex={0} aria-label="Spreadsheet preview">
        <table aria-label="Source cells">
          <thead>
            <tr>
              <th scope="col">Row</th>
              {letters.map((letter) => {
                const role = roles.findIndex((r) => columns[r] === letter);
                return <th key={letter} scope="col">{letter}{role >= 0 && <> · {names[role]}</>}</th>;
              })}
            </tr>
          </thead>
          <tbody>
            {preview.map((row) => {
              const omitted = rows.includes(row.row) && header && row.row > header;
              return (
                <tr key={row.row} className={row.row === header ? "column-names" : omitted ? "skipped" : ""}>
                  <th scope="row">{row.row}{omitted ? " · skipped" : ""}</th>
                  {row.cells.map((cell) => (
                    <td
                      key={cell.cell}
                      title={cell.cell}
                      className={invalid.includes(cell) ? "review-count" : ""}
                    >
                      {cell.text || "—"}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {view.preview.length < view.row_count && (
        <p className="muted">Previewing {view.preview.length} of {view.row_count} filled rows. Confirmation checks all rows below the header, except those you skip.</p>
      )}
      {header && view.preview.some((row) => row.row < header) && (
        <p className="muted">Rows above row {header} will be left out. Check that the first data row is below the header.</p>
      )}
      {formulas.length > 0 && (
        <p className="warn">
          {formulas.map((cell) => cell.cell).join(", ")} {formulas.length === 1 ? "contains a formula" : "contain formulas"}.
          {" "}Paste whole counts or leave subtotal rows out of the comparison.
        </p>
      )}
      {invalid.length > formulas.length && (
        <p className="warn">Check the event and total counts in {invalid.filter((cell) => cell.kind !== "formula").map((cell) => cell.cell).join(", ")}.
          {" "}Each count must be a whole number. Percentages alone cannot be checked.</p>
      )}
      {totals.map((row) => {
        const skipped = rows.includes(row.row);
        return (
          <div className="import-subtotal" key={row.row}>
            <span>{skipped ? "This row will be left out." : `Row ${row.row} looks like a total. Including it could count the same records twice.`}</span>
            <button type="button" className="secondary"
              disabled={rows.some((n) => !Number.isSafeInteger(n) || n <= 0)}
              onClick={() => onSkip((skipped ? rows.filter((n) => n !== row.row) : [...rows, row.row]).join(", "))}>
              {skipped ? "Restore" : "Skip"} row {row.row}
            </button>
          </div>
        );
      })}
    </>
  );
}

export function ColumnMapping({
  view, columns, advice, rate, update,
}: {
  view: View;
  columns: Mapping;
  advice?: Schema["ColumnSuggestion"];
  rate?: Schema["RateMatch"];
  update: (columns: Mapping) => void;
}) {
  const missing = roles.filter((role) => !columns[role]);
  const duplicate = roles.find((role) => columns[role] && roles.some((r) => role !== r && columns[r] === columns[role]));
  const selected = (r: keyof Mapping) => view.columns.find((c) => c.column === columns[r])?.heading || columns[r];
  return (
    <>
      <h3>Match the four columns</h3>
      <div className="grid mapping">
        {roles.map((r, i) => {
          const guess = view.suggestion.roles[r];
          const status = !columns[r] ? "choose" : rate?.columns[r] === columns[r] ? (rate.trace ? "Nexus" : "rules") : advice?.status === "validated" && columns[r] === advice.columns[r] ?
            "Nexus" : columns[r] === guess.column ? guess.confidence : "manual";
          return (
            <label key={r}>
              <span>{names[i]} · {status}</span>
              <select
                aria-label={names[i]}
                aria-describedby={"hint-" + r}
                value={columns[r]}
                onChange={(e) => update({ ...columns, [r]: e.target.value })}
              >
                <option value="">Choose column</option>
                {view.columns.map((c) => (
                  <option value={c.column} key={c.column}>
                    {c.column} · {c.heading || "No heading"}
                  </option>
                ))}
              </select>
              <small id={"hint-" + r}>{hints[i]}</small>
            </label>
          );
        })}
      </div>
      <p role="status" className={duplicate || missing.length ? "warn" : "rate-definition"}>
        {duplicate ? "Choose a different column for each role. Column " + columns[duplicate] + " is used twice." :
          missing.length ? "Choose a column for " + missing.map((r) => names[roles.indexOf(r)]).join(" and ") + " to continue." :
          <>For each <b>{selected("group")}</b> and <b>{selected("stratum")}</b>, the rate is <b>{selected("events")}</b> divided by <b>{selected("total")}</b>. Events must be part of the total.</>}
      </p>
    </>
  );
}
