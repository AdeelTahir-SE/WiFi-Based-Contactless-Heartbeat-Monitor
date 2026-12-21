import { useEffect, useState } from "react";
import { sendControl, useLive } from "./lib/store";
import { Icon } from "./components/Icons";
import Monitor from "./pages/Monitor";
import Simulation from "./pages/Simulation";
import Signals from "./pages/Signals";
import Theory from "./pages/Theory";

const PAGES = [
  { id: "monitor", label: "Live monitor", icon: "pulse", el: Monitor },
  { id: "simulation", label: "Room simulation", icon: "wifi", el: Simulation },
  { id: "signals", label: "Signal processing", icon: "wave", el: Signals },
  { id: "theory", label: "How it works", icon: "book", el: Theory },
];

const fromHash = () => (PAGES.find((p) => "#" + p.id === location.hash) ? location.hash.slice(1) : "monitor");

export default function App() {
  const live = useLive();
  const [page, setPage] = useState(fromHash);
  useEffect(() => {
    const on = () => setPage(fromHash());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const Page = PAGES.find((p) => p.id === page).el;

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <div className="logo"><Icon name="heart" size={20} color="#fb7185" /></div>
          <div>
            <h1>WiFi Contactless Heartbeat Monitor</h1>
            <p>ESP32 CSI sensing · edge processing · MQTT · {live.config ? `room ${live.config.room_id}` : "connecting…"}</p>
          </div>
        </div>
        <nav className="tabs">
          {PAGES.map((p) => (
            <button key={p.id} className={p.id === page ? "on" : ""} onClick={() => (location.hash = p.id)}>
              <Icon name={p.icon} size={15} /> {p.label}
            </button>
          ))}
        </nav>
        <Controls live={live} />
      </header>
      <main>
        <Page live={live} />
      </main>
    </>
  );
}

function Controls({ live }) {
  const names = Object.keys(live.scenarios);
  const current = live.sensing.scenario;
  const [choice, setChoice] = useState(null);
  const [snr, setSnr] = useState(null);
  const [sent, setSent] = useState("");
  const sel = choice ?? current ?? "demo";
  const snrVal = snr ?? Math.round(live.sensing.snr_db ?? 25);
  const flash = (s) => { setSent(s); setTimeout(() => setSent(""), 2200); };

  return (
    <div className="controls">
      <select className="select" value={sel} onChange={(e) => setChoice(e.target.value)} title={live.scenarios[sel]}>
        {names.map((n) => <option key={n} value={n}>{n.replace("_", " ")}</option>)}
      </select>
      <button className="btn primary" onClick={() => sendControl({ scenario: sel }).then(() => { setChoice(null); flash(`Scenario “${sel}” sent`); })}>
        Run scenario
      </button>
      <label className="snr" title="Receiver SNR of the ESP32 CSI">
        SNR
        <input type="range" min="5" max="35" value={snrVal} onChange={(e) => setSnr(+e.target.value)}
          onPointerUp={() => sendControl({ snr_db: snrVal }).then(() => { setSnr(null); flash(`SNR ${snrVal} dB sent`); })}
          onKeyUp={() => sendControl({ snr_db: snrVal }).then(() => setSnr(null))} />
        <span className="mono" style={{ width: 40 }}>{snrVal} dB</span>
      </label>
      <span className={"pill" + (live.connected ? "" : " off")} title={live.config ? `MQTT ${live.config.mqtt}` : ""}>
        <i />{sent || (live.connected ? "LIVE" : "OFFLINE")}
      </span>
    </div>
  );
}
