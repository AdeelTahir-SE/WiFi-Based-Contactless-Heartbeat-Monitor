"""Alert engine: turns the vital-sign stream into clinical-style alerts.

Rules (thresholds in config.yaml -> alerts):
  * BRADYCARDIA   heart rate  <  hr_low_bpm   for persist_s seconds
  * TACHYCARDIA   heart rate  >  hr_high_bpm  for persist_s seconds
  * BRADYPNEA     breathing   <  br_low_bpm   for persist_s seconds
  * TACHYPNEA     breathing   >  br_high_bpm  for persist_s seconds
  * APNEA         breathing pause detected by the estimator (>= 10 s)
  * LOW_SIGNAL    confidence  <  min_confidence for low_quality_s seconds
  * NO_PERSON     the monitored person is no longer detected
Rate alerts are only raised for readings whose confidence is at least
``min_confidence`` (so noisy readings do not cause false alarms) and each
alert type is repeated at most once per ``cooldown_s``.  A RESOLVED event is
emitted when the condition ends.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SEVERITY = {
    "BRADYCARDIA": "critical", "TACHYCARDIA": "critical", "APNEA": "critical",
    "BRADYPNEA": "warning", "TACHYPNEA": "warning", "LOW_SIGNAL": "info", "NO_PERSON": "warning",
}


@dataclass
class _RuleState:
    since: float | None = None      # time the condition started
    clear_since: float | None = None  # time the condition stopped (hysteresis)
    active: bool = False            # alert currently raised
    last_sent: float = -1e18


@dataclass
class AlertEngine:
    cfg: dict
    states: dict = field(default_factory=dict)

    def __post_init__(self):
        a = self.cfg["alerts"]
        self.hr_low, self.hr_high = float(a["hr_low_bpm"]), float(a["hr_high_bpm"])
        self.br_low, self.br_high = float(a["br_low_bpm"]), float(a["br_high_bpm"])
        self.min_conf = float(a["min_confidence"])
        self.persist = float(a["persist_s"])
        self.low_q = float(a["low_quality_s"])
        self.cooldown = float(a["cooldown_s"])
        # a rate estimate covers the whole analysis window, so it is only trusted
        # once the window no longer contains motion / apnea / warm-up samples
        self.window_s = float(self.cfg["processing"]["window_s"])
        self.last_disturbed = -1e18

    # ------------------------------------------------------------------
    def conditions(self, r: dict) -> dict[str, tuple[bool, float, str]]:
        """Evaluate every rule: name -> (condition true?, required duration, message)."""
        st, hr, br, conf = r.get("status"), r.get("hr"), r.get("br"), r.get("confidence", 0.0)
        clean = st == "OK" and float(r["ts"]) - self.last_disturbed >= self.window_s
        valid_hr = hr is not None and conf >= self.min_conf and clean
        valid_br = br is not None and r.get("br_confidence", 0.0) >= self.min_conf and clean
        return {
            "BRADYCARDIA": (valid_hr and hr < self.hr_low, self.persist, f"Low heart rate {hr} BPM"),
            "TACHYCARDIA": (valid_hr and hr > self.hr_high, self.persist, f"High heart rate {hr} BPM"),
            "BRADYPNEA": (valid_br and br < self.br_low, self.persist, f"Low breathing rate {br} /min"),
            "TACHYPNEA": (valid_br and br > self.br_high, self.persist, f"High breathing rate {br} /min"),
            "APNEA": (st == "APNEA", 0.0, f"Breathing pause {r.get('apnea_s', 0):.0f} s"),
            "LOW_SIGNAL": (st == "OK" and conf < self.min_conf, self.low_q, f"Unreliable signal (confidence {conf:.2f})"),
            "NO_PERSON": (st == "NO_PERSON", self.persist, "No person detected in the room"),
        }

    def process(self, r: dict) -> list[dict]:
        """Feed one vital-sign reading; returns the alert events to publish."""
        t = float(r["ts"])
        if r.get("status") in ("MOTION", "APNEA", "WARMUP", "NO_PERSON", "MULTI_PERSON"):
            self.last_disturbed = t
        events = []
        for name, (cond, need, msg) in self.conditions(r).items():
            s = self.states.setdefault(name, _RuleState())
            if cond:
                s.clear_since = None
                if s.since is None:
                    s.since = t
                if t - s.since >= need and not s.active and t - s.last_sent >= self.cooldown:
                    s.active, s.last_sent = True, t
                    events.append(self._event(name, "RAISED", msg, r))
            else:
                s.since = None
                if s.active:
                    if s.clear_since is None:
                        s.clear_since = t
                    # hysteresis: resolve only after the condition is gone for persist_s
                    if t - s.clear_since >= max(need, self.persist):
                        events.append(self._event(name, "RESOLVED", f"{name.title()} resolved", r))
                        s.active, s.clear_since = False, None
        return events

    @staticmethod
    def _event(name: str, state: str, msg: str, r: dict) -> dict:
        return {
            "ts": r["ts"], "type": name, "state": state,
            "severity": SEVERITY[name] if state == "RAISED" else "ok",
            "message": msg, "hr": r.get("hr"), "br": r.get("br"),
            "confidence": r.get("confidence"), "status": r.get("status"),
        }
