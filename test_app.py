#!/usr/bin/env python3
"""3-layer verification test suite for Holter BLE .bin Downloader.

Layer 1: Protocol & Config (`python main.py --self-test` subprocess).
Layer 2: Mock BLE Worker (`rename_device` ACK/NACK/Timeout + `download` atomic `.bin`).
Layer 3: Offscreen PyQt5 Smoke Test & Light/Dark PNG screenshot capture.
"""

from __future__ import annotations

import asyncio
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

# Force Qt offscreen rendering before importing PyQt5 so tests run headless.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and Path(r"C:\Windows\Fonts").is_dir():
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from PyQt5.QtGui import QValidator
from PyQt5.QtWidgets import QApplication

from ble_worker import BleBridge, BleWorker
from config import BleConfig, load_config
from protocol import (
    BLE_PAYLOAD_MAX,
    DEVICE_NAME_SUFFIX_MAX,
    TYPE_DATA,
    TYPE_END,
    crc16_itu_t,
    decode_command,
    encode_command,
    encode_rename_command,
)
from theme import get_theme_qss
from ui import BleDownloaderWindow

SCREENSHOT_DIR = Path(
    r"C:\Users\HP\.gemini\antigravity\brain\a0d93cf9-af83-49c9-b8bd-7cf15b122917"
)
LIGHT_SCREENSHOT = SCREENSHOT_DIR / "preview_light.png"
DARK_SCREENSHOT = SCREENSHOT_DIR / "preview_dark.png"


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0]])
    return app


def _make_ble_frame(ptype: int, seq: int, payload: bytes = b"") -> bytes:
    """Build a valid 244-byte BLE ARQ frame matching ble_thread.c."""
    if len(payload) > BLE_PAYLOAD_MAX:
        raise ValueError(f"Payload too large: {len(payload)} > {BLE_PAYLOAD_MAX}")
    body = (
        struct.pack("<BHB", ptype, seq, len(payload))
        + payload
        + bytes(BLE_PAYLOAD_MAX - len(payload))
    )
    return body + struct.pack("<H", crc16_itu_t(body))


def _make_test_config() -> BleConfig:
    """Use local .env config if present, else synthetic placeholder values for mock tests."""
    try:
        return load_config()
    except RuntimeError:
        return BleConfig(
            service_uuid="00000001-0000-1000-8000-00805f9b34fb",
            tx_uuid="00000002-0000-1000-8000-00805f9b34fb",
            rx_uuid="00000003-0000-1000-8000-00805f9b34fb",
            cmd_read_storage=0x11,
            cmd_rename_device=0x12,
            cmd_ack=0x13,
            cmd_nack=0x14,
        )


class TestLayer1ProtocolAndConfig(unittest.TestCase):
    """Layer 1: Verify CLI --self-test subprocess passes."""

    def test_main_self_test_exits_zero(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(PROJECT_DIR / "main.py"), "--self-test"],
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"--self-test failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        self.assertIn("SELF-TEST PASSED", proc.stdout)


class TestLayer2MockBleWorker(unittest.TestCase):
    """Layer 2: Verify BleWorker rename_device & download with mocked Bleak."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapp()

    def setUp(self) -> None:
        self.cfg = _make_test_config()
        self.bridge = BleBridge()
        self.worker = BleWorker(self.bridge, self.cfg)

    def tearDown(self) -> None:
        self.worker.shutdown()
        self.worker.thread.join(timeout=1.0)
        if not self.worker.loop.is_closed():
            self.worker.loop.close()

    def _make_mock_client(self, mtu: int = 247) -> MagicMock:
        client = MagicMock()
        client.is_connected = True
        client.mtu_size = mtu
        client._notify_cb = None

        async def _start_notify(uuid: str, cb) -> None:
            client._notify_cb = cb

        async def _stop_notify(uuid: str) -> None:
            client._notify_cb = None

        async def _disconnect() -> None:
            client.is_connected = False

        client.start_notify = AsyncMock(side_effect=_start_notify)
        client.stop_notify = AsyncMock(side_effect=_stop_notify)
        client.disconnect = AsyncMock(side_effect=_disconnect)
        client.write_gatt_char = AsyncMock()
        return client

    def test_rename_case_a_ack_disconnect_and_rescan(self) -> None:
        """Case A: ACK with matching length -> emit rename_done, disconnect, and auto-scan."""
        client = self._make_mock_client()
        self.worker.client = client
        target_name = "Holter-Chest1"
        expected_len = len(target_name.encode("ascii"))

        async def _on_write(uuid: str, data: bytes, response: bool = False) -> None:
            if uuid == self.cfg.rx_uuid and client._notify_cb is not None:
                ack_frame = encode_command(self.cfg.cmd_ack, expected_len)
                client._notify_cb(0, bytearray(ack_frame))

        client.write_gatt_char = AsyncMock(side_effect=_on_write)

        rename_done_events: list[str] = []
        rename_error_events: list[str] = []
        scan_done_events: list[list[tuple[str, str]]] = []

        self.bridge.rename_done.connect(rename_done_events.append)
        self.bridge.rename_error.connect(rename_error_events.append)
        self.bridge.scan_done.connect(scan_done_events.append)

        fake_devices = [
            SimpleNamespace(name=target_name, address="AA:BB:CC:DD:EE:42"),
            SimpleNamespace(name="OtherDevice", address="11:22:33:44:55:66"),
        ]

        with patch(
            "ble_worker.BleakScanner.discover",
            new=AsyncMock(return_value=fake_devices),
        ) as mock_discover:
            asyncio.run(
                self.worker.rename_device(
                    new_name=target_name, ack_timeout_s=1.0, rescan_delay_s=0.05
                )
            )

        # Verify variable-length rename command written to rx_uuid.
        expected_cmd = encode_rename_command(target_name, self.cfg.cmd_rename_device)
        self.assertEqual(expected_cmd[0], self.cfg.cmd_rename_device)
        self.assertEqual(expected_cmd[1], expected_len)
        client.write_gatt_char.assert_awaited_once_with(
            self.cfg.rx_uuid, expected_cmd, response=False
        )

        # Verify rename_done emitted and no errors.
        self.assertEqual(rename_done_events, [target_name])
        self.assertEqual(rename_error_events, [])

        # Verify client disconnected and cleared.
        client.disconnect.assert_awaited_once()
        self.assertIsNone(self.worker.client)

        # Verify scan() was automatically triggered and returned target_name.
        mock_discover.assert_awaited_once()
        self.assertEqual(len(scan_done_events), 1)
        discovered_names = [name for name, _addr in scan_done_events[0]]
        self.assertIn(target_name, discovered_names)
        self.assertNotIn("OtherDevice", discovered_names)

    def test_rename_case_b_nack_keeps_connection(self) -> None:
        """Case B: NACK -> emit rename_error and do NOT disconnect client."""
        client = self._make_mock_client()
        self.worker.client = client
        target_name = "Holter-Chest1"

        async def _on_write(uuid: str, data: bytes, response: bool = False) -> None:
            if uuid == self.cfg.rx_uuid and client._notify_cb is not None:
                nack_frame = encode_command(self.cfg.cmd_nack, len(target_name))
                client._notify_cb(0, bytearray(nack_frame))

        client.write_gatt_char = AsyncMock(side_effect=_on_write)

        rename_done_events: list[str] = []
        rename_error_events: list[str] = []
        self.bridge.rename_done.connect(rename_done_events.append)
        self.bridge.rename_error.connect(rename_error_events.append)

        with patch("ble_worker.BleakScanner.discover", new=AsyncMock()) as mock_discover:
            asyncio.run(
                self.worker.rename_device(
                    new_name=target_name, ack_timeout_s=1.0, rescan_delay_s=0.05
                )
            )

        self.assertEqual(rename_done_events, [])
        self.assertEqual(len(rename_error_events), 1)
        self.assertIn("NACK", rename_error_events[0])
        client.disconnect.assert_not_awaited()
        self.assertIs(self.worker.client, client)
        self.assertTrue(client.is_connected)
        mock_discover.assert_not_awaited()

    def test_rename_case_c_timeout_emits_error_cleanly(self) -> None:
        """Case C: Timeout waiting for ACK -> emit rename_error cleanly without disconnect."""
        client = self._make_mock_client()
        self.worker.client = client

        rename_done_events: list[str] = []
        rename_error_events: list[str] = []
        self.bridge.rename_done.connect(rename_done_events.append)
        self.bridge.rename_error.connect(rename_error_events.append)

        asyncio.run(
            self.worker.rename_device(
                new_name="Holter-Chest1", ack_timeout_s=0.5, rescan_delay_s=0.05
            )
        )

        self.assertEqual(rename_done_events, [])
        self.assertEqual(len(rename_error_events), 1)
        self.assertIn("timed out", rename_error_events[0].lower())
        client.disconnect.assert_not_awaited()
        self.assertIs(self.worker.client, client)
        self.assertIsNone(self.worker._busy_op)

    def test_download_atomic_bin_output(self) -> None:
        """Download TYPE_DATA (with duplicate SEQ) + TYPE_END -> atomic .bin output."""
        client = self._make_mock_client(mtu=247)
        self.worker.client = client

        chunk1 = bytes(range(120))
        chunk2 = bytes(reversed(range(80)))
        frames = [
            _make_ble_frame(TYPE_DATA, seq=1, payload=chunk1),
            _make_ble_frame(TYPE_DATA, seq=1, payload=chunk1),  # Duplicate SEQ -> deduped
            _make_ble_frame(TYPE_DATA, seq=2, payload=chunk2),
            _make_ble_frame(TYPE_END, seq=3, payload=b""),
        ]
        written_cmds: list[bytes] = []

        async def _on_write(uuid: str, data: bytes, response: bool = False) -> None:
            self.assertEqual(uuid, self.cfg.rx_uuid)
            written_cmds.append(bytes(data))
            if frames and client._notify_cb is not None:
                client._notify_cb(0, bytearray(frames.pop(0)))

        client.write_gatt_char = AsyncMock(side_effect=_on_write)

        done_events: list[tuple[str, int]] = []
        error_events: list[str] = []
        self.bridge.download_done.connect(lambda p, n: done_events.append((p, n)))
        self.bridge.download_error.connect(error_events.append)

        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "holter_capture.bin"
            tmp_path = target.with_suffix(".bin.tmp")

            asyncio.run(self.worker.download(target))

            self.assertEqual(error_events, [])
            self.assertEqual(done_events, [(str(target), len(chunk1) + len(chunk2))])
            self.assertTrue(target.exists(), "Final .bin file should exist after commit")
            self.assertFalse(tmp_path.exists(), "Temporary .bin.tmp should be atomically renamed")
            self.assertEqual(target.read_bytes(), chunk1 + chunk2)

        # Verify initial READ_STORAGE command + ACKs for seq 1, 1, 2, and END seq 3.
        self.assertGreaterEqual(len(written_cmds), 5)
        ok0, t0, a0 = decode_command(written_cmds[0])
        self.assertTrue(ok0 and t0 == self.cfg.cmd_read_storage and a0 == 0)
        decoded_acks = [decode_command(cmd) for cmd in written_cmds[1:]]
        self.assertEqual(
            decoded_acks,
            [
                (True, self.cfg.cmd_ack, 1),
                (True, self.cfg.cmd_ack, 1),
                (True, self.cfg.cmd_ack, 2),
                (True, self.cfg.cmd_ack, 3),
            ],
        )


class TestLayer3OffscreenUiAndScreenshots(unittest.TestCase):
    """Layer 3: Offscreen PyQt5 smoke tests + Light/Dark PNG preview capture."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapp()
        cls.app.setStyleSheet(get_theme_qss(dark=False))

    def setUp(self) -> None:
        self.cfg = load_config()
        self.win = BleDownloaderWindow(self.cfg)
        # Prevent accidental real BLE calls and close unawaited coroutines cleanly.
        self.win.worker.submit = MagicMock(side_effect=lambda coro: coro.close())

    def tearDown(self) -> None:
        self.win.close()
        self.win.worker.thread.join(timeout=1.0)
        if not self.win.worker.loop.is_closed():
            self.win.worker.loop.close()
        self.app.processEvents()

    def test_theme_toggling_light_and_dark(self) -> None:
        """Verify Light -> Dark -> Light runtime theme switching."""
        self.assertFalse(self.win.is_dark_theme)
        self.assertEqual(self.win.theme_btn.text(), "Dark Mode")

        self.win.toggle_theme()
        self.assertTrue(self.win.is_dark_theme)
        self.assertEqual(self.win.theme_btn.text(), "Light Mode")
        self.assertIn("#0B1120", self.app.styleSheet())

        self.win.toggle_theme()
        self.assertFalse(self.win.is_dark_theme)
        self.assertEqual(self.win.theme_btn.text(), "Dark Mode")
        self.assertIn("#F4F7FA", self.app.styleSheet())

    def test_rename_suffix_validator(self) -> None:
        """Verify custom rename suffix validator and warning popup when length > 16."""
        validator = self.win.rename_id_edit.validator()
        self.assertIsNotNone(validator)

        for valid_text in ("042", "Chest1", "BN_05-A"):
            state, _, _ = validator.validate(valid_text, 0)
            self.assertEqual(state, QValidator.Acceptable, f"Expected {valid_text!r} acceptable")

        for invalid_text in ("Chest 1", "BN@05", "TiếngViệt"):
            state, _, _ = validator.validate(invalid_text, 0)
            self.assertNotEqual(state, QValidator.Acceptable, f"Expected {invalid_text!r} rejected")

        # Check button gating while connected
        self.win._on_connected("Holter-042", 247)
        self.win.rename_id_edit.setText("")
        self.assertFalse(self.win.rename_btn.isEnabled())
        self.win.rename_id_edit.setText("Chest1")
        self.assertEqual(self.win._parse_rename_name(), "Holter-Chest1")
        self.assertTrue(self.win.rename_btn.isEnabled())

        # Entering > 16 chars should trigger QMessageBox.warning and block sending rename command
        with patch("ui.QMessageBox.warning") as mock_warn:
            self.win.rename_id_edit.setText("A" * (DEVICE_NAME_SUFFIX_MAX + 1))
            mock_warn.assert_called_once()
            self.assertIsNone(self.win._parse_rename_name())
            self.win._on_rename()
            self.assertEqual(mock_warn.call_count, 2)
            self.assertEqual(self.win._ui_state, "connected")

    def test_ui_state_transitions(self) -> None:
        """Verify Idle -> Connected -> Renaming -> Downloading -> Done transitions."""
        # 1. Idle
        self.assertEqual(self.win._ui_state, "idle")
        self.assertTrue(self.win.scan_btn.isEnabled())
        self.assertFalse(self.win.rename_id_edit.isEnabled())
        self.assertFalse(self.win.rename_btn.isEnabled())
        self.assertFalse(self.win.download_btn.isEnabled())
        self.assertFalse(self.win.cancel_btn.isVisible())

        # 2. Connected
        self.win._on_scan_done([("Holter-042", "AA:BB:CC:DD:EE:42")])
        self.win._on_connected("Holter-042", 247)
        self.assertEqual(self.win._ui_state, "connected")
        self.assertIn("Holter-042", self.win.conn_pill.text())
        self.assertFalse(self.win.scan_btn.isEnabled())
        self.assertTrue(self.win.connect_btn.isEnabled())
        self.assertEqual(self.win.connect_btn.text(), "Disconnect")
        self.assertTrue(self.win.rename_id_edit.isEnabled())
        self.assertTrue(self.win.download_btn.isEnabled())

        # 3. Renaming
        self.win.rename_id_edit.setText("Chest1")
        self.win._on_rename()
        self.assertEqual(self.win._ui_state, "renaming")
        self.assertIn("Renaming", self.win.conn_pill.text())
        self.assertFalse(self.win.rename_btn.isEnabled())
        self.assertFalse(self.win.download_btn.isEnabled())
        self.assertFalse(self.win.connect_btn.isEnabled())

        # Recover to connected (e.g. after a simulated rename error) then download
        self.win._on_rename_error("Simulated NACK")
        self.assertEqual(self.win._ui_state, "connected")

        # 4. Downloading
        self.win.path_edit.setText(str(PROJECT_DIR / "sample_out.bin"))
        self.win._on_download()
        self.assertEqual(self.win._ui_state, "downloading")
        self.assertIn("Downloading", self.win.conn_pill.text())
        self.assertFalse(self.win.download_btn.isEnabled())
        self.assertFalse(self.win.rename_btn.isEnabled())
        self.assertTrue(self.win.cancel_btn.isEnabled())

        # 5. Done
        self.win._on_progress(1024 * 64, 38.4)
        self.win._on_download_done(str(PROJECT_DIR / "sample_out.bin"), 1024 * 128)
        self.assertEqual(self.win._ui_state, "connected")
        self.assertEqual(self.win.progress_bar.value(), 100)
        self.assertTrue(self.win.open_folder_btn.isEnabled())
        self.assertTrue(self.win.download_btn.isEnabled())

    def test_capture_light_and_dark_screenshots(self) -> None:
        """Render and save Light and Dark preview screenshots in realistic connected state."""
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

        # Populate realistic connected sample state: Holter-042, 65% progress.
        self.win._on_scan_done(
            [
                ("Holter-042", "AA:BB:CC:DD:EE:42"),
                ("Holter-Chest1", "AA:BB:CC:DD:EE:07"),
            ]
        )
        self.win.device_combo.setCurrentIndex(0)
        self.win._on_connected("Holter-042", 247)
        self.win.rename_id_edit.setText("Chest1")
        self.win.path_edit.setText(r"E:\Holter\captures\holter_042_20261126.bin")
        self.win.progress_bar.setRange(0, 100)
        self.win.progress_bar.setValue(65)
        self.win.downloaded_lbl.setText("Downloaded: 1,664.0 KiB")
        self.win.speed_lbl.setText("Speed: 38.4 KB/s")
        self.win.open_folder_btn.setEnabled(True)
        self.win.status_lbl.setText(
            "Status: Connected to Holter-042 — Flash transfer 65% complete."
        )

        # Ensure Light theme is active first.
        if self.win.is_dark_theme:
            self.win.toggle_theme()
        self.app.setStyleSheet(get_theme_qss(dark=False))
        self.win.show()
        self.app.processEvents()

        light_ok = self.win.grab().save(str(LIGHT_SCREENSHOT), "PNG")
        self.assertTrue(light_ok, f"Failed to save {LIGHT_SCREENSHOT}")
        self.assertTrue(LIGHT_SCREENSHOT.exists())
        self.assertGreater(LIGHT_SCREENSHOT.stat().st_size, 0)

        # Switch to Dark theme and capture Dark screenshot.
        self.win.toggle_theme()
        self.app.processEvents()

        dark_ok = self.win.grab().save(str(DARK_SCREENSHOT), "PNG")
        self.assertTrue(dark_ok, f"Failed to save {DARK_SCREENSHOT}")
        self.assertTrue(DARK_SCREENSHOT.exists())
        self.assertGreater(DARK_SCREENSHOT.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
