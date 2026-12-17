"""Institutional Backtesting Engine for Multi-Agent Swing Trading Strategy.

Simulates 5-7+ years of daily market history with:
- Execution Realism: Overnight gap slippage handling (exits at Open if gap down)
- Volatility Risk Management: Dynamic ATR stop-loss and position sizing
- Statistical Significance Filter: Enforces N >= 60 trades per symbol
- Holding Horizon: 5-10 business days swing window
"""

import argparse
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config.settings import settings
from data.data_fetcher import DataFetcher
from agents.trend_agent import TrendAgent
from agents.entry_exit_agent import EntryExitAgent
from agents.position_sizer import PositionSizer


class TradeSimulation:
    def __init__(
        self,
        symbol: str,
        entry_date: pd.Timestamp,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        shares: int,
        initial_risk: float
    ):
        self.symbol = symbol
        self.entry_date = entry_date
        self.entry_price = entry_price
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.shares = shares
        self.initial_risk = initial_risk  # per share risk: entry - sl

        self.exit_date: Optional[pd.Timestamp] = None
        self.exit_price: Optional[float] = None
        self.exit_reason: Optional[str] = None
        self.holding_days: int = 0
        self.pnl_dollars: float = 0.0
        self.pnl_pct: float = 0.0
        self.realized_rr: float = 0.0


class BacktestEngine:
    """Simulates multi-agent swing strategy over historical daily/weekly data."""

    def __init__(
        self,
        account_equity: float = 100000.0,
        risk_pct: float = 0.01,
        max_holding_days: int = 10,
        min_sample_size: int = 60
    ):
        self.initial_equity = account_equity
        self.risk_pct = risk_pct
        self.max_holding_days = max_holding_days
        self.min_sample_size = min_sample_size

        self.data_fetcher = DataFetcher()
        self.trend_agent = TrendAgent()
        self.entry_agent = EntryExitAgent()
        self.sizer = PositionSizer(default_equity=account_equity, default_risk_pct=risk_pct)

    def run_backtest_symbol(
        self,
        symbol: str,
        years: int = 5
    ) -> Dict[str, Any]:
        """Runs historical backtest on a single symbol across the specified years."""
        period_str = f"{years}y"
        daily_df = self.data_fetcher.fetch_daily(symbol, period=period_str)
        weekly_df = self.data_fetcher.fetch_weekly(symbol, daily_df=daily_df)

        if len(daily_df) < 250:
            return {
                "symbol": symbol,
                "error": f"Insufficient historical bars ({len(daily_df)} < 250)"
            }

        trades: List[TradeSimulation] = []
        active_trade: Optional[TradeSimulation] = None

        # Warm-up period of 200 bars for SMA200 and pivots
        start_idx = 200

        for i in range(start_idx, len(daily_df)):
            curr_bar = daily_df.iloc[i]
            curr_date = daily_df.index[i]

            # 1. Manage Active Trade
            if active_trade is not None:
                active_trade.holding_days += 1
                open_p = float(curr_bar["Open"])
                high_p = float(curr_bar["High"])
                low_p = float(curr_bar["Low"])
                close_p = float(curr_bar["Close"])

                # Realism Check 1: Overnight Gap Down Below Stop Loss
                if open_p <= active_trade.stop_loss:
                    active_trade.exit_date = curr_date
                    active_trade.exit_price = open_p  # Slippage fill on Open
                    active_trade.exit_reason = "STOP_LOSS_GAP_SLIPPAGE"

                # Realism Check 2: Overnight Gap Up Beyond Target
                elif open_p >= active_trade.take_profit:
                    active_trade.exit_date = curr_date
                    active_trade.exit_price = open_p  # Favorable gap fill on Open
                    active_trade.exit_reason = "TAKE_PROFIT_GAP_SURPLUS"

                # Normal Intraday Stop Hit
                elif low_p <= active_trade.stop_loss:
                    active_trade.exit_date = curr_date
                    active_trade.exit_price = active_trade.stop_loss
                    active_trade.exit_reason = "STOP_LOSS"

                # Normal Intraday Target Hit
                elif high_p >= active_trade.take_profit:
                    active_trade.exit_date = curr_date
                    active_trade.exit_price = active_trade.take_profit
                    active_trade.exit_reason = "TAKE_PROFIT"

                # Max Holding Horizon Exceeded (5-10 days swing window)
                elif active_trade.holding_days >= self.max_holding_days:
                    active_trade.exit_date = curr_date
                    active_trade.exit_price = close_p
                    active_trade.exit_reason = "TIME_HORIZON_EXIT"

                # If exited today, calculate realized performance
                if active_trade.exit_date is not None:
                    pnl_per_share = active_trade.exit_price - active_trade.entry_price
                    active_trade.pnl_dollars = round(pnl_per_share * active_trade.shares, 2)
                    active_trade.pnl_pct = round((pnl_per_share / active_trade.entry_price) * 100.0, 2)
                    active_trade.realized_rr = round(pnl_per_share / active_trade.initial_risk, 2) if active_trade.initial_risk > 0 else 0.0

                    trades.append(active_trade)
                    active_trade = None
                    continue

            # 2. Evaluate New Setup (Only if no active position)
            if active_trade is None and i < len(daily_df) - 1:
                # Slice history up to bar i (prevent look-ahead bias)
                history_daily = daily_df.iloc[:i + 1]
                history_weekly = weekly_df[weekly_df.index <= curr_date]

                trend_info = self.trend_agent.analyze(symbol, history_daily, history_weekly)
                setup_info = self.entry_agent.evaluate_setup(symbol, history_daily, trend_info)

                if setup_info.get("setup") == "LONG":
                    # Next-day open entry model
                    next_bar = daily_df.iloc[i + 1]
                    next_open = float(next_bar["Open"])
                    sl = float(setup_info["stop_loss"])
                    tp = float(setup_info["take_profit_1"])

                    # Re-check stop level validity with next open
                    if next_open > sl:
                        size_calc = self.sizer.calculate_size(
                            entry_price=next_open,
                            stop_loss=sl,
                            account_equity=self.initial_equity,
                            risk_pct=self.risk_pct
                        )
                        shares = size_calc.get("shares", 0)
                        if shares > 0:
                            active_trade = TradeSimulation(
                                symbol=symbol,
                                entry_date=daily_df.index[i + 1],
                                entry_price=next_open,
                                stop_loss=sl,
                                take_profit=tp,
                                shares=shares,
                                initial_risk=next_open - sl
                            )

        # 3. Compute Quantitative Metrics
        metrics = self._compute_performance_metrics(symbol, trades, years, len(daily_df))
        return metrics

    def _compute_performance_metrics(
        self,
        symbol: str,
        trades: List[TradeSimulation],
        years: int,
        total_bars: int
    ) -> Dict[str, Any]:
        """Calculates statistical summary, win rate, expectancy, and max drawdown."""
        total_trades = len(trades)
        is_statistically_significant = total_trades >= self.min_sample_size

        if total_trades == 0:
            return {
                "symbol": symbol,
                "years_tested": years,
                "total_trades": 0,
                "is_statistically_significant": False,
                "warning": "No trades generated matching strict quantitative filters."
            }

        wins = [t for t in trades if t.pnl_dollars > 0]
        losses = [t for t in trades if t.pnl_dollars < 0]
        breakevens = [t for t in trades if t.pnl_dollars == 0]

        win_count = len(wins)
        loss_count = len(losses)
        win_rate = round((win_count / total_trades) * 100.0, 2)

        gross_profit = sum(t.pnl_dollars for t in wins)
        gross_loss = abs(sum(t.pnl_dollars for t in losses))

        profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
        net_profit = round(gross_profit - gross_loss, 2)

        avg_win = round(gross_profit / win_count, 2) if win_count > 0 else 0.0
        avg_loss = round(gross_loss / loss_count, 2) if loss_count > 0 else 0.0
        realized_rr = round(avg_win / avg_loss, 2) if avg_loss > 0 else 0.0

        expectancy_dollar = round(((win_rate / 100.0) * avg_win) - (((100.0 - win_rate) / 100.0) * avg_loss), 2)
        avg_holding_days = round(sum(t.holding_days for t in trades) / total_trades, 1)

        # Drawdown calculation
        equity_curve = [self.initial_equity]
        curr_eq = self.initial_equity
        for t in trades:
            curr_eq += t.pnl_dollars
            equity_curve.append(curr_eq)

        eq_series = pd.Series(equity_curve)
        peak = eq_series.cummax()
        drawdown = (eq_series - peak) / peak
        max_drawdown_pct = round(abs(float(drawdown.min())) * 100.0, 2)
        total_return_pct = round(((curr_eq - self.initial_equity) / self.initial_equity) * 100.0, 2)

        # Exit reasons breakdown
        exit_reasons = {}
        for t in trades:
            exit_reasons[t.exit_reason] = exit_reasons.get(t.exit_reason, 0) + 1

        return {
            "symbol": symbol,
            "years_tested": years,
            "total_bars": total_bars,
            "total_trades": total_trades,
            "is_statistically_significant": is_statistically_significant,
            "sample_size_warning": None if is_statistically_significant else f"تعداد نمونه ({total_trades}) کمتر از آستانه معناداری آماری ({self.min_sample_size}) است.",
            "win_count": win_count,
            "loss_count": loss_count,
            "win_rate_pct": win_rate,
            "profit_factor": profit_factor,
            "net_profit_dollars": net_profit,
            "total_return_pct": total_return_pct,
            "max_drawdown_pct": max_drawdown_pct,
            "average_win_dollars": avg_win,
            "average_loss_dollars": avg_loss,
            "realized_avg_rr": realized_rr,
            "expectancy_dollars": expectancy_dollar,
            "average_holding_days": avg_holding_days,
            "exit_reasons_breakdown": exit_reasons
        }


def format_backtest_summary(results: List[Dict[str, Any]]) -> str:
    """Formats backtest results into an institutional console report."""
    lines = [
        "=" * 85,
        "   INSTITUTIONAL SWING STRATEGY BACKTEST RESULTS (OVERNIGHT GAP SLIPPAGE MODEL)",
        "=" * 85,
        f"{'Symbol':<8} {'Trades':<8} {'WinRate':<10} {'Avg R:R':<10} {'ProfitFactor':<14} {'MaxDD %':<10} {'Net Return %':<14} {'StatSig':<8}",
        "-" * 85
    ]

    for res in results:
        sym = res.get("symbol", "N/A")
        if "error" in res:
            lines.append(f"{sym:<8} ERROR: {res['error']}")
            continue

        n_trades = res.get("total_trades", 0)
        win_rate = f"{res.get('win_rate_pct', 0.0):.1f}%"
        avg_rr = f"{res.get('realized_avg_rr', 0.0):.2f}"
        pf = f"{res.get('profit_factor', 0.0):.2f}"
        mdd = f"{res.get('max_drawdown_pct', 0.0):.1f}%"
        ret = f"{res.get('total_return_pct', 0.0):.1f}%"
        stat_sig = "YES" if res.get("is_statistically_significant") else "NO (<60)"

        lines.append(f"{sym:<8} {n_trades:<8} {win_rate:<10} {avg_rr:<10} {pf:<14} {mdd:<10} {ret:<14} {stat_sig:<8}")

    lines.append("=" * 85)
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-Agent Swing Strategy Backtester")
    parser.add_argument("--symbols", nargs="+", default=["AAPL", "MSFT", "NVDA"], help="Symbols to backtest")
    parser.add_argument("--years", type=int, default=5, help="Historical years to test (default: 5)")
    parser.add_argument("--equity", type=float, default=100000.0, help="Initial account equity in USD")
    parser.add_argument("--risk-pct", type=float, default=0.01, help="Fixed risk percentage per trade (e.g. 0.01)")
    args = parser.parse_args()

    engine = BacktestEngine(account_equity=args.equity, risk_pct=args.risk_pct)
    all_results = []

    print(f"\n[*] Starting {args.years}-year historical simulation across symbols: {args.symbols} ...")
    for sym in args.symbols:
        print(f"    - Testing {sym.upper()} (overnight gap model active) ...")
        res = engine.run_backtest_symbol(sym, years=args.years)
        all_results.append(res)

    print("\n" + format_backtest_summary(all_results))
