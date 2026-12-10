"""Signal-conditioning blocks of the CSI pipeline (all vectorised over streams).

Arrays are shaped ``(n_samples, n_streams)``; filtering is along axis 0.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import butter, decimate, savgol_filter, sosfiltfilt

MAD_TO_SIGMA = 1.4826


def hampel(x: np.ndarray, window: int = 15, n_sigmas: float = 3.0) -> tuple[np.ndarray, np.ndarray]:
    """Hampel outlier filter.

    A sample is an outlier if it is more than ``n_sigmas`` robust standard
    deviations (1.4826 x median absolute deviation) away from the median of a
    sliding window; outliers are replaced by that median.
    Returns the cleaned signal and the boolean outlier mask.
    """
    med = median_filter(x, size=(window, 1), mode="nearest")
    dev = np.abs(x - med)
    mad = median_filter(dev, size=(window, 1), mode="nearest")
    floor = 1e-6 + 1e-3 * np.median(np.abs(x), axis=0, keepdims=True)
    mask = dev > n_sigmas * np.maximum(MAD_TO_SIGMA * mad, floor)
    return np.where(mask, med, x), mask


def smooth(x: np.ndarray, window: int = 21, order: int = 3) -> np.ndarray:
    """Savitzky-Golay smoothing: removes high-frequency noise but keeps peak shape."""
    window = min(window, (x.shape[0] // 2) * 2 - 1)
    return savgol_filter(x, window, order, axis=0)


@lru_cache(maxsize=32)
def _sos(kind: str, f1: float, f2: float | None, fs: float, order: int):
    if kind == "band":
        return butter(order, [f1, f2], btype="bandpass", fs=fs, output="sos")
    return butter(order, f1, btype=kind, fs=fs, output="sos")


def bandpass(x: np.ndarray, band: tuple[float, float], fs: float, order: int = 4) -> np.ndarray:
    """Zero-phase Butterworth band-pass filter."""
    return sosfiltfilt(_sos("band", float(band[0]), float(band[1]), float(fs), order), x, axis=0)


def highpass(x: np.ndarray, fc: float, fs: float, order: int = 4) -> np.ndarray:
    return sosfiltfilt(_sos("high", float(fc), None, float(fs), order), x, axis=0)


def lowpass(x: np.ndarray, fc: float, fs: float, order: int = 4) -> np.ndarray:
    return sosfiltfilt(_sos("low", float(fc), None, float(fs), order), x, axis=0)


def downsample(x: np.ndarray, factor: int) -> np.ndarray:
    """Anti-aliased, zero-phase decimation (100 Hz -> 20 Hz)."""
    if factor <= 1:
        return x
    return decimate(x, factor, ftype="fir", axis=0, zero_phase=True)


def sanitize_phase(csi: np.ndarray, subcarrier_idx: np.ndarray) -> np.ndarray:
    """Remove the random per-packet phase offset (CFO) and slope (STO).

    The raw ESP32 phase is ``phi_k + a + b*k`` with random ``a, b`` per packet.
    Unwrapping across subcarriers and subtracting the least-squares line in
    ``k`` removes ``a + b*k`` and keeps the chest-induced phase variation.
    """
    ph = np.unwrap(np.angle(csi), axis=1)
    k = subcarrier_idx.astype(float)
    kc = k - k.mean()
    slope = (ph * kc[None, :]).sum(1) / (kc ** 2).sum()
    offset = ph.mean(1)
    resid = ph - offset[:, None] - slope[:, None] * kc[None, :]
    return np.unwrap(resid, axis=0)


def cancel_breathing(x: np.ndarray, breath_ref: np.ndarray, fs: float, f_breath: float,
                     n_harmonics: int = 8, return_linearity: bool = False):
    """Remove the breathing fundamental and all its harmonics from every stream.

    CSI amplitude is a *non-linear* function of chest position, so a 15 /min
    breathing pattern also appears at 30, 45, 60, 75 ... /min - right inside
    the heart-rate band and ~10x stronger than the heartbeat.  We track the
    instantaneous breathing phase theta(t) (Hilbert transform of the
    narrow-band breathing reference) and least-squares fit
    ``sum_n a_n cos(n theta) + b_n sin(n theta)`` to every stream; subtracting
    the fit cancels the whole harmonic series even when the breathing rate
    drifts, leaving the heartbeat.
    """
    from scipy.signal import hilbert

    if not np.isfinite(f_breath) or f_breath <= 0:
        return (x, np.ones(x.shape[1]), np.zeros(x.shape[1])) if return_linearity else x
    lo, hi = max(0.05, f_breath - 0.08), min(fs / 2 * 0.9, f_breath + 0.08)
    nb = sosfiltfilt(_sos("band", float(lo), float(hi), float(fs), 2), breath_ref)
    theta = np.unwrap(np.angle(hilbert(nb)))
    n = len(theta)
    cols = [np.ones(n), np.linspace(-1, 1, n)]
    for k in range(1, n_harmonics + 1):
        cols += [np.cos(k * theta), np.sin(k * theta)]
    basis = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(basis, x, rcond=None)
    resid = x - basis @ coef
    if not return_linearity:
        return resid
    # breathing linearity of every stream: energy of the fundamental vs harmonics.
    # A stream whose CSI responds linearly to breathing (quadrature operating
    # point) also responds linearly to the heartbeat, so the heart line is not
    # smeared into side-bands - these are the best streams for heart rate.
    power = coef[2::2] ** 2 + coef[3::2] ** 2          # (n_harmonics, n_streams)
    fund = power[0]
    linearity = fund / (power.sum(axis=0) + 1e-20)
    return resid, linearity, fund


def noise_density(x: np.ndarray, fs: float, f_noise: float = 5.0) -> np.ndarray:
    """Estimate white-noise power spectral density per stream (units^2 / Hz).

    Vital signs are below 3 Hz, so everything above ``f_noise`` is noise.
    """
    hp = highpass(x, f_noise, fs)
    edge = int(fs)  # skip filter edge effects
    var = hp[edge:-edge].var(axis=0) if hp.shape[0] > 3 * edge else hp.var(axis=0)
    return np.maximum(var / (fs / 2 - f_noise), 1e-12)
