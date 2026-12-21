// Live charts drawn on canvas. They read the live store every frame, so they
// scroll and morph smoothly between the 1-per-second updates.
import { Canvas, axes, areaUnder, clip, dot, plot, range, series, stroke, text, ticks, tooltip } from "./Canvas";
import { C, STATUS, clamp, lerp, ok } from "../lib/theme";

const BAD = ["MOTION", "APNEA", "MULTI_PERSON", "NO_PERSON"];
const col = (arr, key) => arr.map((r) => (ok(r[key]) ? r[key] : null));

/* ---------------- vital-sign trends (HR, BR, confidence) ---------------- */
export function TrendChart({ live, window = 150, height = 470 }) {
  return (
    <Canvas
      height={height}
      draw={({ g, W, now, mouse, toward }) => {
        const v = live.vitals, r = live.reference;
        if (!v.length) { text(g, "Waiting for the edge gateway…", W / 2, 120, { align: "center", size: 13 }); return; }
        const last = v.at(-1).ts;
        const end = last - 1 + clamp((now - live.rx.vitals) / 1000, 0, 1);
        const x0 = end - window;
        const L = 46, w = W - L - 14;
        const vt = col(v, "ts"), rt = col(r, "ts");
        const xt = ticks(x0, end, Math.max(3, Math.floor(w / 120)));
        const a = live.config?.alerts || { hr_low_bpm: 50, hr_high_bpm: 120 };

        // shaded periods where the gateway reported something other than OK
        const spans = [];
        for (const row of v) {
          if (!BAD.includes(row.status)) continue;
          const q = spans.at(-1);
          if (q && q.s === row.status && row.ts - 0.5 - q.b < 0.6) q.b = row.ts + 0.5;
          else spans.push({ s: row.status, a: row.ts - 0.5, b: row.ts + 0.5 });
        }
        const bounds = (pairs, extra) => {
          let lo = Math.min(...extra), hi = Math.max(...extra);
          for (const [t, y] of pairs) for (let i = 0; i < y.length; i++) if (ok(y[i]) && t[i] >= x0) { lo = Math.min(lo, y[i]); hi = Math.max(hi, y[i]); }
          return [lo, hi];
        };
        const rows = [
          { name: "Heart rate", unit: "BPM", key: "hr", y: 22, h: 190, color: C.hr, yr: range(toward, "hr", ...bounds([[vt, col(v, "hr")], [rt, col(r, "hr")]], [a.hr_low_bpm, a.hr_high_bpm]), 0.08) },
          { name: "Breathing rate", unit: "/min", key: "br", y: 248, h: 120, color: C.br, yr: range(toward, "br", ...bounds([[vt, col(v, "br")], [rt, col(r, "br")]], [10, 20]), 0.08) },
          { name: "Confidence", unit: "", key: "confidence", y: 400, h: 46, color: C.conf, yr: [0, 1.05] },
        ];
        for (const row of rows) {
          const p = plot(L, row.y, w, row.h, x0, end, ...row.yr);
          text(g, row.name.toUpperCase(), L, row.y - 8, { size: 10, weight: 700, color: C.muted });
          axes(g, p, xt, row.key === "confidence" ? [0, 0.5, 1] : ticks(...row.yr, row.key === "hr" ? 5 : 3), {
            showX: row.key === "confidence", fx: (s) => `${Math.round(s)}s`,
          });
          clip(g, p, () => {
            for (const s of spans) {
              const sa = Math.max(s.a, x0), sb = Math.min(s.b, end);
              if (sb > sa) { g.fillStyle = STATUS[s.s].color; g.globalAlpha = 0.1; g.fillRect(p.X(sa), p.y, p.X(sb) - p.X(sa), p.h); g.globalAlpha = 1; }
            }
            if (row.key === "confidence") {
              const grad = g.createLinearGradient(0, p.y, 0, p.y + p.h);
              grad.addColorStop(0, "rgba(52,211,153,.35)"); grad.addColorStop(1, "rgba(52,211,153,0)");
              areaUnder(g, p, vt, col(v, "confidence"), end, grad);
              series(g, p, vt, col(v, "confidence"), end); stroke(g, C.conf, 1.6);
              return;
            }
            if (row.key === "hr") for (const q of [a.hr_low_bpm, a.hr_high_bpm]) {
              g.beginPath(); g.moveTo(p.x, p.Y(q)); g.lineTo(p.x + p.w, p.Y(q)); stroke(g, "rgba(244,63,94,.55)", 1, [6, 5]);
              text(g, String(q), p.x + p.w - 2, p.Y(q) - 4, { align: "right", size: 10, color: "rgba(244,63,94,.8)" });
            }
            series(g, p, rt, col(r, row.key), end); stroke(g, C.ref, 1.5, [2, 4]);
            const vals = col(v, row.key);
            // soft area under the WiFi estimate
            const grad = g.createLinearGradient(0, p.y, 0, p.y + p.h);
            grad.addColorStop(0, row.color + "33"); grad.addColorStop(1, row.color + "00");
            areaUnder(g, p, vt, vals, end, grad);
            const tip = series(g, p, vt, vals, end); stroke(g, row.color, 2.2);
            if (ok(tip) && ok(v.at(-1)[row.key])) dot(g, p.X(end), p.Y(tip), row.color);
          });
        }
        // hover
        if (mouse && mouse[0] >= L && mouse[0] <= L + w) {
          const t = x0 + ((mouse[0] - L) / w) * (end - x0);
          let i = 0;
          for (let j = 0; j < v.length; j++) if (Math.abs(v[j].ts - t) < Math.abs(v[i].ts - t)) i = j;
          const ri = r.findIndex((x) => Math.abs(x.ts - v[i].ts) < 0.6);
          const f = (x, d, u) => (ok(x) ? x.toFixed(d) + u : "—");
          g.beginPath(); g.moveTo(mouse[0], 20); g.lineTo(mouse[0], 446); stroke(g, "rgba(148,163,184,.35)", 1);
          tooltip(g, W, mouse[0], mouse[1], [
            `t = ${v[i].ts.toFixed(0)} s · ${v[i].status}`,
            [`WiFi HR ${f(v[i].hr, 1, " BPM")}`, C.hr],
            [`Reference HR ${f(r[ri]?.hr, 0, " BPM")}`, C.ref],
            [`WiFi BR ${f(v[i].br, 1, " /min")}`, C.br],
            [`Confidence ${f(v[i].confidence, 2, "")}`, C.conf],
          ]);
        }
      }}
    />
  );
}

/* ---------------- filtered waveforms of the current window ---------------- */
export function Waveforms({ live, height = 330 }) {
  return (
    <Canvas
      height={height}
      draw={({ g, W, H, toward }) => {
        const q = live.preview;
        if (!q) { text(g, "Waiting for the first 20 s window…", W / 2, H / 2, { align: "center", size: 13 }); return; }
        const L = 46, w = W - L - 12, rowH = (H - 40) / 3;
        const rows = [
          ["Raw CSI amplitude · best subcarrier", q.raw, 5, C.ref],
          ["Breathing waveform · PCA", q.breath, q.fs, C.br],
          ["Heartbeat waveform · band-pass + harmonic cancel", q.heart, q.fs, C.hr],
        ];
        rows.forEach(([title, arr, fs, color], n) => {
          if (!arr?.length) return;
          const y = 18 + n * rowH, h = rowH - 34, len = (arr.length - 1) / fs;
          const lo = Math.min(...arr), hi = Math.max(...arr);
          const p = plot(L, y, w, h, 0, len, ...range(toward, "w" + n, lo, hi, 0.12));
          text(g, title.toUpperCase(), L, y - 6, { size: 10, weight: 700, color: C.muted });
          axes(g, p, ticks(0, len, 4), ticks(lo, hi, 2), { showX: n === 2, fx: (s) => `${s}s`, fy: (s) => (Math.abs(s) >= 10 ? Math.round(s) : s) });
          const sm = arr.map((v, i) => toward(`w${n}_${i}`, v));
          clip(g, p, () => {
            g.beginPath();
            sm.forEach((v, i) => (i ? g.lineTo(p.X(i / fs), p.Y(v)) : g.moveTo(p.X(0), p.Y(v))));
            g.shadowColor = color; g.shadowBlur = 8; stroke(g, color, 1.8); g.shadowBlur = 0;
          });
        });
      }}
    />
  );
}

/* ---------------- FFT spectrum ---------------- */
export function Spectrum({ live, height = 300 }) {
  return (
    <Canvas
      height={height}
      draw={({ g, W, H, mouse, toward }) => {
        const q = live.preview, last = live.last.vitals;
        if (!q) return;
        const x = q.freqs.map((f) => f * 60), L = 40, w = W - L - 12;
        const p = plot(L, 12, w, H - 46, x[0], x.at(-1), 0, 1.08);
        axes(g, p, ticks(x[0], x.at(-1), 5), [0, 0.25, 0.5, 0.75, 1]);
        text(g, "cycles per minute", L + w / 2, H - 4, { align: "center" });
        const sb = q.spec_br.map((v, i) => toward("sb" + i, v)), sh = q.spec_hr.map((v, i) => toward("sh" + i, v));
        clip(g, p, () => {
          for (const [a, c] of [[sb, C.br], [sh, C.hr]]) {
            g.beginPath(); g.moveTo(p.X(x[0]), p.Y(0));
            a.forEach((v, i) => g.lineTo(p.X(x[i]), p.Y(v)));
            g.lineTo(p.X(x.at(-1)), p.Y(0));
            g.fillStyle = c + "22"; g.fill();
            g.beginPath(); a.forEach((v, i) => (i ? g.lineTo(p.X(x[i]), p.Y(v)) : g.moveTo(p.X(x[i]), p.Y(v))));
            stroke(g, c, 1.8);
          }
          for (const [key, val, c, name] of [["mh", last?.hr, C.hr, "HR"], ["mb", last?.br || null, C.br, "BR"]]) {
            const m = toward(key, val);
            if (!ok(m)) continue;
            g.beginPath(); g.moveTo(p.X(m), p.y); g.lineTo(p.X(m), p.y + p.h); stroke(g, c, 1.2, [3, 4]);
            text(g, `${name} ${m.toFixed(0)}`, p.X(m) + 5, p.y + 12, { color: c, weight: 700 });
          }
        });
        if (mouse && mouse[0] >= L && mouse[0] <= L + w) {
          const i = Math.round(((mouse[0] - L) / w) * (x.length - 1));
          tooltip(g, W, mouse[0], mouse[1], [`${x[i].toFixed(0)} / min`, [`breathing ${sb[i].toFixed(2)}`, C.br], [`heartbeat ${sh[i].toFixed(2)}`, C.hr]]);
        }
      }}
    />
  );
}

/* ---------------- CSI amplitude per subcarrier ---------------- */
export function Subcarriers({ live, height = 300 }) {
  return (
    <Canvas
      height={height}
      draw={({ g, W, H, mouse, toward }) => {
        const q = live.preview;
        const amps = q?.amp_mean || live.last.csi?.amp;
        if (!amps) return;
        const n = amps.length, half = n / 2, L = 40, w = W - L - 12;
        const idx = (i) => (i < half ? i - half : i - half + 1);
        const sel = new Set(q?.selected || []);
        const top = toward("top", Math.max(...amps) * 1.1);
        const p = plot(L, 12, w, H - 46, -half - 0.8, half + 0.8, 0, top);
        axes(g, p, [-26, -13, 0, 13, 26], ticks(0, top, 4));
        text(g, "subcarrier index", L + w / 2, H - 4, { align: "center" });
        const bw = (w / (n + 2)) * 0.72;
        amps.forEach((raw, i) => {
          const v = toward("a" + i, raw), on = toward("s" + i, sel.has(`A${idx(i) > 0 ? "+" : ""}${idx(i)}`) ? 1 : 0);
          const X = p.X(idx(i)) - bw / 2, Y = p.Y(v);
          g.fillStyle = "rgba(148,163,184,.35)"; g.beginPath(); g.roundRect(X, Y, bw, p.y + p.h - Y, [3, 3, 0, 0]); g.fill();
          g.globalAlpha = on; g.fillStyle = C.conf; g.beginPath(); g.roundRect(X, Y, bw, p.y + p.h - Y, [3, 3, 0, 0]); g.fill(); g.globalAlpha = 1;
        });
        if (mouse && mouse[0] >= L && mouse[0] <= L + w) {
          let best = 0;
          amps.forEach((_, j) => { if (Math.abs(p.X(idx(j)) - mouse[0]) < Math.abs(p.X(idx(best)) - mouse[0])) best = j; });
          tooltip(g, W, mouse[0], mouse[1], [`Subcarrier ${idx(best)}`, `|H| = ${amps[best].toFixed(3)}`]);
        }
      }}
    />
  );
}

/* ---------------- CSI waterfall: |H| per subcarrier over the last batches ---------------- */
const viridis = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
function cmap(x) {
  x = clamp(x, 0, 1) * 4;
  const i = Math.min(3, Math.floor(x)), f = x - i;
  return `rgb(${viridis[i].map((v, j) => Math.round(lerp(v, viridis[i + 1][j], f)))})`;
}

export function Waterfall({ live, height = 230, rows = 40 }) {
  return (
    <Canvas
      height={height}
      draw={({ g, W, H, now, mouse }) => {
        const hist = live.csi.slice(-rows);
        if (!hist.length) return;
        const k = hist[0].amp.length, L = 40, top = 6, w = W - L - 12, h = H - 34;
        let lo = Infinity, hi = -Infinity;
        for (const b of hist) for (const v of b.amp) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
        const cw = w / k, rh = h / rows;
        // newest batch slides in from the top
        const slide = clamp((now - live.rx.csi) / 400, 0, 1);
        g.save(); g.beginPath(); g.rect(L, top, w, h); g.clip();
        hist.forEach((b, r) => {
          const age = hist.length - 1 - r;
          const y = top + (age - 1 + slide) * rh;
          b.amp.forEach((v, j) => { g.fillStyle = cmap((v - lo) / (hi - lo || 1)); g.fillRect(L + j * cw, y, cw + 0.6, rh + 0.6); });
        });
        g.restore();
        text(g, "now", L - 6, top + 10, { align: "right" });
        text(g, `−${rows}s`, L - 6, top + h, { align: "right" });
        for (const s of [-26, -13, 0, 13, 26]) {
          const j = s < 0 ? s + k / 2 : s === 0 ? k / 2 : s + k / 2 - 1;
          text(g, String(s), L + (j + 0.5) * cw, H - 12, { align: "center" });
        }
        text(g, "subcarrier", L + w, H, { align: "right", size: 10 });
        if (mouse && mouse[0] >= L && mouse[0] <= L + w && mouse[1] >= top && mouse[1] <= top + h) {
          const j = Math.floor((mouse[0] - L) / cw), age = Math.floor((mouse[1] - top) / rh);
          const b = hist[hist.length - 1 - age];
          if (b) tooltip(g, W, mouse[0], mouse[1], [`batch #${b.seq}`, `subcarrier ${j < k / 2 ? j - k / 2 : j - k / 2 + 1}`, `|H| = ${b.amp[j]?.toFixed(3)}`]);
        }
      }}
    />
  );
}
