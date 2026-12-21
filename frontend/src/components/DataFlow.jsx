// Hardware data flow: ESP32 Tx ~WiFi~> ESP32 Rx --MQTT--> Raspberry Pi (broker +
// edge gateway) --> dashboard / cloud / alerts.  Every real MQTT message that
// reaches the browser launches a packet along the matching link, so what you see
// is the actual traffic of the running system.
import { useCallback, useEffect, useRef } from "react";
import { useLiveEvents } from "../lib/store";
import { C } from "../lib/theme";

const SVGNS = "http://www.w3.org/2000/svg";
const LINKS = {
  air: "M150 130 C 190 100, 230 100, 262 130",
  rx2broker: "M352 130 L 452 130",
  broker2gw: "M548 130 L 600 130",
  gw2dash: "M760 120 C 800 120, 800 62, 842 62",
  gw2cloud: "M760 130 L 842 130",
  gw2alert: "M760 140 C 800 140, 800 198, 842 198",
  ctrl: "M842 70 C 700 20, 420 20, 300 104",
};
const STEPS = ["Hampel", "Savitzky–Golay", "Motion gate", "Subcarrier PCA", "Band-pass", "FFT peak", "Confidence"];

export function DataFlow({ live, compact = false }) {
  const layer = useRef(null);
  const paths = useRef({});
  const steps = useRef([]);
  const packets = useRef([]);

  const launch = useCallback((link, label, color, delay = 0, dur = 900) => {
    packets.current.push({ link, label, color, t0: performance.now() + delay, dur, el: null });
  }, []);

  const onEvent = useCallback((kind, msg) => {
    if (kind === "csi") {
      const kb = (msg.bytes / 1024).toFixed(1);
      launch("rx2broker", `#${msg.seq} · ${kb} kB`, C.esp, 0, 700);
      launch("broker2gw", "", C.esp, 700, 450);
    } else if (kind === "vitals") {
      const lbl = msg.hr != null ? `HR ${msg.hr.toFixed(0)} · BR ${msg.br?.toFixed(0) ?? "—"}` : msg.status;
      launch("gw2dash", lbl, C.conf, 0, 800);
      launch("gw2cloud", "", C.violet, 100, 700);
      steps.current.forEach((el, i) => {
        if (!el) return;
        el.animate([{ fill: "rgba(244,114,182,.55)" }, { fill: "rgba(244,114,182,.08)" }], { duration: 500, delay: i * 70, easing: "ease-out" });
      });
    } else if (kind === "alert") {
      launch("gw2alert", `${msg.type} ${msg.state.toLowerCase()}`, msg.severity === "ok" ? C.conf : C.hr, 0, 1100);
    }
  }, [launch]);
  useLiveEvents(onEvent);

  useEffect(() => {
    let id;
    const loop = (now) => {
      id = requestAnimationFrame(loop);
      const g = layer.current;
      if (!g) return;
      packets.current = packets.current.filter((p) => {
        const path = paths.current[p.link];
        const t = (now - p.t0) / p.dur;
        if (t < 0) return true;
        if (!p.el) {
          p.el = document.createElementNS(SVGNS, "g");
          const c = document.createElementNS(SVGNS, "circle");
          c.setAttribute("r", "5"); c.setAttribute("fill", p.color);
          c.setAttribute("style", `filter: drop-shadow(0 0 6px ${p.color})`);
          p.el.appendChild(c);
          if (!compact && p.label) {
            const tx = document.createElementNS(SVGNS, "text");
            tx.textContent = p.label; tx.setAttribute("y", "-11"); tx.setAttribute("text-anchor", "middle");
            tx.setAttribute("font-size", "10.5"); tx.setAttribute("font-weight", "600"); tx.setAttribute("fill", p.color);
            p.el.appendChild(tx);
          }
          g.appendChild(p.el);
        }
        if (t >= 1 || !path) { p.el.remove(); return false; }
        const e = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
        const pt = path.getPointAtLength(e * path.getTotalLength());
        p.el.setAttribute("transform", `translate(${pt.x} ${pt.y})`);
        p.el.setAttribute("opacity", String(Math.min(1, (1 - t) * 4)));
        const label = p.el.childNodes[1];
        if (label) label.setAttribute("opacity", String(Math.max(0, Math.min(1, (t - 0.12) * 6, (0.72 - t) * 6))));
        return true;
      });
    };
    id = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(id); packets.current.forEach((p) => p.el?.remove()); packets.current = []; };
  }, [compact]);

  const csi = live.csi, last = csi.at(-1);
  const rate = csi.length > 2 ? ((csi.at(-1).bytes / 1024) * (csi.length - 1)) / Math.max(1, csi.at(-1)._rx - csi[0]._rx) : 0;
  const latency = live.last.vitals?.latency_ms;
  const box = (x, y, w, h, color) => ({ x, y, width: w, height: h, rx: 12, fill: color + "14", stroke: color, strokeOpacity: 0.55 });

  return (
    <svg className="diagram" viewBox="0 0 1000 250" role="img" aria-label="Data flow from the ESP32 boards to the Raspberry Pi and the dashboard">
      {/* links */}
      {Object.entries(LINKS).map(([k, d]) => (
        <path key={k} ref={(el) => (paths.current[k] = el)} d={d} fill="none"
          stroke={k === "air" ? C.esp : k === "ctrl" ? "#475569" : "#334155"} strokeWidth={k === "air" ? 1.5 : 2}
          strokeDasharray={k === "air" || k === "ctrl" ? "4 5" : "none"} markerEnd={k === "air" ? "" : "url(#arrow)"} />
      ))}
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="#475569" />
        </marker>
      </defs>
      {[0, 0.33, 0.66].map((b) => (
        <circle key={b} r="3" fill="#a5f3fc">
          <animateMotion dur="1s" begin={`${b}s`} repeatCount="indefinite" path={LINKS.air} />
        </circle>
      ))}
      {!compact && <text x="206" y="94" textAnchor="middle" fontSize="10.5" fill={C.esp}>802.11n frames · 100/s</text>}
      {!compact && <text x="392" y="152" textAnchor="middle" fontSize="10.5" fill="#94a3b8">MQTT …/csi</text>}
      {!compact && <text x="570" y="26" textAnchor="middle" fontSize="10.5" fill="#64748b">control: scenario / SNR  (…/control)</text>}

      {/* ESP32 Tx / Rx */}
      <g>
        <rect {...box(40, 96, 110, 68, C.esp)} />
        <text x="95" y="124" textAnchor="middle" className="flow-node-label">ESP32 · Tx</text>
        <text x="95" y="142" textAnchor="middle" className="flow-node-sub">transmitter</text>
      </g>
      <g>
        <rect {...box(262, 96, 90, 68, C.esp)} />
        <text x="307" y="124" textAnchor="middle" className="flow-node-label">ESP32 · Rx</text>
        <text x="307" y="142" textAnchor="middle" className="flow-node-sub">CSI capture</text>
      </g>

      {/* Raspberry Pi */}
      <rect {...box(432, 48, 340, 168, C.pi)} fill="rgba(244,114,182,.04)" strokeDasharray="6 5" />
      <text x="602" y="68" textAnchor="middle" fontSize="12" fontWeight="700" fill={C.pi}>Raspberry Pi · edge gateway</text>
      <g>
        <rect {...box(452, 96, 96, 68, C.mqtt)} />
        <text x="500" y="124" textAnchor="middle" className="flow-node-label">MQTT</text>
        <text x="500" y="142" textAnchor="middle" className="flow-node-sub">broker</text>
      </g>
      <g>
        <rect {...box(600, 80, 160, 112, C.pi)} />
        <text x="680" y="98" textAnchor="middle" className="flow-node-label">Signal processing</text>
        {STEPS.map((s, i) => (
          <g key={s} transform={`translate(${612 + (i % 2) * 74} ${106 + Math.floor(i / 2) * 20})`}>
            <rect ref={(el) => (steps.current[i] = el)} width="68" height="16" rx="4" fill="rgba(244,114,182,.08)" />
            <text x="34" y="11.5" textAnchor="middle" fontSize="9" fill="#e2e8f0">{s}</text>
          </g>
        ))}
      </g>

      {/* outputs */}
      {[["Dashboard", "this page", 62, C.conf], ["Cloud", "ThingSpeak (optional)", 130, C.violet], ["Alerts", "log · e-mail", 198, C.hr]].map(([t, s, y, c]) => (
        <g key={t}>
          <rect {...box(842, y - 26, 130, 50, c)} />
          <text x="907" y={y - 4} textAnchor="middle" className="flow-node-label">{t}</text>
          <text x="907" y={y + 13} textAnchor="middle" className="flow-node-sub">{s}</text>
        </g>
      ))}

      <g ref={layer} />

      {!compact && (
        <g fontSize="11" fill="#94a3b8">
          <text x="40" y="240">last batch #{last?.seq ?? "—"} · {last ? `${last.n} packets × ${last.k} subcarriers` : ""}</text>
          <text x="432" y="240">{rate ? `${rate.toFixed(1)} kB/s over MQTT` : ""}</text>
          <text x="842" y="240">{latency != null ? `CSI → result ${latency.toFixed(0)} ms` : ""}</text>
        </g>
      )}
    </svg>
  );
}
