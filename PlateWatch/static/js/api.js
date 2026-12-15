// Talks to the local PlateWatch server. Writes carry X-PlateWatch so other websites can't trigger them.

async function req(method, path, body) {
  const opts = { method, headers: { Accept: "application/json" } };
  if (method !== "GET") opts.headers["X-PlateWatch"] = "1";
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch { data = null; }
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
    throw new Error(typeof msg === "string" ? msg : "Request failed");
  }
  return data;
}

export const api = {
  summary: () => req("GET", "/api/summary"),
  agents: () => req("GET", "/api/agents"),
  agentAction: (site, action) => req("POST", `/api/agents/${site}/${action}`),
  relayKey: (key) => req("POST", "/api/relay/key", { key }),
  plates: (params) => req("GET", `/api/plates?${new URLSearchParams(params)}`),
  plate: (key) => req("GET", `/api/plates/${encodeURIComponent(key).replace(/%3A/gi, ":")}`),
  justIn: (limit = 9) => req("GET", `/api/just-in?limit=${limit}`),
  feed: (limit = 30) => req("GET", `/api/feed?limit=${limit}`),
  mostWatched: (limit = 6) => req("GET", `/api/most-watched?limit=${limit}`),
  keptOut: (reason = "") => req("GET", `/api/kept-out${reason ? `?reason=${encodeURIComponent(reason)}` : ""}`),
  settings: () => req("GET", "/api/settings"),
  saveSettings: (patch) => req("PUT", "/api/settings", patch),
  desk: () => req("GET", "/api/desk"),
  deskShow: (show) => req("POST", "/api/desk/show", { show }),
  deskLogin: (email, password) => req("POST", "/api/desk/login", { email, password }),
  deskLogout: () => req("POST", "/api/desk/logout"),
  excelOpen: () => req("POST", "/api/excel/open"),
  openFolder: () => req("POST", "/api/excel/open-folder"),
};
