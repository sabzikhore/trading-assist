"""Abstract base class for corporate and macro event adapters."""

from abc import ABC, abstractmethod
from datetime import date
from typing import List, Optional
from pydantic import BaseModel


class CalendarEvent(BaseModel):
    """Normalized event model across all providers."""
    date: str                # YYYY-MM-DD
    symbol: Optional[str] = None  # None for macro events
    event_type: str          # EARNINGS, FOMC, CPI, NFP, MACRO
    title: str               # e.g., "Q3 Earnings Report"
    impact: str              # HIGH, MEDIUM, LOW
    source: str              # FINNHUB, STATIC, FRED, YFINANCE


class BaseEventAdapter(ABC):
    """Base interface for all calendar event providers."""

    @abstractmethod
    def get_events(
        self,
        symbol: Optional[str],
        start_date: date,
        end_date: date
    ) -> List[CalendarEvent]:
        """Fetch scheduled events within the specified date range."""
        pass
