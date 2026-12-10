"""Live IoT dashboard (application layer) - Streamlit + Plotly.

Subscribes to the MQTT topics of one room and shows live heart rate, breathing
rate, confidence, status, alerts, the reference device, the filtered CSI
waveforms and spectra.  The sidebar publishes control messages that change the
simulated scenario, so every feature can be demonstrated live.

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
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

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
SEV_ICON = {"critical": "🔴", "warning": "🟠", "info": "🔵", "ok": "🟢"}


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

with st.sidebar:
    st.header("Room: " + cfg["room_id"])
    st.caption(f"MQTT broker {cfg['mqtt']['host']}:{cfg['mqtt']['port']}  ·  topic `{store.topics.prefix}/#`")
    if store.error:
        st.error(f"MQTT not connected: {store.error}")
    st.subheader("Simulation control")
    names = list(SCENARIOS)
    current = store.sensing_status.get("scenario", "demo")
    choice = st.selectbox("Scenario", names, index=names.index(current) if current in names else 0,
                          format_func=lambda n: f"{n} - {SCENARIOS[n].description}")
    if st.button("Apply scenario", use_container_width=True):
        store.control(scenario=choice)
        st.toast(f"Scenario '{choice}' sent to the sensing node")
    snr = st.slider("Receiver SNR (dB)", 5, 35, int(store.sensing_status.get("snr_db", cfg["sensing"]["snr_db"])))
    if st.button("Apply SNR", use_container_width=True):
        store.control(snr_db=snr)
    st.divider()
    st.caption("Alert thresholds")
    a = cfg["alerts"]
    st.markdown(f"- Bradycardia < **{a['hr_low_bpm']}** BPM\n- Tachycardia > **{a['hr_high_bpm']}** BPM\n"
                f"- Breathing < **{a['br_low_bpm']}** or > **{a['br_high_bpm']}** /min\n"
                f"- Apnea ≥ **{cfg['processing']['apnea_window_s']}** s")
    st.caption("Research prototype - not a certified medical device.")

st.title("💓 WiFi-Based Contactless Heartbeat Monitor")
st.caption("ESP32 CSI sensing (simulated) → edge processing → MQTT → live dashboard & alerts")


def fmt(v, unit="", nd=1):
    return "—" if v is None or (isinstance(v, float) and pd.isna(v)) else f"{v:.{nd}f}{unit}"


@st.fragment(run_every=1.0)
def live():
    vit, ref, alerts, prev, sstat = store.snapshot()
    if vit.empty:
        st.info("Waiting for data from the edge gateway… (start everything with `python main.py`)")
        return
    last = vit.iloc[-1].to_dict()
    lref = ref.iloc[-1].to_dict() if not ref.empty else {}
    status = last.get("status", "WARMUP")
    color, text = STATUS_STYLE.get(status, ("#5f6b7a", status))
    extra = f" ({last.get('warmup_pct', 0)}%)" if status == "WARMUP" else ""
    if status == "APNEA":
        extra = f" - {last.get('apnea_s', 0):.0f} s"
    st.markdown(
        f"<div style='background:{color};color:white;padding:10px 16px;border-radius:8px;font-size:1.1rem'>"
        f"<b>{status}</b> &nbsp;·&nbsp; {text}{extra} &nbsp;·&nbsp; scenario: <i>{sstat.get('scenario', '?')}</i>"
        f" &nbsp;·&nbsp; t = {last.get('ts', 0):.0f} s</div>", unsafe_allow_html=True)
    st.write("")

    c = st.columns(6)
    hr, br = last.get("hr"), last.get("br")
    rhr, rbr = lref.get("hr"), lref.get("br")
    c[0].metric("Heart rate (WiFi)", fmt(hr, " BPM"),
                None if hr is None or rhr is None else f"{hr - rhr:+.1f} vs ref", delta_color="off")
    c[1].metric("Breathing (WiFi)", fmt(br, " /min"),
                None if br is None or rbr is None else f"{br - rbr:+.1f} vs ref", delta_color="off")
    c[2].metric("Confidence", fmt(last.get("confidence"), "", 2))
    c[3].metric("Reference HR (oximeter)", fmt(rhr, " BPM", 0))
    c[4].metric("Reference BR (belt)", fmt(rbr, " /min"))
    c[5].metric("Latency CSI→cloud", fmt(last.get("latency_ms"), " ms", 0))
    st.progress(float(last.get("confidence") or 0.0), text="Signal-quality / confidence score")

    left, right = st.columns([3, 2])
    with left:
        fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                            subplot_titles=("Heart rate (BPM)", "Breathing rate (/min)", "Confidence"),
                            row_heights=[0.42, 0.38, 0.2])
        if "true_hr" in ref:
            fig.add_scatter(x=ref["ts"], y=ref["hr"], name="Reference HR", line=dict(color="#999", dash="dot"), row=1, col=1)
            fig.add_scatter(x=ref["ts"], y=ref["br"], name="Reference BR", line=dict(color="#999", dash="dot"), row=2, col=1)
        fig.add_scatter(x=vit["ts"], y=vit["hr"], name="WiFi HR", mode="lines+markers",
                        marker=dict(size=5, color=vit["confidence"], colorscale="RdYlGn", cmin=0, cmax=1),
                        line=dict(color="#d62728"), row=1, col=1)
        fig.add_scatter(x=vit["ts"], y=vit["br"], name="WiFi BR", line=dict(color="#1f77b4"), row=2, col=1)
        fig.add_scatter(x=vit["ts"], y=vit["confidence"], name="Confidence", fill="tozeroy",
                        line=dict(color="#2ca02c"), row=3, col=1)
        for lvl in (cfg["alerts"]["hr_low_bpm"], cfg["alerts"]["hr_high_bpm"]):
            fig.add_hline(y=lvl, line=dict(color="red", width=1, dash="dash"), row=1, col=1)
        # shade non-OK periods
        if "status" in vit:
            bad = vit[vit["status"].isin(["MOTION", "APNEA", "MULTI_PERSON", "NO_PERSON"])]
            for _, r in bad.iterrows():
                fig.add_vrect(x0=r["ts"] - 0.5, x1=r["ts"] + 0.5, fillcolor=STATUS_STYLE[r["status"]][0],
                              opacity=0.12, line_width=0)
        fig.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=-0.08))
        fig.update_yaxes(range=[0, 1.05], row=3, col=1)
        st.plotly_chart(fig, use_container_width=True, key="trend")

    with right:
        st.subheader("Alerts")
        if not alerts:
            st.caption("No alerts so far.")
        for ev in alerts[:8]:
            icon = SEV_ICON.get(ev.get("severity"), "•")
            st.markdown(f"{icon} **{ev['type']}** {ev['state'].lower()} · {ev['message']} "
                        f"<span style='color:#888'>(t={ev['ts']:.0f}s)</span>", unsafe_allow_html=True)
        st.subheader("Pipeline diagnostics")
        st.markdown(
            f"- Motion index: **{fmt(last.get('motion_index'), '', 2)}** (gate at {cfg['processing']['motion_threshold']})\n"
            f"- Breathing SNR (last 10 s): **{fmt(last.get('breathing_snr'), '', 0)}**\n"
            f"- Selected subcarriers (BR): `{', '.join(last.get('selected_br') or [])}`\n"
            f"- Selected subcarriers (HR): `{', '.join(last.get('selected_hr') or [])}`\n"
            f"- Hampel outliers removed: **{100 * (last.get('outlier_rate') or 0):.2f}%**\n"
            f"- Processing time: **{fmt(last.get('proc_ms'), ' ms', 0)}** per window")

    if prev:
        st.subheader("Live signal processing (current 20 s window)")
        g1, g2, g3 = st.columns(3)
        n = len(prev["breath"])
        tt = [i / prev["fs"] for i in range(n)]
        f1 = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                           subplot_titles=("Raw CSI amplitude (best subcarrier)", "Breathing waveform (PCA)", "Heartbeat waveform"))
        f1.add_scatter(x=[i / 5 for i in range(len(prev["raw"]))], y=prev["raw"], line=dict(color="#555"), row=1, col=1)
        f1.add_scatter(x=tt, y=prev["breath"], line=dict(color="#1f77b4"), row=2, col=1)
        f1.add_scatter(x=tt, y=prev["heart"], line=dict(color="#d62728"), row=3, col=1)
        f1.update_layout(height=380, showlegend=False, margin=dict(l=10, r=10, t=30, b=10))
        f1.update_xaxes(title_text="seconds", row=3, col=1)
        g1.plotly_chart(f1, use_container_width=True, key="wave")

        fq = [f * 60 for f in prev["freqs"]]
        f2 = go.Figure()
        f2.add_scatter(x=fq, y=prev["spec_br"], name="breathing", line=dict(color="#1f77b4"))
        f2.add_scatter(x=fq, y=prev["spec_hr"], name="heartbeat", line=dict(color="#d62728"))
        if hr is not None:
            f2.add_vline(x=hr, line=dict(color="#d62728", dash="dot"))
        if br:
            f2.add_vline(x=br, line=dict(color="#1f77b4", dash="dot"))
        f2.update_layout(title="FFT spectrum (per minute)", height=380, xaxis_title="cycles / min",
                         margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.0, x=0.55))
        g2.plotly_chart(f2, use_container_width=True, key="spec")

        amp = prev["amp_mean"]
        k = len(amp)
        idx = list(range(-k // 2, 0)) + list(range(1, k // 2 + 1))
        sel = set(prev.get("selected") or [])
        colors = ["#d62728" if f"A{i:+d}" in sel else "#9aa5b1" for i in idx]
        f3 = go.Figure(go.Bar(x=idx, y=amp, marker_color=colors))
        f3.update_layout(title="CSI amplitude per subcarrier (red = selected)", height=380,
                         xaxis_title="subcarrier index", margin=dict(l=10, r=10, t=40, b=10))
        g3.plotly_chart(f3, use_container_width=True, key="sub")


live()
