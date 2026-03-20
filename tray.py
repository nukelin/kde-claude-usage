from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from api import UsageData

AUTOSTART_FILE = Path.home() / ".config" / "autostart" / "claude-usage-kde.desktop"
ICON_SIZE = 22


def usage_color(pct: float) -> str:
    if pct >= 90:
        return "#da4453"  # Breeze red
    if pct >= 80:
        return "#f67400"  # Breeze orange
    return "#27ae60"      # Breeze green


def _make_icon(pct: float) -> QPixmap:
    size = ICON_SIZE
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)

    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    color = QColor(usage_color(pct))
    bg = QColor(color)
    bg.setAlpha(50)

    margin = 2
    rect = px.rect().adjusted(margin, margin, -margin, -margin)

    # Background circle
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bg)
    painter.drawEllipse(rect)

    # Arc: clockwise from top, proportional to pct
    span = int(pct / 100 * 360 * 16)
    painter.setBrush(color)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPie(rect, 90 * 16, -span)

    # Thin border ring
    pen = QPen(color)
    pen.setWidth(1)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(rect)

    painter.end()
    return px


class UsagePopup(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        title = QLabel("Claude Usage")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)

        self._rows: dict[str, tuple[QProgressBar, QLabel]] = {}
        for key, label in [
            ("5h", "5h Session"),
            ("7d", "7d Weekly"),
            ("sonnet", "Sonnet (7d)"),
        ]:
            row_layout = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setFixedWidth(90)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setFixedWidth(160)
            bar.setFixedHeight(14)
            bar.setTextVisible(False)
            pct_lbl = QLabel("—")
            pct_lbl.setFixedWidth(42)
            pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row_layout.addWidget(lbl)
            row_layout.addWidget(bar)
            row_layout.addWidget(pct_lbl)
            layout.addLayout(row_layout)
            self._rows[key] = (bar, pct_lbl)

        self._footer = QLabel("")
        self._footer.setStyleSheet("color: gray; font-size: 10px;")
        layout.addWidget(self._footer)

        self.adjustSize()

    def _set_row(self, key: str, pct: Optional[float]):
        bar, lbl = self._rows[key]
        if pct is None:
            bar.setValue(0)
            bar.setEnabled(False)
            lbl.setText("N/A")
            bar.setStyleSheet("")
        else:
            val = min(int(pct), 100)
            bar.setEnabled(True)
            bar.setValue(val)
            color = usage_color(pct)
            bar.setStyleSheet(
                f"QProgressBar::chunk {{ background-color: {color}; border-radius: 3px; }}"
                "QProgressBar { border: 1px solid #888; border-radius: 3px; background: transparent; }"
            )
            lbl.setText(f"{pct:.0f}%")

    def update_data(self, data: UsageData, last_error: Optional[str]):
        self._set_row("5h", data.five_hour_pct)
        self._set_row("7d", data.seven_day_pct)
        self._set_row("sonnet", data.sonnet_pct)

        elapsed = int((datetime.now() - data.fetched_at).total_seconds() / 60)
        footer = f"Updated {elapsed} min ago"
        if last_error:
            footer += f" · Error: {last_error[:50]}"
        self._footer.setText(footer)
        self.adjustSize()

    def show_at_cursor(self):
        self.adjustSize()
        pos = QCursor.pos()
        screen = QApplication.screenAt(pos)
        if screen is None:
            screen = QApplication.primaryScreen()
        sg = screen.availableGeometry()
        x = min(pos.x(), sg.right() - self.width() - 4)
        y = min(pos.y() - self.height() - 4, sg.bottom() - self.height() - 4)
        x = max(x, sg.left() + 4)
        y = max(y, sg.top() + 4)
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()

    def focusOutEvent(self, event):
        self.hide()
        super().focusOutEvent(event)


class TrayManager(QSystemTrayIcon):
    def __init__(self, poller, parent=None):
        super().__init__(parent)
        self._poller = poller
        self._last_data: Optional[UsageData] = None
        self._last_error: Optional[str] = None
        self._popup = UsagePopup()

        self._set_icon(0)
        self.setToolTip("Claude Usage")

        self._build_menu()

        self.activated.connect(self._on_activated)
        poller.data_ready.connect(self._on_data)
        poller.error.connect(self._on_error)

    def _set_icon(self, pct: float):
        px = _make_icon(pct)
        from PyQt6.QtGui import QIcon
        self.setIcon(QIcon(px))

    def _build_menu(self):
        menu = QMenu()
        self._refresh_action = menu.addAction("Refresh Now")
        self._refresh_action.triggered.connect(self._poller.poll)
        menu.addSeparator()
        self._autostart_action = menu.addAction(self._autostart_label())
        self._autostart_action.triggered.connect(self._toggle_autostart)
        menu.addSeparator()
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(QApplication.quit)
        self.setContextMenu(menu)

    def _autostart_label(self) -> str:
        return "Autostart: Disable" if AUTOSTART_FILE.exists() else "Autostart: Enable"

    def _toggle_autostart(self):
        if AUTOSTART_FILE.exists():
            AUTOSTART_FILE.unlink()
        else:
            _write_autostart()
        self._autostart_action.setText(self._autostart_label())

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self._popup.isVisible():
                self._popup.hide()
            elif self._last_data:
                self._popup.update_data(self._last_data, self._last_error)
                self._popup.show_at_cursor()
            else:
                self._popup.show_at_cursor()

    def _on_data(self, data: UsageData):
        self._last_data = data
        self._last_error = None
        peak = max(data.five_hour_pct, data.seven_day_pct)
        if data.sonnet_pct is not None:
            peak = max(peak, data.sonnet_pct)
        self._set_icon(peak)
        tip = f"5h: {data.five_hour_pct:.0f}%  7d: {data.seven_day_pct:.0f}%"
        if data.sonnet_pct is not None:
            tip += f"  Sonnet: {data.sonnet_pct:.0f}%"
        self.setToolTip(tip)
        if self._popup.isVisible():
            self._popup.update_data(data, None)

    def _on_error(self, msg: str):
        self._last_error = msg
        self.setToolTip(f"Claude Usage — Error: {msg[:60]}")


def _write_autostart():
    import sys
    AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
    script = Path(sys.argv[0]).resolve()
    content = f"""[Desktop Entry]
Type=Application
Name=Claude Usage
Exec={script}
Icon=utilities-system-monitor
StartupNotify=false
X-KDE-autostart-condition=
"""
    AUTOSTART_FILE.write_text(content)
