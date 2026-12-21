# WiFi-Based Contactless Heartbeat Monitor (simulated IoT system)

CS335 Internet of Things, BESE-14 (AB), Fall 2026, NUST SEECS.
Group: Adeel Tahir, Ali Haider, Arsalan Khan, Muhammad Anas

The system measures **breathing rate and heart rate without contact**, using the
WiFi Channel State Information (CSI) between two ESP32 boards. The ESP32 hardware
is **simulated in Python with a physical channel model**. Everything after the
radio is real working code:

- signal processing
- edge gateway
- MQTT broker and clients
- cloud upload
- alert engine
- live dashboard
- evaluation

> Research prototype, not a certified medical device.

---

## 1. Quick start

```powershell
pip install -r requirements.txt
python main.py                       # full system + React dashboard at http://localhost:8600
```

The first run builds the React dashboard (`frontend/`) with npm, so Node.js 18+ must be installed.
To build it by hand: `cd frontend; npm install; npm run build`.

The dashboard has four pages:

- **Monitor**: status, heart rate, breathing rate, confidence and latency, vital-sign trends against the reference device, alerts and pipeline diagnostics.
- **Simulation**: the bedroom with the ESP32 Tx/Rx on the walls and the person in bed. The body moves with the simulator's real chest displacement (breathing, breath holds, turning over, a second person). Also shows the live traffic ESP32 → Raspberry Pi → dashboard, the CSI waterfall and the raw MQTT payload.
- **Signals**: filtered waveforms, FFT spectrum and the selected subcarriers of the current 20 s window.
- **How it works**: hardware and architecture diagrams, the processing pipeline and the equations.

Options:

```powershell
python main.py --scenario apnea      # normal | bradycardia | tachycardia | apnea | motion | multi_person | empty_room | demo
python main.py --speed 3             # 3x faster than real time
python main.py --no-dashboard        # console only (the gateway prints an "OLED" line every second)
python main.py --no-browser          # do not open the dashboard automatically
python main.py --streamlit           # the older Streamlit dashboard (http://localhost:8501)
```

Run the tests and the evaluation:

```powershell
python -m pytest -q                         # 16 unit / integration tests
python -m evaluation.run_experiments        # full evaluation -> evaluation/results/
python -m evaluation.run_experiments --quick
```

You can also start each component on its own, for example on different machines:

```powershell
python -m communication.broker --port 1883
python -m processing.edge_gateway
python -m sensing.sensing_node --scenario demo
python -m application.web_bridge     # React dashboard at http://localhost:8600
```

For frontend development run `npm run dev` in `frontend/` (http://localhost:5173, with `/api` forwarded to the web bridge).

## 2. Architecture (the four layers of the proposal)

```
 SENSING (simulated ESP32)       PROCESSING (edge gateway)      COMMUNICATION        APPLICATION
 ┌──────────────────────┐  CSI  ┌─────────────────────────┐    ┌────────────┐      ┌───────────────────┐
 │ ESP32 Tx ─> person ─>│ ────> │ Hampel → Savitzky-Golay │──> │ MQTT broker│ ───> │ React dashboard   │
 │ ESP32 Rx (CSI 100 Hz)│ MQTT  │ → motion gate → PCA     │    │ (+ThingSpeak)    │ alert engine      │
 │ + reference oximeter │       │ → band-pass → FFT       │    └────────────┘      │ log / e-mail      │
 └──────────────────────┘       └─────────────────────────┘          ^             └───────────────────┘
            ^                                                        └── control (scenario / SNR) ──┘
```

MQTT topics (`wifi_hb/<room>/...`):

| Topic | From → to | Content |
|---|---|---|
| `csi` | sensing → gateway | 1-second batches of raw CSI (int8 imag/real pairs, the ESP32 format) |
| `reference` | sensing → dashboard | ground-truth "pulse oximeter / respiration belt" reading (1 Hz) |
| `vitals` | gateway → dashboard / cloud | `{ts, hr, br, confidence, status, latency_ms, ...}` every second |
| `alerts` | gateway → dashboard / phone | alert events (RAISED / RESOLVED) |
| `preview` | gateway → dashboard | filtered waveforms and spectra of the current window |
| `control` | dashboard → sensing | change the scenario or SNR live |
| `status/*` | all | retained node status |

## 3. Project structure

```
config.yaml                     all parameters (sensing, processing, MQTT, alerts)
main.py                         starts broker + gateway + sensing node + dashboard
common/      config.py          config loader, topic names
             codec.py           ESP32-style CSI wire format (int8, base64 JSON)
sensing/     csi_simulator.py   physical CSI model of ESP32 Tx/Rx + impairments
             scenarios.py       normal, brady/tachycardia, apnea, motion, 2 people, empty
             reference_device.py ground truth (simulated pulse oximeter)
             sensing_node.py    real-time CSI streamer (MQTT)
processing/  filters.py         Hampel, Savitzky-Golay, band-pass, phase sanitising,
                                noise whitening, breathing-harmonic cancellation
             subcarrier_select.py  variance / linearity ranking + PCA
             motion_gate.py     motion-aware gating
             estimator.py       full pipeline: HR, BR, confidence, status
             edge_gateway.py    MQTT gateway (Raspberry Pi role)
communication/ broker.py        pure-Python MQTT 3.1.1 broker
             mqtt_client.py     paho-mqtt wrapper
             thingspeak.py      optional cloud upload (HTTP)
application/ alerts.py          alert rules (brady/tachycardia, apnea, ...)
             notifier.py        log file / e-mail notifications
             web_bridge.py      MQTT -> browser bridge (Server-Sent Events) + serves the React app
             dashboard.py       older Streamlit dashboard (python main.py --streamlit)
             live_view/         its animated charts (HTML/JavaScript)
frontend/    src/pages/         React dashboard: Monitor, Simulation, Signals, How it works
             src/components/    room scene, data-flow view, canvas charts, diagrams (KaTeX)
evaluation/  harness.py         offline runner (same code, faster than real time)
             run_experiments.py E1-E8 experiments
             plots.py           report figures
tests/                          pytest suite
```

## 4. How the simulation works (`sensing/csi_simulator.py`)

For each of the 52 subcarriers *k*, the CSI is the sum of the static paths
(line of sight, walls, furniture) and the path reflected from the chest:

```
H_k(t) = Σ_l a_l·e^{-j2πf_k τ_l}  +  α·e^{-j2πf_k(τ_p + 2d(t)/c)}
d(t)   = breathing (4-12 mm) + heartbeat (0.2-0.5 mm) + body motion
```

`α` falls with distance (∝ 1/d²). The simulator adds the same impairments a
real ESP32 shows:

- thermal noise (configurable SNR)
- impulsive outliers
- 1% packet loss
- AGC gain jitter
- a random CFO/STO phase offset on every packet
- int8 quantisation

The physiology is modelled too: heart-rate variability, breathing-depth
variation, smooth rate changes, breath holds, random body movements and an
optional second person.

## 5. Signal-processing pipeline (`processing/estimator.py`)

The pipeline runs on a 20 s window every 1 s:

1. **Streams:** take the CSI amplitude of all 52 subcarriers. Sanitised phase is optional.
2. **Hampel filter:** removes outliers.
3. **Smoothing and decimation:**
   - Savitzky-Golay smoothing
   - noise-floor whitening (the noise PSD is measured above 5 Hz)
   - decimation from 100 Hz to 20 Hz
4. **Motion-aware gating:** compares the CSI rate of change against a learned baseline. When it fires, the system reports `MOTION` instead of wrong numbers.
5. **Adaptive subcarrier selection:**
   - Breathing: the top-10 streams by breathing-band variance, fused with PCA.
   - Heart rate: the top-10 streams by *breathing linearity*. These subcarriers sit at a quadrature operating point, where the heartbeat is not smeared.
6. **Band-pass filtering:** 0.1-0.5 Hz for breathing, 0.7-2.5 Hz for the heartbeat.
7. **Breathing-harmonic cancellation:** the instantaneous breathing phase (Hilbert transform) drives a least-squares fit that removes the breathing harmonics (2f, 3f, ...) falling in the heart band.
8. **FFT peak:**
   - parabolic interpolation refines the peak
   - exponential spectral tracking smooths it over time
   - band-edge maxima are rejected
9. **Confidence:** the concentration of the spectral peak (0-1), published with every reading.
10. **Status:** one of `OK`, `WARMUP`, `MOTION`, `APNEA` (breathing pause ≥ 10 s), `MULTI_PERSON` (second breathing rhythm) or `NO_PERSON`.

Two changes from the proposal:

- **Heart band widened:** from 0.8-2.0 Hz to 0.7-2.5 Hz (42-150 BPM). The proposal's band (48-120 BPM) could not measure bradycardia or tachycardia.
- **Harmonic cancellation and linearity-based selection added:** the simulation showed that the non-linear CSI response makes breathing harmonics stronger than the heartbeat, so without them the heart rate is not measurable.

## 6. Alerts (`application/alerts.py`)

| Alert | Rule |
|---|---|
| BRADYCARDIA / TACHYCARDIA | HR < 50 or > 120 BPM for 5 s, confidence ≥ 0.3 |
| BRADYPNEA / TACHYPNEA | BR < 8 or > 25 /min for 5 s |
| APNEA | breathing pause ≥ 10 s |
| LOW_SIGNAL | confidence < 0.3 for 30 s |
| NO_PERSON | nobody detected |

Extra rules prevent false alarms:

- **Hysteresis:** an alert resolves only after its condition has been gone for 5 s.
- **Cooldown:** the same alert repeats at most once every 60 s.
- **Clean window:** rate alerts are suppressed until the 20 s window no longer contains motion or apnea.

Alerts are published on MQTT, shown on the dashboard, written to `logs/alerts.log` and can be e-mailed. E-mail uses SMTP: set `alerts.email.enabled` and the `ALERT_EMAIL_USER` / `ALERT_EMAIL_PASSWORD` environment variables.

## 7. Evaluation

`python -m evaluation.run_experiments` writes `evaluation/results/summary.md`, CSV files and figures (`evaluation/results/figures/fig01…fig12`):

| | Experiment |
|---|---|
| E1 | Accuracy per scenario (MAE, RMSE, % within ±5 BPM) |
| E2 | SNR sweep |
| E3 | Distance sweep |
| E4 | Ablation over 10 random rooms |
| E5 | Motion gating on/off |
| E6 | Alert detection rate, delay and false alarms |
| E7 | Live MQTT latency |
| E8 | Confidence calibration |

## 8. Limitations

- **Simulated data:** results come from a physics-based simulation, not real ESP32 measurements. Real rooms add effects the model does not include, such as people walking far away and furniture changes.
- **Rate collisions:** heart-rate accuracy drops when the heart rate is very close to a breathing harmonic, during fast heart-rate changes (the 20 s window adds lag), below about 15 dB SNR and beyond about 3 m.
- **Leaving looks like apnea:** if a person leaves without the motion being detected, the system reports apnea until the 60 s presence timeout.
