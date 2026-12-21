"""Virtual ESP32 transmitter/receiver pair producing WiFi Channel State Information.

Physical model
--------------
For OFDM subcarrier *k* with frequency ``f_k`` the channel between the two
ESP32 boards is the sum of all propagation paths::

    H_k(t) = sum_l a_l e^{-j 2 pi f_k tau_l}                    (static: walls, furniture, LOS)
           + alpha * e^{-j 2 pi f_k (tau_p + 2 d(t) / c)}       (reflection from the chest)

``d(t)`` is the chest displacement towards the link.  Breathing moves the chest
4-12 mm and the heartbeat 0.2-0.5 mm, so the reflected path length changes by
``2 d(t)`` and its phase by ``4 pi d(t) / lambda`` (lambda = 12.3 cm at 2.4 GHz).
Because the static and the dynamic paths add with a different relative phase on
every subcarrier, some subcarriers are very sensitive to the chest motion and
others are almost blind - this is why adaptive subcarrier selection is needed.

Receiver impairments that a real ESP32 shows are reproduced as well:
thermal noise (SNR), impulsive outliers, packet loss, AGC gain jitter,
random carrier-frequency / sampling-time phase offsets and int8 quantisation.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .scenarios import PersonState, Scenario, get_scenario

C = 299_792_458.0


@dataclass
class CSIChunk:
    t: np.ndarray            # (n,) timestamps in seconds
    csi: np.ndarray          # (n, K) complex CSI as reported by the receiver
    truth: dict              # per-sample ground truth arrays


class _Body:
    """Physiological state of one person, integrated sample by sample."""

    def __init__(self, rng: np.random.Generator, init: PersonState):
        self.rng = rng
        self.hr = init.hr_bpm
        self.br = init.br_bpm
        self.theta_h = rng.uniform(0, 2 * np.pi)
        self.theta_b = rng.uniform(0, 2 * np.pi)
        self.hrv = 0.0                     # heart-rate variability (random walk)
        self.br_env = 1.0 if init.breathing else 0.0
        self.motion_env = 0.0
        self.presence = 1.0 if init.present else 0.0
        self.br_amp_jitter = 1.0
        self._new_motion_pattern()

    def _new_motion_pattern(self):
        r = self.rng
        self.m_freq = r.uniform(0.3, 2.5, 4)
        self.m_amp = r.uniform(0.010, 0.040, 4)      # metres
        self.m_phase = r.uniform(0, 2 * np.pi, 4)

    def step(self, st: PersonState, dt: float, t: float):
        tau_rate = dt / 4.0                          # vital signs change with ~4 s lag
        self.hr += (st.hr_bpm - self.hr) * tau_rate
        self.br += (st.br_bpm - self.br) * tau_rate
        self.hrv += -0.05 * self.hrv * dt + 0.6 * np.sqrt(dt) * self.rng.standard_normal()
        self.br_amp_jitter += -0.1 * (self.br_amp_jitter - 1) * dt + 0.05 * np.sqrt(dt) * self.rng.standard_normal()
        hr_inst = max(self.hr + self.hrv, 30.0)
        self.theta_h += 2 * np.pi * hr_inst / 60.0 * dt
        self.theta_b += 2 * np.pi * self.br / 60.0 * dt
        self.br_env += ((1.0 if st.breathing else 0.0) - self.br_env) * min(1.0, dt / 1.0)
        target_m = 1.0 if st.motion else 0.0
        if target_m > 0 and self.motion_env < 0.01:
            self._new_motion_pattern()
        self.motion_env += (target_m - self.motion_env) * min(1.0, dt / 0.3)
        self.presence += ((1.0 if st.present else 0.0) - self.presence) * min(1.0, dt / 1.0)

        breath = np.sin(self.theta_b) + 0.12 * np.sin(2 * self.theta_b)       # slight inhale/exhale asymmetry
        heart = np.sin(self.theta_h) + 0.3 * np.sin(2 * self.theta_h + 0.8)    # pulse-like shape
        motion = np.sum(self.m_amp * np.sin(2 * np.pi * self.m_freq * t + self.m_phase))
        d = (st.br_amp_mm * 1e-3 * self.br_amp_jitter * self.br_env * breath
             + st.hr_amp_mm * 1e-3 * heart
             + self.motion_env * motion)
        return d, hr_inst


class CSISimulator:
    """Streams CSI packets for a chosen scenario, like an ESP32 CSI receiver."""

    def __init__(self, cfg: dict, scenario: str | Scenario = "normal", seed: int | None = None):
        s = cfg["sensing"]
        self.fs = float(s["sample_rate_hz"])
        self.snr_db = float(s["snr_db"])
        self.outlier_prob = float(s["outlier_prob"])
        self.loss_prob = float(s["packet_loss_prob"])
        self.agc_jitter = float(s["agc_jitter"])
        self.quantize = bool(s["quantize_int8"])
        k_half = int(s["n_subcarriers"]) // 2
        self.subcarrier_idx = np.r_[np.arange(-k_half, 0), np.arange(1, k_half + 1)]
        fc = float(s["carrier_freq_ghz"]) * 1e9
        self.freqs = fc + self.subcarrier_idx * float(s["subcarrier_spacing_khz"]) * 1e3

        env = np.random.default_rng(s["env_seed"])
        # --- static multipath: line of sight + reflections from walls/furniture
        n_paths = 6
        amps = np.r_[1.0, env.uniform(0.15, 0.55, n_paths - 1)]
        delays = np.r_[10e-9, env.uniform(20e-9, 160e-9, n_paths - 1)]
        phases = env.uniform(0, 2 * np.pi, n_paths)
        self.h_static = (amps[None, :] * np.exp(1j * (phases[None, :] - 2 * np.pi * self.freqs[:, None] * delays[None, :]))).sum(1)
        self.h_static /= np.mean(np.abs(self.h_static))
        # --- person reflection: strength falls with distance (radar equation ~ 1/d^2)
        dist = float(s["person_distance_m"])
        self.alpha1 = 0.35 * (2.0 / dist) ** 2
        self.tau1 = (2 * dist + 1.0) / C + env.uniform(0, 30e-9)
        self.alpha2 = 0.35 * (2.0 / 2.5) ** 2           # second person ~2.5 m away
        self.tau2 = (2 * 2.5 + 1.0) / C + env.uniform(30e-9, 60e-9)
        self.drift_phase = env.uniform(0, 2 * np.pi)

        self.rng = np.random.default_rng(seed)
        self.t = 0.0
        self.seq = 0
        self._last = self.h_static.copy()
        self.set_scenario(scenario)
        # ESP32-like int8 scaling: keep peaks well inside [-128, 127]
        self.int8_scale = 30.0

    # ------------------------------------------------------------------
    def set_scenario(self, scenario: str | Scenario):
        self.scenario = get_scenario(scenario) if isinstance(scenario, str) else scenario
        self.scenario_t0 = self.t
        p1, p2 = self.scenario.state_at(0.0)
        if not hasattr(self, "body1"):
            self.body1 = _Body(self.rng, p1)
            self.body2 = _Body(self.rng, p2 or PersonState(present=False))
            self.body2.presence = 1.0 if p2 is not None else 0.0

    # ------------------------------------------------------------------
    def generate(self, n: int) -> CSIChunk:
        dt = 1.0 / self.fs
        t = self.t + np.arange(n) * dt
        d1 = np.empty(n); d2 = np.empty(n)
        pres1 = np.empty(n); pres2 = np.empty(n)
        truth = {k: np.empty(n) for k in ("hr", "br", "breathing", "motion", "present", "multi_person")}
        truth["chest1"], truth["chest2"] = d1, d2        # chest displacement (m), for the live room view
        absent = PersonState(present=False)
        for i in range(n):
            p1, p2 = self.scenario.state_at(t[i] - self.scenario_t0)
            d1[i], hr1 = self.body1.step(p1, dt, t[i])
            d2[i], _ = self.body2.step(p2 or absent, dt, t[i])
            pres1[i] = self.body1.presence
            pres2[i] = self.body2.presence
            truth["hr"][i] = hr1 if p1.present else np.nan
            truth["br"][i] = (self.body1.br if p1.breathing else 0.0) if p1.present else np.nan
            truth["breathing"][i] = float(p1.breathing and p1.present)
            truth["motion"][i] = float(p1.motion)
            truth["present"][i] = float(p1.present)
            truth["multi_person"][i] = float(p2 is not None)

        f = self.freqs[None, :]
        h = (self.h_static[None, :] * (1 + 0.01 * np.sin(2 * np.pi * 0.005 * t + self.drift_phase))[:, None]
             + (self.alpha1 * pres1)[:, None] * np.exp(-2j * np.pi * f * (self.tau1 + 2 * d1[:, None] / C))
             + (self.alpha2 * pres2)[:, None] * np.exp(-2j * np.pi * f * (self.tau2 + 2 * d2[:, None] / C)))
        h = self._impair(h)
        self.t += n * dt
        self.seq += 1
        return CSIChunk(t=t, csi=h, truth=truth)

    # ------------------------------------------------------------------
    def _impair(self, h: np.ndarray) -> np.ndarray:
        n, k = h.shape
        r = self.rng
        sigma = np.mean(np.abs(self.h_static)) * 10 ** (-self.snr_db / 20) / np.sqrt(2)
        h = h + sigma * (r.standard_normal((n, k)) + 1j * r.standard_normal((n, k)))
        h = h * (1 + self.agc_jitter * r.standard_normal(n))[:, None]
        spikes = r.random((n, k)) < self.outlier_prob
        h[spikes] *= r.uniform(1.8, 3.0, spikes.sum())
        # random common phase (CFO) + linear phase slope (sampling time offset) per packet
        cfo = r.uniform(0, 2 * np.pi, n)
        sto = r.uniform(-0.1, 0.1, n)
        h = h * np.exp(1j * (cfo[:, None] + sto[:, None] * self.subcarrier_idx[None, :]))
        # packet loss -> receiver keeps the last valid CSI
        lost = r.random(n) < self.loss_prob
        prev = self._last
        for i in range(n):
            if lost[i]:
                h[i] = prev
            prev = h[i]
        self._last = h[-1].copy()
        if self.quantize:
            q = self.int8_scale
            h = (np.clip(np.round(h.real * q), -128, 127) + 1j * np.clip(np.round(h.imag * q), -128, 127)) / q
        return h
