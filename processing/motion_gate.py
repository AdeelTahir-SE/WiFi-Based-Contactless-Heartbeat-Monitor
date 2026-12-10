"""Motion-aware gating.

Breathing and heartbeat move the chest slowly (< 2.5 Hz, mm scale).  Turning
over or walking moves the body by centimetres, which makes the CSI change many
times faster.  We measure the RMS *rate of change* of the 0.5-8 Hz CSI signal in
1-second segments and compare it with a learned quiet baseline.  If any segment
of the analysis window exceeds ``threshold`` x baseline the window is marked as
MOTION and vital-sign estimation is suspended instead of reporting wrong values.
"""
from __future__ import annotations

import numpy as np

from .filters import bandpass


class MotionGate:
    def __init__(self, threshold: float = 3.5, ema: float = 0.05, band=(0.5, 8.0)):
        self.threshold = threshold
        self.band = tuple(band)
        self.ema = ema
        self.baseline: float | None = None

    def segment_energy(self, z: np.ndarray, fs: float) -> np.ndarray:
        """Median over streams of the RMS derivative in each 1-s segment."""
        y = bandpass(z, self.band, fs, order=3)
        dy = np.diff(y, axis=0) * fs
        seg = int(fs)
        n_seg = dy.shape[0] // seg
        dy = dy[: n_seg * seg].reshape(n_seg, seg, -1)
        rms = np.sqrt((dy ** 2).mean(axis=1))          # (n_seg, n_streams)
        return np.median(rms, axis=1)

    def update(self, z: np.ndarray, fs: float) -> tuple[bool, float, np.ndarray]:
        """Returns (motion_detected, motion_index, per-segment index)."""
        e = self.segment_energy(z, fs)
        typical = float(np.median(e))
        if self.baseline is None:
            self.baseline = typical
        idx = e / (self.baseline + 1e-12)
        motion = bool(np.any(idx > self.threshold))
        if not motion:
            # slowly adapt the baseline to the room / person
            self.baseline = (1 - self.ema) * self.baseline + self.ema * typical
        return motion, float(idx.max()), idx
