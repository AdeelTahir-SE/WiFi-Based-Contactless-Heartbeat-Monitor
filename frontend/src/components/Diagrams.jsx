// Static diagrams for the "How it works" page.
import katex from "katex";
import { C } from "../lib/theme";

export function Tex({ children, block = true }) {
  const html = katex.renderToString(children, { displayMode: block, throwOnError: false, strict: false });
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

/* ---------- layered system architecture ---------- */
const layers = () => [
  { name: "Sensing layer", color: C.esp, items: [["ESP32 · Tx", "WiFi transmitter, 100 packets/s, channel 6 (2.437 GHz)"], ["ESP32 · Rx", "esp-csi: 52 subcarriers, int8 I/Q per packet"], ["Reference device", "pulse oximeter + respiration belt (ground truth)"]] },
  { name: "Communication layer", color: C.mqtt, items: [["WiFi / LAN", "1 s CSI batches, JSON + base64"], ["MQTT broker", "wifi_hb/<room>/{csi, vitals, alerts, …}"], ["HTTP", "ThingSpeak upload, SSE to the browser"]] },
  { name: "Processing layer", color: C.pi, items: [["Raspberry Pi", "edge gateway, 20 s sliding window"], ["DSP pipeline", "Hampel → SG → PCA → band-pass → FFT"], ["Decision", "motion gate, apnea, multi-person, confidence"]] },
  { name: "Application layer", color: C.conf, items: [["Live dashboard", "React UI (this page)"], ["Alert engine", "brady/tachycardia, apnea, low quality"], ["Cloud & notify", "ThingSpeak, log file, e-mail"]] },
];

export function ArchitectureDiagram() {
  const W = 1000, colW = 226, gap = 24, x0 = 12;
  return (
    <svg className="diagram" viewBox={`0 0 ${W} 330`} role="img" aria-label="Four-layer IoT architecture">
      <defs>
        <marker id="arr2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill={C.arrow} /></marker>
      </defs>
      {layers().map((l, i, L) => {
        const x = x0 + i * (colW + gap);
        return (
          <g key={l.name}>
            <rect x={x} y="8" width={colW} height="314" rx="18" fill={C.node} />
            <text x={x + colW / 2} y="36" textAnchor="middle" fontSize="13" fontWeight="700" fill={l.color} letterSpacing=".04em">{l.name.toUpperCase()}</text>
            {l.items.map(([t, s], j) => (
              <g key={t} transform={`translate(${x + 14} ${54 + j * 88})`}>
                <rect width={colW - 28} height="74" rx="12" fill={C.surface2} />
                <text x="14" y="28" fontSize="14" fontWeight="650" fill={C.text}>{t}</text>
                <foreignObject x="14" y="36" width={colW - 56} height="36">
                  <div style={{ fontSize: 11, lineHeight: "15px", color: C.sub }}>{s}</div>
                </foreignObject>
              </g>
            ))}
            {i < L.length - 1 && (
              <path d={`M${x + colW + 2} 165 L${x + colW + gap - 2} 165`} stroke={C.arrow} strokeWidth="2" markerEnd="url(#arr2)" />
            )}
          </g>
        );
      })}
    </svg>
  );
}

/* ---------- hardware deployment (bedroom) ---------- */
export function HardwareDiagram() {
  return (
    <svg className="diagram" viewBox="0 0 1000 300" role="img" aria-label="Hardware deployment">
      <defs>
        <marker id="arr3" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill={C.arrow} /></marker>
      </defs>
      <rect x="10" y="10" width="560" height="280" rx="18" fill="none" stroke={C.stroke} />
      <text x="30" y="36" fontSize="12" fontWeight="700" fill={C.sub} letterSpacing=".08em">BEDROOM</text>
      {/* bed and person (top view) */}
      <rect x="200" y="90" width="180" height="150" rx="12" fill={C.mattress} stroke={C.stroke} />
      <rect x="215" y="100" width="150" height="34" rx="10" fill={C.pillow} stroke={C.stroke} strokeWidth=".5" />
      <circle cx="290" cy="128" r="16" fill={C.skin} />
      <rect x="258" y="146" width="64" height="70" rx="20" fill={C.torso} />
      <text x="290" y="262" textAnchor="middle" fontSize="11" fill={C.sub}>person in bed (0.5–3 m from the link)</text>
      {/* ESP32 boards */}
      {[[70, 165, "ESP32 Tx"], [500, 165, "ESP32 Rx"]].map(([x, y, t]) => (
        <g key={t}>
          <rect x={x - 34} y={y - 20} width="68" height="40" rx="6" fill={C.board} stroke={C.esp} strokeOpacity=".6" />
          <rect x={x - 12} y={y - 9} width="24" height="18" rx="2" fill={C.screen} />
          <text x={x} y={y + 40} textAnchor="middle" fontSize="12" fontWeight="700" fill={C.text}>{t}</text>
        </g>
      ))}
      <path d="M104 165 L466 165" stroke={C.esp} strokeDasharray="5 5" strokeWidth="1.5" />
      <path d="M104 160 Q 290 70 466 160" stroke={C.esp} strokeWidth="2" fill="none" />
      <text x="290" y="70" textAnchor="middle" fontSize="11" fill={C.esp}>reflection off the chest</text>
      <text x="152" y="184" textAnchor="middle" fontSize="11" fill={C.sub}>LOS · 2.4 GHz</text>
      {/* reference device */}
      <rect x="390" y="210" width="70" height="30" rx="8" fill={C.surface2} stroke={C.stroke} />
      <text x="425" y="229" textAnchor="middle" fontSize="10.5" fill={C.sub}>oximeter</text>
      {/* Pi */}
      <rect x="640" y="110" width="150" height="110" rx="14" fill={C.node} stroke={C.pi} strokeOpacity=".45" />
      <text x="715" y="146" textAnchor="middle" fontSize="14" fontWeight="700" fill={C.text}>Raspberry Pi 4</text>
      <text x="715" y="166" textAnchor="middle" fontSize="11" fill={C.sub}>MQTT broker</text>
      <text x="715" y="182" textAnchor="middle" fontSize="11" fill={C.sub}>edge DSP · alerts</text>
      <text x="715" y="198" textAnchor="middle" fontSize="11" fill={C.sub}>(optional OLED)</text>
      <path d="M534 165 L636 165" stroke={C.arrow} strokeWidth="2" markerEnd="url(#arr3)" />
      <text x="585" y="156" textAnchor="middle" fontSize="10.5" fill={C.sub}>WiFi / USB</text>
      {/* outputs */}
      {[["Dashboard", 60, C.conf], ["Cloud", 165, C.violet], ["Phone / e-mail", 270, C.hr]].map(([t, y, c]) => (
        <g key={t}>
          <path d={`M792 165 C 830 165 830 ${y} 862 ${y}`} stroke={C.arrow} strokeWidth="1.6" fill="none" markerEnd="url(#arr3)" />
          <rect x="864" y={y - 20} width="126" height="40" rx="10" fill={C.node} stroke={c} strokeOpacity=".35" />
          <text x="927" y={y + 4} textAnchor="middle" fontSize="12" fontWeight="650" fill={C.text}>{t}</text>
        </g>
      ))}
    </svg>
  );
}

/* ---------- processing pipeline ---------- */
const stages = () => [
  ["CSI window", "20 s × 52 subcarriers @ 100 Hz", C.esp],
  ["Hampel filter", "remove impulsive outliers", C.pi],
  ["Smooth + decimate", "Savitzky–Golay, whitening, 100→20 Hz", C.pi],
  ["Motion gate", "pause on large movement", C.warn],
  ["Subcarrier selection", "variance / linearity rank + PCA", C.conf],
  ["Band-pass", "BR 0.1–0.5 Hz · HR 0.7–2.5 Hz", C.br],
  ["FFT peak", "harmonic cancel + parabolic fit", C.hr],
  ["Decision", "HR, BR, confidence, status", C.violet],
];

export function PipelineDiagram() {
  const bw = 112, gap = 13.5;
  return (
    <svg className="diagram" viewBox="0 0 1000 164" role="img" aria-label="Signal-processing pipeline">
      <defs>
        <marker id="arr4" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill={C.arrow} /></marker>
      </defs>
      {stages().map(([t, s, c], i, S) => {
        const x = 4 + i * (bw + gap);
        return (
          <g key={t}>
            <rect x={x} y="14" width={bw} height="138" rx="14" fill={C.node} />
            <circle cx={x + 18} cy="34" r="10" fill={c + "30"} />
            <text x={x + 18} y="38" textAnchor="middle" fontSize="11" fontWeight="700" fill={c}>{i + 1}</text>
            <foreignObject x={x + 8} y="50" width={bw - 14} height="100">
              <div style={{ fontSize: 12.5, fontWeight: 650, color: C.text, lineHeight: "16px" }}>{t}</div>
              <div style={{ fontSize: 10.5, color: C.sub, lineHeight: "14px", marginTop: 4 }}>{s}</div>
            </foreignObject>
            {i < S.length - 1 && <path d={`M${x + bw + 1} 83 L${x + bw + gap - 1} 83`} stroke={C.arrow} strokeWidth="1.6" markerEnd="url(#arr4)" />}
          </g>
        );
      })}
    </svg>
  );
}
