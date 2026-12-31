"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";

function StatusBadge({ status }) {
  const cls =
    status === "completed"
      ? "ok"
      : status === "failed"
        ? "fail"
        : status === "running"
          ? "info"
          : "warn";
  return <span className={`badge ${cls}`}>{status}</span>;
}

export default function DashboardPage() {
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.pipeline.listRuns();
      setRuns(data);
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runNow() {
    setRunning(true);
    setError("");
    try {
      await api.pipeline.createRun({ window_hours: 48, top_n_topics: 5 });
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div>
      <h1>Editorial Dashboard</h1>
      <p className="muted">
        Autonomous YouTube editorial pipeline: discovery → research → script →
        fact-check → daily briefing.
      </p>

      <div className="row" style={{ marginTop: 16 }}>
        <button onClick={runNow} disabled={running}>
          {running ? "Running pipeline…" : "▶ Run pipeline now"}
        </button>
        <button className="secondary" onClick={load} disabled={loading}>
          Refresh
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      <h2>Pipeline runs</h2>
      {loading && <p className="muted">Loading…</p>}
      {!loading && runs.length === 0 && (
        <p className="muted">
          No runs yet. Start one with “Run pipeline now” (requires LLM +
          research keys configured on the backend).
        </p>
      )}

      <div className="list">
        {runs.map((run) => (
          <div className="item" key={run.id}>
            <div className="row">
              <span className="item-title">
                <Link href={`/runs/${run.id}`}>Run {run.id.slice(0, 8)}</Link>
              </span>
              <StatusBadge status={run.status} />
              <span className="muted">trigger: {run.trigger}</span>
            </div>
            <div className="muted">
              Window: {new Date(run.window_start).toLocaleString()} →{" "}
              {new Date(run.window_end).toLocaleString()}
            </div>
            {run.stats && Object.keys(run.stats).length > 0 && (
              <div className="row" style={{ marginTop: 8 }}>
                {Object.entries(run.stats).map(([key, value]) => (
                  <div className="stat" key={key}>
                    <span className="value">{value}</span>
                    <span className="muted">{key}</span>
                  </div>
                ))}
              </div>
            )}
            {run.error_message && (
              <div className="error" style={{ marginTop: 8 }}>
                {run.error_message}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
