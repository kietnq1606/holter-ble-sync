"""BLE ARQ wire protocol codec and atomic .bin writer matching ble_thread.c."""

from __future__ import annotations

import os
import struct
import tempfile
from pathlib import Path
from typing import Optional, Tuple

# Fixed 5-byte control frame size: TYPE(1) + ARG(2 LE) + CRC16(2 LE).
# All command opcodes (READ_STORAGE, RENAME_DEVICE, ACK, NACK) are loaded from .env via config.py.
CMD_FRAME_SIZE = 5

# Custom device naming limits (BLE legacy advertising fits <= 23-byte "Holter-<suffix>").
DEVICE_NAME_PREFIX = "Holter-"
DEVICE_NAME_SUFFIX_MAX = 16
DEVICE_NAME_MAX_LEN = len(DEVICE_NAME_PREFIX) + DEVICE_NAME_SUFFIX_MAX  # 23 bytes

# Packet types sent from node to app (244-byte frames).
TYPE_DATA = 0x02
TYPE_END = 0x05

# Fixed wire geometry matching ble_thread.c: TYPE(1)+SEQ(2)+LEN(1)+DATA(238)+CRC(2).
BLE_PACKET_SIZE = 244
BLE_DATA_SIZE = 242
BLE_HEADER_SIZE = 4
BLE_PAYLOAD_MAX = 238
MIN_ATT_MTU = BLE_PACKET_SIZE + 3  # ATT notification header requires 3 extra bytes.


def crc16_itu_t(data: bytes, init: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE matching Zephyr crc16_itu_t(0xFFFFU, ...)."""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def encode_command(cmd_type: int, seq: int = 0) -> bytes:
    """Encode 5-byte command: TYPE(1) + ARG/SEQ(2 LE) + CRC16(2 LE)."""
    body = struct.pack("<BH", cmd_type & 0xFF, seq & 0xFFFF)
    return body + struct.pack("<H", crc16_itu_t(body))


def encode_rename_command(new_name: str, cmd_type: int) -> bytes:
    """Encode variable-length rename command: TYPE(1) + LEN(1) + NAME(LEN B) + CRC16(2 LE)."""
    try:
        name_bytes = new_name.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("Device name must contain ASCII characters only.") from exc
    if not (1 <= len(name_bytes) <= DEVICE_NAME_MAX_LEN):
        raise ValueError(
            f"Device name length must be 1..{DEVICE_NAME_MAX_LEN} bytes, got {len(name_bytes)}."
        )
    body = struct.pack("<BB", cmd_type & 0xFF, len(name_bytes)) + name_bytes
    return body + struct.pack("<H", crc16_itu_t(body))


def decode_command(raw: bytes) -> Tuple[bool, int, int]:
    """Decode 5-byte command/ACK/NACK frame: TYPE(1) + ARG(2 LE) + CRC16(2 LE).

    Returns (ok, cmd_type, arg).
    """
    if len(raw) != CMD_FRAME_SIZE:
        return False, 0, 0
    cmd_type, arg, stored_crc = struct.unpack_from("<BHH", raw, 0)
    if stored_crc != crc16_itu_t(raw[:3]):
        return False, cmd_type, arg
    return True, cmd_type, arg


def decode_packet(raw: bytes) -> Tuple[bool, int, int, bytes]:
    """Decode 244-byte BLE frame. Returns (ok, ptype, seq, payload)."""
    if len(raw) != BLE_PACKET_SIZE:
        seq = struct.unpack_from("<H", raw, 1)[0] if len(raw) >= 3 else 0
        return False, 0, seq, b""

    ptype, seq, plen = struct.unpack_from("<BHB", raw, 0)
    stored_crc = struct.unpack_from("<H", raw, BLE_DATA_SIZE)[0]
    calc_crc = crc16_itu_t(raw[:BLE_DATA_SIZE])

    if stored_crc != calc_crc or plen > BLE_PAYLOAD_MAX or ptype not in (TYPE_DATA, TYPE_END):
        return False, ptype, seq, b""

    return True, ptype, seq, raw[BLE_HEADER_SIZE : BLE_HEADER_SIZE + plen]


class BinSessionWriter:
    """Atomic .bin.tmp writer with sequence deduplication and fsync commit."""

    def __init__(self, target_path: Path) -> None:
        self.target_path = target_path
        self.tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
        self.target_path.parent.mkdir(parents=True, exist_ok=True)
        self._fp = self.tmp_path.open("wb")
        self.last_acked_seq: Optional[int] = None
        self.bytes_written = 0
        self.packets_written = 0

    def write_chunk(self, seq: int, payload: bytes) -> bool:
        """Write payload if seq is new. Returns True if written, False if duplicate."""
        if self.last_acked_seq == seq:
            return False
        if payload:
            self._fp.write(payload)
            self.bytes_written += len(payload)
        self.last_acked_seq = seq
        self.packets_written += 1
        return True

    def commit(self) -> None:
        """Flush, fsync, close, and atomically rename to target .bin path."""
        self._fp.flush()
        os.fsync(self._fp.fileno())
        self._fp.close()
        os.replace(self.tmp_path, self.target_path)

    def abort(self) -> None:
        """Close and remove incomplete temporary file."""
        try:
            if not self._fp.closed:
                self._fp.close()
        finally:
            if self.tmp_path.exists():
                self.tmp_path.unlink()


def run_self_test(
    cmd_read_storage: int,
    cmd_rename_device: int,
    cmd_ack: int,
    cmd_nack: int,
) -> None:
    """Offline protocol, config, and atomic writer verification."""
    assert crc16_itu_t(b"123456789") == 0x29B1, "CRC16 mismatch"

    cmd = encode_command(cmd_read_storage, 0)
    assert len(cmd) == CMD_FRAME_SIZE and cmd[0] == (cmd_read_storage & 0xFF) and cmd[1:3] == b"\x00\x00"
    assert struct.unpack_from("<H", cmd, 3)[0] == crc16_itu_t(cmd[:3])

    # Verify variable-length rename command encoding and 5-byte ACK/NACK decoding + CRC rejection.
    sample_name = "Holter-Chest1"
    rename_cmd = encode_rename_command(sample_name, cmd_rename_device)
    assert len(rename_cmd) == 2 + len(sample_name) + 2
    assert rename_cmd[0] == (cmd_rename_device & 0xFF)
    assert rename_cmd[1] == len(sample_name)
    assert rename_cmd[2:-2] == sample_name.encode("ascii")
    assert struct.unpack_from("<H", rename_cmd, len(rename_cmd) - 2)[0] == crc16_itu_t(rename_cmd[:-2])

    ack_frame = encode_command(cmd_ack, len(sample_name))
    ok_ack, type_ack, arg_ack = decode_command(ack_frame)
    assert ok_ack and type_ack == (cmd_ack & 0xFF) and arg_ack == len(sample_name)

    nack_frame = encode_command(cmd_nack, len(sample_name))
    ok_nack, type_nack, arg_nack = decode_command(nack_frame)
    assert ok_nack and type_nack == (cmd_nack & 0xFF) and arg_nack == len(sample_name)

    bad_ack = bytearray(ack_frame)
    bad_ack[4] ^= 0xFF
    ok_bad_ack, _, _ = decode_command(bytes(bad_ack))
    assert not ok_bad_ack
    assert not decode_command(ack_frame[:4])[0]

    payload = bytes(range(100))
    body = struct.pack("<BHB", TYPE_DATA, 42, len(payload)) + payload + bytes(BLE_PAYLOAD_MAX - len(payload))
    frame = body + struct.pack("<H", crc16_itu_t(body))
    ok, ptype, seq, dec = decode_packet(frame)
    assert ok and ptype == TYPE_DATA and seq == 42 and dec == payload

    bad_frame = bytearray(frame)
    bad_frame[10] ^= 0xFF
    ok_bad, _, seq_bad, _ = decode_packet(bytes(bad_frame))
    assert not ok_bad and seq_bad == 42

    with tempfile.TemporaryDirectory() as td:
        out_path = Path(td) / "test.bin"
        writer = BinSessionWriter(out_path)
        assert writer.write_chunk(1, b"ABC") is True
        assert writer.write_chunk(1, b"ABC") is False
        assert writer.write_chunk(2, b"DEF") is True
        writer.commit()
        assert out_path.read_bytes() == b"ABCDEF"
        assert not writer.tmp_path.exists()

    print("SELF-TEST PASSED: CRC16, 5B cmd/rename/ACK/NACK, 244B frame, seq dedup, and atomic .bin commit OK.")
