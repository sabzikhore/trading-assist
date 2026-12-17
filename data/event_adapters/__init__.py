"""Event adapters package for macro and corporate events."""

from .base_adapter import BaseEventAdapter, CalendarEvent
from .static_calendar import StaticCalendarAdapter
from .finnhub_adapter import FinnhubAdapter
from .fred_adapter import FredAdapter

__all__ = [
    "BaseEventAdapter",
    "CalendarEvent",
    "StaticCalendarAdapter",
    "FinnhubAdapter",
    "FredAdapter",
]
