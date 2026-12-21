import { useCallback, useRef } from "react";
import { Canvas, axes, clip, plot, stroke, text, ticks } from "../components/Canvas";
import { Waterfall } from "../components/Charts";
import { DataFlow } from "../components/DataFlow";
import { RoomScene, truthRows } from "../components/RoomScene";
import { sendControl, useLiveEvents } from "../lib/store";
import { C, STATUS, clamp, fmt, ok } from "../lib/theme";


export default function Simulation({ live }) {
  const r = live.last.reference || {}, v = live.last.vitals || {};
  const s = STATUS[v.status] || STATUS.WARMUP;
  const detected = [
    ["Status", <span className="tag" style={{ "--c": s.color }}>{v.status || "—"}</span>],
    ["WiFi heart rate", fmt(v.hr, 1, " BPM")],
    ["WiFi breathing", v.status === "APNEA" ? "no breathing" : fmt(v.br, 1, " /min")],
    ["Motion index", fmt(v.motion_index, 2)],
    ["Confidence", fmt(v.confidence, 2)],
  ];
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Room simulation.</h2>
          <p>
            A virtual ESP32 transmitter and receiver sit on opposite walls. The WiFi signal bounces off the sleeper's chest, so every
            breath and heartbeat changes the channel (CSI) a little. The body below moves with the simulator's real chest displacement.
          </p>
        </div>
      </div>

      <div className="grid g-main">
        <div className="card" style={{ padding: 14 }}>
          <RoomScene live={live} />
          <ScenarioBar live={live} />
        </div>
        <div className="stack">
          <div className="card">
            <div className="card-h"><h3>Truth vs. detection</h3><span className="sub">simulator · WiFi CSI</span></div>
            <div className="truth">
              <div>
                <h4>Ground truth</h4>
                {truthRows(r).map(([k, val]) => <div className="row" key={k}><span>{k}</span><span>{val}</span></div>)}
              </div>
              <div>
                <h4>Detected from CSI</h4>
                {detected.map(([k, val]) => <div className="row" key={k}><span>{k}</span><span>{val}</span></div>)}
              </div>
            </div>
          </div>
          <div className="card">
            <div className="card-h"><h3>Chest displacement d(t)</h3><span className="sub">simulator truth · mm</span></div>
            <ChestTrace live={live} />
          </div>
        </div>
      </div>

      <div className="section-title">Live data path</div>
      <div className="card"><DataFlow live={live} /></div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card">
          <div className="card-h"><h3>CSI waterfall</h3><span className="sub">|H| of every subcarrier, one row per batch</span></div>
          <Waterfall live={live} />
        </div>
        <div className="card">
          <div className="card-h"><h3>Latest CSI batch</h3><span className="sub">MQTT payload, ESP32 format</span></div>
          <Inspector live={live} />
        </div>
      </div>
    </>
  );
}

function ScenarioBar({ live }) {
  const cur = live.sensing.scenario;
  return (
    <div style={{ padding: "14px 6px 4px" }}>
      <div className="seg">
        {Object.keys(live.scenarios).map((name) => (
          <button key={name} className={cur === name ? "on" : ""} onClick={() => sendControl({ scenario: name })}>
            {name.replace("_", " ")}
          </button>
        ))}
      </div>
      <p className="seg-desc">{live.scenarios[cur] || "Choose a scenario to send to the sensing node."}</p>
    </div>
  );
}

function ChestTrace({ live, seconds = 12 }) {
  const buf = useRef([]); // [t, d]
  const onEvent = useCallback((kind, m) => {
    if (kind !== "reference" || !m.chest_mm) return;
    const n = m.chest_mm.length, fs = m.chest_fs || 20;
    if (buf.current.length && m.ts < buf.current.at(-1)[0] - 2) buf.current = [];
    m.chest_mm.forEach((d, i) => buf.current.push([m.ts - (n - 1 - i) / fs, d]));
    if (buf.current.length > fs * 60) buf.current.splice(0, buf.current.length - fs * 60);
  }, []);
  useLiveEvents(onEvent);
  return (
    <Canvas height={230} draw={({ g, W, H, now, toward }) => {
      const b = buf.current;
      if (b.length < 2) { text(g, "Waiting for the sensing node…", W / 2, H / 2, { align: "center", size: 13 }); return; }
      const end = b.at(-1)[0] - 1 + clamp((now - live.rx.reference) / 1000, 0, 1), x0 = end - seconds;
      let lo = Infinity, hi = -Infinity;
      for (const [t, d] of b) if (t >= x0) { lo = Math.min(lo, d); hi = Math.max(hi, d); }
      const pad = Math.max(1, (hi - lo) * 0.15);
      const y0 = toward("lo", lo - pad), y1 = toward("hi", hi + pad);
      const p = plot(40, 10, W - 52, H - 36, x0, end, y0, y1);
      axes(g, p, ticks(x0, end, 4), ticks(y0, y1, 4), { fx: (s) => `${Math.round(s)}s`, fy: (s) => (Math.abs(s) >= 10 ? Math.round(s) : s) });
      clip(g, p, () => {
        g.beginPath();
        let pen = false;
        for (const [t, d] of b) { if (t < x0 - 1 || t > end) continue; pen ? g.lineTo(p.X(t), p.Y(d)) : g.moveTo(p.X(t), p.Y(d)); pen = true; }
        stroke(g, C.esp, 2);
      });
    }} />
  );
}

function Inspector({ live }) {
  const b = live.last.csi;
  if (!b) return <div className="inspector">waiting for CSI…</div>;
  const pairs = [];
  for (let i = 0; i < Math.min(8, b.sample.length / 2); i++) pairs.push(`${b.sample[2 * i]},${b.sample[2 * i + 1]}`);
  const age = ok(b.wall) ? (b._rx - b.wall) * 1000 : null;
  return (
    <div className="inspector">
      <span className="c">// topic {live.config?.topic}/csi</span>{"\n"}
      {"{"}{"\n"}
      {"  "}<span className="k">"seq"</span>: <span className="n">{b.seq}</span>,{"\n"}
      {"  "}<span className="k">"t0"</span>: <span className="n">{b.t0.toFixed(2)}</span>,{"  "}<span className="c">// seconds</span>{"\n"}
      {"  "}<span className="k">"fs"</span>: <span className="n">{b.fs}</span>,{"  "}<span className="c">// packets per second</span>{"\n"}
      {"  "}<span className="k">"n"</span>: <span className="n">{b.n}</span>, <span className="k">"k"</span>: <span className="n">{b.k}</span>,{"  "}<span className="c">// packets × subcarriers</span>{"\n"}
      {"  "}<span className="k">"dtype"</span>: <span className="s">"{b.dtype}"</span>,{"  "}<span className="c">// [imag, real] pairs</span>{"\n"}
      {"  "}<span className="k">"data"</span>: <span className="s">"{btoaPreview(b.sample)}…"</span>{"\n"}
      {"}"}{"\n"}
      <span className="c">// first packet, subcarriers {b.subcarriers?.[0]}…:</span>{"\n"}
      <span className="n">{pairs.join("  ")}</span>{"\n"}
      <span className="c">// payload {(b.bytes / 1024).toFixed(1)} kB (raw {(b.raw_bytes / 1024).toFixed(1)} kB){age !== null ? ` · broker hop ${age.toFixed(1)} ms` : ""}</span>
    </div>
  );
}

function btoaPreview(sample) {
  const bytes = sample.slice(0, 18).map((v) => (v + 256) % 256);
  return btoa(String.fromCharCode(...bytes));
}
