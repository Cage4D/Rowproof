import { Link } from "react-router-dom";
import { Arrow } from "../components/Brand";

const pages: Record<string, [string, string][]> = {
  "/method": [
    [
      "How the comparison works",
      "Rowproof checks a descriptive comparison in one table. A difference alone cannot explain its cause.",
    ],
    [
      "Start with the totals",
      "For a rate, add the event counts in a group and divide by its total eligible count. A large category has more influence than a small one. Select any displayed rate to inspect its source rows.",
    ],
    [
      "Compare like with like",
      "Check each category separately. Then apply a single set of weights to both groups. Equal weights give each category the same influence. Pooled weights use the category shares in the combined table.",
    ],
    [
      "Read the gap",
      "The gap is the first group’s rate minus the second’s, in percentage points. A change from negative to positive means the ranking reversed. A zero gap is a tie.",
    ],
    [
      "Find the limits",
      "With a minimum share for each category, assign that share first. Put all remaining weight on the smallest category gap to find the lower limit, or the largest to find the upper limit. Select the limit to see those weights.",
    ],
  ],
  "/evidence": [
    [
      "Verify an investigation",
      "Open an investigation and select Download evidence. The ZIP includes the source counts, selected comparison, report and independent verifier. Keep it somewhere private.",
    ],
    [
      "Run the offline check",
      "Unzip the bundle, open a terminal in the folder containing replay.py and run the command below with Python 3. No network connection or Rowproof installation is required.",
    ],
    [
      "Read the result",
      "A match means the figures follow from the included counts. Check the original source separately. If a check fails, inspect the differences before sharing the claim.",
    ],
  ],
  "/guide": [
    [
      "Your first investigation",
      "Try the historical airline table, then repeat the check with your own two groups.",
    ],
    [
      "Check the headline",
      "Open the dashboard and select Investigate. Read the overall verdict and the result within each airport. Select a rate to see exactly which counts produced it.",
    ],
    [
      "Change the comparison",
      "Select Equal mix. Both airlines now have the same share at each airport. Compare the two gaps and try leaving out Phoenix. Reset restores the original comparison.",
    ],
    [
      "Save a sourced sentence",
      "Review the proposed wording, apply and recheck it, then copy the checked sentence. Download the evidence so a colleague can verify the result.",
    ],
  ],
};

export function Guide({ page }: { page: string }) {
  const [[title, intro], ...steps] = pages[page];
  return (
    <section>
      <h2>{title}</h2>
      <p>{intro}</p>
      {steps.map(([heading, body], i) => (
        <article key={heading}>
          <h3>{heading}</h3>
          <p>{body}</p>
          {page === "/evidence" && !i && <code>python3 -I replay.py --verify</code>}
        </article>
      ))}
      {page === "/method" && (
        <article id="testing">
          <h3>How we tested this</h3>
          <p>
            In a repeat test of 100 frozen examples using fixed rules, 75 comparisons had the correct verdict and
            numerical gap. The other 25 stopped for clarification. Two cases ranked a mix reversal above a mixed
            subgroup warning, so 98 of 100 passed every scoring criterion.
          </p>
          <p>
            In the missed-appointments example, Eastside had 91 misses in 195 visits and Westgate had 327 in 975.
            Eastside had a higher overall rate and a lower rate for both routine and urgent visits.
          </p>
          <p>
            Two cases involving tickets and course results show a limitation. Their subgroup directions differed.
            The test expected that finding first, and the report led with the change under shared weights.
          </p>
          <p>
            The examples were reused during development. These figures describe that test set. We have no user
            study results yet.
          </p>
        </article>
      )}
      <div className="actions">
        <Link className="primary" to="/dashboard">
          Open dashboard <Arrow />
        </Link>
        <Link to="/history">Recent investigations</Link>
      </div>
    </section>
  );
}
