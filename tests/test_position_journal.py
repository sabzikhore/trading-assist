"""Unit tests for Position Journal."""

import pytest
import json
from pathlib import Path
from agents.position_journal import PositionJournal


def test_record_and_close_position(tmp_path):
    j_path = tmp_path / "journal.json"
    journal = PositionJournal(journal_path=j_path)

    # 1. Record trade
    pos = journal.record_trade(
        symbol="AAPL",
        entry_price=200.0,
        stop_loss=190.0,
        take_profit=220.0,
        shares=50,
        entry_date="2026-01-01",
        notes="Test trade"
    )

    assert pos["status"] == "OPEN"
    assert pos["symbol"] == "AAPL"
    assert pos["shares"] == 50

    # 2. List positions
    open_pos = journal.list_positions(status="OPEN")
    assert len(open_pos) == 1
    assert open_pos[0]["trade_id"] == pos["trade_id"]

    # 3. Close position
    closed = journal.close_position(
        trade_id=pos["trade_id"],
        exit_price=215.0,
        exit_date="2026-01-08",
        exit_reason="TARGET_HIT"
    )

    assert closed is not None
    assert closed["status"] == "CLOSED"
    assert closed["exit_price"] == 215.0
    # PnL: 50 shares * ($215 - $200) = $750
    assert closed["realized_pnl"] == 750.0

    # Verify open list is now 0
    assert len(journal.list_positions(status="OPEN")) == 0
    assert len(journal.list_positions(status="CLOSED")) == 1
