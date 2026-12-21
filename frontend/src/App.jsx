import { useEffect, useState } from "react";
import { sendControl, useLive } from "./lib/store";
import { useTheme } from "./lib/theme";
import { Icon } from "./components/Icons";
import Monitor from "./pages/Monitor";
import Simulation from "./pages/Simulation";
import Signals from "./pages/Signals";
import Theory from "./pages/Theory";

const PAGES = [
  { id: "monitor", label: "Monitor", el: Monitor },
  { id: "simulation", label: "Simulation", el: Simulation },
  { id: "signals", label: "Signals", el: Signals },
  { id: "theory", label: "How it works", el: Theory },
];

const fromHash = () => (PAGES.find((p) => "#" + p.id === location.hash) ? location.hash.slice(1) : "monitor");

export default function App() {
  const live = useLive();
  const [theme, toggleTheme] = useTheme();
  const [page, setPage] = useState(fromHash);
  useEffect(() => {
    const on = () => { setPage(fromHash()); scrollTo({ top: 0 }); };
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const Page = PAGES.find((p) => p.id === page).el;

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <div className="logo"><Icon name="heart" size={22} /></div>
          <div>
            <h1>Heartbeat Monitor</h1>
            <p>WiFi CSI · {live.config ? `room ${live.config.room_id}` : "connecting…"}</p>
          </div>
        </div>
        <nav className="tabs">
          {PAGES.map((p) => (
            <button key={p.id} className={p.id === page ? "on" : ""} onClick={() => (location.hash = p.id)}>{p.label}</button>
          ))}
        </nav>
        <Controls live={live} theme={theme} toggleTheme={toggleTheme} />
      </header>
      <main data-theme-key={theme}>
        <Page live={live} />
      </main>
    </>
  );
}

function Controls({ live, theme, toggleTheme }) {
  const names = Object.keys(live.scenarios);
  const current = live.sensing.scenario;
  const [choice, setChoice] = useState(null);
  const [snr, setSnr] = useState(null);
  const [sent, setSent] = useState("");
  const sel = choice ?? current ?? "demo";
  const snrVal = snr ?? Math.round(live.sensing.snr_db ?? 25);
  const flash = (s) => { setSent(s); setTimeout(() => setSent(""), 2200); };
  const dark = theme === "dark";

  return (
    <div className="controls">
      <span className={"pill" + (live.connected ? "" : " off")} title={live.config ? `MQTT ${live.config.mqtt}` : ""}>
        <i />{sent || (live.connected ? "LIVE" : "OFFLINE")}
      </span>
      <select className="select" value={sel} onChange={(e) => setChoice(e.target.value)} title={live.scenarios[sel]} aria-label="Scenario">
        {names.map((n) => <option key={n} value={n}>{n.replace("_", " ")}</option>)}
      </select>
      <button className="btn primary" onClick={() => sendControl({ scenario: sel }).then(() => { setChoice(null); flash("Sent"); })}>
        Run
      </button>
      <label className="snr" title="Receiver SNR of the ESP32 CSI">
        SNR
        <input type="range" min="5" max="35" value={snrVal} onChange={(e) => setSnr(+e.target.value)}
          onPointerUp={() => sendControl({ snr_db: snrVal }).then(() => { setSnr(null); flash("Sent"); })}
          onKeyUp={() => sendControl({ snr_db: snrVal }).then(() => setSnr(null))} />
        <span className="mono">{snrVal} dB</span>
      </label>
      <button className="icon-btn" onClick={toggleTheme} title={dark ? "Switch to white theme" : "Switch to black theme"}
        aria-label={dark ? "Switch to white theme" : "Switch to black theme"}>
        <Icon name={dark ? "sun" : "moon"} size={16} />
      </button>
    </div>
  );
}
