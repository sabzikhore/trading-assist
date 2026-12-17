"""Manual Position Journal and Swing Trade Lifecycle Monitor."""

import json
import os
import uuid
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
from config.settings import JOURNAL_PATH
from data.data_fetcher import DataFetcher
from .notifier import Notifier


class PositionJournal:
    """Tracks manually executed swing trades and monitors them against holding horizons and stop/target boundaries."""

    def __init__(self, journal_path=JOURNAL_PATH, notifier: Optional[Notifier] = None):
        self.journal_path = journal_path
        self.notifier = notifier or Notifier()
        self._ensure_journal_exists()

    def _ensure_journal_exists(self):
        if not self.journal_path.exists():
            with open(self.journal_path, "w", encoding="utf-8") as f:
                json.dump({"description": "Manual swing trade journal", "positions": []}, f, indent=2)

    def _load_data(self) -> Dict[str, Any]:
        with open(self.journal_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_data(self, data: Dict[str, Any]):
        with open(self.journal_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def record_trade(
        self,
        symbol: str,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        shares: int,
        entry_date: Optional[str] = None,
        notes: str = ""
    ) -> Dict[str, Any]:
        """Manually records an opened swing position."""
        data = self._load_data()
        trade_date = entry_date or date.today().strftime("%Y-%m-%d")
        trade_id = f"TRD-{datetime.now().strftime('%Y%m%d%H%M')}-{symbol.upper()}"

        position = {
            "trade_id": trade_id,
            "symbol": symbol.upper(),
            "entry_date": trade_date,
            "entry_price": round(float(entry_price), 2),
            "stop_loss": round(float(stop_loss), 2),
            "take_profit": round(float(take_profit), 2),
            "shares": int(shares),
            "status": "OPEN",
            "notes": notes,
            "exit_date": None,
            "exit_price": None,
            "exit_reason": None,
            "realized_pnl": None
        }

        data.setdefault("positions", []).append(position)
        self._save_data(data)
        return position

    def list_positions(self, status: str = "OPEN") -> List[Dict[str, Any]]:
        """List positions filtered by status ('OPEN', 'CLOSED', or 'ALL')."""
        data = self._load_data()
        positions = data.get("positions", [])
        if status.upper() == "ALL":
            return positions
        return [p for p in positions if p.get("status", "").upper() == status.upper()]

    def close_position(
        self,
        trade_id: str,
        exit_price: float,
        exit_date: Optional[str] = None,
        exit_reason: str = "MANUAL_CLOSE"
    ) -> Optional[Dict[str, Any]]:
        """Closes an open position and calculates realized P&L."""
        data = self._load_data()
        positions = data.get("positions", [])
        found_pos = None

        for p in positions:
            if p.get("trade_id") == trade_id and p.get("status") == "OPEN":
                found_pos = p
                break

        if not found_pos:
            return None

        c_date = exit_date or date.today().strftime("%Y-%m-%d")
        shares = found_pos["shares"]
        entry = found_pos["entry_price"]
        pnl = round(shares * (exit_price - entry), 2)

        found_pos["status"] = "CLOSED"
        found_pos["exit_date"] = c_date
        found_pos["exit_price"] = round(float(exit_price), 2)
        found_pos["exit_reason"] = exit_reason
        found_pos["realized_pnl"] = pnl

        self._save_data(data)
        return found_pos

    def check_alerts(self, data_fetcher: Optional[DataFetcher] = None) -> List[Dict[str, Any]]:
        """Evaluates active positions for stop hits, target hits, and 10-day horizon expiry."""
        fetcher = data_fetcher or DataFetcher()
        open_trades = self.list_positions(status="OPEN")
        alerts: List[Dict[str, Any]] = []

        if not open_trades:
            return alerts

        today = date.today()

        for trade in open_trades:
            sym = trade["symbol"]
            try:
                # Fetch recent daily data
                daily = fetcher.fetch_daily(sym, period="1mo")
                curr_price = float(daily["Close"].iloc[-1])
            except Exception:
                curr_price = trade["entry_price"]

            # Calculate business days elapsed
            entry_dt = datetime.strptime(trade["entry_date"], "%Y-%m-%d").date()
            holding_days = int(np.busday_count(entry_dt, today)) if today >= entry_dt else 0
            trade["holding_days"] = holding_days

            alert_type = None
            action_msg = ""

            if curr_price <= trade["stop_loss"]:
                alert_type = "ALERT_STOP_LOSS_REACHED"
                action_msg = f"Price ({curr_price:.2f}) dropped below Stop Loss ({trade['stop_loss']:.2f}). Consider manual exit."
            elif curr_price >= trade["take_profit"]:
                alert_type = "ALERT_TAKE_PROFIT_REACHED"
                action_msg = f"Price ({curr_price:.2f}) reached Target ({trade['take_profit']:.2f}). Consider taking profit."
            elif holding_days >= 10:
                alert_type = "ALERT_MAX_HORIZON_EXCEEDED"
                action_msg = f"Position held for {holding_days} business days (exceeds 10-day swing limit). Review position."

            if alert_type:
                alert_obj = {
                    "trade_id": trade["trade_id"],
                    "symbol": sym,
                    "alert_type": alert_type,
                    "current_price": curr_price,
                    "holding_days": holding_days,
                    "action_msg": action_msg,
                    "trade_details": trade
                }
                alerts.append(alert_obj)
                self.notifier.notify_journal_alert(alert_type, trade, curr_price)

        return alerts
