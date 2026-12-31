"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";

export default function RunDetailPage({ params }) {
  const { id } = params;
  const [run, setRun] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await api.pipeline.getRun(id);
        if (active) setRun(data);
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [id]);

  if (loading) return <p className="muted">Loading run…</p>;
  if (error) return <div className="error">{error}</div>;
  if (!run) return <p className="muted">Run not found.</p>;

  return (
    <div>
      <div className="row">
        <Link href="/">← Back to dashboard</Link>
        <span className="muted">Run {run.id.slice(0, 8)}</span>
      </div>

      <h1>Pipeline run</h1>
      <div className="card">
        <div className="row">
          <span className={`badge ${run.status === "completed" ? "ok" : run.status === "failed" ? "fail" : "info"}`}>
            {run.status}
          </span>
          <span className="muted">trigger: {run.trigger}</span>
          <span className="muted">
            {new Date(run.window_start).toLocaleString()} →{" "}
            {new Date(run.window_end).toLocaleString()}
          </span>
        </div>
        {run.error_message && <div className="error">{run.error_message}</div>}
      </div>

      <h2>Topics ({run.topics.length})</h2>
      {run.topics.length === 0 && (
        <p className="muted">No topics were selected for this run.</p>
      )}

      <div className="list">
        {run.topics.map((topic) => (
          <div className="item" key={topic.id}>
            <div className="row">
              <span className="item-title">
                #{topic.rank} {topic.title}
              </span>
              <span className="badge info">{topic.niche}</span>
              <span className={`badge ${topic.status === "scripted" ? "ok" : "warn"}`}>
                {topic.status}
              </span>
            </div>
            <p className="muted">{topic.summary}</p>
            <div className="row" style={{ marginTop: 8 }}>
              <span className="muted">
                Trend {topic.trend_score.toFixed(1)} · Virality {topic.virality_score} ·
                Relevance {topic.enterprise_relevance_score} · Sources{" "}
                {topic.source_count}
              </span>
            </div>

            <div style={{ marginTop: 10 }}>
              <div className="muted">Sources</div>
              <ul style={{ margin: "6px 0", paddingLeft: 18 }}>
                {topic.sources.map((source) => (
                  <li key={source.id}>
                    <a href={source.url} target="_blank" rel="noreferrer">
                      {source.title}
                    </a>
                    <span className="muted"> · {source.publisher || source.source_type}</span>
                  </li>
                ))}
              </ul>
            </div>

            {topic.scripts && topic.scripts.length > 0 && (
              <div className="row" style={{ marginTop: 10 }}>
                {topic.scripts.map((script) => (
                  <Link key={script.id} href={`/script/${script.id}`}>
                    <span className="badge ok">Script v{script.version}</span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
