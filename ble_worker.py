"""Background asyncio + bleak worker managing BLE connection and ARQ transfer."""

from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from typing import Optional

from bleak import BleakClient, BleakScanner
from PyQt5.QtCore import QObject, pyqtSignal

from config import BleConfig
from protocol import (
    DEVICE_NAME_MAX_LEN,
    DEVICE_NAME_PREFIX,
    MIN_ATT_MTU,
    TYPE_DATA,
    TYPE_END,
    BinSessionWriter,
    decode_command,
    decode_packet,
    encode_command,
    encode_rename_command,
)

PACKET_TIMEOUT_S = 12.0


class BleBridge(QObject):
    """Thread-safe Qt signals emitted by BleWorker to the UI thread."""

    scan_done = pyqtSignal(list)
    scan_error = pyqtSignal(str)
    connected = pyqtSignal(str, int)
    disconnected = pyqtSignal(str)
    rename_done = pyqtSignal(str)
    rename_error = pyqtSignal(str)
    progress = pyqtSignal(int, float)  # bytes_written, kb_per_sec
    download_done = pyqtSignal(str, int)  # path, total_bytes
    download_error = pyqtSignal(str)
    status_text = pyqtSignal(str)


class BleWorker:
    """Runs bleak coroutines on a dedicated asyncio thread."""

    def __init__(self, bridge: BleBridge, cfg: BleConfig, keep_flash: bool = False) -> None:
        self.bridge = bridge
        self.cfg = cfg
        self.keep_flash = keep_flash
        self.client: Optional[BleakClient] = None
        self.device_name = ""
        self.cancel_event = threading.Event()
        self._busy_op: Optional[str] = None

        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def _run_loop(self) -> None:
        """Keep a persistent asyncio loop so bleak never blocks the Qt GUI thread."""
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro) -> None:
        """Schedule an async BLE operation from the Qt main thread."""
        asyncio.run_coroutine_threadsafe(coro, self.loop)

    async def scan(self) -> None:
        self.bridge.status_text.emit("Scanning for Holter devices...")
        try:
            devices = await BleakScanner.discover(timeout=5.0)
            # Keep only Holter-* devices to avoid cluttering the picker.
            items = [
                (d.name, d.address)
                for d in devices
                if d.name and "holter" in d.name.lower()
            ]
            items.sort(key=lambda x: x[0].lower())
            self.bridge.scan_done.emit(items)
        except Exception as exc:
            self.bridge.scan_done.emit([])
            err_l = str(exc).lower()
            if any(k in err_l for k in ("not ready", "turned off", "radio", "adapter", "bluetooth")):
                self.bridge.scan_error.emit("Bluetooth appears to be OFF. Please turn on Bluetooth and try again.")
            else:
                self.bridge.scan_error.emit(f"Scan failed: {exc}")

    async def connect(self, address: str, name: str) -> None:
        self.bridge.status_text.emit(f"Connecting to {name}...")
        try:
            if self.client and self.client.is_connected:
                await self.client.disconnect()
            client = BleakClient(
                address,
                disconnected_callback=lambda _c: self.bridge.disconnected.emit("Device disconnected."),
            )
            await client.connect(timeout=10.0)
            self.client = client
            self.device_name = name
            mtu = getattr(client, "mtu_size", 0) or 0
            self.bridge.connected.emit(name, mtu)
        except Exception as exc:
            self.client = None
            self.bridge.disconnected.emit(f"Connection failed: {exc}")

    async def disconnect(self) -> None:
        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.client = None
        self.bridge.disconnected.emit("Disconnected")

    async def rename_device(
        self,
        new_name: str,
        ack_timeout_s: float = 5.0,
        rescan_delay_s: float = 1.5,
    ) -> None:
        if self._busy_op is not None:
            self.bridge.rename_error.emit(f"Cannot rename while {self._busy_op} is in progress.")
            return

        if not self.client or not self.client.is_connected:
            self.bridge.rename_error.emit("Device is not connected.")
            return

        clean_name = new_name.strip() if isinstance(new_name, str) else ""
        if (
            not clean_name.startswith(DEVICE_NAME_PREFIX)
            or len(clean_name) <= len(DEVICE_NAME_PREFIX)
            or len(clean_name) > DEVICE_NAME_MAX_LEN
        ):
            self.bridge.rename_error.emit(
                f"Invalid device name '{new_name}'. Must be '{DEVICE_NAME_PREFIX}<suffix>' (max {DEVICE_NAME_MAX_LEN} chars)."
            )
            return

        try:
            rename_frame = encode_rename_command(clean_name, self.cfg.cmd_rename_device)
        except ValueError as exc:
            self.bridge.rename_error.emit(str(exc))
            return

        expected_len = len(clean_name.encode("ascii"))
        self._busy_op = "rename"
        rx_queue: asyncio.Queue[bytes] = asyncio.Queue()
        notify_started = False

        def on_notify(_handle: int, data: bytearray) -> None:
            rx_queue.put_nowait(bytes(data))

        try:
            self.bridge.status_text.emit(f"Renaming device to {clean_name}...")
            await self.client.start_notify(self.cfg.tx_uuid, on_notify)
            notify_started = True
            await self.client.write_gatt_char(
                self.cfg.rx_uuid,
                rename_frame,
                response=False,
            )

            try:
                raw = await asyncio.wait_for(rx_queue.get(), timeout=ack_timeout_s)
            except asyncio.TimeoutError:
                self.bridge.rename_error.emit(
                    f"Rename timed out after {ack_timeout_s:.1f}s waiting for device ACK."
                )
                return

            ok, cmd_type, arg = decode_command(raw)
            if not ok:
                self.bridge.rename_error.emit("Rename failed: invalid response frame or CRC mismatch.")
                return

            if cmd_type == self.cfg.cmd_nack:
                self.bridge.rename_error.emit(
                    f"Device rejected rename to {clean_name} (NACK, arg={arg})."
                )
                return

            if cmd_type != self.cfg.cmd_ack or arg != expected_len:
                self.bridge.rename_error.emit(
                    f"Unexpected rename response (type=0x{cmd_type:02X}, arg={arg}, expected={expected_len})."
                )
                return

            self.bridge.rename_done.emit(clean_name)

            if self.client and self.client.is_connected:
                try:
                    await self.client.stop_notify(self.cfg.tx_uuid)
                except Exception:
                    pass
                notify_started = False
                try:
                    await self.client.disconnect()
                except Exception:
                    pass
            self.client = None

            # Allow nRF52840 time to restart advertising with the updated Holter-<suffix> name.
            await asyncio.sleep(rescan_delay_s)
            self.bridge.status_text.emit("Refreshing device list...")
            await self.scan()

        except Exception as exc:
            self.bridge.rename_error.emit(f"Rename failed: {exc}")
        finally:
            if notify_started and self.client and self.client.is_connected:
                try:
                    await self.client.stop_notify(self.cfg.tx_uuid)
                except Exception:
                    pass
            self._busy_op = None

    async def download(self, target_path: Path) -> None:
        if self._busy_op is not None:
            self.bridge.download_error.emit(f"Cannot download while {self._busy_op} is in progress.")
            return

        if not self.client or not self.client.is_connected:
            self.bridge.download_error.emit("Device is not connected.")
            return

        mtu = getattr(self.client, "mtu_size", 0) or 0
        if mtu and mtu < MIN_ATT_MTU:
            self.bridge.download_error.emit(
                f"Bluetooth MTU too small ({mtu} < {MIN_ATT_MTU}). Cannot transfer."
            )
            return

        self._busy_op = "download"
        self.cancel_event.clear()
        rx_queue: asyncio.Queue[bytes] = asyncio.Queue()
        writer: Optional[BinSessionWriter] = None

        def on_notify(_handle: int, data: bytearray) -> None:
            rx_queue.put_nowait(bytes(data))

        try:
            writer = BinSessionWriter(target_path)
            await self.client.start_notify(self.cfg.tx_uuid, on_notify)
            await self.client.write_gatt_char(
                self.cfg.rx_uuid,
                encode_command(self.cfg.cmd_read_storage, 0),
                response=False,
            )

            start_ts = time.monotonic()
            last_ui_ts = start_ts

            while True:
                if self.cancel_event.is_set():
                    writer.abort()
                    self.bridge.download_error.emit("Download cancelled.")
                    return

                if not self.client.is_connected:
                    writer.abort()
                    self.bridge.download_error.emit("Connection lost during download.")
                    return

                try:
                    raw = await asyncio.wait_for(rx_queue.get(), timeout=PACKET_TIMEOUT_S)
                except asyncio.TimeoutError:
                    writer.abort()
                    self.bridge.download_error.emit("Device stopped responding (timeout).")
                    return

                ok, ptype, seq, payload = decode_packet(raw)
                if not ok:
                    await self.client.write_gatt_char(
                        self.cfg.rx_uuid,
                        encode_command(self.cfg.cmd_nack, seq),
                        response=False,
                    )
                    continue

                if ptype == TYPE_DATA:
                    # Deduplicate retransmitted SEQ so lost ACKs never duplicate bytes in .bin.
                    writer.write_chunk(seq, payload)
                    await self.client.write_gatt_char(
                        self.cfg.rx_uuid,
                        encode_command(self.cfg.cmd_ack, seq),
                        response=False,
                    )
                    # Throttle UI progress signals to ~6-7 Hz for smooth rendering.
                    now = time.monotonic()
                    if now - last_ui_ts >= 0.15:
                        elapsed = max(0.05, now - start_ts)
                        kbps = (writer.bytes_written / 1024.0) / elapsed
                        self.bridge.progress.emit(writer.bytes_written, kbps)
                        last_ui_ts = now

                elif ptype == TYPE_END:
                    total_bytes = writer.bytes_written
                    # Commit and fsync .bin BEFORE ACKing END, because END ACK triggers Flash erase on node.
                    writer.commit()
                    if not self.keep_flash:
                        await self.client.write_gatt_char(
                            self.cfg.rx_uuid,
                            encode_command(self.cfg.cmd_ack, seq),
                            response=False,
                        )
                    self.bridge.download_done.emit(str(target_path), total_bytes)
                    return

        except Exception as exc:
            if writer is not None:
                writer.abort()
            self.bridge.download_error.emit(f"Download failed: {exc}")
        finally:
            if self.client and self.client.is_connected:
                try:
                    await self.client.stop_notify(self.cfg.tx_uuid)
                except Exception:
                    pass
            self._busy_op = None

    def shutdown(self) -> None:
        self.cancel_event.set()
        if self.client and self.client.is_connected:
            try:
                fut = asyncio.run_coroutine_threadsafe(self.client.disconnect(), self.loop)
                fut.result(timeout=2.0)
            except Exception:
                pass
        self.loop.call_soon_threadsafe(self.loop.stop)
