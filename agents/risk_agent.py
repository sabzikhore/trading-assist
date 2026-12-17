"""Risk and Event Agent evaluating 10-day forward catalysts."""

from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional
from data.event_adapters import (
    BaseEventAdapter,
    CalendarEvent,
    StaticCalendarAdapter,
    FinnhubAdapter,
    FredAdapter
)
from data.data_fetcher import DataFetcher
from agents.dashboard_config import is_agent_enabled


class RiskAgent:
    """Monitors upcoming corporate earnings and macroeconomic releases within a 10-day window.
    
    Decoupled from fragile scrapers by utilizing structured adapters:
    StaticCalendarAdapter, FinnhubAdapter, and FredAdapter.
    """

    def __init__(
        self,
        adapters: Optional[List[BaseEventAdapter]] = None,
        data_fetcher: Optional[DataFetcher] = None,
        horizon_days: int = 14  # ~10 business days
    ):
        self.adapters = adapters or [
            StaticCalendarAdapter(),
            FinnhubAdapter(),
            FredAdapter()
        ]
        self.data_fetcher = data_fetcher or DataFetcher()
        self.horizon_days = horizon_days

    def evaluate_risk(
        self,
        symbol: str,
        reference_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """Scans for high-impact events for the symbol in the next 10 business days."""
        if not is_agent_enabled('risk_agent'):
            return {"symbol": symbol.upper(), "event_risk": False, "risk_level": "DISABLED"}

        ref_date = reference_date or date.today()
        end_date = ref_date + timedelta(days=self.horizon_days)

        collected_events: List[CalendarEvent] = []

        # 1. Query registered adapters
        for adapter in self.adapters:
            try:
                evts = adapter.get_events(symbol=symbol, start_date=ref_date, end_date=end_date)
                collected_events.extend(evts)
            except Exception:
                pass

        # 2. Check corporate earnings date fallback via DataFetcher if none found from Finnhub
        has_earnings = any(e.event_type == "EARNINGS" for e in collected_events)
        if not has_earnings:
            try:
                earn_dt = self.data_fetcher.get_upcoming_earnings_date(symbol)
                if earn_dt and ref_date <= earn_dt.date() <= end_date:
                    collected_events.append(
                        CalendarEvent(
                            date=earn_dt.strftime("%Y-%m-%d"),
                            symbol=symbol.upper(),
                            event_type="EARNINGS",
                            title=f"{symbol.upper()} Corporate Earnings Release",
                            impact="HIGH",
                            source="YFINANCE_CALENDAR"
                        )
                    )
            except Exception:
                pass

        # 3. Analyze risks
        has_earnings_in_window = any(e.event_type == "EARNINGS" for e in collected_events)
        has_high_macro = any(e.event_type in ("FOMC", "CPI", "NFP") and e.impact == "HIGH" for e in collected_events)

        event_risk = has_earnings_in_window or has_high_macro
        risk_level = "HIGH" if has_earnings_in_window else ("MEDIUM" if has_high_macro else "LOW")

        # Rationale generation
        reasons_fa: List[str] = []
        reasons_en: List[str] = []

        if has_earnings_in_window:
            earn_evt = next(e for e in collected_events if e.event_type == "EARNINGS")
            reasons_fa.append(
                f"گزارش سود سهام ({symbol.upper()}) در تاریخ {earn_evt.date} قرار دارد؛ نگهداری سهم در شب گزارش سود ریسک گپ سنگین دارد."
            )
            reasons_en.append(
                f"Corporate earnings for {symbol.upper()} scheduled on {earn_evt.date}; binary overnight gap risk."
            )

        if has_high_macro:
            macro_evts = [e for e in collected_events if e.event_type in ("FOMC", "CPI", "NFP")]
            m_names = ", ".join(f"{m.title} ({m.date})" for m in macro_evts)
            reasons_fa.append(f"رویداد کلان پرریسک در بازه نگهداری: {m_names}.")
            reasons_en.append(f"High-impact macro event in window: {m_names}.")

        if not event_risk:
            rationale_fa = "هیچ رویداد پرریسک درآمدی یا کلان در افق ۱۰ روز آینده شناسایی نشد (ریسک تقویمی پایین)."
            rationale_en = "No high-impact corporate or macroeconomic catalysts identified within 10-day window."
        else:
            rationale_fa = " ".join(reasons_fa)
            rationale_en = " ".join(reasons_en)

        return {
            "symbol": symbol.upper(),
            "event_risk": event_risk,
            "risk_level": risk_level,
            "has_earnings_in_window": has_earnings_in_window,
            "has_macro_in_window": has_high_macro,
            "events_count": len(collected_events),
            "events": [e.model_dump() for e in collected_events],
            "rationale_fa": rationale_fa,
            "rationale_en": rationale_en
        }
