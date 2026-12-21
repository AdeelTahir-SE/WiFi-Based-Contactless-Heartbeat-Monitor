"""Sensing node = virtual ESP32 Tx + ESP32 CSI receiver + reference device.

Streams CSI in real time (100 packets/s, sent as 1-second batches) to the
MQTT broker, exactly like a real ESP32 receiver forwarding ``esp-csi`` data.
It also publishes the ground-truth reference device readings (1 Hz) and
listens on the control topic so the dashboard can change the scenario live.

    python -m sensing.sensing_node --scenario demo --speed 1
"""
from __future__ import annotations

import argparse
import json
import logging
import time

from common.codec import encode_batch
from common.config import Topics, load_config
from communication.mqtt_client import MqttNode

from .csi_simulator import CSISimulator
from .reference_device import ReferenceDevice
from .scenarios import SCENARIOS

log = logging.getLogger("sensing")


def run(cfg: dict, scenario: str, speed: float = 1.0, seed: int | None = None, duration: float | None = None):
    topics = Topics(cfg)
    sim = CSISimulator(cfg, scenario, seed=seed)
    ref = ReferenceDevice(seed=None if seed is None else seed + 1)
    node = MqttNode(cfg, client_id=f"esp32-rx-{cfg['room_id']}").connect()

    state = {"scenario": scenario, "pending": None}

    def on_control(_topic: str, payload: bytes):
        msg = json.loads(payload)
        name = msg.get("scenario")
        if name in SCENARIOS:
            state["pending"] = name
        snr = msg.get("snr_db")
        if snr is not None:
            sim.snr_db = float(snr)
            log.info("SNR set to %.1f dB", sim.snr_db)

    node.subscribe(topics.control, on_control)

    batch_s = float(cfg["sensing"]["batch_seconds"])
    n = int(round(batch_s * sim.fs))
    seq = 0
    t_wall0 = time.time()
    log.info("streaming CSI: %d subcarriers @ %.0f Hz, scenario=%s, speed=x%.1f",
             len(sim.subcarrier_idx), sim.fs, scenario, speed)

    def publish_status():
        node.publish_json(topics.status + "/sensing", {
            "node": "esp32-rx", "scenario": state["scenario"], "snr_db": sim.snr_db,
            "fs": sim.fs, "subcarriers": len(sim.subcarrier_idx), "t": sim.t,
            "scenarios": {k: v.description for k, v in SCENARIOS.items()},
        }, retain=True)

    publish_status()
    try:
        while duration is None or sim.t < duration:
            if state["pending"]:
                sim.set_scenario(state["pending"])
                state["scenario"], state["pending"] = state["pending"], None
                log.info("scenario changed to %s", state["scenario"])
                publish_status()
            chunk = sim.generate(n)
            t_sent = time.time()
            payload = encode_batch(chunk.csi, float(chunk.t[0]), sim.fs, seq, sim.int8_scale,
                                   sim.subcarrier_idx, quantized=sim.quantize, wall=t_sent)
            node.publish(topics.csi, payload)
            reading = ref.read(chunk.truth)
            reading.update(ts=float(chunk.t[-1]), wall=t_sent, scenario=state["scenario"])
            # true chest motion of each person (mm, 20 Hz) so the dashboard can animate the room
            step = max(1, int(round(sim.fs / 20)))
            reading["chest_fs"] = sim.fs / step
            reading["chest_mm"] = [round(float(v) * 1000, 3) for v in chunk.truth["chest1"][::step]]
            if reading["multi_person"]:
                reading["chest2_mm"] = [round(float(v) * 1000, 3) for v in chunk.truth["chest2"][::step]]
            node.publish_json(topics.reference, reading)
            seq += 1
            if seq % 10 == 0:
                publish_status()
            # real-time pacing (speed > 1 = faster than real time)
            target = t_wall0 + sim.t / speed
            delay = target - time.time()
            if delay > 0:
                time.sleep(delay)
    except KeyboardInterrupt:
        pass
    finally:
        node.close()


def main():
    ap = argparse.ArgumentParser(description="Virtual ESP32 CSI sensing node")
    ap.add_argument("--scenario", default="demo", choices=list(SCENARIOS))
    ap.add_argument("--speed", type=float, default=1.0, help="simulation speed factor")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--duration", type=float, default=None, help="stop after N simulated seconds")
    ap.add_argument("--config", default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [sensing] %(message)s")
    run(load_config(args.config), args.scenario, args.speed, args.seed, args.duration)


if __name__ == "__main__":
    main()
