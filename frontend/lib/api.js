// API client for the editorial backend.
// The dashboard talks to the FastAPI backend at VITE/NEXT_PUBLIC_API_BASE_URL
// (defaults to http://localhost:8000/api/v1 in development).

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail);
  }

  return response.json();
}

export const api = {
  health: () => request("/health"),

  settings: {
    get: () => request("/settings"),
    update: (payload) => request("/settings", { method: "PUT", body: JSON.stringify(payload) }),
    addSampleScript: (payload) =>
      request("/settings/sample-scripts", { method: "POST", body: JSON.stringify(payload) }),
    listSampleScripts: () => request("/settings/sample-scripts"),
  },

  pipeline: {
    createRun: (payload) =>
      request("/pipeline/runs", { method: "POST", body: JSON.stringify(payload || {}) }),
    listRuns: () => request("/pipeline/runs"),
    getRun: (id) => request(`/pipeline/runs/${id}`),
  },

  topics: {
    list: (params = {}) => {
      const query = new URLSearchParams();
      if (params.run_id) query.set("run_id", params.run_id);
      if (params.status) query.set("status", params.status);
      const qs = query.toString();
      return request(`/topics${qs ? `?${qs}` : ""}`);
    },
    get: (id) => request(`/topics/${id}`),
  },

  scripts: {
    list: (topicId) =>
      request(`/scripts${topicId ? `?topic_id=${topicId}` : ""}`),
    get: (id) => request(`/scripts/${id}`),
    update: (id, payload) =>
      request(`/scripts/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
    review: (id) => request(`/scripts/${id}/review`, { method: "POST" }),
    rewrite: (id) => request(`/scripts/${id}/rewrite`, { method: "POST" }),
  },

  chat: {
    send: (payload) =>
      request("/chat", { method: "POST", body: JSON.stringify(payload) }),
    messages: (topicId) =>
      request(`/chat/messages${topicId ? `?topic_id=${topicId}` : ""}`),
  },
};

export { API_BASE };
