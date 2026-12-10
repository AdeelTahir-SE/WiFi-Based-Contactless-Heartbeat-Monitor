"""Wire format for CSI batches sent from the (virtual) ESP32 receiver.

The real ESP32 ``esp_wifi_csi`` callback delivers CSI as a buffer of signed
8-bit integers ordered ``[imag0, real0, imag1, real1, ...]``.  We keep the same
layout so that the gateway code would work unchanged with a real board.
A batch holds ``n`` consecutive packets and is sent base64 encoded in JSON.
"""
from __future__ import annotations

import base64
import json

import numpy as np


def encode_batch(csi: np.ndarray, t0: float, fs: float, seq: int, scale: float,
                 subcarrier_idx: np.ndarray, quantized: bool = True, **extra) -> str:
    """Encode a complex CSI matrix (n_packets, n_subcarriers) to a JSON string."""
    n, k = csi.shape
    inter = np.empty((n, 2 * k), dtype=np.float32)
    inter[:, 0::2] = csi.imag
    inter[:, 1::2] = csi.real
    if quantized:
        raw = np.clip(np.round(inter * scale), -128, 127).astype(np.int8)
        dtype = "int8"
    else:
        raw = (inter * scale).astype(np.float32)
        dtype = "float32"
    return json.dumps({
        "seq": seq,
        "t0": t0,
        "fs": fs,
        "n": n,
        "k": k,
        "dtype": dtype,
        "scale": scale,
        "subcarriers": subcarrier_idx.tolist(),
        "data": base64.b64encode(raw.tobytes()).decode("ascii"),
        **extra,
    })


def decode_batch(payload: str | bytes) -> dict:
    """Inverse of :func:`encode_batch`; returns dict with complex ``csi`` array."""
    msg = json.loads(payload)
    raw = np.frombuffer(base64.b64decode(msg["data"]), dtype=np.dtype(msg["dtype"]))
    inter = raw.astype(np.float32).reshape(msg["n"], 2 * msg["k"]) / msg["scale"]
    msg["csi"] = inter[:, 1::2] + 1j * inter[:, 0::2]
    msg["subcarriers"] = np.asarray(msg["subcarriers"])
    del msg["data"]
    return msg
