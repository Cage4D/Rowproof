import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { Brand } from "../components/Brand";
import { request, useTask } from "../client";
import { Results } from "./Results";
import { Exercise } from "./Exercise";
import "./study.css";

export type State = {
  stage: "consent" | "ready" | "task" | "reflect" | "feedback" | "done";
  usual: "calculator" | "spreadsheet";
  tool: "rowproof" | "usual";
  order: number;
  timeout?: boolean;
  remaining_ms: number;
  task: {
    title: string;
    draft: string;
    csv: string;
    source: string;
    rate_label: string;
    stratum_label: string;
    event_label: string;
    total_label: string;
  };
};
type Proceed = (path: string, data: object) => void;

export default function Study() {
  const { pathname } = useLocation();
  const path = pathname.replace(/\/+$/, "");
  const results = path === "/study/results";
  return (
    <div className="study">
      <header>
        <Brand />
        <span>Editorial study</span>
      </header>
      {results ? (
        <Results />
      ) : path === "/study" || path === "/study/preview" ? (
        <Participant key={path} preview={path.endsWith("/preview")} />
      ) : (
        <main>
          <h1>Study page unavailable</h1>
          <Link to="/study">Open the study</Link>
        </main>
      )}
    </div>
  );
}

function Participant({ preview }: { preview: boolean }) {
  const [state, setState] = useState<State>();
  const [withdrawn, setWithdrawn] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const { execute, busy, error } = useTask();
  const [loadingError, setLoadingError] = useState("");
  const title = useRef<HTMLHeadingElement>(null);
  const suffix = preview ? "?preview=true" : "";
  const change: Proceed = (path, data) => {
    void execute(async (signal) => {
      const next = await request<State>("/study/" + path + suffix, data, signal);
      if (!signal.aborted) {
        setState(next);
        setConfirming(false);
        if (path === "withdraw") setWithdrawn(true);
      }
    });
  };
  useEffect(() => {
    const stop = new AbortController();
    request<State>("/study" + suffix, undefined, stop.signal)
      .then((value) => {
        if (!stop.signal.aborted) setState(value);
      })
      .catch((e) => {
        if (!stop.signal.aborted) setLoadingError(e.message);
      });
    return () => stop.abort();
  }, [suffix]);
  useEffect(() => {
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [state?.stage, withdrawn]);
  const stage = state?.stage;
  const assisted = state?.tool === "rowproof";
  const toolName = assisted ? "Rowproof" : "your " + state?.usual;
  const joined = state && stage !== "consent";
  const heading = withdrawn
    ? "Study data deleted"
    : stage === "consent"
      ? "Which headline would you publish?"
      : stage === "ready"
        ? "Use " + toolName
        : stage === "task"
          ? state?.task.title
          : stage === "reflect"
            ? state?.timeout
              ? "Time’s up"
              : "Task ended"
            : stage === "feedback"
              ? "Optional closing questions"
              : stage === "done"
                ? "Thank you for taking part"
                : "Opening study…";
  function form(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const entries = Object.fromEntries(new FormData(e.currentTarget));
    if (stage === "consent") change("enroll", { ...entries, consent: entries.consent === "on" });
    if (stage === "reflect")
      change("reflect", {
        order: state?.order,
        confidence: Number(entries.confidence) || null,
        assisted: entries.assisted ? entries.assisted === "yes" : null,
      });
    if (stage === "feedback")
      change("finish", {
        explanation: entries.explanation || null,
        difficulty: entries.difficulty || null,
        use_again: entries.use_again || null,
      });
  }
  useEffect(() => {
    if (error)
      document.querySelector<HTMLElement>(".study main [role=alert]")?.scrollIntoView({ block: "nearest" });
  }, [error]);
  return (
    <main className={stage === "task" ? "study-wide" : ""}>
      {preview && (
        <div className="study-note">
          <strong>Practice only. This preview saves no study results.</strong>
          {stage === "consent" && !withdrawn && (
            <span>
              If you’re taking part for the first time, <Link to="/study">join the recorded study</Link> before viewing the tasks.
            </span>
          )}
        </div>
      )}
      {state && !withdrawn && (
        <div className="study-meta">
          <span>
            {stage === "consent"
              ? "Two tasks · About 12 minutes"
              : stage === "done"
                ? "Study complete"
                : stage === "feedback"
                  ? "Optional feedback"
                  : `Task ${state.order} of 2 · ${toolName}`}
          </span>
          {joined ? (
            <button className="study-link" onClick={() => setConfirming(true)}>
              Withdraw and delete
            </button>
          ) : (
            <Link to="/">Leave study</Link>
          )}
        </div>
      )}
      {confirming && (
        <section className="study-note">
          <p>
            Delete all your observations from this server and leave? The timer keeps running while you decide.
          </p>
          <div className="study-row">
            <button disabled={busy} onClick={() => change("withdraw", {})}>
              Delete my study data
            </button>
            <button className="study-minor" onClick={() => setConfirming(false)}>
              Keep my data
            </button>
          </div>
        </section>
      )}
      {!loadingError && (
        <h1 tabIndex={-1} ref={title}>
          {heading}
        </h1>
      )}
      {(error || loadingError) && (
        <div role="alert">
          {error || loadingError}{" "}
          <button className="study-link" onClick={() => location.reload()}>
            Refresh
          </button>
        </div>
      )}
      {withdrawn ? (
        <Link to="/">Return home</Link>
      ) : !state ? null : stage === "consent" ? (
        <>
          <p className="study-lede">
            Help us see how editors check a draft against a table. Try one with your usual spreadsheet or
            calculator and one with Rowproof. Both tables are invented.
          </p>
          <form onSubmit={form}>
            <div className="study-pair">
              <label>
                Usual tool
                <select name="usual" defaultValue="" required>
                  <option value="" disabled>
                    Choose a tool
                  </option>
                  <option value="calculator">Calculator</option>
                  <option value="spreadsheet">Spreadsheet</option>
                </select>
              </label>
              <label>
                Role (optional)
                <select name="role" defaultValue="undisclosed">
                  <option value="undisclosed">Prefer not to say</option>
                  <option value="editor">Editor</option>
                  <option value="journalist">Journalist</option>
                  <option value="analyst">Analyst</option>
                  <option value="other">Other</option>
                </select>
              </label>
            </div>
            <div className="study-privacy">
              <h2>Your choice</h2>
              <p>
                Work alone on two new tasks, up to five minutes each. Join once. You can withdraw during this
                browser session.
              </p>
              <p>
                {preview
                  ? "Preview steps stay in memory until cleared or expired. No study results are saved."
                  : "A cookie lets you resume or delete your data in this browser. We keep scores, timing, tool, role and optional feedback for 30 days, then delete them on the next study visit. Only grouped results are public."}
              </p>
              <p>
                No names or AI calls. We use network addresses for rate limits. They may appear in hosting
                logs and are excluded from study records.
              </p>
            </div>
            <label className="study-tick">
              <input type="checkbox" name="consent" required />
              {preview
                ? "I understand this is a preview."
                : "I agree to take part and share anonymous study data."}
            </label>
            <div className="study-row">
              <button disabled={busy}>Continue</button>
              <span>You choose when to start.</span>
            </div>
          </form>
          {!preview && (
            <div className="study-foot">
              <Link to="/study/results">Study results</Link>
            </div>
          )}
        </>
      ) : stage === "ready" ? (
        <>
          <p className="study-lede">
            {assisted
              ? "Use Rowproof to check the draft. You can apply the rates and source, then choose your decision and the leader in each category."
              : `Have your ${state.usual} ready. You can copy the counts or download the CSV. Use only your ${state.usual} for this task.`}
          </p>
          <p>
            Decide whether the draft holds in every category. Enter both overall percentages to two decimal places,
            choose each category’s leader and cite the file containing the counts.
          </p>
          <p>
            Starting reveals the table and starts the five-minute timer. Refreshing keeps the timer running
            and clears unfinished answers.
          </p>
          <div>
            <button disabled={busy} onClick={() => change("start", { order: state.order })}>
              Start task {state.order}
            </button>
          </div>
        </>
      ) : stage === "task" ? (
        <Exercise
          state={state}
          suffix={suffix}
          disabled={busy}
          onSubmit={(answer) => change("submit", { order: state.order, ...answer })}
        />
      ) : stage === "reflect" ? (
        <form onSubmit={form}>
          {!preview && <p>Task {state.order} saved. We keep the score and time, then discard the answer fields.</p>}
          <p>These questions are optional. Your timer has stopped.</p>
          <label>
            How confident did you feel?
            <select name="confidence">
              <option value="">Prefer not to say</option>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}
                  {n === 1 ? " · Unsure" : n === 5 ? " · Very confident" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Did you get help beyond the assigned tool?
            <select name="assisted">
              <option value="">Prefer not to say</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
          <div>
            <button disabled={busy}>Continue</button>
          </div>
        </form>
      ) : stage === "feedback" ? (
        <form onSubmit={form}>
          <label>
            How can one group lead overall and trail in every category?
            <select name="explanation">
              <option value="">Skip</option>
              <option value="equal">All categories have equal weight.</option>
              <option value="weights">The groups can have different category mixes.</option>
              <option value="impossible">This cannot happen.</option>
            </select>
          </label>
          <label>
            What was hardest with Rowproof?
            <select name="difficulty">
              <option value="">Skip</option>
              <option value="counts">Checking counts</option>
              <option value="categories">Comparing categories</option>
              <option value="wording">Writing the sentence</option>
              <option value="source">Citing the source</option>
              <option value="time">Finishing on time</option>
              <option value="none">Nothing was hard</option>
            </select>
          </label>
          <label>
            Would you use Rowproof again to check a headline?
            <select name="use_again">
              <option value="">Skip</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
              <option value="unsure">Unsure</option>
            </select>
          </label>
          <div>
            <button disabled={busy}>Finish study</button>
          </div>
        </form>
      ) : (
        <>
          <p>
            {preview
              ? "Your preview is excluded from the study."
              : "Your observations have been saved. You can withdraw and delete them in this browser while your session is active."}
          </p>
          <div className="study-row">
            <Link to="/">Return home</Link>
            <Link to="/study/results">View grouped results</Link>
            {preview && (
              <button className="study-link" disabled={busy} onClick={() => change("withdraw", {})}>
                Clear preview
              </button>
            )}
          </div>
        </>
      )}
    </main>
  );
}
