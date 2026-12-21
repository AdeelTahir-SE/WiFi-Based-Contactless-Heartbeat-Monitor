// A canvas that redraws every animation frame (only while it is on screen),
// plus small drawing helpers shared by all charts.
import { useEffect, useRef } from "react";
import { C, clamp, lerp, ok } from "../lib/theme";

const reduced = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)");

export function Canvas({ draw, height, style }) {
  const ref = useRef(null);
  const drawRef = useRef(draw);
  const mouse = useRef(null);
  const smooth = useRef({});
  drawRef.current = draw;

  useEffect(() => {
    let id, before = performance.now();
    const loop = (now) => {
      id = requestAnimationFrame(loop);
      const c = ref.current;
      if (!c || !c.offsetParent) return;
      const r = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight;
      if (c.width !== Math.round(W * r) || c.height !== Math.round(H * r)) { c.width = Math.round(W * r); c.height = Math.round(H * r); }
      const g = c.getContext("2d");
      g.setTransform(r, 0, 0, r, 0, 0);
      g.clearRect(0, 0, W, H);
      g.lineJoin = "round"; g.lineCap = "round";
      // k = share of the remaining gap a smoothed value closes this frame
      const k = reduced?.matches ? 1 : 1 - Math.exp(-Math.min(now - before, 200) / 240);
      before = now;
      const toward = (key, target) => {
        const s = smooth.current;
        if (!ok(target)) { delete s[key]; return null; }
        s[key] = key in s ? lerp(s[key], target, k) : target;
        return s[key];
      };
      drawRef.current({ g, W, H, now, mouse: mouse.current, toward, k });
    };
    id = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(id);
  }, []);

  return (
    <canvas
      ref={ref}
      className="chart"
      style={{ height, ...style }}
      onMouseMove={(e) => (mouse.current = [e.nativeEvent.offsetX, e.nativeEvent.offsetY])}
      onMouseLeave={() => (mouse.current = null)}
    />
  );
}

/* ---------------- helpers ---------------- */
export const FONT = '-apple-system, "SF Pro Text", "Inter Variable", "Segoe UI", sans-serif';

export function text(g, s, x, y, { align = "left", size = 11, weight = 400, color = C.axis } = {}) {
  g.font = `${weight} ${size}px ${FONT}`;
  g.textAlign = align;
  g.fillStyle = color;
  g.fillText(s, x, y);
}

export function ticks(a, b, n) {
  if (!(b > a)) return [a];
  const raw = (b - a) / n, e = 10 ** Math.floor(Math.log10(raw));
  const s = [1, 2, 5, 10].find((m) => m * e >= raw) * e, out = [];
  for (let v = Math.ceil(a / s) * s; v <= b + 1e-9; v += s) out.push(+v.toFixed(6));
  return out;
}

export const plot = (x, y, w, h, x0, x1, y0, y1) => ({
  x, y, w, h, x0, x1, y0, y1,
  X: (v) => x + ((v - x0) / (x1 - x0 || 1)) * w,
  Y: (v) => y + h - ((v - y0) / (y1 - y0 || 1)) * h,
});

export function axes(g, p, xt, yt, { showX = true, fx = (v) => v, fy = (v) => v } = {}) {
  g.strokeStyle = C.grid; g.lineWidth = 1; g.setLineDash([]);
  g.beginPath();
  for (const v of yt) { const y = Math.round(p.Y(v)) + 0.5; g.moveTo(p.x, y); g.lineTo(p.x + p.w, y); }
  for (const v of xt) { const x = Math.round(p.X(v)) + 0.5; g.moveTo(x, p.y); g.lineTo(x, p.y + p.h); }
  g.stroke();
  for (const v of yt) text(g, String(fy(v)), p.x - 8, p.Y(v) + 4, { align: "right" });
  if (showX) for (const v of xt) text(g, String(fx(v)), p.X(v), p.y + p.h + 16, { align: "center" });
}

export function clip(g, p, fn) {
  g.save(); g.beginPath(); g.rect(p.x, p.y - 4, p.w + 6, p.h + 8); g.clip(); fn(); g.restore();
}

export function stroke(g, color, width = 2, dash = []) {
  g.strokeStyle = color; g.lineWidth = width; g.setLineDash(dash); g.stroke(); g.setLineDash([]);
}

/** Path through (t, v) up to time `end` (last segment cut at end); gaps (null) stay gaps. Returns tip value. */
export function series(g, p, t, v, end = Infinity) {
  g.beginPath();
  let pen = false, tip = null;
  for (let i = 0; i < t.length; i++) {
    if (!ok(v[i])) { pen = false; continue; }
    if (t[i] > end) {
      if (pen && t[i] > t[i - 1]) {
        const y = lerp(v[i - 1], v[i], (end - t[i - 1]) / (t[i] - t[i - 1]));
        g.lineTo(p.X(end), p.Y(y)); tip = y;
      }
      break;
    }
    pen ? g.lineTo(p.X(t[i]), p.Y(v[i])) : g.moveTo(p.X(t[i]), p.Y(v[i]));
    pen = true; tip = v[i];
  }
  return tip;
}

export function areaUnder(g, p, t, v, end, color) {
  g.fillStyle = color;
  let open = false;
  g.beginPath();
  for (let i = 0; i < t.length && t[i] <= end; i++) {
    if (!ok(v[i])) {
      if (open) { g.lineTo(p.X(t[i - 1]), p.Y(p.y0)); open = false; }
      continue;
    }
    if (!open) { g.moveTo(p.X(t[i]), p.Y(p.y0)); open = true; }
    g.lineTo(p.X(t[i]), p.Y(v[i]));
    if (i + 1 >= t.length || t[i + 1] > end || !ok(v[i + 1])) { g.lineTo(p.X(t[i]), p.Y(p.y0)); open = false; }
  }
  g.fill();
}

export function dot(g, x, y, color, r = 4, glow = true) {
  if (glow) { g.globalAlpha = 0.18; g.fillStyle = color; g.beginPath(); g.arc(x, y, r * 2.4, 0, 7); g.fill(); g.globalAlpha = 1; }
  g.fillStyle = color; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
}

export function tooltip(g, W, x, y, lines) {
  g.font = `12px ${FONT}`;
  const w = Math.max(...lines.map((s) => g.measureText(typeof s === "string" ? s : s[0]).width)) + 26;
  const h = lines.length * 18 + 12;
  const tx = x + w + 16 > W ? x - w - 12 : x + 12, ty = clamp(y - h / 2, 4, 9999);
  g.fillStyle = "rgba(44,44,46,.97)"; g.strokeStyle = "rgba(84,84,88,.6)"; g.lineWidth = 1;
  g.beginPath(); g.roundRect(tx, ty, w, h, 8); g.fill(); g.stroke();
  lines.forEach((s, i) => {
    const [label, color] = typeof s === "string" ? [s, null] : s;
    if (color) { g.fillStyle = color; g.beginPath(); g.arc(tx + 12, ty + 18 + i * 18 - 4, 3.5, 0, 7); g.fill(); }
    text(g, label, tx + (color ? 21 : 10), ty + 18 + i * 18, { color: "#e2e8f0", size: 12 });
  });
}

export function range(toward, key, lo, hi, padFrac = 0.1) {
  const pad = (hi - lo) * padFrac || 1;
  return [toward(key + "0", lo - pad), toward(key + "1", hi + pad)];
}
