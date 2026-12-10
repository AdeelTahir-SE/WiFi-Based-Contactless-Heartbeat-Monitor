"""Adaptive subcarrier selection (variance / periodicity ranking + PCA).

Which subcarriers "see" the chest depends on the room, the furniture and where
the person lies.  Instead of fixed subcarriers we rank every CSI stream
(amplitude and sanitised phase of each subcarrier) for every window and fuse
the best ones with Principal Component Analysis.
"""
from __future__ import annotations

import numpy as np
from sklearn.decomposition import PCA


def rank_by_variance(x: np.ndarray, k: int) -> np.ndarray:
    """Indices of the ``k`` streams with the largest (band-limited) variance."""
    var = x.var(axis=0)
    return np.argsort(var)[::-1][:k]


def rank_by_periodicity(spectra: np.ndarray, k: int) -> np.ndarray:
    """Indices of the ``k`` streams whose spectrum has the sharpest peak.

    ``spectra`` is (n_freqs, n_streams); score = peak power / median power.
    """
    score = spectra.max(axis=0) / (np.median(spectra, axis=0) + 1e-12)
    return np.argsort(score)[::-1][:k]


def rank_by_linearity(fund_power: np.ndarray, linearity: np.ndarray, k: int, p: float = 2.0) -> np.ndarray:
    """Heart-rate stream ranking: strong *and* linear breathing response.

    score = fundamental breathing power x linearity^p.  Sensitive subcarriers
    that sit at a quadrature operating point respond linearly to chest motion,
    so the (tiny) heartbeat appears as a clean spectral line there.
    """
    score = fund_power * linearity ** p
    return np.argsort(score)[::-1][:k]


def pca_fuse(x: np.ndarray, idx: np.ndarray) -> tuple[np.ndarray, float]:
    """First principal component of the selected streams.

    Returns the fused 1-D signal and the fraction of variance it explains
    (a measure of how coherent the selected streams are).
    """
    sub = x[:, idx]
    if sub.shape[1] == 1:
        return sub[:, 0], 1.0
    pca = PCA(n_components=1)
    pc = pca.fit_transform(sub)[:, 0]
    return pc, float(pca.explained_variance_ratio_[0])
