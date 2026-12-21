import { Spectrum, Subcarriers, Waterfall, Waveforms } from "../components/Charts";
import { C, fmt } from "../lib/theme";

export default function Signals({ live }) {
  const v = live.last.vitals || {};
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Signal processing.</h2>
          <p>What the edge gateway does with the current 20-second window of CSI: clean it, pick the subcarriers that see the chest,
            split breathing from heartbeat, and find the dominant rhythm in the spectrum.</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <span className="chip">window 20 s · step 1 s</span>
          <span className="chip">100 Hz → 20 Hz</span>
          <span className="chip">processing {fmt(v.proc_ms, 0, " ms")}</span>
        </div>
      </div>
      <div className="card">
        <div className="card-h">
          <h3>Waveforms of the current window</h3>
          <div className="legend">
            <span style={{ "--c": C.ref }}>raw |H|</span><span style={{ "--c": C.br }}>breathing 0.1–0.5 Hz</span><span style={{ "--c": C.hr }}>heartbeat 0.7–2.5 Hz</span>
          </div>
        </div>
        <Waveforms live={live} height={360} />
      </div>
      <div className="grid g3" style={{ marginTop: 16 }}>
        <div className="card">
          <div className="card-h"><h3>FFT spectrum</h3><div className="legend"><span style={{ "--c": C.br }}>breathing</span><span style={{ "--c": C.hr }}>heartbeat</span></div></div>
          <Spectrum live={live} />
        </div>
        <div className="card">
          <div className="card-h"><h3>Subcarrier amplitude</h3><div className="legend"><span className="box" style={{ "--c": "rgba(148,163,184,.5)" }}>other</span><span className="box" style={{ "--c": C.conf }}>selected</span></div></div>
          <Subcarriers live={live} />
        </div>
        <div className="card">
          <div className="card-h"><h3>CSI waterfall</h3><span className="sub">last 40 batches</span></div>
          <Waterfall live={live} height={300} />
        </div>
      </div>
    </>
  );
}
