from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import requests
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from credentials import CredentialsError, load_token

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
POLL_INTERVAL_MS = 5 * 60 * 1000       # 5 minutes
BACKOFF_INTERVAL_MS = 15 * 60 * 1000   # 15 minutes on 429


@dataclass
class UsageData:
    five_hour_pct: float
    seven_day_pct: float
    sonnet_pct: Optional[float]
    fetched_at: datetime


class UsagePoller(QObject):
    data_ready = pyqtSignal(object)   # UsageData
    error = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)

    def start(self):
        self.poll()
        self._timer.start(POLL_INTERVAL_MS)

    def poll(self):
        try:
            token = load_token()
        except CredentialsError as e:
            self.error.emit(str(e))
            return

        headers = {
            "Authorization": f"Bearer {token}",
            "anthropic-beta": "oauth-2025-04-20",
        }
        try:
            resp = requests.get(USAGE_URL, headers=headers, timeout=15)
        except requests.RequestException as e:
            self.error.emit(f"Network error: {e}")
            return

        if resp.status_code == 429:
            self._timer.setInterval(BACKOFF_INTERVAL_MS)
            self.error.emit("Rate limited — backing off to 15 min")
            return

        if not resp.ok:
            self.error.emit(f"API error {resp.status_code}: {resp.text[:120]}")
            return

        # Restore normal interval after a successful call
        if self._timer.interval() != POLL_INTERVAL_MS:
            self._timer.setInterval(POLL_INTERVAL_MS)

        try:
            body = resp.json()
            five_hour = float((body.get("five_hour") or {}).get("utilization") or 0)
            seven_day = float((body.get("seven_day") or {}).get("utilization") or 0)
            raw_sonnet = body.get("seven_day_sonnet")
            sonnet = float(raw_sonnet["utilization"]) if raw_sonnet and raw_sonnet.get("utilization") is not None else None
        except (ValueError, TypeError, KeyError) as e:
            self.error.emit(f"Parse error: {e}")
            return

        self.data_ready.emit(UsageData(
            five_hour_pct=five_hour,
            seven_day_pct=seven_day,
            sonnet_pct=sonnet,
            fetched_at=datetime.now(),
        ))
