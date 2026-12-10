"""Configuration loading and MQTT topic naming shared by every component."""
from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_ROOT / "config.yaml"


def deep_update(base: dict, override: dict) -> dict:
    """Recursively merge ``override`` into a copy of ``base``."""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_update(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | os.PathLike | None = None, overrides: dict | None = None) -> dict[str, Any]:
    """Load ``config.yaml`` (or ``$WIFI_HB_CONFIG``) and apply optional overrides."""
    path = Path(path or os.environ.get("WIFI_HB_CONFIG", DEFAULT_CONFIG))
    with open(path, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    return deep_update(cfg, overrides or {})


class Topics:
    """MQTT topic tree:  <base>/<room>/<channel>."""

    def __init__(self, cfg: dict):
        self.prefix = f"{cfg['mqtt']['base_topic']}/{cfg['room_id']}"
        self.csi = f"{self.prefix}/csi"              # sensing node  -> gateway (raw CSI batches)
        self.reference = f"{self.prefix}/reference"  # reference device -> dashboard
        self.vitals = f"{self.prefix}/vitals"        # gateway -> dashboard / cloud
        self.alerts = f"{self.prefix}/alerts"        # gateway -> dashboard / phone
        self.preview = f"{self.prefix}/preview"      # gateway -> dashboard (filtered waveforms)
        self.control = f"{self.prefix}/control"      # dashboard -> sensing node (scenario)
        self.status = f"{self.prefix}/status"        # component heartbeats (retained)
