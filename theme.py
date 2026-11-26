"""Centralized Clinical Medical QSS themes (Light default & Dark Pro)."""

from __future__ import annotations

LIGHT_THEME_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #F4F7FA;
    color: #0F172A;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #0F172A;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

/* Header Bar */
QFrame#headerBar {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}

QLabel[role="appTitle"] {
    font-size: 16px;
    font-weight: 700;
    color: #0F172A;
    background: transparent;
}

QLabel[role="appSubtitle"] {
    font-size: 11px;
    font-weight: 600;
    color: #0D9488;
    background: transparent;
}

/* Elevated Cards */
QFrame[card="true"] {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}

QLabel[role="cardTitle"] {
    font-size: 11px;
    font-weight: 700;
    color: #475569;
    letter-spacing: 0.6px;
    background: transparent;
}

QLabel[role="fieldLabel"] {
    font-size: 13px;
    font-weight: 600;
    color: #334155;
    background: transparent;
}

QLabel[role="prefix"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 13px;
    font-weight: 700;
    color: #0F172A;
    background-color: #F1F5F9;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 10px;
}

QLabel[role="muted"] {
    font-size: 12px;
    color: #64748B;
    background: transparent;
}

QLabel[role="metric"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
    font-weight: 600;
    color: #0F172A;
    background: transparent;
}

QLabel[role="footer"] {
    font-size: 12px;
    color: #475569;
    background: transparent;
    padding: 2px 4px;
}

QLabel[mono="true"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
}

/* Semantic Status Pills */
QLabel[badge="true"] {
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid transparent;
}

QLabel[badge="true"][status="disconnected"] {
    background-color: #FEE2E2;
    color: #B91C1C;
    border-color: #FECACA;
}

QLabel[badge="true"][status="scanning"],
QLabel[badge="true"][status="busy"] {
    background-color: #FEF3C7;
    color: #B45309;
    border-color: #FDE68A;
}

QLabel[badge="true"][status="connected"],
QLabel[badge="true"][status="success"] {
    background-color: #DCFCE7;
    color: #15803D;
    border-color: #BBF7D0;
}

QLabel[badge="true"][status="info"] {
    background-color: #E0F2FE;
    color: #0369A1;
    border-color: #BAE6FD;
}

QLabel[badge="true"][status="neutral"] {
    background-color: #F1F5F9;
    color: #475569;
    border-color: #E2E8F0;
}

/* Inline Status Messages */
QLabel[inlineStatus="true"] {
    font-size: 12px;
    background: transparent;
}

QLabel[inlineStatus="true"][tone="neutral"] {
    color: #64748B;
}

QLabel[inlineStatus="true"][tone="info"] {
    color: #0284C7;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="success"] {
    color: #16A34A;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="warning"] {
    color: #D97706;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="error"] {
    color: #DC2626;
    font-weight: 600;
}

/* Inputs & ComboBox */
QLineEdit, QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: #0D9488;
    selection-color: #FFFFFF;
}

QLineEdit[mono="true"], QComboBox[mono="true"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
}

QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #0D9488;
}

QLineEdit:disabled, QComboBox:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QLineEdit[invalid="true"] {
    border: 1.5px solid #DC2626;
    background-color: #FEF2F2;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border-left: 1px solid #E2E8F0;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    selection-background-color: #CCFBF1;
    selection-color: #0F172A;
    outline: 0;
}

/* Buttons */
QPushButton {
    background-color: #F8FAFC;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 600;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #94A3B8;
}

QPushButton:pressed {
    background-color: #E2E8F0;
}

QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton[variant="primary"] {
    background-color: #0D9488;
    color: #FFFFFF;
    border: 1px solid #0D9488;
}

QPushButton[variant="primary"]:hover {
    background-color: #0F766E;
    border-color: #0F766E;
}

QPushButton[variant="primary"]:pressed {
    background-color: #115E59;
    border-color: #115E59;
}

QPushButton[variant="primary"]:disabled {
    background-color: #99F6E4;
    color: #FFFFFF;
    border-color: #99F6E4;
}

QPushButton[variant="secondary"] {
    background-color: #EFF6FF;
    color: #0284C7;
    border: 1px solid #BAE6FD;
}

QPushButton[variant="secondary"]:hover {
    background-color: #E0F2FE;
    border-color: #7DD3FC;
}

QPushButton[variant="secondary"]:pressed {
    background-color: #BAE6FD;
}

QPushButton[variant="secondary"]:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton[variant="danger"] {
    background-color: #FEF2F2;
    color: #DC2626;
    border: 1px solid #FECACA;
}

QPushButton[variant="danger"]:hover {
    background-color: #FEE2E2;
    border-color: #FCA5A5;
}

QPushButton[variant="danger"]:pressed {
    background-color: #FECACA;
}

QPushButton[variant="danger"]:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}

QPushButton[variant="ghost"] {
    background-color: transparent;
    color: #475569;
    border: 1px solid #E2E8F0;
    padding: 5px 12px;
}

QPushButton[variant="ghost"]:hover {
    background-color: #F1F5F9;
    color: #0F172A;
    border-color: #CBD5E1;
}

/* Progress Bar */
QProgressBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 6px;
    min-height: 12px;
    max-height: 12px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background-color: #0D9488;
    border-radius: 6px;
}

/* Status Footer */
QFrame#footerBar {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}

QMessageBox {
    background-color: #FFFFFF;
}
"""

DARK_THEME_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #0B1120;
    color: #F8FAFC;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #F8FAFC;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

/* Header Bar */
QFrame#headerBar {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 12px;
}

QLabel[role="appTitle"] {
    font-size: 16px;
    font-weight: 700;
    color: #F8FAFC;
    background: transparent;
}

QLabel[role="appSubtitle"] {
    font-size: 11px;
    font-weight: 600;
    color: #14B8A6;
    background: transparent;
}

/* Elevated Cards */
QFrame[card="true"] {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 12px;
}

QLabel[role="cardTitle"] {
    font-size: 11px;
    font-weight: 700;
    color: #94A3B8;
    letter-spacing: 0.6px;
    background: transparent;
}

QLabel[role="fieldLabel"] {
    font-size: 13px;
    font-weight: 600;
    color: #CBD5E1;
    background: transparent;
}

QLabel[role="prefix"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 13px;
    font-weight: 700;
    color: #F8FAFC;
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 5px 10px;
}

QLabel[role="muted"] {
    font-size: 12px;
    color: #94A3B8;
    background: transparent;
}

QLabel[role="metric"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
    font-weight: 600;
    color: #E2E8F0;
    background: transparent;
}

QLabel[role="footer"] {
    font-size: 12px;
    color: #94A3B8;
    background: transparent;
    padding: 2px 4px;
}

QLabel[mono="true"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
}

/* Semantic Status Pills */
QLabel[badge="true"] {
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid transparent;
}

QLabel[badge="true"][status="disconnected"] {
    background-color: #450A0A;
    color: #F87171;
    border-color: #7F1D1D;
}

QLabel[badge="true"][status="scanning"],
QLabel[badge="true"][status="busy"] {
    background-color: #451A03;
    color: #FBBF24;
    border-color: #78350F;
}

QLabel[badge="true"][status="connected"],
QLabel[badge="true"][status="success"] {
    background-color: #064E3B;
    color: #34D399;
    border-color: #065F46;
}

QLabel[badge="true"][status="info"] {
    background-color: #0C4A6E;
    color: #38BDF8;
    border-color: #075985;
}

QLabel[badge="true"][status="neutral"] {
    background-color: #1E293B;
    color: #94A3B8;
    border-color: #334155;
}

/* Inline Status Messages */
QLabel[inlineStatus="true"] {
    font-size: 12px;
    background: transparent;
}

QLabel[inlineStatus="true"][tone="neutral"] {
    color: #94A3B8;
}

QLabel[inlineStatus="true"][tone="info"] {
    color: #38BDF8;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="success"] {
    color: #34D399;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="warning"] {
    color: #FBBF24;
    font-weight: 600;
}

QLabel[inlineStatus="true"][tone="error"] {
    color: #F87171;
    font-weight: 600;
}

/* Inputs & ComboBox */
QLineEdit, QComboBox {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: #14B8A6;
    selection-color: #0B1120;
}

QLineEdit[mono="true"], QComboBox[mono="true"] {
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
}

QLineEdit:focus, QComboBox:focus {
    border: 1.5px solid #14B8A6;
}

QLineEdit:disabled, QComboBox:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #1F2937;
}

QLineEdit[invalid="true"] {
    border: 1.5px solid #F87171;
    background-color: #2A1215;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border-left: 1px solid #334155;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
}

QComboBox QAbstractItemView {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #334155;
    selection-background-color: #134E4A;
    selection-color: #F8FAFC;
    outline: 0;
}

/* Buttons */
QPushButton {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 600;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #0F172A;
}

QPushButton:disabled {
    background-color: #161F30;
    color: #475569;
    border-color: #1F2937;
}

QPushButton[variant="primary"] {
    background-color: #14B8A6;
    color: #042F2E;
    border: 1px solid #14B8A6;
}

QPushButton[variant="primary"]:hover {
    background-color: #2DD4BF;
    border-color: #2DD4BF;
}

QPushButton[variant="primary"]:pressed {
    background-color: #0D9488;
    border-color: #0D9488;
}

QPushButton[variant="primary"]:disabled {
    background-color: #134E4A;
    color: #5EEAD4;
    border-color: #115E59;
}

QPushButton[variant="secondary"] {
    background-color: #0C4A6E;
    color: #E0F2FE;
    border: 1px solid #0369A1;
}

QPushButton[variant="secondary"]:hover {
    background-color: #075985;
    border-color: #38BDF8;
}

QPushButton[variant="secondary"]:pressed {
    background-color: #082F49;
}

QPushButton[variant="secondary"]:disabled {
    background-color: #161F30;
    color: #475569;
    border-color: #1F2937;
}

QPushButton[variant="danger"] {
    background-color: #450A0A;
    color: #FCA5A5;
    border: 1px solid #7F1D1D;
}

QPushButton[variant="danger"]:hover {
    background-color: #7F1D1D;
    color: #FEE2E2;
    border-color: #EF4444;
}

QPushButton[variant="danger"]:pressed {
    background-color: #991B1B;
}

QPushButton[variant="danger"]:disabled {
    background-color: #161F30;
    color: #475569;
    border-color: #1F2937;
}

QPushButton[variant="ghost"] {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid #334155;
    padding: 5px 12px;
}

QPushButton[variant="ghost"]:hover {
    background-color: #1E293B;
    color: #F8FAFC;
    border-color: #475569;
}

/* Progress Bar */
QProgressBar {
    background-color: #1E293B;
    border: none;
    border-radius: 6px;
    min-height: 12px;
    max-height: 12px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background-color: #14B8A6;
    border-radius: 6px;
}

/* Status Footer */
QFrame#footerBar {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 8px;
}

QMessageBox {
    background-color: #111827;
}
"""


def get_theme_qss(dark: bool = False) -> str:
    """Return the centralized QSS stylesheet for Light (default) or Dark Pro mode."""
    return DARK_THEME_QSS if dark else LIGHT_THEME_QSS
