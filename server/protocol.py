"""
protocol.py - message format and framing for the exam protocol.

Every message on the wire is:

    +----------------+---------------------------+
    | length (4 B)   | body (length bytes)       |
    | big-endian u32 | UTF-8 JSON object         |
    +----------------+---------------------------+

TCP is a byte stream, so one recv() can return half a header, a header plus
part of a body, or several messages at once. FrameReader keeps a buffer and
only returns complete messages. send_frame() uses sendall() which loops until
every byte is written (handles partial writes).

Client -> server message types
    LOGIN      {"type","student_id","password"}
    GET_PAPER  {"type","token"}
    SAVE       {"type","token","seq","qid","answer"}
    HEARTBEAT  {"type","token"}
    SUBMIT     {"type","token","seq"}
    RESUME     {"type","token"}

Server -> client
    ACK        {"type":"ACK","for","seq","remaining_ms", ...extra}
    ERR        {"type":"ERR","code","msg","retry_after_ms"}
"""

import json
import struct

HEADER = struct.Struct("!I")
HEADER_SIZE = HEADER.size

MAX_REQUEST = 16 * 1024          # a client message is never bigger than 16 KB
MAX_RESPONSE = 4 * 1024 * 1024   # question paper can be large

REQUEST_TYPES = {"LOGIN", "GET_PAPER", "SAVE", "HEARTBEAT", "SUBMIT", "RESUME"}

# error codes
E_BAD = "BAD_REQUEST"
E_AUTH = "AUTH"
E_BUSY = "BUSY"          # server overloaded, client should back off and retry
E_LIMIT = "RATE_LIMIT"   # this client/IP is over its limit
E_OVER = "EXAM_OVER"
E_TOO_BIG = "TOO_BIG"


class ProtocolError(Exception):
    pass


def encode(msg: dict) -> bytes:
    body = json.dumps(msg, separators=(",", ":")).encode("utf-8")
    return HEADER.pack(len(body)) + body


def decode_body(body: bytes) -> dict:
    try:
        msg = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ProtocolError(f"bad json: {e}")
    if not isinstance(msg, dict) or "type" not in msg:
        raise ProtocolError("message must be an object with a 'type'")
    return msg


class FrameReader:
    """Collects bytes from the socket and cuts them into whole frames."""

    def __init__(self, max_size=MAX_REQUEST):
        self.buf = bytearray()
        self.max_size = max_size

    def feed(self, data: bytes):
        self.buf.extend(data)

    def has_partial(self) -> bool:
        return len(self.buf) > 0

    def frames(self):
        """Yield every complete frame currently in the buffer."""
        while True:
            if len(self.buf) < HEADER_SIZE:
                return
            (length,) = HEADER.unpack_from(self.buf, 0)
            if length > self.max_size:
                raise ProtocolError(f"frame of {length} bytes is over limit {self.max_size}")
            if len(self.buf) < HEADER_SIZE + length:
                return
            body = bytes(self.buf[HEADER_SIZE:HEADER_SIZE + length])
            del self.buf[:HEADER_SIZE + length]
            yield decode_body(body)


# ---- blocking helpers (used by the threaded server and simple clients) ----

def recv_exact(sock, n: int) -> bytes:
    """Read exactly n bytes. recv() may return fewer, so loop."""
    chunks = []
    got = 0
    while got < n:
        chunk = sock.recv(min(n - got, 65536))
        if not chunk:
            raise ConnectionError("peer closed connection")
        chunks.append(chunk)
        got += len(chunk)
    return b"".join(chunks)


def recv_frame(sock, max_size=MAX_REQUEST) -> dict:
    (length,) = HEADER.unpack(recv_exact(sock, HEADER_SIZE))
    if length > max_size:
        raise ProtocolError(f"frame of {length} bytes is over limit {max_size}")
    return decode_body(recv_exact(sock, length))


def send_frame(sock, msg: dict):
    sock.sendall(encode(msg))


# ---- asyncio helpers ----

async def async_recv_frame(reader, max_size=MAX_REQUEST) -> dict:
    header = await reader.readexactly(HEADER_SIZE)
    (length,) = HEADER.unpack(header)
    if length > max_size:
        raise ProtocolError(f"frame of {length} bytes is over limit {max_size}")
    body = await reader.readexactly(length)
    return decode_body(body)


async def async_send_frame(writer, msg: dict):
    writer.write(encode(msg))
    await writer.drain()


def ack(for_type, seq, remaining_ms, **extra):
    m = {"type": "ACK", "for": for_type, "seq": seq, "remaining_ms": remaining_ms}
    m.update(extra)
    return m


def err(code, msg, retry_after_ms=0):
    return {"type": "ERR", "code": code, "msg": msg, "retry_after_ms": retry_after_ms}
