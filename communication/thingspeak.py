"""Optional cloud upload to ThingSpeak over HTTP (proposal: application layer).

Field mapping of the ThingSpeak channel:
  field1 = heart rate (BPM)     field2 = breathing rate (/min)
  field3 = confidence (0-1)     field4 = status code
ThingSpeak free accounts accept one update every 15 s, so readings are
rate-limited.  Enable in config.yaml (thingspeak.enabled) and set the write
API key there or in the ``THINGSPEAK_KEY`` environment variable.
"""
from __future__ import annotations

import logging
import os
import threading
import time
import urllib.parse
import urllib.request

log = logging.getLogger("thingspeak")
STATUS_CODE = {"OK": 0, "WARMUP": 1, "MOTION": 2, "APNEA": 3, "MULTI_PERSON": 4, "NO_PERSON": 5}
URL = "https://api.thingspeak.com/update"


class ThingSpeakUploader:
    def __init__(self, cfg: dict):
        t = cfg.get("thingspeak", {})
        self.enabled = bool(t.get("enabled"))
        self.key = os.environ.get("THINGSPEAK_KEY", t.get("write_api_key", ""))
        self.min_interval = float(t.get("min_interval_s", 15))
        self._last = 0.0
        if self.enabled and not self.key:
            log.error("ThingSpeak enabled but no write API key - disabled")
            self.enabled = False

    def maybe_upload(self, r: dict):
        if not self.enabled or time.time() - self._last < self.min_interval:
            return
        self._last = time.time()
        fields = {"api_key": self.key, "field3": r.get("confidence", 0),
                  "field4": STATUS_CODE.get(r.get("status"), -1)}
        if r.get("hr") is not None:
            fields["field1"] = r["hr"]
        if r.get("br") is not None:
            fields["field2"] = r["br"]
        threading.Thread(target=self._post, args=(fields,), daemon=True).start()

    @staticmethod
    def _post(fields: dict):
        try:
            data = urllib.parse.urlencode(fields).encode()
            with urllib.request.urlopen(URL, data=data, timeout=10) as resp:
                log.info("ThingSpeak entry %s", resp.read().decode())
        except Exception as exc:
            log.error("ThingSpeak upload failed: %s", exc)
