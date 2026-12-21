export const C = {
  hr: "#ff375f",
  br: "#0a84ff",
  conf: "#30d158",
  warn: "#ff9f0a",
  violet: "#bf5af2",
  ref: "#8e8e93",
  grid: "rgba(84,84,88,.4)",
  axis: "rgba(235,235,245,.5)",
  text: "#f5f5f7",
  muted: "rgba(235,235,245,.6)",
  esp: "#64d2ff",
  pi: "#ff6482",
  mqtt: "#bf5af2",
};

export const STATUS = {
  OK: { color: "#30d158", label: "Monitoring", desc: "Signal good - vital signs are being measured" },
  WARMUP: { color: "#8e8e93", label: "Warming up", desc: "Collecting the first 20 s of CSI" },
  MOTION: { color: "#ff9f0a", label: "Body movement", desc: "Estimation paused until the person is still" },
  APNEA: { color: "#ff375f", label: "Apnea", desc: "Breathing pause detected" },
  MULTI_PERSON: { color: "#bf5af2", label: "Several people", desc: "Second breathing rhythm - heart rate paused" },
  NO_PERSON: { color: "#636366", label: "Room empty", desc: "No breathing person detected" },
};

export const SEVERITY = { critical: "#ff375f", warning: "#ff9f0a", info: "#0a84ff", ok: "#30d158" };

export const ok = (v) => v !== null && v !== undefined && !Number.isNaN(v);
export const fmt = (v, d = 0, u = "") => (ok(v) ? Number(v).toFixed(d) + u : "—");
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, p) => a + (b - a) * p;

/** red -> amber -> green for a 0..1 quality value */
export function qualityColor(q) {
  q = clamp(q || 0, 0, 1);
  const stops = [[255, 55, 95], [255, 159, 10], [48, 209, 88]];
  const x = q * 2, i = Math.min(1, Math.floor(x)), f = x - i;
  const c = stops[i].map((v, j) => Math.round(lerp(v, stops[i + 1][j], f)));
  return `rgb(${c})`;
}
