"""Static macro calendar adapter using local JSON storage."""

import json
from datetime import date, datetime
from typing import List, Optional
from config.settings import MACRO_CALENDAR_PATH
from .base_adapter import BaseEventAdapter, CalendarEvent


class StaticCalendarAdapter(BaseEventAdapter):
    """Provides high-impact macro announcements from local static table."""

    def __init__(self, calendar_path=MACRO_CALENDAR_PATH):
        self.calendar_path = calendar_path

    def get_events(
        self,
        symbol: Optional[str],
        start_date: date,
        end_date: date
    ) -> List[CalendarEvent]:
        events: List[CalendarEvent] = []
        if not self.calendar_path.exists():
            return events

        try:
            with open(self.calendar_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for item in data.get("events", []):
                evt_date = datetime.strptime(item["date"], "%Y-%m-%d").date()
                if start_date <= evt_date <= end_date:
                    events.append(
                        CalendarEvent(
                            date=item["date"],
                            symbol=None,
                            event_type=item.get("type", "MACRO"),
                            title=item["event"],
                            impact=item.get("impact", "HIGH"),
                            source="STATIC_CALENDAR"
                        )
                    )
        except Exception:
            pass

        return events
