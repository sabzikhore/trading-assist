"""Finnhub API adapter for corporate earnings calendar."""

from datetime import date
from typing import List, Optional
import requests
from config.settings import settings
from .base_adapter import BaseEventAdapter, CalendarEvent


class FinnhubAdapter(BaseEventAdapter):
    """Fetches company earnings announcements from Finnhub API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.finnhub_api_key

    def get_events(
        self,
        symbol: Optional[str],
        start_date: date,
        end_date: date
    ) -> List[CalendarEvent]:
        events: List[CalendarEvent] = []
        if not self.api_key or not symbol:
            return events

        url = "https://finnhub.io/api/v1/calendar/earnings"
        params = {
            "from": start_date.strftime("%Y-%m-%d"),
            "to": end_date.strftime("%Y-%m-%d"),
            "symbol": symbol.upper(),
            "token": self.api_key
        }

        try:
            resp = requests.get(url, params=params, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("earningsCalendar", []):
                    item_date = item.get("date")
                    if item_date:
                        events.append(
                            CalendarEvent(
                                date=item_date,
                                symbol=symbol.upper(),
                                event_type="EARNINGS",
                                title=f"{symbol.upper()} Earnings Release (Q{item.get('quarter', '')} {item.get('year', '')})",
                                impact="HIGH",
                                source="FINNHUB"
                            )
                        )
        except Exception:
            pass

        return events
