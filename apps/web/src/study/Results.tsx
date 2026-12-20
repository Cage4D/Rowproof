import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { request } from "../client";
import browserReport from "./paired-report.json";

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
  minimum_cell_size: number;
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
// The API lists the current build first, then earlier builds by latest enrollment.
// Select on disclosure only. Never compare scores or combine different builds.
function defaultReport(reports: Report[]) {
  return reports.find((r) => r.usual.correct != null && r.rowproof.correct != null)
    ?? reports.find((r) => r.usual.correct != null || r.rowproof.correct != null)
    ?? reports.find((r) => r.participants > 0)
    ?? reports[0];
}
const tally = (n?: number | null, total?: number) => (n == null ? "Private" : n + " / " + total);
function medianTime(c: Condition) {
  if (c.median_correct_seconds != null) return c.median_correct_seconds + " s";
  if (c.correct == null) return "Private";
  return c.correct === 0 ? "No correct answers" : "Too few correct";
}
const outcomes: [string, (condition: Condition) => string][] = [
  ["Submitted", (c) => tally(c.submitted, c.attempts)],
  ["Right decision", (c) => tally(c.decisions, c.attempts)],
  ["All categories correct", (c) => tally(c.qualifications, c.attempts)],
  ["Correct and sourced", (c) => tally(c.correct, c.attempts)],
  ["Median correct time", medianTime],
  ["Timed out", (c) => tally(c.timeouts, c.attempts)],
  ["Still in progress", (c) => tally(c.active, c.attempts)],
  ["Extra help reported", (c) => tally(c.assistance_reported, c.attempts)],
];

const browser = browserReport.summary;
type BrowserScores = typeof browser.usual;
const browserRows: [string, (scores: BrowserScores) => string][] = [
  ["Attempts", (c) => String(c.attempts)],
  ["Submitted", (c) => tally(c.submitted, c.attempts)],
  ["Right decision", (c) => tally(c.correct_decisions, c.attempts)],
  ["Misleading drafts approved", (c) => tally(c.wrong_approvals, c.misleading)],
  ["Valid drafts rejected", (c) => tally(c.unnecessary_revisions, c.publishable)],
  ["Both rates correct", (c) => tally(c.both_rates_correct, c.attempts)],
  ["All categories correct", (c) => tally(c.all_categories_correct, c.attempts)],
  ["Correct and sourced", (c) => tally(c.correct_and_sourced, c.attempts)],
  ["Median to sentence", (c) => c.median_sentence_ms + " ms"],
  ["Median through submission", (c) => c.median_submitted_ms + " ms"],
];

export function Results() {
  const [reports, setReports] = useState<Report[]>([]);
  const [params, setParams] = useSearchParams();
  const selectedBuild = params.get("build");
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
  const requested = reports.find((item) => item.build === selectedBuild);
  const report = requested ?? defaultReport(reports);
  const sessions = reports.reduce((n, item) => n + item.participants, 0);
  const buildsWithData = reports.filter((item) => item.participants > 0).length;
  const threshold = report.minimum_cell_size;
  const bothPublished = report.usual.correct != null && report.rowproof.correct != null;
  const noScores = report.usual.correct == null && report.rowproof.correct == null;
  const delta = report.paired_usual_minus_rowproof_seconds;
  return (
    <main>
      <div className="study-meta">
        <span>Study results</span>
        <button className="study-link" onClick={() => location.reload()}>
          Refresh
        </button>
      </div>
      <h1>Time to a correct, sourced sentence</h1>
      <p className="study-lede">
        Compare the editor study with{" "}
        <a href="#browser-sessions">{browser.sessions} automated browser sessions</a>.
        Each session checked one draft per tool.
      </p>
      {sessions > 0 && (
        <p>
          <strong>{sessions} recorded {sessions === 1 ? "session" : "sessions"}</strong> across{" "}
          {buildsWithData} enrollment {buildsWithData === 1 ? "build" : "builds"}.
          The build selector applies only to the editor study.
        </p>
      )}
      {selectedBuild && !requested && (
        <p role="status">The requested build is unavailable. Showing the default report.</p>
      )}
      {reports.length > 1 && (
        <label>
          Enrollment build
          <select value={report.build} onChange={(e) => setParams({ build: e.target.value })}>
            {reports.map((item, index) => (
              <option key={item.build} value={item.build}>
                {index ? "Earlier" : "Current"} · {item.build} · {item.participants} started
              </option>
            ))}
          </select>
          {!requested && report !== reports[0] && bothPublished &&
            "The current build has too few attempts. Showing the latest build with scores for both tools."}
        </label>
      )}
      <p aria-live="polite">
        {report.participants === 0
          ? "No sessions recorded for this build yet."
          : `Sessions started · ${report.participants} / Both tasks attempted · ${report.attempted_both}`}
      </p>
      {!bothPublished && (
        <p>
          For privacy, each tool needs {threshold} attempts on this build before its scores appear.
          {noScores && report.participants > 0 && " Only attempt counts are available so far."}
        </p>
      )}
      <table className="study-results" aria-label="Results by assigned tool">
        <thead>
          <tr>
            <th scope="col">Measure</th>
            <th scope="col">Usual tool</th>
            <th scope="col">Rowproof</th>
          </tr>
        </thead>
        <tbody aria-label="Editor study">
          <tr>
            <th scope="rowgroup" colSpan={3}>
              Editor study · {report.participants} {report.participants === 1 ? "session" : "sessions"}
            </th>
          </tr>
          <tr>
            <th scope="row">Attempts</th>
            <td>{report.usual.attempts}</td>
            <td>{report.rowproof.attempts}</td>
          </tr>
          {!noScores && outcomes.map(([label, format]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{format(report.usual)}</td>
              <td>{format(report.rowproof)}</td>
            </tr>
          ))}
        </tbody>
        <tbody aria-label="Playwright" id="browser-sessions">
          <tr>
            <th scope="rowgroup" colSpan={3}>
              {browser.sessions} automated browser sessions · Playwright
              <small>Chrome, Firefox and WebKit · 20 Dec 2026</small>
            </th>
          </tr>
          {browserRows.map(([label, format]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{format(browser.usual)}</td>
              <td>{format(browser.rowproof)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="study-method">
        Playwright calculated the usual-tool answers in code and used Rowproof through the interface.
        These local timings exclude human reading and editing. Browser runs add no participants to the study.{" "}
        <a
          href={"data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(browserReport, null, 2))}
          download={"rowproof-playwright-" + browserReport.build + ".json"}
        >
          Download {browser.sessions} browser sessions
        </a>
      </p>
      {report.participants > 0 && (
        <>
          {!noScores && <p>
            Each attempt has a five-minute limit. A correct answer requires the right decision, both rates,
            all category leaders and a checkable source. Editor study medians need {threshold} correct answers per tool.
          </p>}
          <section>
            <h2>Editor study timing</h2>
            <p>
              {report.correct_both != null &&
                `${report.correct_both} of ${report.attempted_both} pairs were correct both ways. `}
              {delta == null
                ? `Comparing times requires ${threshold} sessions with both answers correct.`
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
        <span>Editor study · Build {report.build}</span>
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
