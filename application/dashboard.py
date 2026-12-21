"""Live IoT dashboard (application layer) - Streamlit + animated live view.

Subscribes to the MQTT topics of one room and shows live heart rate, breathing
rate, confidence, status, alerts, the reference device, the filtered CSI
waveforms and spectra.  The sidebar publishes control messages that change the
simulated scenario, so every feature can be demonstrated live.

The live part (``live_view/index.html``) stays on the page and animates from one
reading to the next, so the charts scroll smoothly instead of being redrawn.

    streamlit run application/dashboard.py
"""
from __future__ import annotations

import json
import sys
import threading
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from common.config import Topics, load_config
from communication.mqtt_client import MqttNode
from sensing.scenarios import SCENARIOS

STATUS_STYLE = {
    "OK": ("#1b7f3b", "Monitoring - signal good"),
    "WARMUP": ("#5f6b7a", "Collecting the first 20 s of CSI..."),
    "MOTION": ("#b26a00", "Body movement - estimation paused"),
    "APNEA": ("#b00020", "Breathing pause detected"),
    "MULTI_PERSON": ("#7a4fb0", "Several people detected - heart rate paused"),
    "NO_PERSON": ("#5f6b7a", "No person detected"),
}
live_view = components.declare_component("live_view", path=str(Path(__file__).parent / "live_view"))
# Streamlit's own text font, so the live view matches the rest of the page
FONT = next((f.name for f in Path(st.__file__).parent.glob("static/static/media/SourceSansVF-Upright*.woff2")), None)


class LiveStore:
    """Background MQTT subscriber that keeps the recent history in memory."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.topics = Topics(cfg)
        n = int(cfg["dashboard"]["history_s"])
        self.vitals: deque = deque(maxlen=n)
        self.reference: deque = deque(maxlen=n)
        self.alerts: deque = deque(maxlen=50)
        self.preview: dict | None = None
        self.sensing_status: dict = {}
        self.lock = threading.Lock()
        self.error: str | None = None
        self.node = MqttNode(cfg, client_id=f"dashboard-{int(time.time() * 1000) % 100000}")
        try:
            self.node.connect(timeout=5)
            self.node.subscribe(self.topics.vitals, self._on("vitals"))
            self.node.subscribe(self.topics.reference, self._on("reference"))
            self.node.subscribe(self.topics.alerts, self._on("alerts"))
            self.node.subscribe(self.topics.preview, self._on("preview"))
            self.node.subscribe(self.topics.status + "/sensing", self._on("status"))
        except Exception as exc:
            self.error = str(exc)

    def _on(self, kind: str):
        def handler(_t, payload):
            msg = json.loads(payload)
            msg["_rx"] = time.time()
            with self.lock:
                if kind == "vitals":
                    self.vitals.append(msg)
                elif kind == "reference":
                    self.reference.append(msg)
                elif kind == "alerts":
                    self.alerts.appendleft(msg)
                elif kind == "preview":
                    self.preview = msg
                elif kind == "status":
                    self.sensing_status = msg
        return handler

    def snapshot(self):
        with self.lock:
            return (pd.DataFrame(list(self.vitals)), pd.DataFrame(list(self.reference)),
                    list(self.alerts), self.preview, dict(self.sensing_status))

    def control(self, **msg):
        self.node.publish_json(self.topics.control, msg)


@st.cache_resource
def get_store() -> LiveStore:
    return LiveStore(load_config())


# ----------------------------------------------------------------------
st.set_page_config(page_title="WiFi Contactless Heartbeat Monitor", page_icon="💓", layout="wide")
store = get_store()
cfg = store.cfg

st.markdown("""<style>
  .block-container { padding-top: 3.5rem; padding-bottom: 2rem; max-width: 1500px; }
  [data-testid="stAppDeployButton"] { display: none; }
  .hb-head { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
  .hb-logo { width: 44px; height: 44px; border-radius: 12px; display: grid; place-items: center; font-size: 24px;
             background: linear-gradient(135deg, rgba(229,72,77,.25), rgba(62,142,247,.25)); flex: none; }
  .hb-head h1 { font-size: 1.6rem; line-height: 1.2; margin: 0; padding: 0; font-weight: 700; }
  .hb-head p { margin: 0; font-size: .85rem; opacity: .65; }
  .hb-live { margin-left: auto; display: flex; align-items: center; gap: 6px; font-size: .75rem; font-weight: 700;
             letter-spacing: .08em; padding: 4px 10px; border-radius: 999px; border: 1px solid rgba(128,132,149,.3); }
  .hb-live i { width: 8px; height: 8px; border-radius: 50%; background: #30a46c; box-shadow: 0 0 0 0 rgba(48,164,108,.6);
               animation: hb-pulse 1.6s infinite; }
  .hb-live.off i { background: #e5484d; animation: none; }
  @keyframes hb-pulse { 70% { box-shadow: 0 0 0 7px rgba(48,164,108,0); } 100% { box-shadow: 0 0 0 0 rgba(48,164,108,0); } }
  .hb-thr { display: grid; grid-template-columns: 1fr auto; gap: 4px 10px; font-size: .85rem; }
  .hb-thr span:nth-child(even) { font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
  @media (prefers-reduced-motion: reduce) { .hb-live i { animation: none; } }
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.subheader(f"🏠 Room · {cfg['room_id']}")
    if store.error:
        st.error(f"MQTT not connected: {store.error}")
    else:
        st.caption(f"🟢 MQTT {cfg['mqtt']['host']}:{cfg['mqtt']['port']}  ·  `{store.topics.prefix}/#`")

    st.markdown("##### Simulation control")
    names = list(SCENARIOS)
    current = store.sensing_status.get("scenario", "demo")
    choice = st.selectbox("Scenario", names, index=names.index(current) if current in names else 0,
                          format_func=lambda n: f"{n} - {SCENARIOS[n].description}")
    if st.button("Apply scenario", type="primary", use_container_width=True):
        store.control(scenario=choice)
        st.toast(f"Scenario '{choice}' sent to the sensing node")
    snr = st.slider("Receiver SNR (dB)", 5, 35, int(store.sensing_status.get("snr_db", cfg["sensing"]["snr_db"])))
    if st.button("Apply SNR", use_container_width=True):
        store.control(snr_db=snr)
        st.toast(f"SNR {snr} dB sent to the sensing node")

    st.divider()
    st.markdown("##### Alert thresholds")
    a = cfg["alerts"]
    st.markdown(f"""<div class="hb-thr">
      <span>Bradycardia</span><span>&lt; {a['hr_low_bpm']} BPM</span>
      <span>Tachycardia</span><span>&gt; {a['hr_high_bpm']} BPM</span>
      <span>Breathing</span><span>{a['br_low_bpm']} – {a['br_high_bpm']} /min</span>
      <span>Apnea</span><span>≥ {cfg['processing']['apnea_window_s']} s</span></div>""", unsafe_allow_html=True)
    st.divider()
    st.caption("⚠️ Research prototype - not a certified medical device.")

st.markdown(f"""<div class="hb-head"><div class="hb-logo">💓</div><div>
  <h1>WiFi Contactless Heartbeat Monitor</h1>
  <p>ESP32 CSI sensing (simulated) → edge processing → MQTT → live dashboard &amp; alerts</p></div>
  <div class="hb-live{' off' if store.error else ''}"><i></i>{'OFFLINE' if store.error else 'LIVE'}</div></div>""",
            unsafe_allow_html=True)


def columns(df: pd.DataFrame, names: list[str]) -> dict:
    """Selected columns as JSON-safe lists (missing values -> None)."""
    df = df.reindex(columns=names).astype(object)
    return df.where(df.notna(), None).to_dict("list")


@st.fragment(run_every=1.0)
def live():
    vit, ref, alerts, prev, sstat = store.snapshot()
    live_view(key="live", data={
        "last": store.vitals[-1] if len(vit) else None,
        "lref": store.reference[-1] if len(ref) else {},
        "vit": columns(vit, ["ts", "hr", "br", "confidence", "status"]),
        "ref": columns(ref, ["ts", "hr", "br"]),
        "alerts": alerts[:8],
        "prev": prev,
        "scenario": sstat.get("scenario", "?"),
        "styles": STATUS_STYLE,
        "limits": [cfg["alerts"]["hr_low_bpm"], cfg["alerts"]["hr_high_bpm"]],
        "gate": cfg["processing"]["motion_threshold"],
        "history": int(cfg["dashboard"]["history_s"]),
        "font": FONT,
    })


live()
