"""Unit tests of the signal-processing blocks and the end-to-end estimator."""
import numpy as np
import pytest

from evaluation.harness import run_scenario
from processing import filters as F
from processing.estimator import find_peak, power_spectrum

FS = 20.0


def test_hampel_removes_spikes():
    rng = np.random.default_rng(0)
    x = np.sin(np.linspace(0, 20, 2000))[:, None] + 0.01 * rng.standard_normal((2000, 1))
    spiky = x.copy()
    spiky[[100, 500, 1500]] += 5.0
    clean, mask = F.hampel(spiky, 15, 3.0)
    assert mask[[100, 500, 1500], 0].all()
    assert np.abs(clean - x).max() < 0.1


def test_bandpass_keeps_band_and_rejects_rest():
    t = np.arange(0, 60, 1 / FS)
    inband = np.sin(2 * np.pi * 1.2 * t)
    out_low = np.sin(2 * np.pi * 0.25 * t)
    y = F.bandpass((inband + out_low)[:, None], (0.7, 2.5), FS)[:, 0]
    core = slice(200, -200)
    assert np.corrcoef(y[core], inband[core])[0, 1] > 0.99


def test_sanitize_phase_removes_cfo_and_sto():
    k = np.r_[np.arange(-26, 0), np.arange(1, 27)]
    rng = np.random.default_rng(1)
    true_phase = 0.3 * np.sin(np.linspace(0, 6, 200))[:, None] * np.cos(k / 8.0)[None, :]
    offsets = rng.uniform(0, 2 * np.pi, 200)[:, None] + rng.uniform(-0.1, 0.1, 200)[:, None] * k[None, :]
    csi = np.exp(1j * (true_phase + offsets))
    clean = F.sanitize_phase(csi, k)
    ref = F.sanitize_phase(np.exp(1j * true_phase), k)
    assert np.allclose(clean - clean.mean(0), ref - ref.mean(0), atol=1e-6)


def test_cancel_breathing_removes_harmonics_keeps_heartbeat():
    t = np.arange(0, 20, 1 / FS)
    phase = 2 * np.pi * 0.25 * t
    breath = np.sin(phase)
    # non-linear CSI response creates breathing harmonics
    x = (np.cos(1.0 + 1.2 * breath) + 0.02 * np.sin(2 * np.pi * 1.2 * t))[:, None]
    resid = F.cancel_breathing(x, breath, FS, 0.25)
    f, p = power_spectrum(F.bandpass(resid, (0.7, 2.5), FS)[:, 0], FS)
    f_peak, _ = find_peak(f, p, (0.7, 2.5), 0.1)
    assert abs(f_peak - 1.2) < 0.03


def test_find_peak_parabolic_interpolation():
    t = np.arange(0, 20, 1 / FS)
    f, p = power_spectrum(np.sin(2 * np.pi * 1.137 * t), FS)
    f_peak, q = find_peak(f, p, (0.7, 2.5), 0.1)
    assert abs(f_peak - 1.137) < 0.01 and q > 0.8


# ---------------------------------------------------------------- end to end
@pytest.fixture(scope="module")
def normal_run():
    df, _ = run_scenario("normal", 90, seed=1)
    return df


def test_breathing_rate_accurate(normal_run):
    ok = normal_run[normal_run.status == "OK"]
    assert (ok.br_err.abs() <= 1.0).mean() > 0.95


def test_heart_rate_accurate(normal_run):
    ok = normal_run[(normal_run.status == "OK") & (normal_run.confidence >= 0.3)]
    assert len(ok) > 20
    assert ok.hr_err.abs().median() < 3.0


def test_motion_is_gated():
    df, _ = run_scenario("motion", 100, seed=2)
    mw = df[df.motion_in_window]
    assert (mw.status == "MOTION").mean() > 0.8
    assert df[df.status == "MOTION"].hr.isna().all()


def test_apnea_detected():
    df, _ = run_scenario("apnea", 80, seed=1)
    pause = df[(df.ts > 60) & (df.ts < 66)]          # pause starts at 45 s, >=10 s later
    assert (pause.status == "APNEA").all()
    assert (pause.br == 0).all()


def test_empty_room_reports_no_person():
    df, _ = run_scenario("empty_room", 60, seed=1)
    assert (df.status == "NO_PERSON").all()
    assert df.hr.isna().all()
