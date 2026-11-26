"""Load BLE UUID configuration from local .env without hardcoding secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

REQUIRED_KEYS = (
    "BT_UUID_NUS_VAL",
    "BT_UUID_NUS_TX_VAL",
    "BT_UUID_NUS_RX_VAL",
    "CMD_READ_STORAGE",
    "CMD_RENAME_DEVICE",
    "CMD_ACK",
    "CMD_NACK",
)


@dataclass(frozen=True)
class BleConfig:
    service_uuid: str
    tx_uuid: str
    rx_uuid: str
    cmd_read_storage: int
    cmd_rename_device: int
    cmd_ack: int
    cmd_nack: int


def _parse_opcode(key: str, raw_val: str) -> int:
    """Parse a single-byte opcode (hex or decimal) from .env."""
    try:
        val = int(raw_val, 0)
    except ValueError as exc:
        raise RuntimeError(f"Invalid {key} value: {raw_val}") from exc
    if not (0 <= val <= 0xFF):
        raise RuntimeError(f"{key} must be a single byte (0..255), got {val}")
    return val


def _parse_env_file(path: Path) -> Dict[str, str]:
    """Parse KEY=VALUE lines from .env without requiring python-dotenv."""
    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def load_config(env_path: Path | None = None) -> BleConfig:
    """Load required BLE UUIDs and read command from .env (env vars override file)."""
    path = env_path or (Path(__file__).resolve().parent / ".env")
    file_vals = _parse_env_file(path) if path.exists() else {}

    resolved: Dict[str, str] = {}
    missing = []
    for key in REQUIRED_KEYS:
        val = os.environ.get(key) or file_vals.get(key, "")
        if not val:
            missing.append(key)
        else:
            resolved[key] = val

    if missing:
        hint = f"Missing .env file at {path}" if not path.exists() else f"Missing key(s) in {path}"
        raise RuntimeError(
            f"{hint}: {', '.join(missing)}. Create .env and define the required BLE UUIDs."
        )

    cmd_read = _parse_opcode("CMD_READ_STORAGE", resolved["CMD_READ_STORAGE"])
    cmd_rename = _parse_opcode("CMD_RENAME_DEVICE", resolved["CMD_RENAME_DEVICE"])
    cmd_ack = _parse_opcode("CMD_ACK", resolved["CMD_ACK"])
    cmd_nack = _parse_opcode("CMD_NACK", resolved["CMD_NACK"])

    return BleConfig(
        service_uuid=resolved["BT_UUID_NUS_VAL"],
        tx_uuid=resolved["BT_UUID_NUS_TX_VAL"],
        rx_uuid=resolved["BT_UUID_NUS_RX_VAL"],
        cmd_read_storage=cmd_read,
        cmd_rename_device=cmd_rename,
        cmd_ack=cmd_ack,
        cmd_nack=cmd_nack,
    )
