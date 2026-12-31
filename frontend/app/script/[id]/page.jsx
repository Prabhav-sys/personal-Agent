"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "../../../lib/api";

export default function ScriptEditorPage({ params }) {
  const { id } = params;
  const [script, setScript] = useState(null);
  const [title, setTitle] = useState("");
  const [hook, setHook] = useState("");
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await api.scripts.get(id);
        if (active) {
          setScript(data);
          setTitle(data.title);
          setHook(data.hook);
          setBody(data.body);
        }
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

  function save() {
    setBusy(true);
    setError("");
    setNotice("");
    api
      .scripts.update(id, { title, hook, body })
      .then((updated) => {
        setScript(updated);
        setNotice("Script saved.");
      })
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false));
  }

  function review() {
    setBusy(true);
    setError("");
    setNotice("");
    api.scripts
      .review(id)
      .then((review) => {
        setNotice(
          review.passed
            ? `Review passed (score ${review.overall_score}).`
            : `Review failed (score ${review.overall_score}). ${review.rewrite_instructions || ""}`
        );
        load();
      })
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false));
  }

  function rewrite() {
    setBusy(true);
    setError("");
    setNotice("");
    api.scripts
      .rewrite(id)
      .then((updated) => {
        setScript(updated);
        setTitle(updated.title);
        setHook(updated.hook);
        setBody(updated.body);
        setNotice(`Rewritten — now version ${updated.version}.`);
      })
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false));
  }

  async function load() {
    const data = await api.scripts.get(id);
    setScript(data);
  }

  if (loading) return <p className="muted">Loading script…</p>;
  if (error && !script) return <div className="error">{error}</div>;
  if (!script) return <p className="muted">Script not found.</p>;

  return (
    <div>
      <div className="row">
        <Link href={`/runs/${script.topic_id}`}>← Back to run</Link>
        <span className="muted">Script v{script.version}</span>
        <span className={`badge ${script.status === "approved" ? "ok" : "warn"}`}>
          {script.status}
        </span>
      </div>

      <h1>{script.title}</h1>
      <p className="muted">
        Language: {script.language} · {script.word_count} words · ~
        {Math.round(script.estimated_duration_seconds)}s estimated
      </p>

      {error && <div className="error">{error}</div>}
      {notice && <div className="success">{notice}</div>}

      <div className="card">
        <label>Title</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} />

        <label style={{ marginTop: 12 }}>Hook</label>
        <textarea
          style={{ minHeight: 80 }}
          value={hook}
          onChange={(e) => setHook(e.target.value)}
        />

        <label style={{ marginTop: 12 }}>Body</label>
        <textarea
          className="script-body"
          style={{ minHeight: 280 }}
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />

        <div className="row" style={{ marginTop: 16 }}>
          <button onClick={save} disabled={busy}>
            Save changes
          </button>
          <button className="secondary" onClick={review} disabled={busy}>
            Re-run fact-check
          </button>
          <button className="secondary" onClick={rewrite} disabled={busy}>
            Rewrite
          </button>
        </div>
      </div>

      <h2>Reviews</h2>
      {script.reviews.length === 0 && (
        <p className="muted">No reviews yet. Run a fact-check to score the script.</p>
      )}
      <div className="list">
        {script.reviews.map((review) => (
          <div className="item" key={review.id}>
            <div className="row">
              <span className={`badge ${review.passed ? "ok" : "fail"}`}>
                {review.passed ? "passed" : "failed"}
              </span>
              <span className="muted">loop {review.loop_number}</span>
              <span className="muted">overall {review.overall_score}</span>
            </div>
            <div className="muted" style={{ marginTop: 6 }}>
              Hook {review.hook_strength} · Clarity {review.clarity} · Human feel{" "}
              {review.human_feel} · Citations {review.citation_accuracy}
            </div>
            {review.notes.length > 0 && (
              <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
                {review.notes.map((note, index) => (
                  <li key={index}>{note}</li>
                ))}
              </ul>
            )}
            {review.rewrite_instructions && (
              <div className="muted" style={{ marginTop: 8 }}>
                Rewrite: {review.rewrite_instructions}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
