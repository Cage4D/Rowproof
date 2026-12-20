import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { request } from "../client";

type Condition = {
  attempts: number;
  submitted?: number;
  correct?: number;
  decisions?: number;
  qualifications?: number;
  timeouts?: number;
  active?: number;
  assistance_reported?: number;
  median_correct_seconds?: number | null;
};
type Report = {
  build: string;
  participants: number;
  attempted_both: number;
  correct_both: number | null;
  paired_usual_minus_rowproof_seconds: number | null;
  comprehension_answered: number;
  comprehension_correct: number | null;
  feedback: Record<string, number>;
  use_again_answered?: number | null;
  use_again?: Record<string, number>;
  rowproof: Condition;
  usual: Condition;
  scope: string;
};
const tally = (n?: number | null, total?: number) => (n == null ? "—" : n + " / " + total);
const seconds = (n?: number | null) => (n == null ? "—" : n + " s");
const metrics: [string, (condition: Condition) => string][] = [
  ["Attempts", (c) => String(c.attempts)],
  ["Submitted", (c) => tally(c.submitted, c.attempts)],
  ["Right decision", (c) => tally(c.decisions, c.attempts)],
  ["All categories correct", (c) => tally(c.qualifications, c.attempts)],
  ["Correct and sourced", (c) => tally(c.correct, c.attempts)],
  ["Median correct time", (c) => seconds(c.median_correct_seconds)],
  ["Timed out", (c) => tally(c.timeouts, c.attempts)],
  ["Still in progress", (c) => tally(c.active, c.attempts)],
  ["Extra help reported", (c) => tally(c.assistance_reported, c.attempts)],
];

export function Results() {
  const [reports, setReports] = useState<Report[]>([]);
  const [selectedBuild, setSelectedBuild] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const url = location.origin + "/study";
  useEffect(() => {
    const controller = new AbortController();
    request<Report & { previous_builds?: Report[] }>("/study/results", undefined, controller.signal)
      .then(({ previous_builds = [], ...current }) => {
        if (!controller.signal.aborted) setReports([current, ...previous_builds]);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setMessage("Participant link copied.");
    } catch {
      setMessage("Select the address below to copy it.");
    }
  }
  if (error)
    return (
      <main>
        <div role="alert">
          {error} <button onClick={() => location.reload()}>Retry</button>
        </div>
      </main>
    );
  if (!reports.length) return <main role="status">Loading grouped results…</main>;
  const report = reports.find((item) => item.build === selectedBuild) ?? reports[0];
  const delta = report.paired_usual_minus_rowproof_seconds;
  return (
    <main>
      <div className="study-meta">
        <span>Editorial study · Results</span>
        <button className="study-link" onClick={() => location.reload()}>
          Refresh
        </button>
      </div>
      <h1>Time to a correct, sourced sentence</h1>
      {reports.length > 1 && (
        <label>
          Enrollment build
          <select value={report.build} onChange={(e) => setSelectedBuild(e.target.value)}>
            {reports.map((item, index) => (
              <option key={item.build} value={item.build}>
                {index ? "Earlier" : "Current"} · {item.build} · {item.participants} started
              </option>
            ))}
          </select>
          Earlier results are available here. Each download covers only the selected build.
        </label>
      )}
      <p className="study-lede">
        {report.participants === 0
          ? reports.length > 1
            ? "No participants have started on this build yet."
            : "No participants yet. Accuracy and timing are unmeasured."
          : `${report.participants} sessions started. ${report.attempted_both} attempted both tasks.`}
      </p>
      <p>
        Recruitment target · 10–15 editors or analysts. Count one browser session per participant. Confirm
        participation independently before reporting outcomes.
      </p>
      {!report.participants && (
        <p>
          The two tasks have a five-minute limit each. Once five sessions use each tool, this page will show
          decision accuracy and sourced completions. Times appear after five correct answers.
        </p>
      )}
      {report.participants > 0 && (
        <>
          <table aria-label="Results by assigned tool">
            <thead>
              <tr>
                <th scope="col">Measure</th>
                <th scope="col">Usual tool</th>
                <th scope="col">Rowproof</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map(([label, format]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{format(report.usual)}</td>
                  <td>{format(report.rowproof)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            Each attempt has a five-minute limit. A correct answer requires the right decision, both rates,
            all category leaders and a checkable source. Dashes indicate missing or withheld data. We require
            five observations per group and five correct times per median.
          </p>
          <section>
            <h2>Paired timing</h2>
            <p>
              {report.correct_both == null
                ? "Too few pairs to report."
                : `${report.correct_both} of ${report.attempted_both} pairs were correct both ways.`}{" "}
              {delta == null
                ? "No paired time estimate."
                : `Median usual time minus Rowproof time was ${delta} seconds. ${delta > 0 ? "Rowproof was faster." : delta < 0 ? "The usual tool was faster." : "Times were tied."}`}
            </p>
            <h2>Comprehension and feedback</h2>
            <p>
              {report.comprehension_correct == null
                ? "Fewer than five responses to the question about category mix."
                : `${report.comprehension_correct} of ${report.comprehension_answered} respondents identified the role of category mix.`}
            </p>
            <p>
              {Object.keys(report.feedback).length
                ? "Reported difficulty · " +
                  Object.entries(report.feedback)
                    .map(([k, v]) => k + " (" + v + ")")
                    .join(", ")
                : "No feedback category has five responses yet."}
            </p>
            <h2>Would people use Rowproof again?</h2>
            <p>
              {report.use_again_answered == null
                ? "Fewer than five answers are available for this build."
                : `${report.use_again_answered} answered. Only choices with five or more responses appear. ` +
                  Object.entries(report.use_again ?? {})
                    .map(([choice, count]) => choice[0].toUpperCase() + choice.slice(1) + " (" + count + ")")
                    .join(", ")}
            </p>
          </section>
          <p>{report.scope}</p>
        </>
      )}
      <div className="study-row">
        <a
          className="study-download"
          href={"data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(report, null, 2))}
          download={"rowproof-study-" + report.build + ".json"}
        >
          Download report
        </a>
        <span>Build {report.build}</span>
      </div>
      <section className="study-note">
        <h2>Invite a participant</h2>
        <p>Send this link only to someone who hasn’t seen the tasks. Use the preview for a rehearsal.</p>
        <div className="study-row">
          <button onClick={copy}>Copy participant link</button>
          <Link to="/study/preview">Open preview</Link>
        </div>
        {message && <span role="status">{message}</span>}
        <a href={url}>{url}</a>
        {["localhost", "127.0.0.1", "[::1]"].includes(location.hostname) && (
          <p>This address is local to this device. Remote testers need a reachable hosted address.</p>
        )}
      </section>
    </main>
  );
}
