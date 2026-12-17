"""Unit tests for Position Sizer."""

import pytest
from agents.position_sizer import PositionSizer


def test_fixed_fractional_risk_sizing():
    sizer = PositionSizer(default_equity=100000.0, default_risk_pct=0.01, max_alloc_pct=0.25)
    # Entry: $100, Stop Loss: $95 -> Per share risk = $5
    # Max risk dollars = $100,000 * 0.01 = $1,000
    # Expected shares = 1,000 / 5 = 200 shares
    res = sizer.calculate_size(entry_price=100.0, stop_loss=95.0)

    assert res["shares"] == 200
    assert res["capital_required"] == 20000.0
    assert res["risk_dollars"] == 1000.0
    assert res["risk_pct_effective"] == 1.0


def test_portfolio_allocation_cap():
    # If 1% risk gives shares exceeding 20% max allocation
    # e.g., Entry: $10, Stop Loss: $9.90 (per share risk $0.10)
    # Raw shares = 1000 / 0.10 = 10,000 shares ($100,000 capital, 100% allocation!)
    # But max alloc is 20% -> $20,000 / $10 = 2,000 shares
    sizer = PositionSizer(default_equity=100000.0, default_risk_pct=0.01, max_alloc_pct=0.20)
    res = sizer.calculate_size(entry_price=10.0, stop_loss=9.90)

    assert res["shares"] == 2000
    assert res["capital_required"] == 20000.0
    assert res["is_capped_by_allocation"] is True
    assert res["portfolio_alloc_pct"] == 20.0


def test_invalid_price_or_stop():
    sizer = PositionSizer()
    res = sizer.calculate_size(entry_price=100.0, stop_loss=105.0)  # SL above entry
    assert res["shares"] == 0
    assert "error" in res

    res2 = sizer.calculate_size(entry_price=100.0, stop_loss=100.0)  # zero risk division
    assert res2["shares"] == 0
    assert "error" in res2
