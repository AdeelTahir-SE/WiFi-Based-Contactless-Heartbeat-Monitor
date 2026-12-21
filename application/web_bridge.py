"""Web bridge (application layer) - MQTT <-> browser for the React dashboard.

Subscribes to every MQTT topic of one room and streams the messages to the
browser as Server-Sent Events.  The browser sends control messages (scenario,
SNR) back with a POST, which are published on the control topic.  The same
server also serves the built React app from ``frontend/dist``.

    GET  /api/stream    text/event-stream: a "snapshot" event, then live events
    POST /api/control   {"scenario": "...", "snr_db": 20}
    GET  /*             the React app

Only the Python standard library (+ paho-mqtt) is used.

    python -m application.web_bridge
"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import mimetypes
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from common.config import PROJECT_ROOT, Topics, load_config
from communication.mqtt_client import MqttNode, _json_default
from sensing.scenarios import SCENARIOS

log = logging.getLogger("web")
DIST = PROJECT_ROOT / "frontend" / "dist"
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")


class Hub:
    """Keeps recent history and fans every MQTT message out to the browsers."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.topics = Topics(cfg)
        n = int(cfg["dashboard"]["history_s"])
        self.vitals: deque = deque(maxlen=n)
        self.reference: deque = deque(maxlen=n)
        self.alerts: deque = deque(maxlen=50)
        self.csi: deque = deque(maxlen=40)
        self.preview: dict | None = None
        self.sensing: dict = {}
        self.gateway: dict = {}
        self.clients: set[queue.Queue] = set()
        self.lock = threading.Lock()
        self.node = MqttNode(cfg, client_id=f"web-bridge-{int(time.time() * 1000) % 100000}")
        self.node.connect()
        t = self.topics
        self.node.subscribe(t.vitals, self._json("vitals"))
        self.node.subscribe(t.reference, self._json("reference"))
        self.node.subscribe(t.alerts, self._json("alert"))
        self.node.subscribe(t.preview, self._json("preview"))
        self.node.subscribe(t.status + "/sensing", self._json("sensing"))
        self.node.subscribe(t.status + "/gateway", self._json("gateway"))
        self.node.subscribe(t.csi, self._on_csi)

    # ------------------------------------------------------------------
    def _json(self, kind: str):
        def handler(_topic, payload):
            msg = json.loads(payload)
            msg["_rx"] = time.time()
            with self.lock:
                if kind == "vitals":
                    self.vitals.append(msg)
                elif kind == "reference":
                    # keep history small: the chest trace is only needed live
                    self.reference.append({k: v for k, v in msg.items() if not k.startswith("chest")})
                elif kind == "alert":
                    self.alerts.appendleft(msg)
                elif kind == "preview":
                    self.preview = msg
                elif kind == "sensing":
                    self.sensing = msg
                elif kind == "gateway":
                    self.gateway = msg
            self.broadcast(kind, msg)
        return handler

    def _on_csi(self, _topic, payload: bytes):
        """Summary of one CSI batch (ESP32 -> gateway) - the raw bytes stay on MQTT."""
        m = json.loads(payload)
        raw = np.frombuffer(base64.b64decode(m["data"]), dtype=np.dtype(m["dtype"]))
        inter = raw.astype(np.float32).reshape(m["n"], 2 * m["k"])
        amp = np.hypot(inter[:, 0::2], inter[:, 1::2]) / m["scale"]
        msg = {
            "seq": m["seq"], "t0": m["t0"], "fs": m["fs"], "n": m["n"], "k": m["k"], "dtype": m["dtype"],
            "bytes": len(payload), "raw_bytes": int(raw.nbytes), "wall": m.get("wall"), "_rx": time.time(),
            "amp": np.round(amp.mean(axis=0).astype(float), 3).tolist(),
            "sample": raw[: 2 * m["k"]][:24].astype(int).tolist(),     # first packet, first 12 (imag, real) pairs
            "subcarriers": [m["subcarriers"][0], m["subcarriers"][-1]],
        }
        with self.lock:
            self.csi.append(msg)
        self.broadcast("csi", msg)

    # ------------------------------------------------------------------
    def broadcast(self, kind: str, msg: dict):
        data = f"event: {kind}\ndata: {json.dumps(msg, default=_json_default)}\n\n".encode()
        with self.lock:
            clients = list(self.clients)
        for q in clients:
            try:
                q.put_nowait(data)
            except queue.Full:
                pass        # a stalled browser tab just misses messages

    def snapshot(self) -> dict:
        c = self.cfg
        with self.lock:
            return {
                "vitals": list(self.vitals), "reference": list(self.reference), "alerts": list(self.alerts),
                "csi": list(self.csi), "preview": self.preview, "sensing": self.sensing, "gateway": self.gateway,
                "config": {
                    "room_id": c["room_id"], "mqtt": f"{c['mqtt']['host']}:{c['mqtt']['port']}",
                    "topic": self.topics.prefix, "alerts": c["alerts"], "processing": c["processing"],
                    "sensing": c["sensing"], "history_s": c["dashboard"]["history_s"],
                },
                "scenarios": {k: v.description for k, v in SCENARIOS.items()},
            }

    def control(self, msg: dict):
        out = {}
        if msg.get("scenario") in SCENARIOS:
            out["scenario"] = msg["scenario"]
        if isinstance(msg.get("snr_db"), (int, float)):
            out["snr_db"] = float(np.clip(msg["snr_db"], 0, 40))
        if out:
            self.node.publish_json(self.topics.control, out)
        return out


def make_handler(hub: Hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):      # keep the console quiet
            log.debug(fmt, *args)

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/stream":
                return self._stream()
            if path == "/api/snapshot":
                body = json.dumps(hub.snapshot(), default=_json_default).encode()
                return self._send(200, body, "application/json")
            self._static(path)

        def do_POST(self):
            if self.path != "/api/control":
                return self._send(404, b"not found", "text/plain")
            n = int(self.headers.get("Content-Length") or 0)
            try:
                msg = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self._send(400, b"bad json", "text/plain")
            self._send(200, json.dumps(hub.control(msg)).encode(), "application/json")

        def _stream(self):
            q: queue.Queue = queue.Queue(maxsize=500)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                snap = json.dumps(hub.snapshot(), default=_json_default)
                self.wfile.write(f"event: snapshot\ndata: {snap}\n\n".encode())
                self.wfile.flush()
                with hub.lock:
                    hub.clients.add(q)
                while True:
                    try:
                        data = q.get(timeout=10)
                    except queue.Empty:
                        data = b": keep-alive\n\n"
                    self.wfile.write(data)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                with hub.lock:
                    hub.clients.discard(q)

        def _static(self, path: str):
            if not DIST.exists():
                msg = (b"<h2>React frontend not built</h2><p>Run <code>cd frontend &amp;&amp; npm install &amp;&amp; "
                       b"npm run build</code>, or use the Vite dev server (<code>npm run dev</code>).</p>")
                return self._send(503, msg, "text/html; charset=utf-8")
            f = (DIST / path.lstrip("/")).resolve()
            if not f.is_relative_to(DIST.resolve()) or not f.is_file():
                f = DIST / "index.html"          # single-page app
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            cache = {"Cache-Control": "no-cache" if f.name == "index.html" else "max-age=31536000, immutable"}
            self._send(200, f.read_bytes(), ctype, cache)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="MQTT -> browser bridge + React dashboard server")
    ap.add_argument("--config", default=None)
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [web] %(message)s")
    cfg = load_config(args.config)
    port = args.port or int(cfg["dashboard"].get("web_port", 8600))
    hub = Hub(cfg)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(hub))
    server.daemon_threads = True
    log.info("React dashboard on http://localhost:%d  (MQTT topic %s/#)", port, hub.topics.prefix)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hub.node.close()


if __name__ == "__main__":
    main()
