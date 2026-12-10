"""Thin wrapper around paho-mqtt used by every node of the system."""
from __future__ import annotations

import json
import logging
import socket
import time
from typing import Callable

import paho.mqtt.client as mqtt

log = logging.getLogger("mqtt")


def wait_for_broker(host: str, port: int, timeout: float = 15.0) -> bool:
    """Block until a TCP connection to the broker succeeds (or timeout)."""
    t_end = time.time() + timeout
    while time.time() < t_end:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.3)
    return False


class MqttNode:
    """An MQTT client with JSON helpers and automatic reconnects."""

    def __init__(self, cfg: dict, client_id: str):
        self.host = cfg["mqtt"]["host"]
        self.port = int(cfg["mqtt"]["port"])
        self.qos = int(cfg["mqtt"].get("qos", 0))
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, clean_session=True)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(1, 5)
        self._handlers: dict[str, Callable[[str, bytes], None]] = {}
        self.connected = False

    # ------------------------------------------------------------------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        self.connected = True
        log.info("connected to MQTT broker %s:%d", self.host, self.port)
        for topic in self._handlers:
            client.subscribe(topic, qos=self.qos)

    def _on_message(self, client, userdata, msg):
        for pattern, handler in self._handlers.items():
            if mqtt.topic_matches_sub(pattern, msg.topic):
                try:
                    handler(msg.topic, msg.payload)
                except Exception:  # keep the network loop alive
                    log.exception("handler for %s failed", msg.topic)

    # ------------------------------------------------------------------
    def connect(self, timeout: float = 15.0):
        if not wait_for_broker(self.host, self.port, timeout):
            raise ConnectionError(f"MQTT broker {self.host}:{self.port} not reachable")
        self.client.connect(self.host, self.port, keepalive=30)
        self.client.loop_start()
        t_end = time.time() + timeout
        while not self.connected and time.time() < t_end:
            time.sleep(0.05)
        return self

    def subscribe(self, topic: str, handler: Callable[[str, bytes], None]):
        self._handlers[topic] = handler
        if self.connected:
            self.client.subscribe(topic, qos=self.qos)

    def publish(self, topic: str, payload: str | bytes, retain: bool = False):
        self.client.publish(topic, payload, qos=self.qos, retain=retain)

    def publish_json(self, topic: str, obj: dict, retain: bool = False):
        self.publish(topic, json.dumps(obj, default=_json_default), retain=retain)

    def close(self):
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass


def _json_default(o):
    import numpy as np

    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)
