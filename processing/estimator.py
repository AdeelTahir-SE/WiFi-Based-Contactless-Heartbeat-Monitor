"""Vital-sign estimation pipeline (proposal section 4, steps 1-7).

    CSI window (20 s x 52 subcarriers, 100 Hz)
      1. amplitude + sanitised phase streams
      2. Hampel outlier removal
      3. Savitzky-Golay smoothing, noise whitening, decimation to 20 Hz
      -  motion gating (suspend estimation during large movements)
      4. adaptive subcarrier selection (variance / periodicity ranking + PCA)
      5. band-pass 0.1-0.5 Hz (breathing) and 0.7-2.5 Hz (heartbeat)
      6. FFT peak (+ parabolic interpolation) -> breaths/min and BPM
         breathing harmonics are suppressed before searching the heart peak
      7. confidence score, status (OK / MOTION / APNEA / MULTI_PERSON / NO_PERSON)
"""
from __future__ import annotations

import time
from collections import deque

import numpy as np

from . import filters as F
from .motion_gate import MotionGate
from .subcarrier_select import pca_fuse, rank_by_linearity, rank_by_periodicity, rank_by_variance

OK, MOTION, APNEA, MULTI, NO_PERSON, WARMUP = "OK", "MOTION", "APNEA", "MULTI_PERSON", "NO_PERSON", "WARMUP"


def power_spectrum(x: np.ndarray, fs: float, nfft: int = 4096) -> tuple[np.ndarray, np.ndarray]:
    """Hann-windowed, zero-padded power spectrum along axis 0."""
    x = x - x.mean(axis=0)
    w = np.hanning(x.shape[0])
    w = w[:, None] if x.ndim == 2 else w
    spec = np.abs(np.fft.rfft(x * w, n=nfft, axis=0)) ** 2
    return np.fft.rfftfreq(nfft, 1 / fs), spec


def find_peak(freqs: np.ndarray, power: np.ndarray, band, half_width: float,
              interior_only: bool = True) -> tuple[float, float]:
    """Dominant frequency in ``band`` and spectral concentration around it.

    Quality = power within +-half_width of the peak / total power in the band.
    The peak position is refined with parabolic interpolation.
    """
    m = (freqs >= band[0]) & (freqs <= band[1])
    f, p = freqs[m], power[m]
    if p.sum() <= 0 or len(p) < 3:
        return float("nan"), 0.0
    # only genuine (interior) local maxima count: energy piling up at a band
    # edge is leakage from outside the band (e.g. a breathing harmonic)
    interior = np.flatnonzero((p[1:-1] >= p[:-2]) & (p[1:-1] >= p[2:])) + 1
    if not interior_only:
        interior = np.arange(len(p))
    if len(interior) == 0:
        return float(f[int(np.argmax(p))]), 0.0
    i = int(interior[np.argmax(p[interior])])
    f_peak = f[i]
    if 0 < i < len(p) - 1:
        a, b, c = np.log(p[i - 1] + 1e-20), np.log(p[i] + 1e-20), np.log(p[i + 1] + 1e-20)
        denom = a - 2 * b + c
        if denom != 0:
            f_peak = f[i] + 0.5 * (a - c) / denom * (f[1] - f[0])
    q = p[np.abs(f - f_peak) <= half_width].sum() / p.sum()
    return float(f_peak), float(q)


def harmonic_notch(freqs: np.ndarray, f_breath: float, orders=(2, 3, 4, 5), width: float = 0.04,
                   depth: float = 0.9) -> np.ndarray:
    """Spectral weights that attenuate breathing harmonics n*f_b.

    Breathing moves the chest ~20x more than the heartbeat; the non-linear
    CSI response creates harmonics of the breathing rate that can fall inside
    the heart-rate band and would otherwise be mistaken for the heartbeat.
    """
    w = np.ones_like(freqs)
    if not np.isfinite(f_breath) or f_breath <= 0:
        return w
    for n in orders:
        w *= 1 - depth * np.exp(-0.5 * ((freqs - n * f_breath) / width) ** 2)
    return w


def confidence_from_quality(q: float, lo: float, hi: float) -> float:
    return float(np.clip((q - lo) / (hi - lo), 0.0, 1.0))


class VitalSignEstimator:
    """Stateful estimator: call :meth:`process` once per step with the latest window."""

    def __init__(self, cfg: dict, subcarrier_idx: np.ndarray | None = None):
        p = cfg["processing"]
        self.p = p
        self.fs = float(cfg["sensing"]["sample_rate_hz"])
        self.dec = int(p["decimate_factor"])
        self.fs2 = self.fs / self.dec
        self.k = int(p["top_k_streams"])
        self.br_band = tuple(p["br_band_hz"])
        self.hr_band = tuple(p["hr_band_hz"])
        self.subcarrier_idx = subcarrier_idx
        self.gate = MotionGate(float(p["motion_threshold"]))
        self.hr_hist: deque = deque(maxlen=int(p["smoothing"]))
        self.br_hist: deque = deque(maxlen=int(p["smoothing"]))
        self.last_breath_t: float | None = None
        self.multi_count = 0
        self.breath_streak = 0
        self.hr_spec_track: np.ndarray | None = None
        self.last_debug: dict = {}

    # ------------------------------------------------------------------
    def _streams(self, csi: np.ndarray) -> tuple[np.ndarray, list[str]]:
        idx = self.subcarrier_idx if self.subcarrier_idx is not None else np.arange(csi.shape[1])
        amp = np.abs(csi)
        names = [f"A{k:+d}" for k in idx]
        if self.p.get("use_phase", True):
            ph = F.sanitize_phase(csi, idx)
            return np.hstack([amp, ph]), names + [f"P{k:+d}" for k in idx]
        return amp, names

    # ------------------------------------------------------------------
    def process(self, csi: np.ndarray, t_end: float, keep_debug: bool = False) -> dict:
        t_start = time.perf_counter()
        p = self.p
        x, names = self._streams(csi)

        # 2. outliers  3. noise floor, smoothing, whitening, decimation
        x_h, outliers = F.hampel(x, int(p["hampel_window"]), float(p["hampel_sigmas"]))
        dens = F.noise_density(x_h, self.fs)
        x_s = F.smooth(x_h, int(p["savgol_window"]), int(p["savgol_order"]))
        z = (x_s - x_s.mean(axis=0)) / np.sqrt(dens)
        zd = F.downsample(z, self.dec)
        fs2 = self.fs2

        # motion gating
        motion, motion_index, _ = self.gate.update(zd, fs2)

        # 4-6  breathing
        b = F.bandpass(zd, self.br_band, fs2)
        mode = p.get("selection", "adaptive")          # adaptive | fixed | all  (ablation)
        if mode == "fixed":
            fixed = [names.index(f"A{int(p.get('fixed_subcarrier', 10)):+d}")]
            sel_br = np.array(fixed)
        elif mode == "all":
            sel_br = np.arange(b.shape[1])
        else:
            sel_br = rank_by_variance(b, self.k)
        pc_br, ev_br = pca_fuse(b, sel_br)
        freqs, spec_br = power_spectrum(pc_br, fs2)
        f_br, q_br = find_peak(freqs, spec_br, self.br_band, 0.05)

        # breathing presence in the most recent apnea window
        n_last = int(float(p.get("apnea_window_s", 10)) * fs2)
        bw = self.br_band[1] - self.br_band[0]
        breathing_snr = float(b[-n_last:, sel_br].var(axis=0).mean() / bw)
        breathing_now = breathing_snr > float(p["breathing_snr_threshold"])

        # multi-person: a second, non-harmonic breathing rhythm.  Every stream that
        # carries breathing contributes its normalised spectrum, so subcarriers on
        # which the second person dominates are not out-voted by the first person.
        stream_snr = b.var(axis=0) / bw
        breathing_streams = np.flatnonzero(stream_snr > float(p["breathing_snr_threshold"]))
        if len(breathing_streams) == 0:
            breathing_streams = sel_br
        _, sp_all = power_spectrum(b[:, breathing_streams], fs2)
        mean_sp = (sp_all / (sp_all.max(axis=0, keepdims=True) + 1e-20)).mean(axis=1)
        second_ratio = self._second_breather_ratio(freqs, mean_sp)
        multi_now = breathing_now and second_ratio >= float(p["multi_person_ratio"])
        self.multi_count = self.multi_count + 1 if multi_now else 0

        # 4-6  heartbeat (with breathing-harmonic suppression)
        breathing_any = breathing_snr > float(p["breathing_snr_threshold"]) or q_br > 0.5
        zc, linearity, fund = F.cancel_breathing(zd, pc_br, fs2, f_br if breathing_any else float("nan"),
                                                 return_linearity=True)
        if not p.get("hr_cancel_breathing", True):     # ablation switch
            zc = zd
        h = F.bandpass(zc, self.hr_band, fs2)
        _, sp_h = power_spectrum(h, fs2)
        w = harmonic_notch(freqs, f_br if breathing_any else float("nan"), depth=0.5)
        band_m = (freqs >= self.hr_band[0]) & (freqs <= self.hr_band[1])
        if mode in ("fixed", "all"):
            sel_hr = sel_br
        elif breathing_any:
            sel_hr = rank_by_linearity(fund, linearity, self.k)
        else:
            sel_hr = rank_by_periodicity((sp_h * w[:, None])[band_m], self.k)
        pc_hr, ev_hr = pca_fuse(h, sel_hr)
        if p.get("hr_fusion", "average") == "pca":
            _, spec_hr = power_spectrum(pc_hr, fs2)
        else:
            # incoherent fusion: average of the selected streams' normalised spectra
            # (robust to the different sign / gain of the heartbeat on each subcarrier)
            sp_sel = sp_h[:, sel_hr]
            spec_hr = (sp_sel / (sp_sel[band_m].sum(axis=0, keepdims=True) + 1e-20)).mean(axis=1)
        spec_hr = spec_hr / (spec_hr[band_m].sum() + 1e-20)
        # temporal spectral tracking: heart rate changes slowly, noise does not
        # repeat -> exponential averaging of successive spectra raises the SNR
        alpha = float(p.get("hr_tracking", 0.0))
        if alpha > 0 and self.hr_spec_track is not None and not (motion and p.get("motion_gating", True)):
            self.hr_spec_track = alpha * self.hr_spec_track + (1 - alpha) * spec_hr
        else:
            self.hr_spec_track = spec_hr
        spec_hr_w = self.hr_spec_track * w
        f_hr, q_hr = find_peak(freqs, spec_hr_w, self.hr_band, 0.1, bool(p.get("edge_reject", True)))

        hr_raw = f_hr * 60.0
        br_raw = f_br * 60.0
        hr_conf = confidence_from_quality(q_hr, 0.15, 0.55)
        br_conf = confidence_from_quality(q_br, 0.35, 0.85)

        # 7. status decision
        gating = bool(p.get("motion_gating", True))
        apnea_dur = 0.0
        self.breath_streak = self.breath_streak + 1 if breathing_now else 0
        if motion and gating:
            status = MOTION
            self.last_breath_t = None          # person moved (maybe left): re-learn presence
        elif breathing_now and self.last_breath_t is None and self.breath_streak < int(p.get("presence_confirm", 5)):
            status = WARMUP                     # breathing seen, presence not yet confirmed
        elif breathing_now:
            self.last_breath_t = t_end
            status = MULTI if self.multi_count >= int(p.get("multi_person_persist", 8)) else OK
        elif self.last_breath_t is not None and t_end - self.last_breath_t <= float(p["presence_timeout_s"]):
            status = APNEA
            apnea_dur = t_end - self.last_breath_t + n_last / fs2
        else:
            status = NO_PERSON

        hr = br = None
        if status in (OK, APNEA) or (status == MOTION and not gating):
            self.hr_hist.append(hr_raw)
            hr = float(np.median(self.hr_hist))
        else:
            self.hr_hist.clear()
        if status == OK or (status == MOTION and not gating):
            self.br_hist.append(br_raw)
            br = float(np.median(self.br_hist))
        elif status == APNEA:
            br = 0.0
            self.br_hist.clear()
        else:
            self.br_hist.clear()
        if status in (MOTION, NO_PERSON, MULTI, WARMUP):
            hr_conf_pub, br_conf_pub = 0.0, 0.0
        else:
            hr_conf_pub, br_conf_pub = hr_conf, (br_conf if status == OK else 0.0)

        out = {
            "ts": t_end,
            "status": status,
            "hr": None if hr is None else round(hr, 1),
            "br": None if br is None else round(br, 1),
            "confidence": round(hr_conf_pub, 3),
            "br_confidence": round(br_conf_pub, 3),
            "hr_raw": round(hr_raw, 2),
            "br_raw": round(br_raw, 2),
            "motion_index": round(motion_index, 2),
            "breathing_snr": round(breathing_snr, 1),
            "second_breather": round(second_ratio, 3),
            "apnea_s": round(apnea_dur, 1),
            "pca_var_br": round(ev_br, 3),
            "pca_var_hr": round(ev_hr, 3),
            "selected_br": [names[i] for i in sel_br[:5]],
            "selected_hr": [names[i] for i in sel_hr[:5]],
            "outlier_rate": round(float(outliers.mean()), 4),
            "proc_ms": round((time.perf_counter() - t_start) * 1000, 1),
        }
        if keep_debug:
            self.last_debug = dict(
                raw=x, hampel=x_h, smooth=x_s, z=zd, fs2=fs2, freqs=freqs,
                b=b, h=h, sel_br=sel_br, sel_hr=sel_hr, pc_br=pc_br, pc_hr=pc_hr,
                spec_br=spec_br, spec_hr=spec_hr, spec_hr_w=spec_hr_w, notch=w, names=names,
            )
        return out

    # ------------------------------------------------------------------
    def _second_breather_ratio(self, freqs: np.ndarray, sp: np.ndarray) -> float:
        """Height of the strongest non-harmonic secondary breathing peak (0..1)."""
        from scipy.signal import find_peaks

        m = (freqs >= self.br_band[0]) & (freqs <= self.br_band[1])
        f, s = freqs[m], sp[m]
        pk, _ = find_peaks(s)
        if len(pk) < 2:
            return 0.0
        order = pk[np.argsort(s[pk])[::-1]]
        f1, p1 = f[order[0]], s[order[0]]
        for j in order[1:]:
            f2 = f[j]
            harmonic = abs(f2 - 2 * f1) < 0.04 or abs(f1 - 2 * f2) < 0.04
            if abs(f2 - f1) > 0.06 and not harmonic:
                return float(s[j] / p1)
        return 0.0
