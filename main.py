"""Start the complete simulated IoT system with one command.

    python main.py                      # demo scenario, real time, React dashboard
    python main.py --streamlit          # the older Streamlit dashboard instead
    python main.py --scenario apnea     # choose a scenario
    python main.py --speed 3            # run the simulation 3x faster
    python main.py --no-dashboard       # console only

Processes started:
  1. MQTT broker            (communication/broker.py)      - unless an external broker is configured
  2. Edge gateway           (processing/edge_gateway.py)   - Raspberry Pi role
  3. Sensing node           (sensing/sensing_node.py)      - ESP32 Tx/Rx + reference device
  4. Web bridge + React UI  (application/web_bridge.py)    - http://localhost:8600
     (frontend/ is built automatically with npm the first time)
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time

from common.config import PROJECT_ROOT, load_config
from communication.mqtt_client import wait_for_broker
from sensing.scenarios import SCENARIOS


def main():
    ap = argparse.ArgumentParser(description="WiFi-based contactless heartbeat monitor (simulation)")
    ap.add_argument("--scenario", default="demo", choices=list(SCENARIOS))
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--no-dashboard", action="store_true")
    ap.add_argument("--streamlit", action="store_true", help="use the older Streamlit dashboard")
    ap.add_argument("--no-browser", action="store_true", help="do not open the dashboard in a browser")
    ap.add_argument("--config", default=None)
    args = ap.parse_args()

    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config(args.config)
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    if args.config:
        env["WIFI_HB_CONFIG"] = os.path.abspath(args.config)
    py = sys.executable
    procs: list[subprocess.Popen] = []

    def start(cmd, name):
        print(f"[main] starting {name}: {' '.join(cmd[1:])}")
        procs.append(subprocess.Popen(cmd, cwd=PROJECT_ROOT, env=env))

    host, port = cfg["mqtt"]["host"], int(cfg["mqtt"]["port"])
    if cfg["mqtt"].get("embedded_broker", True):
        if wait_for_broker(host, port, timeout=0.5):
            print(f"[main] an MQTT broker is already running on {host}:{port} - using it")
        else:
            start([py, "-m", "communication.broker", "--port", str(port)], "MQTT broker")
    if not wait_for_broker(host, port, timeout=10):
        sys.exit(f"[main] MQTT broker {host}:{port} not reachable")

    start([py, "-m", "processing.edge_gateway"], "edge gateway")
    cmd = [py, "-m", "sensing.sensing_node", "--scenario", args.scenario, "--speed", str(args.speed)]
    if args.seed is not None:
        cmd += ["--seed", str(args.seed)]
    start(cmd, "sensing node")
    if not args.no_dashboard and not args.streamlit:
        build_frontend()
        wport = int(cfg["dashboard"].get("web_port", 8600))
        while wait_for_broker("127.0.0.1", wport, timeout=0.2):   # port busy -> try the next one
            wport += 1
        start([py, "-m", "application.web_bridge", "--port", str(wport)], "web dashboard")
        print(f"[main] dashboard: http://localhost:{wport}")
        if not args.no_browser and wait_for_broker("127.0.0.1", wport, timeout=10):
            import webbrowser
            webbrowser.open(f"http://localhost:{wport}")
    elif not args.no_dashboard:
        dport = int(cfg["dashboard"]["port"])
        while wait_for_broker("127.0.0.1", dport, timeout=0.2):   # port busy -> try the next one
            dport += 1
        start([py, "-m", "streamlit", "run", str(PROJECT_ROOT / "application" / "dashboard.py"),
               "--server.port", str(dport), "--server.headless", "false",
               "--browser.gatherUsageStats", "false"], "dashboard")
        print(f"[main] dashboard: http://localhost:{dport}")
    print("[main] running - press Ctrl+C to stop")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        print("[main] a component exited - shutting down")
    except KeyboardInterrupt:
        print("\n[main] stopping...")
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                if os.name == "nt":
                    p.terminate()
                else:
                    p.send_signal(signal.SIGINT)
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


def build_frontend():
    """Build the React app once (frontend/dist) if npm is available."""
    front = PROJECT_ROOT / "frontend"
    if (front / "dist" / "index.html").exists():
        return
    npm = shutil.which("npm")
    if not npm:
        print("[main] npm not found - install Node.js to build the React dashboard (frontend/)")
        return
    print("[main] building the React dashboard (first run only)...")
    if not (front / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=front, check=False)
    subprocess.run([npm, "run", "build"], cwd=front, check=False)


if __name__ == "__main__":
    main()
