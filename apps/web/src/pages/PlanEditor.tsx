import type { Dataset, Schema } from "../client";

type Plan = Schema["Plan"];
type Size = Schema["Magnitude"];

export const percent = (value: string) => {
  const [whole, part = ""] = value.split(".");
  return { numerator: String(Number(whole + part)), denominator: "100" + "0".repeat(part.length) };
};

export function startingPlan(d: Dataset): Plan {
  const [a, b] = d.group.categories;
  return {
    schema_version: 2,
    dataset_id: d.id,
    dimension: d.group.column,
    stratify_by: d.stratum.column,
    group_a: a.value,
    group_b: b.value,
    metric: d.metrics[0].id,
    operator: "compare",
    scope: "overall",
    filters: [],
  };
}

export function PlanEditor({
  data,
  plan,
  onChange,
}: {
  data: Dataset;
  plan: Plan;
  onChange: (next: Plan) => void;
}) {
  const metric = data.metrics.find((m) => m.id === plan.metric)!;
  const rate = metric.kind === "rate";
  const shared = plan.scope.endsWith("_shared");
  const magnitude = plan.magnitude;
  const floor = plan.minimum_share;
  const selected = plan.filters[0]?.values ?? data.stratum.categories.map((c) => c.value);
  function update(change: Partial<Plan>) {
    const next = { ...plan, ...change };
    const isRate = data.metrics.find((m) => m.id === next.metric)?.kind === "rate";
    if ((!isRate || next.operator === "compare") && next.scope.endsWith("_shared")) next.scope = "overall";
    next.minimum_share = next.scope.endsWith("_shared") ? (next.minimum_share ?? percent("0")) : null;
    if (!isRate || next.operator === "compare" || next.scope !== "overall") next.magnitude = null;
    onChange(next);
  }
  return (
    <>
      <div className="grid">
        {(["group_a", "group_b"] as const).map((key, i) => (
          <label key={key}>
            {i ? "Compared with" : "First group"}
            <select value={plan[key]} onChange={(e) => update({ [key]: e.target.value })}>
              {data.group.categories.map((g) => (
                <option key={g.key} value={g.value}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
        ))}
        <label>
          Measure
          <select value={plan.metric} onChange={(e) => update({ metric: e.target.value })}>
            {data.metrics.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label} · {m.kind}
              </option>
            ))}
          </select>
        </label>
        <label>
          Direction
          <select value={plan.operator} onChange={(e) => update({ operator: e.target.value as Plan["operator"] })}>
            <option value="compare">Compare only</option>
            <option value="lt">Lower than</option>
            <option value="gt">Higher than</option>
          </select>
        </label>
        <label>
          Scope
          <select value={plan.scope} onChange={(e) => update({ scope: e.target.value as Plan["scope"] })}>
            <option value="overall">Overall</option>
            <option value="every_stratum">Every {data.stratum.noun}</option>
            <option disabled={!rate || plan.operator === "compare"} value="exists_shared">
              Some shared mix
            </option>
            <option disabled={!rate || plan.operator === "compare"} value="every_shared">
              Every shared mix
            </option>
          </select>
        </label>
        {shared && floor && (
          <label>
            Minimum per {data.stratum.noun} (%)
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              required
              defaultValue={(100 * Number(floor.numerator)) / Number(floor.denominator)}
              onChange={(e) => update({ minimum_share: percent(e.target.value) })}
            />
          </label>
        )}
        {rate && plan.scope === "overall" && plan.operator !== "compare" && (
          <label>
            Size
            <select
              value={magnitude?.kind ?? ""}
              onChange={(e) =>
                update({
                  magnitude: e.target.value
                    ? {
                        kind: e.target.value as Size["kind"],
                        comparator: "rounded",
                        value: "",
                        reference: "group_b",
                      }
                    : null,
                })
              }
            >
              <option value="">Direction only</option>
              <option value="percentage_points">Percentage points</option>
              <option value="relative_percent">Percent relative to second group</option>
            </select>
          </label>
        )}
        {magnitude && (
          <>
            <label>
              Stated size
              <input
                inputMode="decimal"
                required
                value={magnitude.value}
                pattern="(0|[1-9][0-9]{0,8})([.][0-9]{1,4})?"
                onChange={(e) => update({ magnitude: { ...magnitude, value: e.target.value } })}
              />
            </label>
            <label>
              Precision
              <select
                value={magnitude.comparator}
                onChange={(e) =>
                  update({ magnitude: { ...magnitude, comparator: e.target.value as Size["comparator"] } })
                }
              >
                <option value="rounded">Rounded as written</option>
                <option value="exact">Exactly</option>
                <option value="at_least">At least</option>
                <option value="at_most">At most</option>
              </select>
            </label>
          </>
        )}
      </div>
      <details>
        <summary>
          Included {data.stratum.noun_plural} · {selected.length} of {data.stratum.categories.length}
        </summary>
        <div className="grid">
          {data.stratum.categories.map((c) => (
            <label className="opt-in" key={c.key}>
              <input
                type="checkbox"
                checked={selected.includes(c.value)}
                onChange={(e) => {
                  const values = e.target.checked ? [...selected, c.value] : selected.filter((v) => v !== c.value);
                  update({
                    filters:
                      values.length === data.stratum.categories.length
                        ? []
                        : [{ column: data.stratum.column, op: values.length === 1 ? "eq" : "in", values }],
                  });
                }}
              />
              {c.label}
            </label>
          ))}
        </div>
      </details>
      <p className="muted">
        Shared mixes require a rate and a direction. Changing those fields resets incompatible options. This form
        uses fixed rules.
      </p>
    </>
  );
}
