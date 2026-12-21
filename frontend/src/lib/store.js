// Live data from the Python web bridge (Server-Sent Events), kept in one small store.
//
// The bridge sends one "snapshot" event when the page connects, then every MQTT
// message as it arrives: csi (ESP32 batch summary), reference (ground truth +
// chest motion), vitals (edge gateway result), preview (filtered waveforms),
// alert, sensing/gateway (node status).
import { useEffect, useSyncExternalStore } from "react";

const HISTORY = 300;
const CSI_HISTORY = 60;

const state = {
  connected: false,
  config: null,
  scenarios: {},
  vitals: [],
  reference: [],
  alerts: [],
  csi: [],
  preview: null,
  sensing: {},
  gateway: {},
  last: { vitals: null, reference: null, csi: null },
  rx: { csi: 0, vitals: 0, reference: 0 }, // performance.now() of the last arrival
  version: 0,
};

const listeners = new Set();
const eventListeners = new Set(); // (kind, msg) => void, for animations
let scheduled = false;

function notify() {
  if (scheduled) return;
  scheduled = true;
  requestAnimationFrame(() => {
    scheduled = false;
    state.version++;
    listeners.forEach((l) => l());
  });
}

const push = (arr, item, max) => {
  // the sensing node restarted (time went backwards) -> start a new history
  if (arr.length && item.ts !== undefined && item.ts < arr[arr.length - 1].ts - 5) arr.length = 0;
  arr.push(item);
  if (arr.length > max) arr.splice(0, arr.length - max);
};

function handle(kind, msg) {
  const now = performance.now();
  switch (kind) {
    case "snapshot":
      state.config = msg.config;
      state.scenarios = msg.scenarios;
      state.vitals = msg.vitals;
      state.reference = msg.reference;
      state.alerts = msg.alerts;
      state.csi = msg.csi;
      state.preview = msg.preview;
      state.sensing = msg.sensing || {};
      state.gateway = msg.gateway || {};
      state.last = { vitals: msg.vitals.at(-1) || null, reference: msg.reference.at(-1) || null, csi: msg.csi.at(-1) || null };
      break;
    case "vitals":
      push(state.vitals, msg, HISTORY);
      state.last.vitals = msg;
      state.rx.vitals = now;
      break;
    case "reference":
      push(state.reference, msg, HISTORY);
      state.last.reference = msg;
      state.rx.reference = now;
      break;
    case "csi":
      if (state.csi.length && msg.seq < state.csi.at(-1).seq) state.csi.length = 0;
      state.csi.push(msg);
      if (state.csi.length > CSI_HISTORY) state.csi.shift();
      state.last.csi = msg;
      state.rx.csi = now;
      break;
    case "preview":
      state.preview = msg;
      break;
    case "alert":
      state.alerts.unshift(msg);
      if (state.alerts.length > 50) state.alerts.pop();
      break;
    case "sensing":
      state.sensing = msg;
      break;
    case "gateway":
      state.gateway = msg;
      break;
  }
  eventListeners.forEach((l) => l(kind, msg));
  notify();
}

let source = null;
function connect() {
  if (source) return;
  source = new EventSource("/api/stream");
  source.onopen = () => { state.connected = true; notify(); };
  source.onerror = () => { state.connected = false; notify(); }; // EventSource reconnects by itself
  for (const kind of ["snapshot", "vitals", "reference", "csi", "preview", "alert", "sensing", "gateway"]) {
    source.addEventListener(kind, (e) => handle(kind, JSON.parse(e.data)));
  }
}

export function useLive() {
  useEffect(connect, []);
  useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => state.version,
  );
  return state;
}

/** Subscribe to raw events (for animations that react to each message). */
export function useLiveEvents(fn) {
  useEffect(() => {
    eventListeners.add(fn);
    return () => eventListeners.delete(fn);
  }, [fn]);
}

export async function sendControl(msg) {
  const r = await fetch("/api/control", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(msg) });
  return r.json();
}

export const live = state;
