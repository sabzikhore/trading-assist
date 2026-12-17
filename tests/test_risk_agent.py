"""Unit tests for Risk and Event Agent."""

from datetime import date, timedelta
from typing import List, Optional
import pytest
from agents.risk_agent import RiskAgent
from data.event_adapters import BaseEventAdapter, CalendarEvent


class MockEarningsAdapter(BaseEventAdapter):
    """Mock adapter returning scheduled earnings in 5 days."""
    def get_events(self, symbol: Optional[str], start_date: date, end_date: date) -> List[CalendarEvent]:
        target_dt = start_date + timedelta(days=5)
        return [
            CalendarEvent(
                date=target_dt.strftime("%Y-%m-%d"),
                symbol=symbol,
                event_type="EARNINGS",
                title=f"{symbol} Q3 Earnings",
                impact="HIGH",
                source="MOCK"
            )
        ]


class MockEmptyAdapter(BaseEventAdapter):
    def get_events(self, symbol: Optional[str], start_date: date, end_date: date) -> List[CalendarEvent]:
        return []


def test_earnings_within_window_flags_risk():
    agent = RiskAgent(adapters=[MockEarningsAdapter()])
    res = agent.evaluate_risk("AAPL", reference_date=date(2026, 1, 10))

    assert res["event_risk"] is True
    assert res["risk_level"] == "HIGH"
    assert res["has_earnings_in_window"] is True
    assert "گزارش سود" in res["rationale_fa"]


def test_clean_window_no_risk():
    agent = RiskAgent(adapters=[MockEmptyAdapter()])
    res = agent.evaluate_risk("AAPL", reference_date=date(2026, 1, 10))

    assert res["event_risk"] is False
    assert res["risk_level"] == "LOW"
    assert "هیچ رویداد پرریسک" in res["rationale_fa"]
