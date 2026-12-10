"""Tests of the IoT layer: CSI wire format, MQTT broker, alert engine."""
import asyncio
import json
import socket
import threading
import time

import numpy as np

from application.alerts import AlertEngine
from common.codec import decode_batch, encode_batch
from common.config import load_config
from communication.broker import Broker, topic_matches


def test_codec_roundtrip_int8():
    rng = np.random.default_rng(0)
    q = 30.0
    csi = (np.round(rng.normal(0, 1, (100, 52)) * q) + 1j * np.round(rng.normal(0, 1, (100, 52)) * q)) / q
    k = np.r_[np.arange(-26, 0), np.arange(1, 27)]
    msg = decode_batch(encode_batch(csi, 1.5, 100.0, 7, q, k))
    assert msg["seq"] == 7 and msg["n"] == 100 and msg["k"] == 52
    assert np.allclose(msg["csi"], np.clip(csi.real, -128 / q, 127 / q) + 1j * np.clip(csi.imag, -128 / q, 127 / q))


def test_topic_wildcards():
    assert topic_matches("wifi_hb/+/vitals", "wifi_hb/room1/vitals")
    assert topic_matches("wifi_hb/#", "wifi_hb/room1/alerts")
    assert not topic_matches("wifi_hb/+/vitals", "wifi_hb/room1/alerts")
    assert not topic_matches("wifi_hb/room1", "wifi_hb/room1/vitals")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_broker_publish_subscribe_with_paho():
    from communication.mqtt_client import MqttNode

    port = _free_port()
    loop = asyncio.new_event_loop()
    threading.Thread(target=lambda: loop.run_until_complete(Broker("127.0.0.1", port).serve()), daemon=True).start()
    cfg = load_config(overrides={"mqtt": {"host": "127.0.0.1", "port": port}})
    got = []
    sub = MqttNode(cfg, "t-sub").connect()
    sub.subscribe("wifi_hb/+/vitals", lambda t, p: got.append((t, json.loads(p))))
    time.sleep(0.3)
    pub = MqttNode(cfg, "t-pub").connect()
    pub.publish_json("wifi_hb/room1/vitals", {"hr": 72.0})
    pub.publish_json("wifi_hb/room1/other", {"x": 1})
    t_end = time.time() + 3
    while not got and time.time() < t_end:
        time.sleep(0.05)
    sub.close(); pub.close()
    assert got == [("wifi_hb/room1/vitals", {"hr": 72.0})]


def _reading(t, hr, conf=0.8, status="OK", br=15.0):
    return {"ts": t, "hr": hr, "br": br, "confidence": conf, "br_confidence": conf, "status": status}


def test_alert_raised_after_persistence_and_resolved_with_hysteresis():
    eng = AlertEngine(load_config())
    events = []
    for t in range(0, 20):
        events += eng.process(_reading(100 + t, 45.0))
    raised = [e for e in events if e["type"] == "BRADYCARDIA" and e["state"] == "RAISED"]
    assert len(raised) == 1 and raised[0]["ts"] == 105
    # one normal reading must not resolve it (hysteresis)
    assert not [e for e in eng.process(_reading(120, 70.0)) if e["state"] == "RESOLVED"]
    events = []
    for t in range(121, 130):
        events += eng.process(_reading(t, 70.0))
    assert any(e["type"] == "BRADYCARDIA" and e["state"] == "RESOLVED" for e in events)


def test_low_confidence_does_not_raise_rate_alert():
    eng = AlertEngine(load_config())
    events = []
    for t in range(0, 30):
        events += eng.process(_reading(t, 140.0, conf=0.1))
    assert not [e for e in events if e["type"] == "TACHYCARDIA"]


def test_apnea_alert_and_recovery_window():
    eng = AlertEngine(load_config())
    ev = eng.process({**_reading(50, 60.0), "status": "APNEA", "br": 0.0, "apnea_s": 11})
    assert ev and ev[0]["type"] == "APNEA" and ev[0]["severity"] == "critical"
    # right after apnea the 20 s window still contains the pause: no BR-rate alerts
    events = []
    for t in range(51, 65):
        events += eng.process(_reading(t, 60.0, br=6.0))
    assert not [e for e in events if e["type"] == "BRADYPNEA"]
