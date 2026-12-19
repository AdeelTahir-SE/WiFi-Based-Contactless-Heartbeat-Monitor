"""Quantitative evaluation of the system (proposal objective 5).

    python -m evaluation.run_experiments            # full evaluation (~5-10 min, all CPU cores)
    python -m evaluation.run_experiments --quick    # smaller version (~2 min)

Experiments
  E1  accuracy per scenario vs the reference device (MAE, RMSE, % within 5 BPM)
  E2  robustness vs receiver SNR
  E3  robustness vs distance of the person
  E4  ablation: adaptive subcarrier selection vs fixed / all subcarriers, and
      breathing-harmonic cancellation on/off, over 10 random rooms
  E5  motion-aware gating on/off: wrong readings during body movement
  E6  alert reliability: detection rate, detection delay, false alarms
  E7  latency: processing time per window and end-to-end MQTT latency
  E8  confidence calibration: error vs confidence score
Results go to evaluation/results/ (CSV, summary.md and figures).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from application.alerts import AlertEngine  # noqa: E402
from common.config import load_config  # noqa: E402
from evaluation.harness import accuracy, run_scenario  # noqa: E402

RESULTS = ROOT / "evaluation" / "results"
HR_TOL, BR_TOL = 5.0, 2.0

# expected alerts and their onset time (s) for each scenario
EXPECTED = {
    "bradycardia": [("BRADYCARDIA", 40.0)],
    "tachycardia": [("TACHYCARDIA", 40.0)],
    "apnea": [("APNEA", 45.0), ("APNEA", 110.0), ("APNEA", 175.0)],
    "normal": [], "motion": [], "multi_person": [],
}
CRITICAL = {"BRADYCARDIA", "TACHYCARDIA", "APNEA", "BRADYPNEA", "TACHYPNEA"}


def md_table(df: pd.DataFrame) -> str:
    """DataFrame -> GitHub markdown table (no extra dependency)."""
    def cell(v):
        if isinstance(v, float):
            return "" if np.isnan(v) else f"{v:.3f}".rstrip("0").rstrip(".")
        return str(v)
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(cell(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


# ----------------------------------------------------------------------
def _job(args):
    """Worker: run one simulation and return its per-window DataFrame."""
    scenario, duration, seed, overrides, tag = args
    df, _ = run_scenario(scenario, duration, seed=seed, overrides=overrides)
    df["scenario"], df["seed"], df["tag"] = scenario, seed, tag
    return df


def run_many(jobs, workers):
    with ProcessPoolExecutor(workers) as ex:
        return list(ex.map(_job, jobs))


def summarize(df: pd.DataFrame) -> dict:
    hr, br = accuracy(df, "hr", HR_TOL), accuracy(df, "br", BR_TOL)
    hc = accuracy(df[df["confidence"] >= 0.3], "hr", HR_TOL)
    return {
        "hr_mae": hr["mae"], "hr_rmse": hr["rmse"], "hr_within5": hr["within_5"], "hr_coverage": hr["coverage"],
        "hr_mae_conf": hc["mae"], "hr_within5_conf": hc["within_5"],
        "hr_coverage_conf": len(df[(df["confidence"] >= 0.3) & df["hr"].notna()]) / max(len(df), 1),
        "br_mae": br["mae"], "br_within2": br["within_2"], "br_coverage": br["coverage"],
    }


# ----------------------------------------------------------------------
def e1_accuracy(seeds, dur, workers):
    scen = ["normal", "bradycardia", "tachycardia", "apnea", "motion", "multi_person"]
    dfs = run_many([(s, dur, sd, None, "E1") for s in scen for sd in seeds], workers)
    allwin = pd.concat(dfs, ignore_index=True)
    rows = []
    for s in scen:
        d = allwin[allwin.scenario == s]
        rows.append({"scenario": s, **summarize(d), "windows": len(d)})
    rows.append({"scenario": "ALL", **summarize(allwin), "windows": len(allwin)})
    return pd.DataFrame(rows), allwin


def e2_snr(seeds, dur, workers):
    snrs = [5, 10, 15, 20, 25, 30, 35]
    jobs = [("normal", dur, sd, {"sensing": {"snr_db": v}}, v) for v in snrs for sd in seeds]
    jobs += [("tachycardia", dur, sd, {"sensing": {"snr_db": v}}, v) for v in snrs for sd in seeds]
    d = pd.concat(run_many(jobs, workers), ignore_index=True)
    return pd.DataFrame([{"snr_db": v, **summarize(d[d.tag == v])} for v in snrs])


def e3_distance(seeds, dur, workers):
    dists = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
    jobs = [("normal", dur, sd, {"sensing": {"person_distance_m": v}}, v) for v in dists for sd in seeds]
    d = pd.concat(run_many(jobs, workers), ignore_index=True)
    return pd.DataFrame([{"distance_m": v, **summarize(d[d.tag == v])} for v in dists])


def e4_ablation(rooms, dur, workers):
    variants = {
        "Proposed (adaptive + cancel)": {},
        "Fixed subcarrier": {"processing": {"selection": "fixed"}},
        "All subcarriers (PCA)": {"processing": {"selection": "all"}},
        "No harmonic cancellation": {"processing": {"hr_cancel_breathing": False}},
        "No spectral tracking": {"processing": {"hr_tracking": 0.0}},
    }
    jobs = []
    for name, ov in variants.items():
        for room in rooms:
            o = json.loads(json.dumps(ov))
            o.setdefault("sensing", {})["env_seed"] = 100 + room
            jobs.append(("normal", dur, room, o, name))
            jobs.append(("tachycardia", dur, room, o, name))
    d = pd.concat(run_many(jobs, workers), ignore_index=True)
    return pd.DataFrame([{"variant": n, **summarize(d[d.tag == n])} for n in variants])


def e5_motion(seeds, dur, workers):
    jobs = [("motion", dur, sd, {"processing": {"motion_gating": g}}, g) for g in (True, False) for sd in seeds]
    d = pd.concat(run_many(jobs, workers), ignore_index=True)
    rows = []
    for g in (True, False):
        x = d[d.tag == g]
        mw = x[x.motion_in_window]
        rep = mw[mw.hr.notna()]
        wrong = rep[(rep.hr_err.abs() > 10)]
        rows.append({
            "motion_gating": "ON" if g else "OFF",
            "windows_with_motion": len(mw),
            "hr_reported_during_motion": len(rep),
            "wrong_readings_gt10bpm": len(wrong),
            "wrong_rate_of_motion_windows": len(wrong) / max(len(mw), 1),
            "mae_during_motion": float(rep.hr_err.abs().mean()) if len(rep) else np.nan,
            "detected_motion_windows": int((mw.status == "MOTION").sum()),
            "false_motion_quiet_windows": int(((~x.motion_in_window) & (x.status == "MOTION")).sum()),
        })
    return pd.DataFrame(rows), d


def e6_alerts(allwin: pd.DataFrame, cfg: dict):
    rows = []
    for (scen, seed), d in allwin.groupby(["scenario", "seed"]):
        eng = AlertEngine(cfg)
        raised = []
        for r in d.to_dict("records"):
            r = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
            for ev in eng.process(r):
                if ev["state"] == "RAISED":
                    raised.append((ev["type"], ev["ts"]))
        expected = [e for e in EXPECTED.get(scen, []) if e[1] + 30 < d.ts.max()]
        used = set()
        for typ, onset in expected:
            hit = [(i, t) for i, (a, t) in enumerate(raised) if a == typ and t >= onset and i not in used]
            if hit:
                i, t = hit[0]
                used.add(i)
                rows.append({"scenario": scen, "seed": seed, "alert": typ, "detected": True, "delay_s": t - onset})
            else:
                rows.append({"scenario": scen, "seed": seed, "alert": typ, "detected": False, "delay_s": np.nan})
        for i, (a, t) in enumerate(raised):
            if i not in used and a in CRITICAL:
                # the same alert type again while its condition is truly ongoing is a
                # repeat notification (after the cooldown), not a false alarm
                repeat = any(a == typ and t >= onset for typ, onset in EXPECTED.get(scen, []))
                rows.append({"scenario": scen, "seed": seed, "alert": a, "detected": None, "delay_s": np.nan,
                             "false_alarm": not repeat, "repeat": repeat, "t": t})
    ev = pd.DataFrame(rows)
    if "false_alarm" not in ev:
        ev["false_alarm"] = False
    ev["false_alarm"] = ev["false_alarm"].eq(True)
    ev["repeat"] = ev["repeat"].eq(True) if "repeat" in ev else False
    hours = allwin.groupby(["scenario", "seed"]).ts.agg(lambda s: s.max() - s.min()).sum() / 3600
    det = ev[~ev.false_alarm & ~ev.repeat]
    summary = pd.DataFrame([{
        "alert": a,
        "events": int(len(g)),
        "detected": int(g.detected.sum()),
        "detection_rate": float(g.detected.mean()),
        "mean_delay_s": float(g.delay_s.mean()),
    } for a, g in det.groupby("alert")])
    fa = ev[ev.false_alarm]
    false_summary = {"monitored_hours": round(hours, 2), "false_alarms": int(len(fa)),
                     "false_alarms_per_hour": round(len(fa) / hours, 2) if hours else np.nan,
                     "repeat_notifications_of_true_events": int(ev.repeat.sum()),
                     "false_alarm_types": fa.alert.value_counts().to_dict() if len(fa) else {}}
    return summary, false_summary, ev


def e7_latency(cfg: dict, seconds: float = 40.0) -> dict:
    """Start broker + gateway + sensing node and measure end-to-end latency."""
    from common.config import Topics
    from communication.mqtt_client import MqttNode, wait_for_broker

    py = sys.executable
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    port = int(cfg["mqtt"]["port"])
    procs = []
    if not wait_for_broker(cfg["mqtt"]["host"], port, timeout=0.5):
        procs.append(subprocess.Popen([py, "-m", "communication.broker", "--port", str(port)], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    lat = []
    try:
        wait_for_broker(cfg["mqtt"]["host"], port, timeout=10)
        procs.append(subprocess.Popen([py, "-m", "processing.edge_gateway"], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        procs.append(subprocess.Popen([py, "-m", "sensing.sensing_node", "--scenario", "normal", "--speed", "1",
                                       "--seed", "5"], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        node = MqttNode(cfg, "latency-probe").connect()

        def on_vitals(_t, p):
            m = json.loads(p)
            if m.get("status") != "WARMUP" and "wall" in m:
                # sensing (ESP32) -> broker -> gateway processing -> broker -> subscriber
                lat.append({"gateway_ms": m["latency_ms"], "proc_ms": m["proc_ms"],
                            "end_to_end_ms": m["latency_ms"] + (time.time() - m["wall"]) * 1000})

        node.subscribe(Topics(cfg).vitals, on_vitals)
        time.sleep(seconds)
        node.close()
    finally:
        for p in procs:
            p.terminate()
    d = pd.DataFrame(lat)
    if d.empty:
        return {"samples": 0}
    return {"samples": len(d), **{f"{c}_{s}": round(float(getattr(d[c], s)()), 1)
                                  for c in d.columns for s in ("mean", "median", "max")},
            "end_to_end_p95": round(float(d.end_to_end_ms.quantile(0.95)), 1)}


def e8_confidence(allwin: pd.DataFrame) -> pd.DataFrame:
    d = allwin[allwin.hr.notna() & allwin.hr_err.notna()].copy()
    d["bin"] = pd.cut(d.confidence, [-0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0])
    g = d.groupby("bin", observed=True)
    return pd.DataFrame({"windows": g.size(), "hr_mae": g.hr_err.apply(lambda e: e.abs().mean()),
                         "within5": g.hr_err.apply(lambda e: (e.abs() <= 5).mean())}).reset_index()


# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--no-latency", action="store_true")
    args = ap.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    seeds = [0, 1] if args.quick else [0, 1, 2, 3, 4]
    dur = 120 if args.quick else 240
    t0 = time.time()

    def log(msg):
        print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)

    log("E1 accuracy per scenario"); e1, allwin = e1_accuracy(seeds, dur, args.workers)
    allwin.to_csv(RESULTS / "e1_windows.csv", index=False); e1.to_csv(RESULTS / "e1_accuracy.csv", index=False)
    log("E2 SNR sweep"); e2 = e2_snr(seeds[:3], 120, args.workers); e2.to_csv(RESULTS / "e2_snr.csv", index=False)
    log("E3 distance sweep"); e3 = e3_distance(seeds[:3], 120, args.workers); e3.to_csv(RESULTS / "e3_distance.csv", index=False)
    rooms = list(range(4 if args.quick else 10))
    log("E4 ablation"); e4 = e4_ablation(rooms, 120, args.workers); e4.to_csv(RESULTS / "e4_ablation.csv", index=False)
    log("E5 motion gating"); e5, e5win = e5_motion(seeds, dur, args.workers)
    e5.to_csv(RESULTS / "e5_motion.csv", index=False); e5win.to_csv(RESULTS / "e5_windows.csv", index=False)
    log("E6 alerts"); e6, e6fa, e6ev = e6_alerts(allwin, cfg)
    e6.to_csv(RESULTS / "e6_alerts.csv", index=False); e6ev.to_csv(RESULTS / "e6_events.csv", index=False)
    e7 = {"samples": 0}
    if not args.no_latency:
        log("E7 end-to-end latency (live MQTT, 40 s)"); e7 = e7_latency(cfg)
    e7["proc_ms_mean_offline"] = round(float(allwin.proc_ms.mean()), 1)
    json.dump(e7, open(RESULTS / "e7_latency.json", "w"), indent=2)
    log("E8 confidence calibration"); e8 = e8_confidence(allwin); e8.to_csv(RESULTS / "e8_confidence.csv", index=False)

    with open(RESULTS / "summary.md", "w", encoding="utf-8") as fh:
        fh.write("# Evaluation results\n\n")
        fh.write(f"Seeds per scenario: {len(seeds)}, duration {dur} s, SNR {cfg['sensing']['snr_db']} dB, "
                 f"distance {cfg['sensing']['person_distance_m']} m. Tolerances: HR ±{HR_TOL:g} BPM, BR ±{BR_TOL:g} /min.\n\n")
        for title, tab in [("E1 Accuracy per scenario", e1), ("E2 SNR sweep (normal + tachycardia)", e2),
                           ("E3 Distance sweep (normal)", e3), ("E4 Ablation over random rooms", e4),
                           ("E5 Motion-aware gating", e5), ("E6 Alert detection", e6),
                           ("E8 Confidence calibration", e8)]:
            fh.write(f"## {title}\n\n{md_table(tab)}\n\n")
        fh.write(f"## E6 False alarms\n\n```\n{json.dumps(e6fa, indent=2)}\n```\n\n")
        fh.write(f"## E7 Latency\n\n```\n{json.dumps(e7, indent=2)}\n```\n")
    log("figures")
    from evaluation import plots
    plots.make_all(RESULTS)
    log(f"done - see {RESULTS / 'summary.md'}")
    print((RESULTS / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
