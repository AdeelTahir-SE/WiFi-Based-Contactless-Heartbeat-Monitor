"""Minimal MQTT 3.1.1 broker in pure Python (asyncio).

Lets the whole IoT system run on any laptop without installing Mosquitto.
Supported: CONNECT/CONNACK, PUBLISH (QoS 0 and 1, retained messages),
PUBACK, SUBSCRIBE/SUBACK with ``+`` and ``#`` wildcards, UNSUBSCRIBE,
PINGREQ/PINGRESP, DISCONNECT.  Messages are delivered to subscribers at QoS 0.
(For a deployment you can point ``mqtt.host`` in config.yaml at Mosquitto,
HiveMQ or any other MQTT broker instead.)

    python -m communication.broker --port 1883
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import struct

log = logging.getLogger("broker")

CONNECT, CONNACK, PUBLISH, PUBACK = 1, 2, 3, 4
SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK = 8, 9, 10, 11
PINGREQ, PINGRESP, DISCONNECT = 12, 13, 14


def topic_matches(pattern: str, topic: str) -> bool:
    """MQTT wildcard match: ``+`` = one level, ``#`` = this level and below."""
    p, t = pattern.split("/"), topic.split("/")
    for i, part in enumerate(p):
        if part == "#":
            return True
        if i >= len(t):
            return False
        if part != "+" and part != t[i]:
            return False
    return len(p) == len(t)


def encode_remaining_length(n: int) -> bytes:
    out = bytearray()
    while True:
        byte, n = n % 128, n // 128
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def encode_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("!H", len(b)) + b


def build_publish(topic: str, payload: bytes, retain: bool = False) -> bytes:
    body = encode_str(topic) + payload
    return bytes([(PUBLISH << 4) | (1 if retain else 0)]) + encode_remaining_length(len(body)) + body


class Client:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader, self.writer = reader, writer
        self.client_id = "?"
        self.subscriptions: set[str] = set()

    async def send(self, data: bytes):
        try:
            self.writer.write(data)
            await self.writer.drain()
        except (ConnectionError, RuntimeError):
            pass


class Broker:
    def __init__(self, host: str = "0.0.0.0", port: int = 1883):
        self.host, self.port = host, port
        self.clients: set[Client] = set()
        self.retained: dict[str, bytes] = {}
        self.stats = {"published": 0, "delivered": 0}

    async def _read_packet(self, reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
        header = (await reader.readexactly(1))[0]
        mult, length = 1, 0
        while True:
            byte = (await reader.readexactly(1))[0]
            length += (byte & 0x7F) * mult
            if not byte & 0x80:
                break
            mult *= 128
        body = await reader.readexactly(length) if length else b""
        return header >> 4, header & 0x0F, body

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        c = Client(reader, writer)
        self.clients.add(c)
        try:
            while True:
                ptype, flags, body = await self._read_packet(reader)
                if ptype == CONNECT:
                    # variable header: protocol name, level, flags, keepalive; then client id
                    n = struct.unpack("!H", body[:2])[0]
                    pos = 2 + n + 4
                    cid_len = struct.unpack("!H", body[pos:pos + 2])[0]
                    c.client_id = body[pos + 2:pos + 2 + cid_len].decode(errors="replace") or "anon"
                    await c.send(bytes([CONNACK << 4, 2, 0, 0]))
                    log.info("client connected: %s", c.client_id)
                elif ptype == PUBLISH:
                    qos = (flags >> 1) & 0x03
                    retain = bool(flags & 0x01)
                    tlen = struct.unpack("!H", body[:2])[0]
                    topic = body[2:2 + tlen].decode()
                    pos = 2 + tlen
                    if qos > 0:
                        pid = body[pos:pos + 2]
                        pos += 2
                        await c.send(bytes([PUBACK << 4, 2]) + pid)
                    payload = body[pos:]
                    await self.route(topic, payload, retain)
                elif ptype == SUBSCRIBE:
                    pid = body[:2]
                    pos, granted = 2, bytearray()
                    new_filters = []
                    while pos < len(body):
                        tlen = struct.unpack("!H", body[pos:pos + 2])[0]
                        flt = body[pos + 2:pos + 2 + tlen].decode()
                        pos += 2 + tlen + 1  # skip requested QoS byte
                        c.subscriptions.add(flt)
                        new_filters.append(flt)
                        granted.append(0)
                    await c.send(bytes([SUBACK << 4]) + encode_remaining_length(2 + len(granted)) + pid + bytes(granted))
                    for topic, payload in list(self.retained.items()):
                        if any(topic_matches(f, topic) for f in new_filters):
                            await c.send(build_publish(topic, payload, retain=True))
                elif ptype == UNSUBSCRIBE:
                    pid = body[:2]
                    pos = 2
                    while pos < len(body):
                        tlen = struct.unpack("!H", body[pos:pos + 2])[0]
                        c.subscriptions.discard(body[pos + 2:pos + 2 + tlen].decode())
                        pos += 2 + tlen
                    await c.send(bytes([UNSUBACK << 4, 2]) + pid)
                elif ptype == PINGREQ:
                    await c.send(bytes([PINGRESP << 4, 0]))
                elif ptype == DISCONNECT:
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.clients.discard(c)
            log.info("client disconnected: %s", c.client_id)
            try:
                writer.close()
            except Exception:
                pass

    async def route(self, topic: str, payload: bytes, retain: bool = False):
        self.stats["published"] += 1
        if retain:
            if payload:
                self.retained[topic] = payload
            else:
                self.retained.pop(topic, None)
        packet = build_publish(topic, payload)
        for c in list(self.clients):
            if any(topic_matches(f, topic) for f in c.subscriptions):
                self.stats["delivered"] += 1
                await c.send(packet)

    async def serve(self):
        server = await asyncio.start_server(self.handle, self.host, self.port)
        log.info("MQTT broker listening on %s:%d", self.host, self.port)
        async with server:
            await server.serve_forever()


def main():
    ap = argparse.ArgumentParser(description="Minimal MQTT broker")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=1883)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [broker] %(message)s")
    try:
        asyncio.run(Broker(args.host, args.port).serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
