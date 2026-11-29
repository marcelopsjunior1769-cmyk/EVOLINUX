"""Offline codecs for the Audient EVO 16 USB AudioControl protocol."""
from dataclasses import dataclass
import logging
import math
import struct

LOG = logging.getLogger(__name__)
SETUP = struct.Struct("<BBHHH")
CUR, MEM = 1, 3
CLASS_OUT, CLASS_IN = 0x21, 0xA1


def uint(value, bits):
    if type(value) is not int or not 0 <= value < (1 << bits):
        raise ValueError(f"expected uint{bits}, got {value!r}")
    return value


@dataclass(frozen=True)
class Request:
    request_type: int
    request: int
    value: int
    index: int
    length: int

    def __post_init__(self):
        for value in (self.request_type, self.request):
            uint(value, 8)
        for value in (self.value, self.index, self.length):
            uint(value, 16)

    @property
    def entity(self):
        return self.index >> 8

    @property
    def interface(self):
        return self.index & 255

    @property
    def selector(self):
        """Raw high byte. MixerUnit and MEM addresses use their own layout."""
        return self.value >> 8

    @property
    def channel(self):
        return self.value & 255

    def encode(self):
        return SETUP.pack(self.request_type, self.request, self.value,
                          self.index, self.length)

    @classmethod
    def decode(cls, setup):
        if len(setup) != SETUP.size:
            raise ValueError("USB setup must contain exactly eight bytes")
        return cls(*SETUP.unpack(setup))

    def outgoing(self, payload):
        if self.request_type & 0x80 or len(payload) != self.length:
            raise ValueError("direction or OUT payload length mismatch")
        return self.encode() + payload

    def check_response(self, status, payload):
        length = self.length if self.request_type & 0x80 else 0
        if status or len(payload) != length:
            LOG.warning("Unexpected USB response for %s (status=%#x, bytes=%d, expected=%d)",
                        self, status, len(payload), length)
            raise ValueError("USB response status or length mismatch")
        return payload


def q88_encode(db):
    if type(db) not in (int, float):
        raise ValueError("expected a numeric dB value")
    if db == -math.inf:
        return b"\x00\x80"
    if not -32767 / 256 <= db <= 32767 / 256:
        raise ValueError("value is outside the finite Q8.8 range")
    return struct.pack("<h", round(db * 256))


def q88_decode(payload):
    if len(payload) != 2:
        raise ValueError("Q8.8 requires two bytes")
    raw, = struct.unpack("<h", payload)
    return -math.inf if raw == -32768 else raw / 256


def state_queries():
    """Observed requests only. Response meanings remain provisional."""
    return (Request(CLASS_IN, CUR, 0x0600, 0x3E00, 4),) + tuple(
        Request(CLASS_IN, MEM, block, 0x3C00, length)
        for block, length in enumerate((68, 20, 34, 10))
    )


def main_level_query_candidate():
    """Externally reported address. Correlation with device UI is pending."""
    return Request(CLASS_IN, CUR, 0x1200, 0x3600, 2)


@dataclass(frozen=True)
class Route:
    destination: int
    source: int

    def encode(self):
        if uint(self.destination, 8) >= 28:
            raise ValueError("destination outside the 28-channel route matrix")
        payload = bytes((uint(self.source, 8),))
        return Request(CLASS_OUT, CUR, 0x0600 + self.destination,
                       0x3300, 1).outgoing(payload)


def coefficient_request(channel, bus, side):
    """Build a request from the observed address layout and candidate channel map."""
    if uint(channel, 8) >= 34 or uint(bus, 8) >= 5 or uint(side, 8) >= 2:
        raise ValueError("invalid mixer channel, bus or side")
    if bus < 3:
        index, offset = 0x3C00, channel * 6 + 2 * bus + side
    else:
        index, offset = 0x3D00, channel * 4 + 2 * (bus - 3) + side
    value = (0x0100 if offset < 128 else 0xFF00) + offset
    return Request(CLASS_OUT, CUR, value, index, 2)


def estimate_coefficients(fader_db, pan):
    """Approximate linear pan law. Quantization of the official app is unresolved."""
    q88_encode(fader_db)
    if type(pan) not in (int, float) or not 0 <= pan <= 1:
        raise ValueError("pan must be between 0 and 1")
    return tuple(fader_db + 20 * math.log10(gain) if gain else -math.inf
                 for gain in (1 - pan, pan))
