import { TrendChart } from "../components/Charts";
import { DataFlow } from "../components/DataFlow";
import { RoomScene } from "../components/RoomScene";
import { Alerts, Diagnostics, Metrics, StatusBanner } from "../components/Widgets";
import { C } from "../lib/theme";

export default function Monitor({ live }) {
  return (
    <>
      <StatusBanner live={live} />
      <Metrics live={live} />
      <div className="grid g-main" style={{ marginTop: 16 }}>
        <div className="card">
          <div className="card-h">
            <h3>Vital-sign trends</h3>
            <div className="legend">
              <span style={{ "--c": C.hr }}>WiFi heart rate</span>
              <span style={{ "--c": C.br }}>WiFi breathing</span>
              <span style={{ "--c": C.ref, "--s": "dotted" }}>Reference device</span>
              <span style={{ "--c": C.conf }}>Confidence</span>
              <span className="box" style={{ "--c": "rgba(251,191,36,.5)" }}>Paused</span>
            </div>
          </div>
          <TrendChart live={live} />
        </div>
        <div className="stack">
          <div className="card" style={{ padding: 12 }}>
            <div className="card-h" style={{ margin: "2px 6px 8px" }}><h3>Room · live view</h3><a className="sub" href="#simulation">open simulation →</a></div>
            <RoomScene live={live} compact />
          </div>
          <Alerts live={live} max={6} />
        </div>
      </div>
      <div className="grid g-flow" style={{ marginTop: 16 }}>
        <Diagnostics live={live} />
        <div className="card">
          <div className="card-h"><h3>Live data path</h3><span className="sub">each dot is a real MQTT message</span></div>
          <DataFlow live={live} />
        </div>
      </div>
    </>
  );
}
