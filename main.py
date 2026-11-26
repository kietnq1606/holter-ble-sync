#!/usr/bin/env python3
"""Entry point for Holter BLE .bin Downloader."""

from __future__ import annotations

import argparse
import sys

from config import load_config
from protocol import run_self_test


def main() -> None:
    parser = argparse.ArgumentParser(description="HolterSync — BLE ECG Data Acquisition & .bin Downloader")
    parser.add_argument("--self-test", action="store_true", help="Run offline protocol & config self-tests")
    parser.add_argument("--keep-flash", action="store_true", help="Dry-run: skip final END ACK so node keeps Flash data")
    args = parser.parse_args()

    # Load BLE UUIDs and read command from local .env (fails fast if missing).
    cfg = load_config()

    if args.self_test:
        assert cfg.service_uuid and cfg.tx_uuid and cfg.rx_uuid
        run_self_test(
            cfg.cmd_read_storage,
            cfg.cmd_rename_device,
            cfg.cmd_ack,
            cfg.cmd_nack,
        )
        return

    # Delay PyQt5/bleak imports so --self-test runs without GUI dependencies.
    from PyQt5.QtWidgets import QApplication
    from theme import get_theme_qss
    from ui import BleDownloaderWindow

    app = QApplication(sys.argv)
    app.setApplicationName("HolterSync")
    app.setStyleSheet(get_theme_qss(dark=False))
    win = BleDownloaderWindow(cfg, keep_flash=args.keep_flash)
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
