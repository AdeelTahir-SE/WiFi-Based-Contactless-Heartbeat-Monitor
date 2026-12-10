"""Figures for the project report (saved as PNG in evaluation/results/figures)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluation.harness import run_scenario  # noqa: E402
from processing import filters as F  # noqa: E402
from processing.estimator import power_spectrum  # noqa: E402

plt.rcParams.update({"figure.dpi": 130, "axes.grid": True, "grid.alpha": 0.3, "font.size": 9,
                     "axes.spines.top": False, "axes.spines.right": False})
C_HR, C_BR, C_REF, C_GREY = "#d62728", "#1f77b4", "#555555", "#9aa5b1"
STATUS_COLOR = {"MOTION": "#ff9f1c", "APNEA": "#e63946", "MULTI_PERSON": "#9b5de5", "NO_PERSON": "#adb5bd",
                "WARMUP": "#dee2e6"}


def _save(fig, out: Path, name: str):
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / name, bbox_inches="tight")
    plt.close(fig)
    print("  saved", name)


def _shade_status(ax, df):
    for st, col in STATUS_COLOR.items():
        for t in df.ts[df.status == st]:
            ax.axvspan(t - 0.5, t + 0.5, color=col, alpha=0.25, lw=0)


# ----------------------------------------------------------------------
def fig_architecture(out):
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.axis("off")
    boxes = [
        (0.02, "Sensing layer\n(simulated)", "ESP32 Tx  ->  person  ->\nESP32 Rx (CSI 100 Hz,\n52 subcarriers, int8)\n+ reference oximeter", "#e3f2fd"),
        (0.27, "Processing layer\n(edge gateway)", "Hampel -> Savitzky-Golay\n-> motion gate -> PCA\nsubcarrier selection ->\nband-pass -> FFT", "#e8f5e9"),
        (0.52, "Communication\nlayer", "MQTT broker\ntopics: csi / vitals /\nalerts / preview /\ncontrol  (+ThingSpeak)", "#fff3e0"),
        (0.77, "Application\nlayer", "Streamlit dashboard\nalert engine\nlog + e-mail\nnotifications", "#fce4ec"),
    ]
    for x, title, body, col in boxes:
        ax.add_patch(plt.Rectangle((x, 0.08), 0.21, 0.8, fc=col, ec="#333", lw=1.2))
        ax.text(x + 0.105, 0.78, title, ha="center", va="center", fontsize=10, weight="bold")
        ax.text(x + 0.105, 0.40, body, ha="center", va="center", fontsize=8.5)
    for x in (0.23, 0.48, 0.73):
        ax.annotate("", xy=(x + 0.04, 0.48), xytext=(x, 0.48), arrowprops=dict(arrowstyle="->", lw=2))
    ax.text(0.5, 0.0, "MQTT control topic: dashboard -> sensing node (scenario / SNR)", ha="center", fontsize=8, style="italic")
    _save(fig, out, "fig01_architecture.png")


def fig_pipeline(out):
    df, d = run_scenario("normal", 61, seed=1, keep_debug_at=60.0)
    t = np.arange(d["raw"].shape[0]) / 100.0
    td = np.arange(d["z"].shape[0]) / d["fs2"]
    sc = list(d["sel_br"][:3])
    fig, axs = plt.subplots(4, 1, figsize=(9, 8), sharex=True)
    for i in sc:
        axs[0].plot(t, d["raw"][:, i], lw=0.6, label=d["names"][i])
    axs[0].set_title("(a) Raw CSI amplitude of three selected subcarriers (100 Hz, with noise and outliers)")
    axs[0].legend(loc="upper right", fontsize=7)
    for i in sc:
        axs[1].plot(t, d["smooth"][:, i], lw=0.9)
    axs[1].set_title("(b) After Hampel outlier removal + Savitzky-Golay smoothing")
    axs[2].plot(td, d["pc_br"], color=C_BR)
    axs[2].set_title(f"(c) Breathing waveform: 0.1-0.5 Hz band-pass + PCA of top-{len(d['sel_br'])} streams "
                     f"-> {d['result']['br_raw']:.1f} /min (true {np.nanmean(d['truth']['br']):.1f})")
    axs[3].plot(td, d["pc_hr"], color=C_HR)
    axs[3].set_title(f"(d) Heartbeat waveform after breathing-harmonic cancellation, 0.7-2.5 Hz "
                     f"-> {d['result']['hr_raw']:.1f} BPM (true {np.nanmean(d['truth']['hr']):.1f})")
    axs[3].set_xlabel("time in window (s)")
    _save(fig, out, "fig02_pipeline_stages.png")
    return d


def fig_spectra(out, d):
    f = d["freqs"]
    fb = d["result"]["br_raw"] / 60
    hr_true = np.nanmean(d["truth"]["hr"])
    h_raw = F.bandpass(d["z"], (0.7, 2.5), d["fs2"])
    zc = F.cancel_breathing(d["z"], d["pc_br"], d["fs2"], fb)
    h_c = F.bandpass(zc, (0.7, 2.5), d["fs2"])
    sel = d["sel_hr"]
    _, s_raw = power_spectrum(h_raw[:, sel], d["fs2"])
    _, s_c = power_spectrum(h_c[:, sel], d["fs2"])
    m = (f > 0.05) & (f < 2.6)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    axs[0].plot(f[m] * 60, d["spec_br"][m] / d["spec_br"][m].max(), color=C_BR)
    axs[0].axvline(np.nanmean(d["truth"]["br"]), color=C_REF, ls="--", label="reference")
    axs[0].set_xlim(0, 40); axs[0].set_title("Breathing spectrum"); axs[0].set_xlabel("breaths / min"); axs[0].legend()
    a = s_raw.mean(1)[m]; b = s_c.mean(1)[m]
    axs[1].plot(f[m] * 60, a / a.max(), color=C_GREY, label="before cancellation")
    axs[1].plot(f[m] * 60, b / a.max(), color=C_HR, label="after harmonic cancellation")
    for n in range(2, 9):
        if 42 < n * fb * 60 < 150:
            axs[1].axvline(n * fb * 60, color=C_BR, ls=":", lw=0.8)
    axs[1].axvline(hr_true, color=C_REF, ls="--", label="reference HR")
    axs[1].set_xlim(40, 150); axs[1].set_xlabel("beats / min")
    axs[1].set_title("Heart-rate band (dotted = breathing harmonics)"); axs[1].legend(fontsize=7)
    _save(fig, out, "fig03_spectra.png")


def fig_subcarriers(out, d):
    b = d["b"]
    var = b.var(0)
    _, lin, fund = F.cancel_breathing(d["z"], d["pc_br"], d["fs2"], d["result"]["br_raw"] / 60, return_linearity=True)
    names = d["names"]
    idx = [int(n[1:]) for n in names]
    fig, ax = plt.subplots(figsize=(10, 3.4))
    cols = [C_BR if i in d["sel_br"] else C_GREY for i in range(len(names))]
    ax.bar(idx, var / var.max(), color=cols, label="breathing sensitivity (variance)")
    ax.plot(idx, lin, "o-", color=C_HR, ms=3, lw=0.8, label="linearity of response (HR ranking)")
    for i in d["sel_hr"]:
        ax.plot(idx[i], lin[i], "o", ms=8, mfc="none", mec="k")
    ax.set_xlabel("subcarrier index"); ax.set_ylabel("normalised")
    ax.set_title("Adaptive subcarrier selection: blue = selected for breathing, circled = selected for heart rate")
    ax.legend(fontsize=7, loc="upper right")
    _save(fig, out, "fig04_subcarrier_selection.png")


def fig_timeline(out):
    df, _ = run_scenario("demo", 330, seed=3)
    fig, axs = plt.subplots(3, 1, figsize=(10, 7), sharex=True, gridspec_kw=dict(height_ratios=[2, 1.5, 1]))
    axs[0].plot(df.ts, df.true_hr_now, color=C_REF, ls="--", lw=1, label="reference HR")
    sc = axs[0].scatter(df.ts, df.hr, c=df.confidence, cmap="RdYlGn", vmin=0, vmax=1, s=9, label="WiFi HR")
    axs[0].axhline(50, color="r", lw=0.6, ls=":"); axs[0].axhline(120, color="r", lw=0.6, ls=":")
    axs[0].set_ylabel("BPM"); axs[0].legend(loc="upper right", fontsize=7)
    axs[0].set_title("Demo scenario: normal -> tachycardia -> motion -> apnea -> bradycardia")
    fig.colorbar(sc, ax=list(axs), pad=0.01, shrink=0.5, anchor=(0, 1), label="HR confidence")
    axs[1].plot(df.ts, df.true_br, color=C_REF, ls="--", lw=1, label="reference BR (window mean)")
    axs[1].plot(df.ts, df.br, color=C_BR, label="WiFi BR")
    axs[1].set_ylabel("breaths/min"); axs[1].legend(loc="upper right", fontsize=7)
    axs[2].fill_between(df.ts, df.confidence, color="#2ca02c", alpha=0.6)
    axs[2].set_ylabel("confidence"); axs[2].set_xlabel("time (s)")
    for ax in axs:
        _shade_status(ax, df)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.4) for c in STATUS_COLOR.values()]
    axs[2].legend(handles, STATUS_COLOR.keys(), ncol=5, fontsize=7, loc="lower left")
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "fig05_demo_timeline.png", bbox_inches="tight")   # no tight_layout (shared colorbar)
    plt.close(fig)
    print("  saved fig05_demo_timeline.png")


def fig_bland_altman(out, res):
    w = pd.read_csv(res / "e1_windows.csv")
    w = w[w.hr.notna() & w.true_hr.notna() & (w.status == "OK")]
    hc = w[w.confidence >= 0.3]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8))
    mean = (hc.hr + hc.true_hr) / 2
    diff = hc.hr - hc.true_hr
    md, sd = diff.mean(), diff.std()
    axs[0].scatter(mean, diff, s=4, alpha=0.35, color=C_HR)
    for y, ls in ((md, "-"), (md + 1.96 * sd, "--"), (md - 1.96 * sd, "--")):
        axs[0].axhline(y, color="k", ls=ls, lw=0.8)
    axs[0].set_title(f"Bland-Altman (confidence >= 0.3): bias {md:+.2f}, LoA ±{1.96 * sd:.1f} BPM")
    axs[0].set_xlabel("mean of WiFi and reference (BPM)"); axs[0].set_ylabel("WiFi - reference (BPM)")
    axs[1].scatter(w.true_hr, w.hr, s=4, alpha=0.3, c=w.confidence, cmap="RdYlGn", vmin=0, vmax=1)
    lim = [40, 150]
    axs[1].plot(lim, lim, "k--", lw=0.8)
    axs[1].set_xlim(lim); axs[1].set_ylim(lim)
    axs[1].set_xlabel("reference HR (BPM)"); axs[1].set_ylabel("WiFi HR (BPM)")
    axs[1].set_title("All reported windows (colour = confidence)")
    _save(fig, out, "fig06_bland_altman.png")


def fig_accuracy(out, res):
    e1 = pd.read_csv(res / "e1_accuracy.csv")
    e1 = e1[e1.scenario != "ALL"]
    x = np.arange(len(e1))
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    axs[0].bar(x - 0.2, e1.hr_mae, 0.4, color=C_GREY, label="all readings")
    axs[0].bar(x + 0.2, e1.hr_mae_conf, 0.4, color=C_HR, label="confidence >= 0.3")
    axs[0].set_xticks(x, e1.scenario, rotation=20); axs[0].set_ylabel("HR MAE (BPM)"); axs[0].legend(fontsize=7)
    axs[0].set_title("Heart-rate error per scenario")
    axs[1].bar(x, e1.br_mae, color=C_BR)
    axs[1].set_xticks(x, e1.scenario, rotation=20); axs[1].set_ylabel("BR MAE (breaths/min)")
    axs[1].set_title("Breathing-rate error per scenario")
    _save(fig, out, "fig07_accuracy_per_scenario.png")


def fig_sweeps(out, res):
    e2 = pd.read_csv(res / "e2_snr.csv"); e3 = pd.read_csv(res / "e3_distance.csv")
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    for ax, d, xcol, xl in ((axs[0], e2, "snr_db", "receiver SNR (dB)"), (axs[1], e3, "distance_m", "person distance (m)")):
        ax.plot(d[xcol], d.hr_mae, "o-", color=C_HR, label="HR MAE (BPM)")
        ax.plot(d[xcol], d.br_mae, "s-", color=C_BR, label="BR MAE (/min)")
        ax2 = ax.twinx()
        ax2.plot(d[xcol], 100 * d.hr_within5, "^--", color="#2ca02c", label="HR within ±5 BPM (%)")
        ax2.set_ylim(0, 105); ax2.set_ylabel("% within ±5 BPM"); ax2.grid(False)
        ax.set_xlabel(xl); ax.set_ylabel("mean absolute error")
        h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper center")
    axs[0].set_title("Robustness vs SNR"); axs[1].set_title("Robustness vs distance")
    _save(fig, out, "fig08_snr_distance.png")


def fig_ablation(out, res):
    e4 = pd.read_csv(res / "e4_ablation.csv")
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    cols = [C_HR] + [C_GREY] * (len(e4) - 1)
    axs[0].barh(e4.variant, e4.hr_mae, color=cols); axs[0].invert_yaxis()
    axs[0].set_xlabel("HR MAE (BPM)  - lower is better"); axs[0].set_title("Ablation over 10 random rooms")
    axs[1].barh(e4.variant, 100 * e4.hr_within5, color=cols); axs[1].invert_yaxis()
    axs[1].set_xlabel("% readings within ±5 BPM - higher is better"); axs[1].set_yticklabels([])
    for ax, col in ((axs[0], e4.hr_mae), (axs[1], 100 * e4.hr_within5)):
        for i, v in enumerate(col):
            ax.text(v, i, f" {v:.1f}", va="center", fontsize=7)
    _save(fig, out, "fig09_ablation.png")


def fig_motion(out, res):
    w = pd.read_csv(res / "e5_windows.csv")
    fig, axs = plt.subplots(2, 1, figsize=(10, 5), sharex=True)
    for ax, gate in zip(axs, (False, True)):
        d = w[(w.tag == gate) & (w.seed == 0)]
        ax.plot(d.ts, d.true_hr_now, color=C_REF, ls="--", lw=1, label="reference HR")
        ax.plot(d.ts, d.hr, ".", color=C_HR, ms=4, label="WiFi HR")
        for t in d.ts[d.motion_in_window]:
            ax.axvspan(t - 0.5, t + 0.5, color=STATUS_COLOR["MOTION"], alpha=0.15, lw=0)
        ax.set_ylim(30, 160); ax.set_ylabel("BPM")
        ax.set_title(f"Motion-aware gating {'ON: estimation suspended during movement' if gate else 'OFF: wrong values reported'}")
        ax.legend(loc="upper right", fontsize=7)
    axs[1].set_xlabel("time (s)  (orange = window contains body movement)")
    _save(fig, out, "fig10_motion_gating.png")


def fig_confidence(out, res):
    e8 = pd.read_csv(res / "e8_confidence.csv")
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.bar(e8["bin"].astype(str), e8.hr_mae, color=C_HR)
    ax.set_xlabel("confidence score"); ax.set_ylabel("HR MAE (BPM)")
    ax2 = ax.twinx(); ax2.plot(e8["bin"].astype(str), 100 * e8.within5, "ko-"); ax2.set_ylabel("% within ±5 BPM")
    ax2.set_ylim(0, 105); ax2.grid(False)
    ax.set_title("Confidence score is informative: higher score -> lower error")
    ax.tick_params(axis="x", rotation=20)
    _save(fig, out, "fig11_confidence_calibration.png")


def fig_latency(out, res):
    p = res / "e7_latency.json"
    if not p.exists():
        return
    e7 = json.loads(p.read_text())
    if not e7.get("samples"):
        return
    labels = ["processing\n(per window)", "ESP32 -> gateway\n-> published", "end-to-end\n(to dashboard)"]
    vals = [e7["proc_ms_mean"], e7["gateway_ms_mean"], e7["end_to_end_ms_mean"]]
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.bar(labels, vals, color=["#8ecae6", "#219ebc", "#023047"])
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:.0f} ms", ha="center", va="bottom")
    ax.set_ylabel("milliseconds"); ax.set_title(f"Latency (mean of {e7['samples']} live MQTT readings)")
    _save(fig, out, "fig12_latency.png")


def make_all(res: Path):
    out = res / "figures"
    fig_architecture(out)
    d = fig_pipeline(out)
    fig_spectra(out, d)
    fig_subcarriers(out, d)
    fig_timeline(out)
    if (res / "e1_windows.csv").exists():
        fig_bland_altman(out, res)
        fig_accuracy(out, res)
    if (res / "e2_snr.csv").exists():
        fig_sweeps(out, res)
    if (res / "e4_ablation.csv").exists():
        fig_ablation(out, res)
    if (res / "e5_windows.csv").exists():
        fig_motion(out, res)
    if (res / "e8_confidence.csv").exists():
        fig_confidence(out, res)
    fig_latency(out, res)


if __name__ == "__main__":
    make_all(ROOT / "evaluation" / "results")
