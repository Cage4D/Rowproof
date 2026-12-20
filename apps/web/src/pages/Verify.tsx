import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import "./verify.css";

type State =
  | { status: "preparing" | "ready" | "checking" | "invalid" | "unavailable" | "large" | "timeout" }
  | { status: "mismatch"; reason: string }
  | {
      status: "matched";
      dataset: string;
      facts: number;
      clauses: string[];
      digest: string;
      selection: string;
      editorial: string;
      skipped: string[];
    };

export default function Verify() {
  const worker = useRef<Worker | null>(null);
  const [attempt, retry] = useState(0);
  const [result, setResult] = useState<State>({ status: "preparing" });
  const [fileName, setFileName] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const { status } = result;
  const failed = status === "timeout" || status === "unavailable";
  const busy = status === "preparing" || status === "checking";
  useEffect(() => {
    let active: Worker;
    try {
      active = new Worker("/verification/worker.js");
    } catch {
      queueMicrotask(() => setResult({ status: "unavailable" }));
      return;
    }
    worker.current = active;
    active.onmessage = ({ data }) => {
      if (worker.current === active) setResult(data);
    };
    active.onerror = () => {
      if (worker.current === active) setResult({ status: "unavailable" });
    };
    return () => {
      active.terminate();
      worker.current = null;
    };
  }, [attempt]);
  useEffect(() => {
    if (status !== "checking" && status !== "preparing") return;
    const timer = window.setTimeout(
      () => {
        worker.current?.terminate();
        worker.current = null;
        setResult({ status: status === "checking" ? "timeout" : "unavailable" });
      },
      status === "checking" ? 15000 : 90000,
    );
    return () => window.clearTimeout(timer);
  }, [status]);
  async function check(file?: File) {
    const active = worker.current;
    if (!file || !active || busy || failed) return;
    setFileName(file.name);
    if (file.size > 4 * 1024 ** 2) return setResult({ status: "large" });
    setResult({ status: "checking" });
    try {
      const bytes = await file.arrayBuffer();
      if (active === worker.current) active.postMessage(bytes, [bytes]);
    } catch {
      if (active === worker.current) setResult({ status: "invalid" });
    }
  }
  return (
    <div className="verifier">
      <header>
        <Brand />
        <Link to="/evidence">Evidence guide</Link>
      </header>
      <main>
        <h1>Verify an evidence ZIP</h1>
        <p>
          Recalculate the figures and check each sentence against its source rows. Your file stays in this
          tab.
        </p>
        <div
          className={"local-file" + (over ? " over" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            void check(e.dataTransfer.files[0]);
          }}
        >
          <input
            hidden
            ref={input}
            type="file"
            accept=".zip"
            aria-label="Evidence ZIP"
            onChange={(e) => {
              void check(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          {failed ? (
            <button
              onClick={() => {
                setResult({ status: "preparing" });
                retry(attempt + 1);
              }}
            >
              Reload verifier
            </button>
          ) : (
            <button disabled={busy} onClick={() => input.current?.click()}>
              {busy ? (status === "checking" ? "Checking…" : "Loading verifier…") : "Choose ZIP"}
            </button>
          )}
          <span>
            {busy && status === "preparing"
              ? "One-time download in this tab · about 12 MB"
              : "or drop the original ZIP here · up to 4 MB"}
          </span>
        </div>
        <div aria-live="polite" aria-atomic="true">
          {status === "ready" && (
            <p className="ready">Ready for offline use. You can disconnect now. Keep this tab open.</p>
          )}
          {status === "unavailable" && (
            <p className="problem">
              The verifier couldn’t load. Reconnect and try again, or use the Python instructions in the
              evidence guide.
            </p>
          )}
          {fileName && status !== "ready" && status !== "preparing" && <p className="zip-name">{fileName}</p>}
          {status === "large" && (
            <p className="problem">
              This file exceeds 4 MB. Check the original export or use the offline Python verifier.
            </p>
          )}
          {status === "timeout" && (
            <p className="problem">
              Verification timed out. No result was accepted. Reload to try another file.
            </p>
          )}
          {status === "invalid" && (
            <p className="problem">
              Couldn’t verify this file. Use an intact, supported Rowproof ZIP with all original files.
            </p>
          )}
          {result.status === "mismatch" && (
            <div className="problem">
              <h2>Evidence mismatch</h2>
              <p>{result.reason}</p>
              <p>Hold this copy. Check the original rows and request a fresh export.</p>
            </div>
          )}
          {result.status === "matched" && (
            <section className="verified">
              <h2>Calculations match</h2>
              <p>{result.dataset}</p>
              <b>
                {result.facts} facts · {result.clauses.length} checked clauses
              </b>
              {result.clauses.length ? (
                <blockquote>{result.clauses.join(" ")}</blockquote>
              ) : (
                <p>No checked sentence was included.</p>
              )}
              <p>Compare these identifiers with the editor’s PDF and read the wording above.</p>
              <dl>
                {[
                  ["Selection", result.selection],
                  ["Analysis", result.digest],
                  ["Wording", result.editorial],
                ].map(([name, value]) => (
                  <div key={name}>
                    <dt>{name}</dt>
                    <dd>
                      <code>{value.slice(0, 16)}</code>
                    </dd>
                  </div>
                ))}
              </dl>
              {result.skipped.length > 0 && (
                <details>
                  <summary>Checks that didn’t apply ({result.skipped.length})</summary>
                  <p>{result.skipped.map((s) => s.replaceAll("_", " ")).join(", ")}</p>
                </details>
              )}
            </section>
          )}
        </div>
        <section className="limits-note">
          <h2>What this confirms</h2>
          <p>
            The verifier rebuilds the calculations and checked clauses from the included counts. It checks
            other files for changes against the included checksums. Confirm the original source and the sender
            separately.
          </p>
          <p>
            Rowproof runs its own verifier in this browser using{" "}
            <a href="https://github.com/pyodide/pyodide/tree/0.29.3">Pyodide</a>. Code in the ZIP never runs.
          </p>
        </section>
      </main>
    </div>
  );
}
