"""Clinical Medical Desktop UI for HolterSync (PyQt5)."""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QRegularExpression
from PyQt5.QtGui import QRegularExpressionValidator
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ble_worker import BleBridge, BleWorker
from config import BleConfig
from protocol import DEVICE_NAME_PREFIX, DEVICE_NAME_SUFFIX_MAX
from theme import get_theme_qss

RENAME_SUFFIX_RE = re.compile(rf"^[A-Za-z0-9_-]{{1,{DEVICE_NAME_SUFFIX_MAX}}}$")


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after mutating a Qt dynamic property."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _make_card(parent: QWidget) -> tuple[QFrame, QVBoxLayout]:
    """Create an elevated clinical card container with consistent padding."""
    card = QFrame(parent)
    card.setProperty("card", True)
    card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    return card, layout


class BleDownloaderWindow(QMainWindow):
    """Clinical Medical Dashboard for Holter BLE connection, renaming, and Flash download."""

    def __init__(self, cfg: BleConfig, keep_flash: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("HolterSync — BLE Data Acquisition")
        self.setMinimumSize(680, 520)
        self.resize(740, 560)

        self.bridge = BleBridge()
        self.worker = BleWorker(self.bridge, cfg, keep_flash=keep_flash)

        self.is_dark_theme = False
        self.is_connected = False
        self.connected_name = ""
        self.connected_mtu = 0
        self._ui_state = "idle"
        self._pending_renamed_device: Optional[str] = None
        self._rescanning_after_rename = False
        self._last_saved_path: Optional[Path] = None
        self._rename_length_warned = False

        self._build_ui()
        self._connect_signals()
        # Prepare a fresh timestamped filename for the first download session.
        self._update_default_filename()
        self._set_ui_state("idle")

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        # 1. Header Bar
        header = QFrame(central)
        header.setObjectName("headerBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)
        header_layout.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_lbl = QLabel("HolterSync")
        title_lbl.setProperty("role", "appTitle")
        subtitle_lbl = QLabel("BLE Data Acquisition & Flash Sync")
        subtitle_lbl.setProperty("role", "appSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(subtitle_lbl)
        header_layout.addLayout(title_col)

        header_layout.addStretch(1)

        self.conn_pill = QLabel("● Disconnected")
        self.conn_pill.setProperty("badge", True)
        self.conn_pill.setProperty("status", "disconnected")
        header_layout.addWidget(self.conn_pill)

        self.theme_btn = QPushButton("Dark Mode")
        self.theme_btn.setProperty("variant", "ghost")
        self.theme_btn.setToolTip("Switch between Light Clinical Medical and Dark Medical Pro themes")
        header_layout.addWidget(self.theme_btn)

        root.addWidget(header)

        # 2. Device Connection Card
        conn_card, conn_layout = _make_card(central)
        conn_title = QLabel("DEVICE CONNECTION")
        conn_title.setProperty("role", "cardTitle")
        conn_layout.addWidget(conn_title)

        conn_row = QHBoxLayout()
        conn_row.setSpacing(8)
        dev_lbl = QLabel("Device")
        dev_lbl.setProperty("role", "fieldLabel")
        dev_lbl.setMinimumWidth(62)

        self.device_combo = QComboBox()
        self.device_combo.setProperty("mono", True)
        self.device_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.scan_btn = QPushButton("Scan")
        self.scan_btn.setProperty("variant", "secondary")
        self.scan_btn.setMinimumWidth(88)

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setProperty("variant", "primary")
        self.connect_btn.setMinimumWidth(110)

        conn_row.addWidget(dev_lbl)
        conn_row.addWidget(self.device_combo, 1)
        conn_row.addWidget(self.scan_btn)
        conn_row.addWidget(self.connect_btn)
        conn_layout.addLayout(conn_row)

        root.addWidget(conn_card)

        # 3. Device Identity (Rename - 0x00) Card
        rename_card, rename_layout = _make_card(central)
        rename_title = QLabel("DEVICE IDENTITY (RENAME — CMD 0x00)")
        rename_title.setProperty("role", "cardTitle")
        rename_layout.addWidget(rename_title)

        rename_row = QHBoxLayout()
        rename_row.setSpacing(8)

        id_lbl = QLabel("New Name")
        id_lbl.setProperty("role", "fieldLabel")
        id_lbl.setMinimumWidth(68)

        prefix_lbl = QLabel(DEVICE_NAME_PREFIX)
        prefix_lbl.setProperty("role", "prefix")

        self.rename_id_edit = QLineEdit()
        self.rename_id_edit.setProperty("mono", True)
        self.rename_id_edit.setPlaceholderText("e.g. Chest1, BN05")
        self.rename_id_edit.setValidator(
            QRegularExpressionValidator(
                QRegularExpression(r"[A-Za-z0-9_-]*"),
                self,
            )
        )
        self.rename_id_edit.setMinimumWidth(160)

        range_hint = QLabel(f"(1–{DEVICE_NAME_SUFFIX_MAX} chars: A-Z, 0-9, -, _)")
        range_hint.setProperty("role", "muted")

        self.rename_btn = QPushButton("Apply && Auto-Rescan")
        self.rename_btn.setProperty("variant", "secondary")
        self.rename_btn.setMinimumWidth(164)

        rename_row.addWidget(id_lbl)
        rename_row.addWidget(prefix_lbl)
        rename_row.addWidget(self.rename_id_edit)
        rename_row.addWidget(range_hint)
        rename_row.addStretch(1)
        rename_row.addWidget(self.rename_btn)
        rename_layout.addLayout(rename_row)

        self.rename_status_lbl = QLabel("Connect to a Holter device to rename its BLE identity.")
        self.rename_status_lbl.setProperty("inlineStatus", True)
        self.rename_status_lbl.setProperty("tone", "neutral")
        rename_layout.addWidget(self.rename_status_lbl)

        root.addWidget(rename_card)

        # 4. Flash Data Download (0xAA) Card
        dl_card, dl_layout = _make_card(central)
        dl_title = QLabel("FLASH DATA DOWNLOAD (CMD 0xAA)")
        dl_title.setProperty("role", "cardTitle")
        dl_layout.addWidget(dl_title)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        save_lbl = QLabel("Save to")
        save_lbl.setProperty("role", "fieldLabel")
        save_lbl.setMinimumWidth(62)

        self.path_edit = QLineEdit()
        self.path_edit.setProperty("mono", True)

        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.setMinimumWidth(96)

        path_row.addWidget(save_lbl)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_btn)
        dl_layout.addLayout(path_row)

        # Integrated progress bar + live transfer telemetry
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        dl_layout.addWidget(self.progress_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(16)
        self.downloaded_lbl = QLabel("Downloaded: 0.0 KiB")
        self.downloaded_lbl.setProperty("role", "metric")
        self.speed_lbl = QLabel("Speed: 0.0 KB/s")
        self.speed_lbl.setProperty("role", "metric")
        metrics_row.addWidget(self.downloaded_lbl)
        metrics_row.addWidget(self.speed_lbl)
        metrics_row.addStretch(1)
        dl_layout.addLayout(metrics_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.open_folder_btn = QPushButton("Open Folder")
        self.open_folder_btn.setProperty("variant", "ghost")
        self.open_folder_btn.setEnabled(False)

        action_row.addWidget(self.open_folder_btn)
        action_row.addStretch(1)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("variant", "danger")
        self.cancel_btn.setMinimumWidth(96)
        self.cancel_btn.setVisible(False)

        self.download_btn = QPushButton("Download Data")
        self.download_btn.setProperty("variant", "primary")
        self.download_btn.setMinimumSize(164, 36)

        action_row.addWidget(self.cancel_btn)
        action_row.addWidget(self.download_btn)
        dl_layout.addLayout(action_row)

        root.addWidget(dl_card)
        root.addStretch(1)

        # 5. Status Footer Bar
        footer = QFrame(central)
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 8, 12, 8)
        self.status_lbl = QLabel("Status: Turn on Bluetooth, then click Scan to discover Holter devices.")
        self.status_lbl.setProperty("role", "footer")
        footer_layout.addWidget(self.status_lbl)
        root.addWidget(footer)

    def _connect_signals(self) -> None:
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.scan_btn.clicked.connect(self._on_scan)
        self.connect_btn.clicked.connect(self._on_toggle_connect)
        self.device_combo.currentIndexChanged.connect(self._sync_action_buttons)
        self.rename_id_edit.textChanged.connect(self._on_rename_input_changed)
        self.rename_btn.clicked.connect(self._on_rename)
        self.browse_btn.clicked.connect(self._on_browse)
        self.download_btn.clicked.connect(self._on_download)
        self.cancel_btn.clicked.connect(self._on_cancel_download)
        self.open_folder_btn.clicked.connect(self._on_open_folder)

        # Thread-safe signals from BleWorker -> Qt main thread
        self.bridge.scan_done.connect(self._on_scan_done)
        self.bridge.scan_error.connect(self._on_scan_error)
        self.bridge.connected.connect(self._on_connected)
        self.bridge.disconnected.connect(self._on_disconnected)
        self.bridge.rename_done.connect(self._on_rename_done)
        self.bridge.rename_error.connect(self._on_rename_error)
        self.bridge.progress.connect(self._on_progress)
        self.bridge.download_done.connect(self._on_download_done)
        self.bridge.download_error.connect(self._on_download_error)
        self.bridge.status_text.connect(self._on_status_text)

    def toggle_theme(self) -> None:
        """Switch between Light Clinical Medical (default) and Dark Medical Pro at runtime."""
        self.is_dark_theme = not self.is_dark_theme
        qss = get_theme_qss(dark=self.is_dark_theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)
        self.theme_btn.setText("Light Mode" if self.is_dark_theme else "Dark Mode")

    def _set_header_pill(self, text: str, status: str) -> None:
        self.conn_pill.setText(text)
        self.conn_pill.setProperty("status", status)
        _repolish(self.conn_pill)

    def _set_rename_status(self, text: str, tone: str = "neutral") -> None:
        self.rename_status_lbl.setText(text)
        self.rename_status_lbl.setProperty("tone", tone)
        _repolish(self.rename_status_lbl)

    def _set_rename_input_invalid(self, invalid: bool) -> None:
        self.rename_id_edit.setProperty("invalid", invalid)
        _repolish(self.rename_id_edit)

    def _parse_rename_name(self) -> Optional[str]:
        suffix = self.rename_id_edit.text().strip()
        if not suffix or not RENAME_SUFFIX_RE.match(suffix):
            return None
        return f"{DEVICE_NAME_PREFIX}{suffix}"

    def _sync_action_buttons(self) -> None:
        """Keep Connect and Rename buttons consistent with current inputs and UI state."""
        if self._ui_state == "idle":
            self.connect_btn.setEnabled(self.device_combo.count() > 0)
        elif self._ui_state == "connected":
            self.rename_btn.setEnabled(bool(self.rename_id_edit.text().strip()))

    def _set_ui_state(self, state: str) -> None:
        """Apply the UI state machine so conflicting async BLE operations are prevented."""
        self._ui_state = state

        if state == "idle":
            self._set_header_pill("● Disconnected", "disconnected")
            self.scan_btn.setEnabled(True)
            self.device_combo.setEnabled(True)
            self.connect_btn.setText("Connect")
            self.connect_btn.setProperty("variant", "primary")
            _repolish(self.connect_btn)
            self.connect_btn.setEnabled(self.device_combo.count() > 0)
            self.rename_id_edit.setEnabled(False)
            self.rename_btn.setEnabled(False)
            self.path_edit.setEnabled(True)
            self.browse_btn.setEnabled(True)
            self.download_btn.setEnabled(False)
            self.cancel_btn.setVisible(False)
            self.cancel_btn.setEnabled(False)

        elif state == "scanning":
            self._set_header_pill("● Scanning...", "scanning")
            self.scan_btn.setEnabled(False)
            self.device_combo.setEnabled(False)
            self.connect_btn.setEnabled(False)
            self.rename_id_edit.setEnabled(False)
            self.rename_btn.setEnabled(False)
            self.download_btn.setEnabled(False)
            self.cancel_btn.setVisible(False)
            self.cancel_btn.setEnabled(False)

        elif state == "connecting":
            self._set_header_pill("● Connecting...", "scanning")
            self.scan_btn.setEnabled(False)
            self.device_combo.setEnabled(False)
            self.connect_btn.setEnabled(False)
            self.rename_id_edit.setEnabled(False)
            self.rename_btn.setEnabled(False)
            self.download_btn.setEnabled(False)
            self.cancel_btn.setVisible(False)
            self.cancel_btn.setEnabled(False)

        elif state == "connected":
            self._set_header_pill(f"● Connected: {self.connected_name}", "connected")
            self.scan_btn.setEnabled(False)
            self.device_combo.setEnabled(False)
            self.connect_btn.setText("Disconnect")
            self.connect_btn.setProperty("variant", "danger")
            _repolish(self.connect_btn)
            self.connect_btn.setEnabled(True)
            self.rename_id_edit.setEnabled(True)
            self.rename_btn.setEnabled(bool(self.rename_id_edit.text().strip()))
            self.path_edit.setEnabled(True)
            self.browse_btn.setEnabled(True)
            self.download_btn.setEnabled(True)
            self.cancel_btn.setVisible(False)
            self.cancel_btn.setEnabled(False)

        elif state == "renaming":
            self._set_header_pill("● Renaming...", "busy")
            self.scan_btn.setEnabled(False)
            self.device_combo.setEnabled(False)
            self.connect_btn.setEnabled(False)
            self.rename_id_edit.setEnabled(False)
            self.rename_btn.setEnabled(False)
            self.download_btn.setEnabled(False)
            self.cancel_btn.setVisible(False)
            self.cancel_btn.setEnabled(False)

        elif state == "downloading":
            self._set_header_pill("● Downloading...", "info")
            self.scan_btn.setEnabled(False)
            self.device_combo.setEnabled(False)
            self.connect_btn.setEnabled(False)
            self.rename_id_edit.setEnabled(False)
            self.rename_btn.setEnabled(False)
            self.path_edit.setEnabled(False)
            self.browse_btn.setEnabled(False)
            self.download_btn.setEnabled(False)
            self.open_folder_btn.setEnabled(False)
            self.cancel_btn.setVisible(True)
            self.cancel_btn.setEnabled(True)

    def _update_default_filename(self) -> None:
        folder = Path(self.path_edit.text()).parent if self.path_edit.text().strip() else Path.cwd()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path_edit.setText(str(folder / f"holter_{ts}.bin"))

    # --- UI Action Slots ---

    def _on_scan(self) -> None:
        self._pending_renamed_device = None
        self._rescanning_after_rename = False
        self._set_ui_state("scanning")
        self.worker.submit(self.worker.scan())

    def _on_toggle_connect(self) -> None:
        if self.is_connected:
            self.connect_btn.setEnabled(False)
            self.worker.submit(self.worker.disconnect())
            return

        data = self.device_combo.currentData()
        if not data:
            QMessageBox.information(self, "No Device", "Click Scan and select a Holter device first.")
            return

        name, addr = data
        self._set_ui_state("connecting")
        self.worker.submit(self.worker.connect(addr, name))

    def _show_name_too_long_warning(self, suffix_len: int) -> None:
        QMessageBox.warning(
            self,
            "Device Name Too Long",
            f"Tên thiết bị quá dài ({suffix_len}/{DEVICE_NAME_SUFFIX_MAX} ký tự sau '{DEVICE_NAME_PREFIX}').\n\n"
            f"Do giới hạn gói BLE Advertising, phần tên tùy chỉnh chỉ được tối đa {DEVICE_NAME_SUFFIX_MAX} ký tự "
            f"(tổng tối đa {len(DEVICE_NAME_PREFIX) + DEVICE_NAME_SUFFIX_MAX} byte).",
        )

    def _on_rename_input_changed(self, text: str) -> None:
        stripped = text.strip()
        if not stripped:
            self._rename_length_warned = False
            self._set_rename_input_invalid(False)
            if self.is_connected:
                self._set_rename_status(
                    f"Enter a custom suffix (1–{DEVICE_NAME_SUFFIX_MAX} ASCII chars: A-Z, 0-9, -, _).",
                    "neutral",
                )
        elif len(stripped) > DEVICE_NAME_SUFFIX_MAX:
            self._set_rename_input_invalid(True)
            self._set_rename_status(
                f"Name too long ({len(stripped)}/{DEVICE_NAME_SUFFIX_MAX} chars max).",
                "error",
            )
            if not self._rename_length_warned:
                self._rename_length_warned = True
                self._show_name_too_long_warning(len(stripped))
        else:
            self._rename_length_warned = False
            full_name = self._parse_rename_name()
            if full_name is None:
                self._set_rename_input_invalid(True)
                self._set_rename_status(
                    f"Invalid name. Use 1–{DEVICE_NAME_SUFFIX_MAX} characters: letters, digits, '-' or '_'.",
                    "error",
                )
            else:
                self._set_rename_input_invalid(False)
                if self.is_connected:
                    self._set_rename_status(f"Will rename connected device to {full_name}.", "info")
        self._sync_action_buttons()

    def _on_rename(self) -> None:
        stripped = self.rename_id_edit.text().strip()
        if len(stripped) > DEVICE_NAME_SUFFIX_MAX:
            self._set_rename_input_invalid(True)
            self._set_rename_status(
                f"Name too long ({len(stripped)}/{DEVICE_NAME_SUFFIX_MAX} chars max).",
                "error",
            )
            self._show_name_too_long_warning(len(stripped))
            return

        new_name = self._parse_rename_name()
        if new_name is None:
            self._set_rename_input_invalid(True)
            self._set_rename_status(
                f"Enter a valid suffix (1–{DEVICE_NAME_SUFFIX_MAX} chars: A-Z, 0-9, -, _) before applying.",
                "error",
            )
            return

        self._set_rename_input_invalid(False)
        self._set_ui_state("renaming")
        self._set_rename_status(f"Sending CMD 0x00 for {new_name} — awaiting ACK (0xA0)...", "warning")
        self.worker.submit(self.worker.rename_device(new_name))

    def _on_browse(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Holter Data As", self.path_edit.text(), "Binary Files (*.bin)"
        )
        if path:
            self.path_edit.setText(path)

    def _on_download(self) -> None:
        out_str = self.path_edit.text().strip()
        if not out_str:
            QMessageBox.warning(self, "No File", "Choose a destination .bin file first.")
            return

        target = Path(out_str)
        # Indeterminate progress bar because Flash payload size is unknown upfront.
        self.progress_bar.setRange(0, 0)
        self.downloaded_lbl.setText("Downloaded: 0.0 KiB")
        self.speed_lbl.setText("Speed: 0.0 KB/s")
        self._set_ui_state("downloading")
        self.status_lbl.setText(f"Status: Downloading Flash data to {target.name}...")
        self.worker.submit(self.worker.download(target))

    def _on_cancel_download(self) -> None:
        self.cancel_btn.setEnabled(False)
        self.status_lbl.setText("Status: Cancelling download...")
        self.worker.cancel_event.set()

    def _on_open_folder(self) -> None:
        if self._last_saved_path and self._last_saved_path.parent.exists():
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(self._last_saved_path)])
            else:
                subprocess.Popen(["xdg-open", str(self._last_saved_path.parent)])

    # --- BleBridge Signal Slots ---

    def _on_status_text(self, text: str) -> None:
        self.status_lbl.setText(f"Status: {text}")

    def _on_scan_done(self, items: list) -> None:
        self._rescanning_after_rename = False
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for name, addr in items:
            self.device_combo.addItem(f"{name} ({addr})", (name, addr))
        self.device_combo.blockSignals(False)

        target_name = self._pending_renamed_device
        self._pending_renamed_device = None
        selected_renamed = False

        if target_name:
            for idx, (name, _addr) in enumerate(items):
                if name.lower() == target_name.lower():
                    self.device_combo.setCurrentIndex(idx)
                    selected_renamed = True
                    break

        if not self.is_connected:
            self._set_ui_state("idle")

        if target_name:
            if selected_renamed:
                self._set_rename_status(
                    f"Renamed to {target_name} and auto-selected in the device list.",
                    "success",
                )
                self.status_lbl.setText(f"Status: Found {len(items)} device(s) — selected {target_name}.")
            else:
                self._set_rename_status(
                    f"Renamed to {target_name}, but it was not seen in rescan yet. Click Scan to refresh.",
                    "warning",
                )
                self.status_lbl.setText(f"Status: Rescan finished ({len(items)} device(s) found).")
        elif items:
            self.status_lbl.setText(f"Status: Found {len(items)} Holter device(s).")
        else:
            self.status_lbl.setText("Status: No Holter device found. Check Bluetooth and device power.")

    def _on_scan_error(self, msg: str) -> None:
        self._rescanning_after_rename = False
        self._pending_renamed_device = None
        if not self.is_connected:
            self._set_ui_state("idle")
        self.status_lbl.setText(f"Status: {msg}")
        QMessageBox.warning(self, "Bluetooth Required", msg)

    def _on_connected(self, name: str, mtu: int) -> None:
        self.is_connected = True
        self.connected_name = name
        self.connected_mtu = mtu
        self._set_ui_state("connected")
        self._set_rename_status(
            f"Ready to rename {name}. Enter a custom suffix (e.g. Chest1, BN05).",
            "neutral",
        )
        self.status_lbl.setText(f"Status: Connected to {name}.")

    def _on_disconnected(self, msg: str) -> None:
        self.is_connected = False
        self.connected_name = ""
        self.connected_mtu = 0
        # Keep scanning lock active during the automated post-rename disconnect -> rescan flow.
        if self._rescanning_after_rename:
            self._set_ui_state("scanning")
            return

        self._set_ui_state("idle")
        self._set_rename_status("Connect to a Holter device to rename its BLE identity.", "neutral")
        self.status_lbl.setText(f"Status: {msg}")

    def _on_rename_done(self, new_name: str) -> None:
        self._pending_renamed_device = new_name
        self._rescanning_after_rename = True
        self.is_connected = False
        self.connected_name = ""
        self.connected_mtu = 0
        self._set_ui_state("scanning")
        self._set_rename_status(
            f"ACK (0xA0) received! Device renamed to {new_name} — auto-rescanning...",
            "success",
        )
        self.status_lbl.setText(f"Status: Renamed to {new_name}. Refreshing device list...")

    def _on_rename_error(self, msg: str) -> None:
        self._pending_renamed_device = None
        self._rescanning_after_rename = False
        self._set_ui_state("connected" if self.is_connected else "idle")
        self._set_rename_status(msg, "error")
        self.status_lbl.setText(f"Status: {msg}")

    def _on_progress(self, total_bytes: int, kbps: float) -> None:
        self.downloaded_lbl.setText(f"Downloaded: {total_bytes / 1024.0:,.1f} KiB")
        self.speed_lbl.setText(f"Speed: {kbps:.1f} KB/s")

    def _on_download_done(self, path_str: str, total_bytes: int) -> None:
        self._last_saved_path = Path(path_str)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.downloaded_lbl.setText(f"Downloaded: {total_bytes / 1024.0:,.1f} KiB")
        self._set_ui_state("connected" if self.is_connected else "idle")
        self.open_folder_btn.setEnabled(True)
        self.status_lbl.setText(
            f"Status: Saved {total_bytes / 1024.0:,.1f} KiB to {self._last_saved_path.name}"
        )
        # Prepare a fresh timestamped filename for the next download session.
        self._update_default_filename()

    def _on_download_error(self, message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_ui_state("connected" if self.is_connected else "idle")
        self.open_folder_btn.setEnabled(self._last_saved_path is not None)
        self.status_lbl.setText(f"Status: {message}")

    def closeEvent(self, event) -> None:
        self.worker.shutdown()
        super().closeEvent(event)
