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
)


@dataclass(frozen=True)
class BleConfig:
    service_uuid: str
    tx_uuid: str
    rx_uuid: str
    cmd_read_storage: int
    cmd_rename_device: int = 0x00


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

    # Base 0 allows both hex (0xAA) and decimal (170) command values in .env.
    try:
        cmd_read = int(resolved["CMD_READ_STORAGE"], 0)
    except ValueError as exc:
        raise RuntimeError(f"Invalid CMD_READ_STORAGE value: {resolved['CMD_READ_STORAGE']}") from exc
    if not (0 <= cmd_read <= 0xFF):
        raise RuntimeError(f"CMD_READ_STORAGE must be a single byte (0x00..0xFF), got {cmd_read}")

    # Optional rename opcode; default 0x00 keeps existing .env files compatible.
    raw_rename = os.environ.get("CMD_RENAME_DEVICE") or file_vals.get("CMD_RENAME_DEVICE", "")
    if raw_rename:
        try:
            cmd_rename = int(raw_rename, 0)
        except ValueError as exc:
            raise RuntimeError(f"Invalid CMD_RENAME_DEVICE value: {raw_rename}") from exc
        if not (0 <= cmd_rename <= 0xFF):
            raise RuntimeError(f"CMD_RENAME_DEVICE must be a single byte (0x00..0xFF), got {cmd_rename}")
    else:
        cmd_rename = 0x00

    return BleConfig(
        service_uuid=resolved["BT_UUID_NUS_VAL"],
        tx_uuid=resolved["BT_UUID_NUS_TX_VAL"],
        rx_uuid=resolved["BT_UUID_NUS_RX_VAL"],
        cmd_read_storage=cmd_read,
        cmd_rename_device=cmd_rename,
    )
