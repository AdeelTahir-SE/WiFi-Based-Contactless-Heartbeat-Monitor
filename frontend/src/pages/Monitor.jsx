import { TrendChart } from "../components/Charts";
import { DataFlow } from "../components/DataFlow";
import { RoomScene } from "../components/RoomScene";
import { Alerts, Diagnostics, Metrics, StatusLine } from "../components/Widgets";
import { C, fmt } from "../lib/theme";

export default function Monitor({ live }) {
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Vital signs, live.</h2>
          <StatusLine live={live} />
        </div>
        <div className="chips">
          <span className="chip">Scenario <b>{(live.sensing.scenario || "—").replace("_", " ")}</b></span>
          <span className="chip">t <b>{fmt(live.last.vitals?.ts, 0, " s")}</b></span>
          <span className="chip">SNR <b>{fmt(live.sensing.snr_db, 0, " dB")}</b></span>
        </div>
      </div>
      <Metrics live={live} />
      <div className="grid g-main" style={{ marginTop: 20 }}>
        <div className="card">
          <div className="card-h">
            <h3>Vital-sign trends</h3>
            <div className="legend">
              <span style={{ "--c": C.hr }}>WiFi heart rate</span>
              <span style={{ "--c": C.br }}>WiFi breathing</span>
              <span style={{ "--c": C.ref, "--s": "dotted" }}>Reference device</span>
              <span style={{ "--c": C.conf }}>Confidence</span>
              <span className="box" style={{ "--c": C.warn + "66" }}>Paused</span>
            </div>
          </div>
          <TrendChart live={live} />
        </div>
        <div className="stack">
          <div className="card" style={{ padding: 14 }}>
            <div className="card-h" style={{ margin: "6px 10px 12px" }}><h3>Room</h3><a href="#simulation" style={{ fontSize: 13 }}>Open simulation ›</a></div>
            <RoomScene live={live} compact />
          </div>
          <Alerts live={live} max={4} />
        </div>
      </div>
      <div className="grid g-flow" style={{ marginTop: 20 }}>
        <Diagnostics live={live} />
        <div className="card">
          <div className="card-h"><h3>Live data path</h3><span className="sub">Each dot is a real MQTT message.</span></div>
          <DataFlow live={live} />
        </div>
      </div>
    </>
  );
}
