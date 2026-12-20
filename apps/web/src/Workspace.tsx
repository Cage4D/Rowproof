import { lazy, useEffect, useState } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import FileUploadIcon from "@hugeicons/core-free-icons/FileUploadIcon";
import { Icon } from "./components/Icon";
import { Navigation } from "./components/Navigation";
import { Dashboard, DatasetList, History } from "./pages/Dashboard";
import { ImportTable } from "./pages/ImportTable";
import { Investigation } from "./pages/Investigation";
import { Guide } from "./pages/Guide";
import { activeTable, request, type Schema, type Snapshot } from "./client";
import "./workspace.css";
import "./pages/dashboard.css";
import "./pages/investigation.css";

const Evaluation = lazy(() => import("./pages/Evaluation"));

export default function Workspace() {
  const [catalog, setCatalog] = useState<Schema["DatasetList"]>();
  const [snapshot, setSnapshot] = useState<Snapshot>();
  function selectTable(value?: Snapshot) {
    if (value?.snapshot_id) sessionStorage.setItem(activeTable, value.snapshot_id);
    else sessionStorage.removeItem(activeTable);
    setSnapshot(value);
  }
  const [error, setError] = useState("");
  const { pathname, search } = useLocation();

  useEffect(() => {
    const controller = new AbortController();
    const table = sessionStorage.getItem(activeTable);
    Promise.all([
      request<Schema["DatasetList"]>("/datasets", undefined, controller.signal),
      table
        ? request<Schema["SnapshotDetails"]>(
            "/snapshots/" + encodeURIComponent(table),
            undefined,
            controller.signal,
          ).catch(() => undefined)
        : undefined,
    ])
      .then(([datasets, saved]) => {
        if (!controller.signal.aborted) {
          setCatalog(datasets);
          if (saved?.active) setSnapshot(saved);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, []);
  const live = !!catalog?.live_available;
  return (
    <div className="workspace">
      <Navigation>
        <span className="network">{!catalog ? "Connecting" : live ? "Nexus configured" : "Fixed rules"}</span>
        <div className="quick">
          <Link className="primary" to={pathname === "/import" ? "/check" : "/import"}>
            <Icon icon={FileUploadIcon} size={18} />
            {pathname === "/import" ? "Check claim" : "Paste a table"}
          </Link>
        </div>
      </Navigation>
      <main>
        {error ? (
          <p className="error" role="alert">
            {error} <button onClick={() => location.reload()}>Retry</button>
          </p>
        ) : !catalog ? (
          <p role="status">Loading datasets…</p>
        ) : (
          <Routes key={pathname === "/evaluation" ? pathname : pathname + search}>
            {["/dashboard", "/check"].map((path) => (
              <Route
                key={path}
                path={path}
                element={<Dashboard overview={path === "/dashboard"} catalog={catalog} snapshot={snapshot} />}
              />
            ))}
            <Route path="/datasets" element={<DatasetList catalog={catalog} />} />
            <Route path="/import" element={<ImportTable live={live} snapshot={snapshot} onSave={selectTable} />} />
            <Route
              path="/runs/:id"
              element={
                <Investigation
                  catalog={catalog}
                  snapshot={snapshot}
                  onDelete={(id) => {
                    if (id === snapshot?.snapshot_id) selectTable();
                  }}
                />
              }
            />
            <Route path="/evaluation" element={<Evaluation />} />
            <Route path="/history" element={<History catalog={catalog} />} />
            {["/method", "/evidence", "/guide"].map((path) => (
              <Route key={path} path={path} element={<Guide page={path} />} />
            ))}
            <Route
              path="*"
              element={
                <p>
                  Page unavailable. <Link to="/dashboard">Go to the dashboard</Link>
                </p>
              }
            />
          </Routes>
        )}
      </main>
      <footer className="muted">
        Use non-sensitive data. Investigations expire after 24 hours.{" "}
        <Link to="/evidence">Save your evidence</Link> · <Link to="/about">About Rowproof</Link> ·{" "}
        <Link to="/method#testing">How we tested this</Link>
      </footer>
    </div>
  );
}
