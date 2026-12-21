import { useEffect, useRef } from "react";
import { Icon } from "./Icons";
import { C, SEVERITY, STATUS, clamp, fmt, ok, qualityColor } from "../lib/theme";

/** A number that glides to its new value instead of jumping. */
export function Num({ value, d = 0 }) {
  const ref = useRef(null);
  const cur = useRef(value);
  useEffect(() => {
    let id;
    const el = ref.current;
    if (!ok(value)) { cur.current = null; el.textContent = "—"; return; }
    if (!ok(cur.current)) cur.current = value;
    const tick = () => {
      cur.current += (value - cur.current) * 0.12;
      if (Math.abs(value - cur.current) < 10 ** -(d + 1)) cur.current = value;
      el.textContent = cur.current.toFixed(d);
      if (cur.current !== value) id = requestAnimationFrame(tick);
    };
    tick();
    return () => cancelAnimationFrame(id);
  }, [value, d]);
  return <b ref={ref}>{ok(value) ? Number(value).toFixed(d) : "—"}</b>;
}

export function StatusBanner({ live }) {
  const v = live.last.vitals;
  const s = STATUS[v?.status] || STATUS.WARMUP;
  const extra = v?.status === "WARMUP" && ok(v.warmup_pct) ? ` · ${v.warmup_pct}%` : v?.status === "APNEA" ? ` · ${fmt(v.apnea_s, 0)} s without breathing` : "";
  return (
    <div className="banner" style={{ "--st": s.color }}>
      <span className="dot" />
      <b>{v ? s.label : "Waiting for data"}</b>
      <span className="desc">{v ? s.desc + extra : "Start everything with  python main.py"}</span>
      <span className="chip">scenario · {live.sensing.scenario || "?"}</span>
      <span className="chip">t = {fmt(v?.ts, 0)} s</span>
      <span className="chip">SNR {fmt(live.sensing.snr_db, 0)} dB</span>
    </div>
  );
}

function Delta({ a, b, good, warn }) {
  if (!ok(a) || !ok(b)) return null;
  const d = a - b, cls = Math.abs(d) <= good ? "good" : Math.abs(d) <= warn ? "warn" : "bad";
  return <span className={"delta " + cls}>{d < 0 ? "−" : "+"}{Math.abs(d).toFixed(1)}</span>;
}

export function Metrics({ live }) {
  const v = live.last.vitals || {}, r = live.last.reference || {};
  const conf = clamp(v.confidence || 0, 0, 1), qc = qualityColor(conf);
  const beating = ok(v.hr) && v.hr > 20;
  return (
    <div className="grid g4">
      <div className="card metric" style={{ "--c": C.hr }}>
        <div className="lbl"><Icon name="heart" size={15} color={C.hr} className={beating ? "beat" : ""} style={{ "--dur": beating ? `${60 / v.hr}s` : "1s" }} /> Heart rate</div>
        <div className="val"><Num value={v.hr} d={1} /><span>BPM</span></div>
        <div className="foot">Oximeter {fmt(r.hr, 0, " BPM")} <Delta a={v.hr} b={r.hr} good={3} warn={8} /></div>
      </div>
      <div className="card metric" style={{ "--c": C.br }}>
        <div className="lbl"><Icon name="lungs" size={15} color={C.br} /> Breathing rate</div>
        <div className="val"><Num value={v.br} d={1} /><span>breaths/min</span></div>
        <div className="foot">Belt {fmt(r.br, 1, " /min")} <Delta a={v.br} b={r.br} good={1.5} warn={3} /></div>
      </div>
      <div className="card metric" style={{ "--c": qc }}>
        <div className="lbl"><Icon name="gauge" size={15} color={qc} /> Signal confidence</div>
        <div className="val"><Num value={v.confidence ?? null} d={2} /><span>{!v.status ? "" : conf >= 0.8 ? "excellent" : conf >= 0.6 ? "good" : conf >= 0.4 ? "fair" : "poor"}</span></div>
        <div className="foot"><span className="bar"><i style={{ width: `${conf * 100}%`, background: qc }} /></span></div>
      </div>
      <div className="card metric" style={{ "--c": C.violet }}>
        <div className="lbl"><Icon name="clock" size={15} color={C.violet} /> End-to-end latency</div>
        <div className="val"><Num value={v.latency_ms} d={0} /><span>ms</span></div>
        <div className="foot">CSI → gateway → dashboard · processing {fmt(v.proc_ms, 0, " ms")}</div>
      </div>
    </div>
  );
}

export function Alerts({ live, max = 12 }) {
  const list = live.alerts.slice(0, max);
  return (
    <div className="card">
      <div className="card-h"><h3><Icon name="bell" size={14} style={{ verticalAlign: -2, marginRight: 6 }} />Alerts</h3><span className="sub">{list.length ? `${list.length} recent` : ""}</span></div>
      {list.length ? (
        <ul className="alerts">
          {list.map((a) => (
            <li key={`${a.ts}-${a.type}-${a.state}`} style={{ "--c": SEVERITY[a.severity] || C.muted }}>
              <span className="sev" />
              <div><span className="t">{a.type.replace("_", " ")}</span><span className="tag">{a.state.toLowerCase()}</span><div className="msg">{a.message}</div></div>
              <time>t = {a.ts.toFixed(0)} s</time>
            </li>
          ))}
        </ul>
      ) : <div className="empty">No alerts so far</div>}
    </div>
  );
}

export function Diagnostics({ live }) {
  const v = live.last.vitals || {}, gate = live.config?.processing?.motion_threshold ?? 3.5;
  const mf = ok(v.motion_index) ? clamp(v.motion_index / gate, 0, 1) : 0;
  const mcol = mf >= 1 ? C.hr : mf > 0.7 ? C.warn : C.conf;
  const chips = (a) => (a?.length ? a.map((x) => <span className="sc" key={x}>{x}</span>) : "—");
  return (
    <div className="card">
      <div className="card-h"><h3>Pipeline diagnostics</h3><span className="sub">edge gateway · last window</span></div>
      <dl className="kv">
        <dt>Motion index</dt>
        <dd><b>{fmt(v.motion_index, 2)}</b><small>gate {gate}</small><span className="bar" style={{ maxWidth: 110 }}><i style={{ width: `${mf * 100}%`, background: mcol }} /></span></dd>
        <dt>Breathing SNR</dt><dd><b>{fmt(v.breathing_snr, 0)}</b><small>last 10 s</small></dd>
        <dt>Subcarriers · BR</dt><dd>{chips(v.selected_br)}</dd>
        <dt>Subcarriers · HR</dt><dd>{chips(v.selected_hr)}</dd>
        <dt>PCA variance</dt><dd><b>{fmt(v.pca_var_br, 2)}</b><small>BR</small><b>{fmt(v.pca_var_hr, 2)}</b><small>HR</small></dd>
        <dt>Outliers removed</dt><dd><b>{ok(v.outlier_rate) ? (v.outlier_rate * 100).toFixed(2) + "%" : "—"}</b><small>Hampel filter</small></dd>
        <dt>Processing</dt><dd><b>{fmt(v.proc_ms, 0, " ms")}</b><small>per 20 s window</small></dd>
      </dl>
    </div>
  );
}
