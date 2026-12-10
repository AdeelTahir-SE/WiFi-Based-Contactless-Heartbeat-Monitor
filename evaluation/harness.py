"""Offline (faster-than-real-time) runner: simulator -> estimator, window by window.

Used by the experiments and the unit tests.  It runs exactly the same
simulator and estimator code as the live MQTT system, without the network.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common.config import deep_update, load_config
from processing.estimator import VitalSignEstimator
from sensing.csi_simulator import CSISimulator


def run_scenario(scenario: str = "normal", duration_s: float = 120.0, seed: int = 0,
                 cfg: dict | None = None, overrides: dict | None = None,
                 keep_debug_at: float | None = None) -> tuple[pd.DataFrame, dict]:
    """Simulate ``duration_s`` seconds and estimate once per step.

    Returns a DataFrame with one row per estimate (estimate + ground truth
    averaged over the same analysis window) and the debug dict captured at
    ``keep_debug_at`` seconds (for plots).
    """
    cfg = deep_update(cfg or load_config(), overrides or {})
    sim = CSISimulator(cfg, scenario, seed=seed)
    est = VitalSignEstimator(cfg, sim.subcarrier_idx)
    fs = sim.fs
    win = int(cfg["processing"]["window_s"] * fs)
    step = int(cfg["processing"]["step_s"] * fs)

    chunk = sim.generate(int(duration_s * fs))
    csi, t, truth = chunk.csi, chunk.t, chunk.truth
    rows, debug = [], {}
    for end in range(win, len(t) + 1, step):
        sl = slice(end - win, end)
        want_dbg = keep_debug_at is not None and abs(t[end - 1] - keep_debug_at) < cfg["processing"]["step_s"] / 2
        r = est.process(csi[sl], float(t[end - 1]), keep_debug=want_dbg)
        if want_dbg:
            debug = dict(est.last_debug, t=t[sl], truth={k: v[sl] for k, v in truth.items()}, result=r)
        last = slice(end - step, end)
        with np.errstate(all="ignore"):
            r.update(
                true_hr=float(np.nanmean(truth["hr"][sl])) if np.any(~np.isnan(truth["hr"][sl])) else np.nan,
                true_br=float(np.nanmean(truth["br"][sl])) if np.any(~np.isnan(truth["br"][sl])) else np.nan,
                true_hr_now=float(np.nanmean(truth["hr"][last])) if np.any(~np.isnan(truth["hr"][last])) else np.nan,
                motion_in_window=bool(truth["motion"][sl].any()),
                apnea_now=bool((truth["breathing"][last] == 0).all() and truth["present"][last].all()),
                breath_pause_in_window=bool((truth["breathing"][sl] == 0).any()),
                present=bool(truth["present"][last].all()),
                multi_now=bool(truth["multi_person"][last].all()),
            )
        rows.append(r)
    df = pd.DataFrame(rows)
    df["hr_err"] = df["hr"].astype(float) - df["true_hr"]
    df["br_err"] = df["br"].astype(float) - df["true_br"]
    return df, debug


def accuracy(df: pd.DataFrame, col: str = "hr", tol: float = 5.0) -> dict:
    """MAE / RMSE / within-tolerance / coverage over windows with a reported value."""
    err = df[f"{col}_err"].dropna()
    n_total = len(df)
    if len(err) == 0:
        return {"mae": np.nan, "rmse": np.nan, f"within_{tol:g}": np.nan, "coverage": 0.0, "n": 0}
    return {
        "mae": float(err.abs().mean()),
        "rmse": float(np.sqrt((err ** 2).mean())),
        f"within_{tol:g}": float((err.abs() <= tol).mean()),
        "coverage": len(err) / n_total,
        "n": int(len(err)),
    }
