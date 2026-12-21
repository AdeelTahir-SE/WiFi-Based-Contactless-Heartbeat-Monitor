// Side view of the bedroom: ESP32 transmitter and receiver on the walls, the
// person lying in bed between them, and the WiFi paths (line of sight, the
// reflection off the chest, and a ceiling multipath).
//
// The chest moves with the *real* simulated chest displacement d(t) that the
// sensing node publishes (20 Hz), so breathing, breath holds, the heartbeat and
// body movement look exactly like what the CSI simulator feeds into the radio
// channel.  Large movements (turning over) shift the whole body.
import { useCallback, useEffect, useRef } from "react";
import { useLiveEvents } from "../lib/store";
import { C, clamp, fmt, ok } from "../lib/theme";

const TX = [92, 150], RX = [708, 150];
const CHEST = [336, 236];
const P2 = [628, 258]; // second person's chest (sitting in the chair)

/** Plays a stream of 20 Hz samples back smoothly with ~1 s of buffering. */
class Player {
  constructor() { this.buf = []; this.pos = 0; this.fs = 20; this.value = 0; this.last = performance.now(); }
  push(samples, fs) {
    if (!samples?.length) return;
    this.fs = fs || 20;
    this.buf.push(...samples);
    const extra = this.buf.length - this.pos - this.fs * 2; // more than 2 s queued -> catch up
    if (extra > 0) this.pos += extra;
  }
  step(now) {
    const dt = Math.min(now - this.last, 200) / 1000;
    this.last = now;
    if (this.buf.length - this.pos > 1) this.pos += dt * this.fs;
    this.pos = Math.min(this.pos, this.buf.length - 1);
    if (this.pos > 200) { const cut = Math.floor(this.pos) - 10; this.buf.splice(0, cut); this.pos -= cut; }
    const i = Math.floor(this.pos), f = this.pos - i;
    if (this.buf.length) this.value = this.buf[i] + ((this.buf[Math.min(i + 1, this.buf.length - 1)] ?? this.buf[i]) - this.buf[i]) * f;
    return this.value;
  }
}

const torso = (off, tilt) => {
  const o = clamp(off, -26, 26);
  return `M276 272 Q 279 ${246 + tilt} 300 ${240 - o * 0.35} Q 334 ${230 - o} 372 ${236 - o * 0.65} Q 412 ${242 - o * 0.25} 446 ${249} L 446 272 Z`;
};
const seated = (off) => {
  const o = clamp(off, -20, 20);
  return `M612 300 L 612 ${262} Q 612 ${244} 628 ${242 - o * 0.4} Q ${646 + o * 0.5} ${248} ${646 + o * 0.6} ${266} L 648 300 Z`;
};

export function RoomScene({ live, compact = false }) {
  const p1 = useRef(new Player()), p2 = useRef(new Player());
  const els = useRef({});
  const set = (k) => (el) => (els.current[k] = el);
  const truth = live.last.reference || {};
  const present = truth.present !== false && !!live.last.reference;
  const multi = !!truth.multi_person;
  const motion = !!truth.motion;
  const apnea = present && truth.breathing === false;
  const flags = useRef({});
  flags.current = { motion, hr: truth.true_hr || 70 };

  const onEvent = useCallback((kind, msg) => {
    if (kind !== "reference") return;
    p1.current.push(msg.chest_mm, msg.chest_fs);
    if (msg.chest2_mm) p2.current.push(msg.chest2_mm, msg.chest_fs);
  }, []);
  useLiveEvents(onEvent);

  useEffect(() => {
    let id, prev = 0, energy = 0;
    const loop = (now) => {
      id = requestAnimationFrame(loop);
      const e = els.current;
      if (!e.torso) return;
      const d1 = p1.current.step(now), d2 = p2.current.step(now);
      const { motion, hr } = flags.current;
      // chest displacement (mm) -> pixels, exaggerated so millimetres become visible
      const big = Math.abs(d1) > 14 || motion;
      const off = big ? clamp(d1, -14, 14) * 1.2 : d1 * 1.5;
      const shift = big ? clamp(d1 - off / 1.2, -40, 40) * 0.6 : 0;
      const tilt = big ? clamp(d1, -40, 40) * 0.25 : 0;
      e.torso.setAttribute("d", torso(off, tilt));
      e.body.setAttribute("transform", `translate(${shift} ${-Math.abs(shift) * 0.15}) rotate(${tilt * 0.15} 360 270)`);
      e.head.setAttribute("transform", `translate(0 ${-off * 0.12 + tilt * 0.2})`);
      // heartbeat: small pulse at the true heart rate, riding on the chest
      const ph = ((now / 1000) * (hr / 60)) % 1;
      const pulse = 1 + 0.35 * Math.exp(-((ph - 0.08) ** 2) / 0.003) + 0.15 * Math.exp(-((ph - 0.3) ** 2) / 0.003);
      e.heart.setAttribute("transform", `translate(${CHEST[0] + shift} ${CHEST[1] - off - 4}) scale(${pulse})`);
      // reflected path follows the chest; its brightness follows the chest velocity
      const cx = CHEST[0] + shift, cy = CHEST[1] - off;
      e.refl.setAttribute("d", `M${TX[0]} ${TX[1]} L${cx} ${cy} L${RX[0]} ${RX[1]}`);
      e.reflGlow.setAttribute("d", `M${TX[0]} ${TX[1]} L${cx} ${cy} L${RX[0]} ${RX[1]}`);
      energy = energy * 0.9 + Math.min(1, Math.abs(d1 - prev) * 3) * 0.1;
      prev = d1;
      e.reflGlow.setAttribute("stroke-opacity", String(0.15 + energy * 0.9));
      e.bounce.setAttribute("cx", cx); e.bounce.setAttribute("cy", cy);
      if (e.seated) {
        const o2 = d2 * 1.5;
        e.seated.setAttribute("d", seated(o2));
        e.refl2.setAttribute("d", `M${TX[0]} ${TX[1]} L${P2[0]} ${P2[1] - o2 * 0.4} L${RX[0]} ${RX[1]}`);
      }
    };
    id = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(id);
  }, []);

  const badge = !live.last.reference ? ["Waiting for the sensing node…", C.muted]
    : !present ? ["Room empty — only static multipath", C.muted]
    : motion ? ["Person is moving — large CSI changes", C.warn]
    : apnea ? ["Breath held — chest is still", C.hr]
    : multi ? ["Second person in the room", C.violet]
    : ["Resting · breathing " + fmt(truth.true_br, 0) + "/min · heart " + fmt(truth.true_hr, 0) + " BPM", C.conf];

  return (
    <svg className="scene" viewBox="0 0 800 400" role="img" aria-label="Room simulation: ESP32 boards and a person in bed">
      <defs>
        <filter id="blur"><feGaussianBlur stdDeviation="2.5" /></filter>
        <clipPath id="room"><rect x="0" y="0" width="800" height="400" rx="12" /></clipPath>
      </defs>
      <g clipPath="url(#room)">
        <rect width="800" height="360" fill={C.wall} />
        <rect y="360" width="800" height="40" fill={C.floor} />
        <line x1="0" y1="360" x2="800" y2="360" stroke={C.stroke} />
        {/* window */}
        <rect x="335" y="44" width="130" height="78" rx="6" fill={C.window} stroke={C.stroke} />
        <line x1="400" y1="44" x2="400" y2="122" stroke={C.stroke} /><line x1="335" y1="83" x2="465" y2="83" stroke={C.stroke} />
        <circle cx="440" cy="64" r="7" fill={C.sun} opacity=".6" />

        {/* WiFi waves from the transmitter */}
        {[0, 1, 2].map((i) => (
          <circle key={i} cx={TX[0]} cy={TX[1]} r="10" fill="none" stroke={C.esp} strokeWidth="1.5">
            <animate attributeName="r" from="10" to="240" dur="3s" begin={`${i}s`} repeatCount="indefinite" />
            <animate attributeName="stroke-opacity" from=".55" to="0" dur="3s" begin={`${i}s`} repeatCount="indefinite" />
          </circle>
        ))}

        {/* propagation paths */}
        <path id="mp" d={`M${TX[0]} ${TX[1]} L400 22 L${RX[0]} ${RX[1]}`} fill="none" stroke={C.arrow} strokeWidth="1" strokeDasharray="3 6" opacity=".6" />
        <path id="los" d={`M${TX[0]} ${TX[1]} L${RX[0]} ${RX[1]}`} fill="none" stroke={C.ref} strokeWidth="1.2" strokeDasharray="6 6" opacity=".55" />
        <path ref={set("reflGlow")} d="" fill="none" stroke={C.esp} strokeWidth="7" filter="url(#blur)" opacity={present ? 1 : 0} />
        <path ref={set("refl")} id="refl" d="" fill="none" stroke={C.esp} strokeWidth="2" opacity={present ? 0.95 : 0} style={{ transition: "opacity .8s" }} />
        <circle ref={set("bounce")} r="5" fill={C.esp} opacity={present ? 0.9 : 0}>
          <animate attributeName="r" values="3;7;3" dur="1.2s" repeatCount="indefinite" />
        </circle>
        {/* signal "photons" travelling Tx -> chest -> Rx */}
        {present && [0, 0.4, 0.8, 1.2].map((b) => (
          <circle key={b} r="3" fill={C.photon}>
            <animateMotion dur="1.6s" begin={`${b}s`} repeatCount="indefinite"><mpath href="#refl" /></animateMotion>
          </circle>
        ))}
        {[0, 1].map((b) => (
          <circle key={"l" + b} r="2.2" fill={C.photonDim} opacity=".7">
            <animateMotion dur="1.3s" begin={`${b * 0.65}s`} repeatCount="indefinite"><mpath href="#los" /></animateMotion>
          </circle>
        ))}
        <circle r="2" fill={C.ref} opacity=".5">
          <animateMotion dur="2s" repeatCount="indefinite"><mpath href="#mp" /></animateMotion>
        </circle>

        {/* bed */}
        <rect x="200" y="196" width="14" height="140" rx="4" fill={C.frame} />
        <rect x="206" y="270" width="400" height="34" rx="8" fill={C.mattress} stroke={C.stroke} strokeWidth=".5" />
        <rect x="206" y="298" width="400" height="22" rx="4" fill={C.base} />
        <rect x="214" y="320" width="10" height="40" fill={C.frame} /><rect x="584" y="320" width="10" height="40" fill={C.frame} />
        <ellipse cx="252" cy="268" rx="34" ry="9" fill={C.pillow} />

        {/* the person */}
        <g style={{ opacity: present ? 1 : 0, transition: "opacity 1.2s" }}>
          <g ref={set("body")}>
            <g ref={set("head")}>
              <circle cx="252" cy="250" r="19" fill={C.skin} />
              <path d="M234 244 Q 240 228 258 230 Q 270 232 271 244 Q 262 238 248 240 Z" fill={C.hair} />
              <circle cx="262" cy="248" r="1.6" fill="#1c1c1e" />
            </g>
            <path d="M270 262 L 280 262" stroke={C.skin} strokeWidth="9" strokeLinecap="round" />
            <path ref={set("torso")} d={torso(0, 0)} fill={C.torso} />
            <path d="M440 248 Q 520 240 600 252 L 600 272 L 440 272 Z" fill={C.blanket} />
            <path d="M300 258 Q 360 268 420 262" stroke={C.skin} strokeWidth="7" fill="none" strokeLinecap="round" opacity=".9" />
          </g>
          <g ref={set("heart")} opacity={apnea || motion ? 0.6 : 1}>
            <path d="M0 4 C -7 -1 -6 -7 -2 -7 C 0 -7 0 -5 0 -5 C 0 -5 0 -7 2 -7 C 6 -7 7 -1 0 4 Z" fill={C.hr} />
          </g>
        </g>

        {/* chair + second person */}
        <g style={{ opacity: multi ? 1 : 0, transition: "opacity 1.2s" }}>
          <path ref={set("refl2")} d="" fill="none" stroke={C.violet} strokeWidth="1.6" strokeDasharray="4 4" />
          <rect x="600" y="300" width="64" height="10" rx="3" fill={C.frame} />
          <rect x="656" y="236" width="8" height="70" rx="3" fill={C.frame} />
          <rect x="604" y="310" width="6" height="50" fill={C.frame} /><rect x="654" y="310" width="6" height="50" fill={C.frame} />
          <path d="M614 300 L 600 330 L 600 360" stroke={C.base} strokeWidth="10" strokeLinecap="round" fill="none" />
          <path ref={set("seated")} d={seated(0)} fill={C.violet} />
          <circle cx="628" cy="226" r="15" fill={C.skin} />
          <path d="M614 222 Q 618 208 632 210 Q 643 212 643 222 Q 634 216 624 218 Z" fill={C.hair} />
        </g>

        {/* ESP32 boards */}
        <Board x={TX[0]} y={TX[1]} label="ESP32 · Tx" sub="100 packets/s · ch 6" compact={compact} />
        <Board x={RX[0]} y={RX[1]} label="ESP32 · Rx" sub="CSI: 52 subcarriers" compact={compact} rx />

        {/* status badge */}
        <g transform="translate(400 382)">
          <rect x={-220} y={-14} width="440" height="26" rx="13" fill={C.badge} stroke={C.stroke} strokeWidth=".5" />
          <circle cx={-202} cy="-1" r="4" fill={badge[1]} />
          <text x="6" y="3.5" textAnchor="middle" fill={C.label} fontSize="12.5" fontWeight="600">{badge[0]}</text>
        </g>
        {!compact && (
          <g fontSize="11" fill={C.sub}>
            <text x="400" y="16" textAnchor="middle">ceiling reflection (static multipath)</text>
            <text x="560" y="143" textAnchor="middle">line of sight</text>
            <text x={CHEST[0]} y="204" textAnchor="middle" fill={C.esp} fontWeight="600" opacity={present ? 1 : 0}>chest reflection</text>
          </g>
        )}
      </g>
    </svg>
  );
}

function Board({ x, y, label, sub, compact, rx }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x="-6" y="12" width="12" height="40" fill={C.pole} />
      <rect x="-26" y="-12" width="52" height="26" rx="4" fill={C.board} stroke={C.esp} strokeOpacity=".5" />
      <rect x="-12" y="-7" width="20" height="16" rx="2" fill={C.screen} />
      <path d={rx ? "M-22 -12 v-8 h8 v8" : "M14 -12 v-8 h8 v8"} stroke={C.warn} strokeWidth="2" fill="none" />
      <circle cx={rx ? 18 : -18} cy="6" r="2" fill={rx ? C.conf : C.hr}>
        <animate attributeName="opacity" values="1;.2;1" dur={rx ? "1s" : ".3s"} repeatCount="indefinite" />
      </circle>
      <text y="-28" textAnchor="middle" fill={C.label} fontSize={compact ? 14 : 12.5} fontWeight="700">{label}</text>
      {!compact && <text y="70" textAnchor="middle" fill={C.sub} fontSize="11">{sub}</text>}
    </g>
  );
}

export const truthRows = (r) => [
  ["Person present", r.present ? "yes" : "no"],
  ["True heart rate", ok(r.true_hr) ? `${r.true_hr.toFixed(1)} BPM` : "—"],
  ["True breathing", r.breathing === false ? "holding breath" : ok(r.true_br) ? `${r.true_br.toFixed(1)} /min` : "—"],
  ["Body movement", r.motion ? "moving" : "still"],
  ["Second person", r.multi_person ? "yes" : "no"],
];
