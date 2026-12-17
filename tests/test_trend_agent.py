"""Unit tests for Multi-Timeframe Trend Agent."""

import pytest
import pandas as pd
import numpy as np
from agents.trend_agent import TrendAgent


def create_uptrend_series(bars: int = 150) -> pd.DataFrame:
    """Creates a synthetic steady uptrend with higher highs and higher lows."""
    dates = pd.date_range(start="2023-01-01", periods=bars, freq="B")
    records = []
    price = 100.0

    for i in range(bars):
        # Stepped zig-zag uptrend
        wave = (i % 10) * 1.5 - ((i % 10) // 8) * 3.0
        p = price + i * 0.8 + wave
        records.append({
            "Open": p - 0.5,
            "High": p + 1.5,
            "Low": p - 1.0,
            "Close": p,
            "Volume": 1500000
        })

    return pd.DataFrame(records, index=dates)


def create_downtrend_series(bars: int = 150) -> pd.DataFrame:
    """Creates a synthetic steady downtrend with lower highs and lower lows."""
    dates = pd.date_range(start="2023-01-01", periods=bars, freq="B")
    records = []
    price = 200.0

    for i in range(bars):
        wave = -((i % 10) * 1.5 - ((i % 10) // 8) * 3.0)
        p = price - i * 0.8 + wave
        records.append({
            "Open": p + 0.5,
            "High": p + 1.0,
            "Low": p - 1.5,
            "Close": p,
            "Volume": 1500000
        })

    return pd.DataFrame(records, index=dates)


def test_uptrend_detection():
    agent = TrendAgent()
    daily_df = create_uptrend_series(150)
    weekly_df = daily_df.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()

    result = agent.analyze("TEST", daily_df, weekly_df)
    assert result["trend"] == "uptrend"
    assert result["alignment"] == "aligned_bullish"
    assert result["confidence"] >= 70
    assert "Higher Highs" in result["metrics"]["price_structure"]


def test_downtrend_detection():
    agent = TrendAgent()
    daily_df = create_downtrend_series(150)
    weekly_df = daily_df.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()

    result = agent.analyze("TEST", daily_df, weekly_df)
    assert result["trend"] == "downtrend"
    assert result["alignment"] == "aligned_bearish"
    assert result["confidence"] >= 70


def test_counter_trend_downgrade():
    agent = TrendAgent()
    # Weekly downtrend with short 10-day daily bounce
    daily_bear = create_downtrend_series(120)
    # Append 10 sharp up bars
    last_p = daily_bear["Close"].iloc[-1]
    extra_dates = pd.date_range(start=daily_bear.index[-1] + pd.Timedelta(days=1), periods=10, freq="B")
    extra_records = [{"Open": last_p + i*2, "High": last_p + i*2 + 1, "Low": last_p + i*2 - 1, "Close": last_p + i*2 + 0.5, "Volume": 2000000} for i in range(10)]
    daily_bounce = pd.concat([daily_bear, pd.DataFrame(extra_records, index=extra_dates)])

    # Weekly from the bear base
    weekly_df = daily_bear.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()

    result = agent.analyze("TEST", daily_bounce, weekly_df)
    # When weekly is downtrend, counter-trend setup confidence should be low
    if result.get("alignment") == "counter_trend_long":
        assert result["confidence"] <= 40
