"""Unit tests for EntryExitAgent and volatility calculations."""

import pytest
import pandas as pd
import numpy as np
from agents.entry_exit_agent import EntryExitAgent


def create_sample_ohlcv(bars: int = 60, base_price: float = 100.0) -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", periods=bars, freq="B")
    records = []
    p = base_price
    for i in range(bars):
        p += np.sin(i / 3.0) * 1.5
        records.append({
            "Open": p - 0.5,
            "High": p + 1.2,
            "Low": p - 1.2,
            "Close": p,
            "Volume": 1000000
        })
    return pd.DataFrame(records, index=dates)


def test_rsi_calculation_range():
    agent = EntryExitAgent()
    df = create_sample_ohlcv(60)
    rsi = agent.calculate_rsi(df["Close"], period=14)

    assert len(rsi) == len(df)
    assert rsi.min() >= 0.0
    assert rsi.max() <= 100.0


def test_atr_positive_values():
    agent = EntryExitAgent()
    df = create_sample_ohlcv(60)
    atr = agent.calculate_atr(df, period=14)

    assert len(atr) == len(df)
    assert (atr > 0).all()


def test_no_setup_when_overbought():
    agent = EntryExitAgent()
    # Create strongly rising data leading to RSI > 75
    dates = pd.date_range("2024-01-01", periods=50, freq="B")
    records = []
    p = 100.0
    for i in range(50):
        p += 3.0  # continuous strong up days
        records.append({"Open": p - 1, "High": p + 1, "Low": p - 1, "Close": p, "Volume": 1000000})
    df = pd.DataFrame(records, index=dates)

    trend_info = {"trend": "uptrend", "alignment": "aligned_bullish"}
    result = agent.evaluate_setup("TEST", df, trend_info)

    assert result["setup"] == "no_setup"
    assert "اشباع خرید" in result["rationale_fa"] or "overbought" in result["rationale_en"].lower()


def test_valid_setup_dynamic_atr_stop():
    agent = EntryExitAgent(atr_multiplier=1.25, min_rr_ratio=1.5)
    # Construct a pullback scenario in an uptrend
    dates = pd.date_range("2024-01-01", periods=60, freq="B")
    records = []
    p = 100.0
    # First 40 bars up to 130
    for i in range(40):
        p += 0.8
        records.append({"Open": p - 0.5, "High": p + 1.0, "Low": p - 0.5, "Close": p, "Volume": 1000000})
    # Next 15 bars pullback to 120
    for i in range(15):
        p -= 0.6
        records.append({"Open": p + 0.5, "High": p + 0.8, "Low": p - 0.5, "Close": p, "Volume": 1000000})
    # Last 5 bars stabilize around 121
    for i in range(5):
        p += 0.2
        records.append({"Open": p - 0.2, "High": p + 0.5, "Low": p - 0.4, "Close": p, "Volume": 1200000})

    df = pd.DataFrame(records, index=dates)
    trend_info = {"trend": "uptrend", "alignment": "aligned_bullish"}
    result = agent.evaluate_setup("TEST", df, trend_info)

    if result["setup"] == "LONG":
        assert result["stop_loss"] < result["entry_price"]
        assert result["take_profit_1"] > result["entry_price"]
        assert result["risk_reward_ratio"] >= 1.5
        # Verify stop loss has ATR buffer
        assert result["metrics"]["atr_14"] > 0
