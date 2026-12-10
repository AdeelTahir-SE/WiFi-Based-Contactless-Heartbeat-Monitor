"""Test scenarios for the virtual person(s) in the room.

A scenario is a timeline of segments.  Each segment lasts ``duration`` seconds
and overrides some fields of the person's physiological state.  Scenarios may
loop so that a live demo keeps producing events.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import inf


@dataclass(frozen=True)
class PersonState:
    present: bool = True
    hr_bpm: float = 72.0          # heart rate
    br_bpm: float = 15.0          # breathing rate
    breathing: bool = True        # False = breath hold / apnea
    motion: bool = False          # large body movement (turning, walking)
    br_amp_mm: float = 8.0        # chest displacement due to breathing (4-12 mm)
    hr_amp_mm: float = 0.35       # chest displacement due to heartbeat (0.2-0.5 mm)


@dataclass(frozen=True)
class Segment:
    duration: float
    person: dict = field(default_factory=dict)
    second_person: dict | None = None   # None = no second person


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    segments: tuple
    loop: bool = False
    base: PersonState = PersonState()

    @property
    def length(self) -> float:
        return sum(s.duration for s in self.segments)

    def segment_at(self, t: float) -> Segment:
        if self.loop and self.length < inf:
            t = t % self.length
        acc = 0.0
        for seg in self.segments:
            acc += seg.duration
            if t < acc:
                return seg
        return self.segments[-1]

    def state_at(self, t: float) -> tuple[PersonState, PersonState | None]:
        seg = self.segment_at(t)
        p1 = replace(self.base, **seg.person)
        p2 = None
        if seg.second_person is not None:
            p2 = replace(PersonState(hr_bpm=64, br_bpm=21, br_amp_mm=7.0), **seg.second_person)
        return p1, p2


SECOND = {}  # a second person with default (different) vital signs

SCENARIOS: dict[str, Scenario] = {
    "normal": Scenario(
        "normal", "One adult resting quietly (HR 72, BR 15).",
        (Segment(inf),)),
    "bradycardia": Scenario(
        "bradycardia", "Resting, then heart rate drops to 44 BPM (bradycardia).",
        (Segment(40), Segment(inf, {"hr_bpm": 44, "br_bpm": 13})),
        base=PersonState(hr_bpm=64, br_bpm=13)),
    "tachycardia": Scenario(
        "tachycardia", "Resting, then heart rate rises to 135 BPM (tachycardia).",
        (Segment(40), Segment(inf, {"hr_bpm": 135, "br_bpm": 22})),
        base=PersonState(hr_bpm=80, br_bpm=16)),
    "apnea": Scenario(
        "apnea", "Normal sleep breathing interrupted by 20 s breathing pauses.",
        (Segment(45), Segment(20, {"breathing": False})), loop=True,
        base=PersonState(hr_bpm=62, br_bpm=13)),
    "motion": Scenario(
        "motion", "Resting person who turns over / moves every ~45 s.",
        (Segment(40), Segment(6, {"motion": True})), loop=True),
    "multi_person": Scenario(
        "multi_person", "A second person enters the room and sits nearby.",
        (Segment(40), Segment(inf, second_person=SECOND))),
    "empty_room": Scenario(
        "empty_room", "Nobody in the room.",
        (Segment(inf, {"present": False}),)),
    "demo": Scenario(
        "demo", "Guided demo: normal -> tachycardia -> motion -> apnea -> bradycardia.",
        (Segment(60),
         Segment(70, {"hr_bpm": 132, "br_bpm": 20}),
         Segment(6, {"hr_bpm": 100, "motion": True}),
         Segment(40, {"hr_bpm": 70}),
         Segment(20, {"hr_bpm": 66, "br_bpm": 13, "breathing": False}),
         Segment(30, {"hr_bpm": 66, "br_bpm": 13}),
         Segment(60, {"hr_bpm": 44, "br_bpm": 13})),
        loop=True),
}


def get_scenario(name: str) -> Scenario:
    if name not in SCENARIOS:
        raise KeyError(f"unknown scenario '{name}', choose from {list(SCENARIOS)}")
    return SCENARIOS[name]
