"""Federal Reserve Economic Data (FRED) API adapter for macro releases."""

from datetime import date
from typing import List, Optional
import requests
from config.settings import settings
from .base_adapter import BaseEventAdapter, CalendarEvent


class FredAdapter(BaseEventAdapter):
    """Fetches high-impact economic releases from FRED API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.fred_api_key

    def get_events(
        self,
        symbol: Optional[str],
        start_date: date,
        end_date: date
    ) -> List[CalendarEvent]:
        events: List[CalendarEvent] = []
        if not self.api_key:
            return events

        # Query FRED release dates endpoint
        url = "https://api.stlouisfed.org/fred/releases/dates"
        params = {
            "api_key": self.api_key,
            "file_type": "json",
            "realtime_start": start_date.strftime("%Y-%m-%d"),
            "realtime_end": end_date.strftime("%Y-%m-%d"),
            "limit": 20
        }

        try:
            resp = requests.get(url, params=params, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("release_dates", []):
                    rel_name = item.get("release_name", "Macro Release")
                    rel_date = item.get("date")
                    if rel_date:
                        events.append(
                            CalendarEvent(
                                date=rel_date,
                                symbol=None,
                                event_type="MACRO",
                                title=rel_name,
                                impact="MEDIUM",
                                source="FRED"
                            )
                        )
        except Exception:
            pass

        return events
