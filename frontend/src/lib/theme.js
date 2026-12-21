export const C = {
  hr: "#f43f5e",
  br: "#38bdf8",
  conf: "#34d399",
  warn: "#fbbf24",
  violet: "#a78bfa",
  ref: "#94a3b8",
  grid: "rgba(148,163,184,.12)",
  axis: "rgba(148,163,184,.75)",
  text: "#e2e8f0",
  muted: "#94a3b8",
  esp: "#22d3ee",
  pi: "#f472b6",
  mqtt: "#a78bfa",
};

export const STATUS = {
  OK: { color: "#34d399", label: "Monitoring", desc: "Signal good - vital signs are being measured" },
  WARMUP: { color: "#94a3b8", label: "Warming up", desc: "Collecting the first 20 s of CSI" },
  MOTION: { color: "#fbbf24", label: "Body movement", desc: "Estimation paused until the person is still" },
  APNEA: { color: "#f43f5e", label: "Apnea", desc: "Breathing pause detected" },
  MULTI_PERSON: { color: "#a78bfa", label: "Several people", desc: "Second breathing rhythm - heart rate paused" },
  NO_PERSON: { color: "#64748b", label: "Room empty", desc: "No breathing person detected" },
};

export const SEVERITY = { critical: "#f43f5e", warning: "#fbbf24", info: "#38bdf8", ok: "#34d399" };

export const ok = (v) => v !== null && v !== undefined && !Number.isNaN(v);
export const fmt = (v, d = 0, u = "") => (ok(v) ? Number(v).toFixed(d) + u : "—");
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, p) => a + (b - a) * p;

/** red -> amber -> green for a 0..1 quality value */
export function qualityColor(q) {
  q = clamp(q || 0, 0, 1);
  const stops = [[244, 63, 94], [251, 191, 36], [52, 211, 153]];
  const x = q * 2, i = Math.min(1, Math.floor(x)), f = x - i;
  const c = stops[i].map((v, j) => Math.round(lerp(v, stops[i + 1][j], f)));
  return `rgb(${c})`;
}
