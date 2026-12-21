// Colours for canvas and SVG drawing. There are two palettes: "dark" (black)
// and "light" (white). `C` is one shared object whose values are swapped in
// place when the theme changes: canvases repaint every frame and SVG scenes
// re-render, so both always read the current palette.
import { useSyncExternalStore } from "react";

const DARK = {
  hr: "#ff375f", br: "#0a84ff", conf: "#30d158", warn: "#ff9f0a", violet: "#bf5af2",
  esp: "#64d2ff", pi: "#ff6482", mqtt: "#bf5af2", ref: "#8e8e93",
  text: "#f5f5f7", muted: "rgba(235,235,245,.6)", dim: "rgba(235,235,245,.32)",
  grid: "rgba(84,84,88,.32)", axis: "rgba(235,235,245,.42)", cursor: "rgba(235,235,245,.28)",
  tipBg: "rgba(44,44,46,.96)", tipLine: "rgba(84,84,88,.55)", tipText: "#f5f5f7",
  surface: "#1c1c1e", surface2: "#2c2c2e", node: "#232325", stroke: "#3a3a3c", link: "#48484a", arrow: "#636366", barOff: "rgba(142,142,147,.38)",
  // room scene
  wall: "#1c1c1e", floor: "#26262a", window: "#0d0d0f", sun: "#ffd60a", frame: "#48484a", mattress: "#d1d1d6",
  base: "#636366", pillow: "#f2f2f7", board: "#2c2c2e", screen: "#aeaeb2", pole: "#3a3a3c",
  photon: "#ffffff", photonDim: "#aeaeb2", badge: "rgba(28,28,30,.9)", hair: "#3b2a20", skin: "#e3b48f",
  torso: "#0a84ff", blanket: "#5e5ce6", label: "#f5f5f7", sub: "#8e8e93",
};

const LIGHT = {
  hr: "#ff2d55", br: "#007aff", conf: "#34c759", warn: "#ff9500", violet: "#af52de",
  esp: "#0a9fd8", pi: "#e8466a", mqtt: "#af52de", ref: "#8e8e93",
  text: "#1d1d1f", muted: "rgba(60,60,67,.62)", dim: "rgba(60,60,67,.36)",
  grid: "rgba(60,60,67,.11)", axis: "rgba(60,60,67,.5)", cursor: "rgba(60,60,67,.22)",
  tipBg: "rgba(255,255,255,.97)", tipLine: "rgba(0,0,0,.08)", tipText: "#1d1d1f",
  surface: "#f5f5f7", surface2: "#ffffff", node: "#f5f5f7", stroke: "#d2d2d7", link: "#c7c7cc", arrow: "#aeaeb2", barOff: "rgba(142,142,147,.28)",
  wall: "#f5f5f7", floor: "#e8e8ed", window: "#ffffff", sun: "#ffcc00", frame: "#8e8e93", mattress: "#ffffff",
  base: "#c7c7cc", pillow: "#e5e5ea", board: "#1d1d1f", screen: "#aeaeb2", pole: "#c7c7cc",
  photon: "#1d1d1f", photonDim: "#8e8e93", badge: "rgba(255,255,255,.94)", hair: "#3b2a20", skin: "#e3b48f",
  torso: "#007aff", blanket: "#5856d6", label: "#1d1d1f", sub: "#6e6e73",
};

export const PALETTES = { dark: DARK, light: LIGHT };
export const C = { ...DARK };

/* ---------------- theme store ---------------- */
const KEY = "hb-theme";
let theme = (() => {
  try {
    const q = new URLSearchParams(location.search).get("theme");
    const s = q || localStorage.getItem(KEY);
    if (s === "dark" || s === "light") return s;
  } catch { /* private mode */ }
  return typeof matchMedia !== "undefined" && matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
})();
const subs = new Set();

function apply() {
  Object.assign(C, PALETTES[theme]);
  for (const [k, s] of Object.entries(STATUS_COLORS)) STATUS[k].color = C[s] ?? s;
  for (const [k, s] of Object.entries(SEV_COLORS)) SEVERITY[k] = C[s];
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "light" ? "#f5f5f7" : "#000000");
  }
}

export function setTheme(t) {
  theme = t;
  try { localStorage.setItem(KEY, t); } catch { /* ignore */ }
  apply();
  subs.forEach((f) => f());
}

export function useTheme() {
  const t = useSyncExternalStore((f) => (subs.add(f), () => subs.delete(f)), () => theme);
  return [t, () => setTheme(t === "dark" ? "light" : "dark")];
}

/* ---------------- status and severity ---------------- */
const STATUS_COLORS = { OK: "conf", WARMUP: "ref", MOTION: "warn", APNEA: "hr", MULTI_PERSON: "violet", NO_PERSON: "#8e8e93" };
const SEV_COLORS = { critical: "hr", warning: "warn", info: "br", ok: "conf" };

export const STATUS = {
  OK: { label: "Monitoring", desc: "Signal is good. Vital signs are being measured." },
  WARMUP: { label: "Warming up", desc: "Collecting the first 20 seconds of CSI." },
  MOTION: { label: "Body movement", desc: "Measurement paused until the person is still." },
  APNEA: { label: "Apnea", desc: "A pause in breathing was detected." },
  MULTI_PERSON: { label: "Several people", desc: "A second breathing rhythm. Heart rate is paused." },
  NO_PERSON: { label: "Room empty", desc: "No breathing person detected." },
};
export const SEVERITY = {};
apply();

/* ---------------- helpers ---------------- */
export const ok = (v) => v !== null && v !== undefined && !Number.isNaN(v);
export const fmt = (v, d = 0, u = "") => (ok(v) ? Number(v).toFixed(d) + u : "—");
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, p) => a + (b - a) * p;

/** red -> amber -> green for a 0..1 quality value */
export function qualityColor(q) {
  q = clamp(q || 0, 0, 1);
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const stops = [hex(C.hr), hex(C.warn), hex(C.conf)];
  const x = q * 2, i = Math.min(1, Math.floor(x)), f = x - i;
  const c = stops[i].map((v, j) => Math.round(lerp(v, stops[i + 1][j], f)));
  return `rgb(${c})`;
}
