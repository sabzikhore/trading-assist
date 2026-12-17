"""Helper utilities for agents to read dashboard settings from SQLite DB.
Provides:
- `get_capital()` – total capital
- `get_risk()` – risk percentage
- `is_agent_enabled(name)` – enabled flag for an agent
"""
import os
import sqlite3
from config.settings import settings

# Resolve path relative to this file: dashboard/data/dashboard.db
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'dashboard', 'data'))
DB_PATH = os.path.join(BASE_DIR, 'dashboard.db')


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_capital() -> float:
    try:
        with _connect() as conn:
            row = conn.execute('SELECT capital FROM settings WHERE id = 1').fetchone()
            return float(row['capital']) if row else settings.default_account_equity
    except sqlite3.Error:
        return settings.default_account_equity


def get_risk():
    try:
        with _connect() as conn:
            row = conn.execute('SELECT risk FROM settings WHERE id = 1').fetchone()
            return row['risk'] if row else settings.default_risk_pct
    except sqlite3.Error:
        return settings.default_risk_pct


def get_risk_pct() -> float:
    """Return normalized risk fraction (e.g., 1 -> 0.01, 20 -> 0.20)."""
    raw = get_risk()
    if raw is None or raw <= 0:
        return settings.default_risk_pct
    return raw / 100.0 if raw >= 1 else float(raw)


def is_agent_enabled(name: str) -> bool:
    try:
        with _connect() as conn:
            row = conn.execute('SELECT enabled FROM agents WHERE name = ?', (name,)).fetchone()
            return bool(row['enabled']) if row else True
    except sqlite3.Error:
        return True
