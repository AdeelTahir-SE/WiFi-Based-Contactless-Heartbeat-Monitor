"""Virtual ground-truth device (pulse oximeter + respiration belt).

In the hardware version a finger pulse oximeter / smartwatch gives the reference
heart rate.  Here it reads the simulator's true values and adds the small
measurement error of a consumer device (about +-1 BPM, integer display).
"""
from __future__ import annotations

import numpy as np


class ReferenceDevice:
    def __init__(self, seed: int | None = None, hr_noise_bpm: float = 1.0, br_noise_bpm: float = 0.5):
        self.rng = np.random.default_rng(seed)
        self.hr_noise = hr_noise_bpm
        self.br_noise = br_noise_bpm

    def read(self, truth: dict) -> dict:
        """Average the last second of ground truth, like a 1 Hz device display."""
        hr = np.nanmean(truth["hr"]) if np.any(~np.isnan(truth["hr"])) else np.nan
        br = np.nanmean(truth["br"]) if np.any(~np.isnan(truth["br"])) else np.nan
        present = bool(np.mean(truth["present"]) > 0.5)
        return {
            "hr": None if np.isnan(hr) else int(round(hr + self.rng.normal(0, self.hr_noise))),
            "br": None if np.isnan(br) else round(float(br + self.rng.normal(0, self.br_noise)), 1),
            "spo2": int(self.rng.integers(96, 100)) if present else None,
            "present": present,
            "true_hr": None if np.isnan(hr) else round(float(hr), 2),
            "true_br": None if np.isnan(br) else round(float(br), 2),
            "breathing": bool(np.mean(truth["breathing"]) > 0.5),
            "motion": bool(np.mean(truth["motion"]) > 0.5),
            "multi_person": bool(np.mean(truth["multi_person"]) > 0.5),
        }
