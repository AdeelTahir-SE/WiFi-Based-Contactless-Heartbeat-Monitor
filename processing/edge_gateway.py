"""Edge gateway (Raspberry Pi / PC): CSI -> vital signs -> MQTT / cloud / alerts.

Subscribes to the raw CSI batches of the ESP32 receiver, keeps a sliding
20-second window, runs the signal-processing pipeline every second and
publishes:

    <base>/<room>/vitals    {"ts","hr","br","confidence","status",...}
    <base>/<room>/preview   filtered waveforms for the dashboard
    <base>/<room>/alerts    alert events (RAISED / RESOLVED)

It also prints a one-line local display (stands in for the optional OLED)
and, if enabled, uploads to ThingSpeak.

    python -m processing.edge_gateway
"""
from __future__ import annotations

import argparse
import logging
import queue
import threading
import time
from collections import deque

import numpy as np

from application.alerts import AlertEngine
from application.notifier import Notifier
from common.codec import decode_batch
from common.config import Topics, load_config
from communication.mqtt_client import MqttNode
from communication.thingspeak import ThingSpeakUploader

from .estimator import VitalSignEstimator

log = logging.getLogger("gateway")


class EdgeGateway:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.topics = Topics(cfg)
        self.fs = float(cfg["sensing"]["sample_rate_hz"])
        self.win = int(cfg["processing"]["window_s"] * self.fs)
        self.buffer: deque = deque()         # CSI rows (complex)
        self.n_buffered = 0
        self.estimator: VitalSignEstimator | None = None
        self.alerts = AlertEngine(cfg)
        self.notifier = Notifier(cfg)
        self.cloud = ThingSpeakUploader(cfg)
        self.q: queue.Queue = queue.Queue(maxsize=30)
        self.last_seq: int | None = None
        self.node = MqttNode(cfg, client_id=f"edge-gateway-{cfg['room_id']}")
        self.stats = {"batches": 0, "estimates": 0, "lost_batches": 0}

    # ------------------------------------------------------------------
    def on_csi(self, _topic: str, payload: bytes):
        try:
            self.q.put_nowait((time.time(), payload))
        except queue.Full:
            log.warning("processing queue full - dropping CSI batch")

    def _ingest(self, batch: dict):
        if self.estimator is None:
            self.estimator = VitalSignEstimator(self.cfg, batch["subcarriers"])
        if self.last_seq is not None and batch["seq"] != self.last_seq + 1:
            gap = batch["seq"] - self.last_seq - 1
            if gap < 0:      # sensing node restarted
                self.buffer.clear(); self.n_buffered = 0
            else:
                self.stats["lost_batches"] += gap
        self.last_seq = batch["seq"]
        self.buffer.append(batch["csi"])
        self.n_buffered += batch["csi"].shape[0]
        while self.n_buffered - self.buffer[0].shape[0] >= self.win:
            self.n_buffered -= self.buffer.popleft().shape[0]

    def worker(self):
        while True:
            t_arrival, payload = self.q.get()
            if payload is None:
                return
            batch = decode_batch(payload)
            self._ingest(batch)
            self.stats["batches"] += 1
            t_end = batch["t0"] + batch["n"] / batch["fs"]
            if self.n_buffered < self.win:
                self.node.publish_json(self.topics.vitals, {
                    "ts": t_end, "status": "WARMUP", "hr": None, "br": None, "confidence": 0.0,
                    "br_confidence": 0.0, "warmup_pct": round(100 * self.n_buffered / self.win)})
                continue
            csi = np.concatenate(list(self.buffer))[-self.win:]
            r = self.estimator.process(csi, t_end, keep_debug=True)
            r["latency_ms"] = round((time.time() - batch.get("wall", t_arrival)) * 1000, 1)
            r["wall"] = time.time()
            self.node.publish_json(self.topics.vitals, r)
            self.node.publish_json(self.topics.preview, self._preview(r))
            for ev in self.alerts.process(r):
                self.notifier.notify(ev)
                self.node.publish_json(self.topics.alerts, ev)
            self.cloud.maybe_upload(r)
            self.stats["estimates"] += 1
            self._local_display(r)

    def _preview(self, r: dict) -> dict:
        """Down-sampled waveforms of the current window for the dashboard (5 Hz)."""
        d = self.estimator.last_debug
        step = max(1, int(d["fs2"] // 5))
        raw_best = d["raw"][:, d["sel_br"][0]] if d["raw"].shape[1] else d["raw"][:, 0]
        f = d["freqs"]
        m = (f >= 0.05) & (f <= 3.0)
        spec_hr = d["spec_hr_w"] / (d["spec_hr_w"].max() + 1e-20)
        spec_br = d["spec_br"] / (d["spec_br"].max() + 1e-20)
        return {
            "ts": r["ts"],
            "fs": d["fs2"] / step,
            "raw": np.round(raw_best[::int(self.fs // 5)], 4).tolist(),
            "breath": np.round(d["pc_br"][::step], 3).tolist(),
            "heart": np.round(d["pc_hr"][::step], 3).tolist(),
            "freqs": np.round(f[m][::4], 3).tolist(),
            "spec_br": np.round(spec_br[m][::4], 4).tolist(),
            "spec_hr": np.round(spec_hr[m][::4], 4).tolist(),
            "amp_mean": np.round(np.abs(d["raw"]).mean(axis=0), 3).tolist(),
            "selected": r["selected_br"],
        }

    def _local_display(self, r: dict):
        hr = "--" if r["hr"] is None else f"{r['hr']:5.1f}"
        br = "--" if r["br"] is None else f"{r['br']:4.1f}"
        log.info("[OLED] t=%6.0fs  HR %s BPM  BR %s /min  conf %.2f  %-12s (%.0f ms)",
                 r["ts"], hr, br, r["confidence"], r["status"], r["proc_ms"])

    # ------------------------------------------------------------------
    def run(self):
        self.node.connect()
        self.node.subscribe(self.topics.csi, self.on_csi)
        self.node.publish_json(self.topics.status + "/gateway", {"node": "edge-gateway", "up": True}, retain=True)
        th = threading.Thread(target=self.worker, daemon=True)
        th.start()
        log.info("edge gateway running - waiting for CSI on %s", self.topics.csi)
        try:
            while th.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            self.node.close()


def main():
    ap = argparse.ArgumentParser(description="Edge gateway: CSI processing + MQTT publishing")
    ap.add_argument("--config", default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [gateway] %(message)s")
    EdgeGateway(load_config(args.config)).run()


if __name__ == "__main__":
    main()
