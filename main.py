"""Main CLI Orchestrator for Multi-Agent Swing Trading Assistant.

Commands:
    python main.py scan                     Run daily pre-market scan & generate reports
    python main.py journal add ...          Manually log an entered position
    python main.py journal check            Check active positions for alerts & holding limits
    python main.py journal list             List recorded open/closed positions
    python main.py backtest ...             Run institutional backtest
"""

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config.settings import WATCHLIST_PATH, settings
from data.data_fetcher import DataFetcher
from agents.trend_agent import TrendAgent
from agents.entry_exit_agent import EntryExitAgent
from agents.position_sizer import PositionSizer
from agents.risk_agent import RiskAgent
from agents.report_agent import ReportAgent
from agents.notifier import Notifier
from agents.position_journal import PositionJournal
from agents.dashboard_config import get_capital, get_risk_pct, is_agent_enabled
from backtest import BacktestEngine, format_backtest_summary


def load_watchlist(filepath: Path = WATCHLIST_PATH) -> List[str]:
    """Loads symbols from JSON watchlist file."""
    if not filepath.exists():
        return ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"]
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("symbols", ["AAPL", "MSFT", "NVDA"])
    except Exception:
        return ["AAPL", "MSFT", "NVDA"]


def run_daily_scan(
    symbols: List[str],
    equity: Optional[float] = None,
    risk_pct: Optional[float] = None,
    notify: bool = True
) -> List[Dict[str, Any]]:
    """Executes the full multi-agent scan pipeline across the watchlist."""
    equity = equity if equity is not None else get_capital()
    risk_pct = risk_pct if risk_pct is not None else get_risk_pct()

    print("=" * 80)
    print(f"🚀 MULTI-AGENT SWING TRADING SCANNER — {date.today().strftime('%Y-%m-%d')}")
    print(f"   Account Equity: ${equity:,.2f} | Risk per Trade: {risk_pct*100:.1f}%")
    print(f"   Watchlist ({len(symbols)} symbols): {', '.join(symbols)}")
    print("=" * 80)

    data_fetcher = DataFetcher()
    trend_agent = TrendAgent()
    entry_agent = EntryExitAgent()
    sizer = PositionSizer(default_equity=equity, default_risk_pct=risk_pct)
    risk_agent = RiskAgent(data_fetcher=data_fetcher)
    report_agent = ReportAgent()
    notifier = Notifier()

    analysis_results: List[Dict[str, Any]] = []

    for idx, sym in enumerate(symbols, 1):
        sym_clean = sym.strip().upper()
        print(f"[{idx}/{len(symbols)}] Analyzing {sym_clean} ...", end=" ", flush=True)

        try:
            daily_df, weekly_df = data_fetcher.fetch_multi_timeframe(sym_clean, period="2y")
            curr_price = float(daily_df["Close"].iloc[-1])

            # 1. Trend Agent (MTF)
            if is_agent_enabled("trend_agent"):
                trend_out = trend_agent.analyze(sym_clean, daily_df, weekly_df)
            else:
                trend_out = {"trend": "DISABLED", "weekly_trend": "DISABLED", "daily_trend": "DISABLED", "confidence": 0}

            # 2. Entry/Exit Agent (ATR Dynamic SL)
            if is_agent_enabled("entry_exit_agent"):
                ee_out = entry_agent.evaluate_setup(sym_clean, daily_df, trend_out)
            else:
                ee_out = {"setup": "DISABLED"}

            # 3. Position Sizer
            if is_agent_enabled("position_sizer") and ee_out.get("setup") == "LONG" and ee_out.get("stop_loss"):
                size_out = sizer.calculate_size(
                    entry_price=curr_price,
                    stop_loss=ee_out["stop_loss"],
                    account_equity=equity,
                    risk_pct=risk_pct
                )
            else:
                size_out = {"shares": 0, "capital_required": 0.0, "risk_dollars": 0.0}

            # 4. Risk Agent (10-day event horizon)
            risk_out = risk_agent.evaluate_risk(sym_clean)

            combined_record = {
                "symbol": sym_clean,
                "current_price": curr_price,
                "trend": trend_out,
                "entry_exit": ee_out,
                "position_size": size_out,
                "risk": risk_out
            }

            analysis_results.append(combined_record)

            status_str = f"Setup: {ee_out.get('setup')} | Trend: {trend_out.get('trend')} ({trend_out.get('confidence')}%)"
            if risk_out.get("event_risk"):
                status_str += " | ⚠️ Event Risk"
            print(f"Done ({status_str})")

            # Dispatch notification if valid setup found
            if notify and is_agent_enabled("notifier") and ee_out.get("setup") == "LONG":
                notifier.notify_setup({
                    "symbol": sym_clean,
                    "entry_price": curr_price,
                    "stop_loss": ee_out["stop_loss"],
                    "take_profit_1": ee_out["take_profit_1"],
                    "risk_reward_ratio": ee_out["risk_reward_ratio"],
                    "position_size": size_out
                })

        except Exception as e:
            print(f"FAILED ({str(e)})")

    # 5. Generate Dual Reports (Markdown & HTML)
    if is_agent_enabled("report_agent"):
        print("\n[*] Synthesizing reports ...")
        md_file, html_file = report_agent.save_reports(analysis_results)
        print(f"    - Markdown Report: {md_file}")
        print(f"    - HTML Dashboard:  {html_file}")
    else:
        print("\n[*] Report agent disabled via dashboard; skipping report generation.")

    # Print summary console table
    print("\n" + "=" * 95)
    print(f"{'Symbol':<10} {'Weekly/Daily':<18} {'Setup':<12} {'Entry Zone':<20} {'Stop Loss':<12} {'Target':<12} {'R:R':<8} {'Shares':<8} {'Risk $':<8} {'EventRisk':<10}")
    print("-" * 100)
    for r in analysis_results:
        s = r["symbol"]
        t = f"{r['trend'].get('weekly_trend', '-')[:4]}/{r['trend'].get('daily_trend', '-')[:4]}"
        setup = r["entry_exit"].get("setup", "no_setup")
        ez = r["entry_exit"].get("entry_zone")

        def _fmt(val, sym=s):
            if val is None or val == 0:
                return "-"
            prefix = "" if "=X" in sym else "$"
            return f"{prefix}{val:.4f}" if abs(val) < 10.0 else f"{prefix}{val:.2f}"

        ez_s = f"{_fmt(ez[0])}-{_fmt(ez[1])}" if ez else "-"
        sl = _fmt(r["entry_exit"].get("stop_loss", 0.0))
        tp = _fmt(r["entry_exit"].get("take_profit_1", 0.0))
        rr = f"{r['entry_exit'].get('risk_reward_ratio', 0.0):.2f}" if r["entry_exit"].get("risk_reward_ratio") else "-"
        sh = f"{r['position_size'].get('shares', 0)}" if r["position_size"].get("shares") else "-"
        rd = f"${r['position_size'].get('risk_dollars', 0.0):,.0f}" if r["position_size"].get("risk_dollars") else "-"
        er = "HIGH RISK" if r["risk"].get("event_risk") else "Clean"

        print(f"{s:<10} {t:<18} {setup:<12} {ez_s:<20} {sl:<12} {tp:<12} {rr:<8} {sh:<8} {rd:<8} {er:<10}")
    print("=" * 100)

    print("\n[!] REMINDER: This system is strictly advisory. Final decisions and risk management remain manual.")
    return analysis_results


def handle_journal_cli(args):
    journal = PositionJournal()

    if args.action == "add":
        pos = journal.record_trade(
            symbol=args.symbol,
            entry_price=args.entry,
            stop_loss=args.stop,
            take_profit=args.target,
            shares=args.shares,
            entry_date=args.date,
            notes=args.notes or ""
        )
        print(f"\n[+] Trade recorded successfully: {pos['trade_id']}")
        print(f"    Symbol: {pos['symbol']} | Entry: ${pos['entry_price']} | SL: ${pos['stop_loss']} | TP: ${pos['take_profit']} | Shares: {pos['shares']}")

    elif args.action == "list":
        positions = journal.list_positions(status=args.status)
        print(f"\n[*] Position Journal ({len(positions)} {args.status} positions):")
        print("-" * 80)
        print(f"{'Trade ID':<24} {'Symbol':<8} {'Entry Date':<12} {'Entry $':<10} {'SL $':<10} {'TP $':<10} {'Shares':<8} {'Status':<8}")
        print("-" * 80)
        for p in positions:
            print(f"{p['trade_id']:<24} {p['symbol']:<8} {p['entry_date']:<12} ${p['entry_price']:<9.2f} ${p['stop_loss']:<9.2f} ${p['take_profit']:<9.2f} {p['shares']:<8} {p['status']:<8}")
        print("-" * 80)

    elif args.action == "check":
        print("\n[*] Checking open positions against current market prices and 10-day swing horizon ...")
        alerts = journal.check_alerts()
        if not alerts:
            print("    ✅ All positions within normal boundaries. No actions required.")
        else:
            print(f"    ⚠️ {len(alerts)} alerts triggered:")
            for a in alerts:
                print(f"    - [{a['alert_type']}] {a['symbol']}: {a['action_msg']} (Holding days: {a['holding_days']})")

    elif args.action == "close":
        res = journal.close_position(
            trade_id=args.trade_id,
            exit_price=args.exit_price,
            exit_reason=args.reason or "MANUAL"
        )
        if res:
            print(f"\n[+] Position {args.trade_id} closed successfully!")
            print(f"    Exit Price: ${res['exit_price']} | Realized P&L: ${res['realized_pnl']}")
        else:
            print(f"\n[-] Trade ID {args.trade_id} not found or already closed.")


def main():
    parser = argparse.ArgumentParser(description="Multi-Agent Swing Trading Assistant CLI")
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Scan command
    scan_parser = subparsers.add_parser("scan", help="Run daily pre-market multi-agent scan")
    scan_parser.add_argument("--symbols", nargs="+", help="Custom symbols list (overrides watchlist.json)")
    scan_parser.add_argument("--equity", type=float, default=None, help="Account equity (defaults to dashboard DB)")
    scan_parser.add_argument("--risk-pct", type=float, default=None, help="Risk percentage per trade (defaults to dashboard DB)")
    scan_parser.add_argument("--no-notify", action="store_true", help="Disable webhooks")

    # Backtest command
    bt_parser = subparsers.add_parser("backtest", help="Run 5-7 year historical backtest")
    bt_parser.add_argument("--symbols", nargs="+", default=["AAPL", "MSFT", "NVDA"], help="Symbols to backtest")
    bt_parser.add_argument("--years", type=int, default=5, help="Years to simulate")
    bt_parser.add_argument("--equity", type=float, default=100000.0, help="Initial equity")
    bt_parser.add_argument("--risk-pct", type=float, default=0.01, help="Risk percentage per trade")

    # Journal command
    j_parser = subparsers.add_parser("journal", help="Manage manual position journal")
    j_sub = j_parser.add_subparsers(dest="action", help="Journal action")

    # journal add
    j_add = j_sub.add_parser("add", help="Log a new open trade")
    j_add.add_argument("--symbol", required=True, help="Ticker symbol")
    j_add.add_argument("--entry", type=float, required=True, help="Entry price")
    j_add.add_argument("--stop", type=float, required=True, help="Stop loss price")
    j_add.add_argument("--target", type=float, required=True, help="Take profit target")
    j_add.add_argument("--shares", type=int, required=True, help="Share count")
    j_add.add_argument("--date", help="Entry date (YYYY-MM-DD), defaults to today")
    j_add.add_argument("--notes", help="Optional trade notes")

    # journal list
    j_list = j_sub.add_parser("list", help="List positions")
    j_list.add_argument("--status", default="OPEN", choices=["OPEN", "CLOSED", "ALL"])

    # journal check
    j_sub.add_parser("check", help="Evaluate open positions for alerts")

    # journal close
    j_close = j_sub.add_parser("close", help="Close a position")
    j_close.add_argument("--trade-id", required=True, help="Trade ID")
    j_close.add_argument("--exit-price", type=float, required=True, help="Exit price")
    j_close.add_argument("--reason", default="MANUAL_CLOSE", help="Reason for exit")

    args = parser.parse_args()

    if args.command == "scan" or args.command is None:
        syms = getattr(args, "symbols", None) or load_watchlist()
        eq = getattr(args, "equity", None)
        rp = getattr(args, "risk_pct", None)
        no_notif = getattr(args, "no_notify", False)
        run_daily_scan(symbols=syms, equity=eq, risk_pct=rp, notify=not no_notif)

    elif args.command == "backtest":
        engine = BacktestEngine(account_equity=args.equity, risk_pct=args.risk_pct)
        results = []
        print(f"\n[*] Running {args.years}-year backtest on {args.symbols} ...")
        for s in args.symbols:
            r = engine.run_backtest_symbol(s, years=args.years)
            results.append(r)
        print("\n" + format_backtest_summary(results))

    elif args.command == "journal":
        handle_journal_cli(args)


if __name__ == "__main__":
    main()
