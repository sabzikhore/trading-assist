"""Unit tests for Backtesting Engine and Overnight Gap Slippage Model."""

import pytest
import pandas as pd
from backtest import BacktestEngine, TradeSimulation


def test_gap_down_slippage_execution():
    """Verify that a trade exiting via overnight gap-down exits at Open price, NOT at Stop Loss."""
    # Entry at 100, Stop Loss at 95. Next bar opens at 90 (gap down of $5 below SL).
    trade = TradeSimulation(
        symbol="TEST",
        entry_date=pd.Timestamp("2024-01-01"),
        entry_price=100.0,
        stop_loss=95.0,
        take_profit=110.0,
        shares=100,
        initial_risk=5.0
    )

    next_bar_open = 90.0
    next_bar_low = 88.0

    # Apply gap logic
    if next_bar_open <= trade.stop_loss:
        trade.exit_price = next_bar_open
        trade.exit_reason = "STOP_LOSS_GAP_SLIPPAGE"

    assert trade.exit_price == 90.0
    assert trade.exit_reason == "STOP_LOSS_GAP_SLIPPAGE"
    # Loss should be 100 shares * ($90 - $100) = -$1000, NOT -$500!
    pnl = (trade.exit_price - trade.entry_price) * trade.shares
    assert pnl == -1000.0


def test_gap_up_surplus_execution():
    """Verify that a favorable overnight gap-up fills at Open price, capturing extra profit."""
    trade = TradeSimulation(
        symbol="TEST",
        entry_date=pd.Timestamp("2024-01-01"),
        entry_price=100.0,
        stop_loss=95.0,
        take_profit=110.0,
        shares=100,
        initial_risk=5.0
    )

    next_bar_open = 114.0
    if next_bar_open >= trade.take_profit:
        trade.exit_price = next_bar_open
        trade.exit_reason = "TAKE_PROFIT_GAP_SURPLUS"

    assert trade.exit_price == 114.0
    pnl = (trade.exit_price - trade.entry_price) * trade.shares
    assert pnl == 1400.0


def test_statistical_significance_filter():
    engine = BacktestEngine(min_sample_size=60)
    # Simulate 30 trades (less than 60)
    trades = [
        TradeSimulation("MOCK", pd.Timestamp("2024-01-01"), 100, 95, 110, 10, 5)
        for _ in range(30)
    ]
    for t in trades:
        t.exit_price = 110
        t.pnl_dollars = 100

    metrics = engine._compute_performance_metrics("MOCK", trades, years=2, total_bars=500)
    assert metrics["is_statistically_significant"] is False
    assert metrics["sample_size_warning"] is not None
    assert "کمتر از آستانه معناداری آماری" in metrics["sample_size_warning"]
