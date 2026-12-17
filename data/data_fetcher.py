"""Unified Data Fetcher with multi-timeframe support and local caching."""

import os
import time
from datetime import datetime, timedelta
from typing import Optional, Tuple
import pandas as pd
import yfinance as yf
from config.settings import CACHE_DIR


class DataFetcher:
    """Fetches Daily and Weekly OHLCV price series with local file caching."""

    def __init__(self, cache_ttl_hours: float = 4.0):
        self.cache_ttl_seconds = cache_ttl_hours * 3600
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _get_cache_path(self, symbol: str, timeframe: str) -> str:
        clean_sym = symbol.replace("/", "_").replace("^", "").replace("=", "_")
        return str(CACHE_DIR / f"{clean_sym}_{timeframe}.csv")

    def _is_cache_valid(self, cache_file: str) -> bool:
        if not os.path.exists(cache_file):
            return False
        file_age = time.time() - os.path.getmtime(cache_file)
        return file_age < self.cache_ttl_seconds

    def fetch_daily(
        self,
        symbol: str,
        period: str = "5y",
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """Fetch daily OHLCV dataframe.
        
        Guarantees columns: Open, High, Low, Close, Volume. Index is DatetimeIndex.
        """
        cache_file = self._get_cache_path(symbol, "daily")
        if not force_refresh and self._is_cache_valid(cache_file):
            try:
                df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                df = df.dropna(subset=["Open", "High", "Low", "Close"])
                df = df[df["Close"] > 0]
                if not df.empty and len(df) > 50:
                    return df
            except Exception:
                pass

        # Fetch from yfinance
        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(period=period, interval="1d", auto_adjust=True)
            if df.empty or len(df) < 20:
                for alt in ["max", "2y", "1y"]:
                    if alt != period:
                        try:
                            df = ticker.history(period=alt, interval="1d", auto_adjust=True)
                            if not df.empty and len(df) >= 20:
                                break
                        except Exception:
                            pass
            if df.empty or len(df) < 20:
                raise ValueError(f"Insufficient data returned for {symbol}")

            # Normalize column names
            df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            df = df[df["Close"] > 0]
            df.index = pd.to_datetime(df.index)
            # Remove timezone if present to avoid indexing issues
            if df.index.tz is not None:
                df.index = df.index.tz_localize(None)

            # Save to cache
            df.to_csv(cache_file)
            return df
        except Exception as e:
            # Fallback to expired cache if available during network outage
            if os.path.exists(cache_file):
                try:
                    df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
                    if not df.empty:
                        return df
                except Exception:
                    pass
            raise RuntimeError(f"Failed to fetch market data for {symbol}: {str(e)}")

    def fetch_weekly(
        self,
        symbol: str,
        daily_df: Optional[pd.DataFrame] = None,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """Construct weekly OHLCV dataframe from daily series.
        
        Aggregates Open (first), High (max), Low (min), Close (last), Volume (sum).
        """
        if daily_df is None or daily_df.empty:
            daily_df = self.fetch_daily(symbol, force_refresh=force_refresh)

        # Resample to weekly ending Friday
        weekly = daily_df.resample("W-FRI").agg({
            "Open": "first",
            "High": "max",
            "Low": "min",
            "Close": "last",
            "Volume": "sum"
        }).dropna()

        return weekly

    def fetch_multi_timeframe(
        self,
        symbol: str,
        period: str = "5y",
        force_refresh: bool = False
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Returns tuple of (daily_df, weekly_df)."""
        daily_df = self.fetch_daily(symbol, period=period, force_refresh=force_refresh)
        weekly_df = self.fetch_weekly(symbol, daily_df=daily_df)
        return daily_df, weekly_df

    def get_upcoming_earnings_date(self, symbol: str) -> Optional[datetime]:
        """Fetch next scheduled corporate earnings date using yfinance."""
        sym_clean = symbol.upper()
        if sym_clean in ("SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "XLK", "XLF") or \
           "=X" in sym_clean or "=F" in sym_clean or sym_clean.startswith("^"):
            return None
        try:
            ticker = yf.Ticker(symbol)
            cal = ticker.calendar
            if cal is not None and not cal.empty:
                # Can be a DataFrame with 'Earnings Date' or dictionary
                if isinstance(cal, dict):
                    earnings_list = cal.get("Earnings Date") or cal.get("Earnings Date", [])
                    if earnings_list:
                        val = earnings_list[0] if isinstance(earnings_list, list) else earnings_list
                        return pd.to_datetime(val).to_pydatetime()
                elif isinstance(cal, pd.DataFrame):
                    if "Earnings Date" in cal.index:
                        val = cal.loc["Earnings Date"].iloc[0]
                        return pd.to_datetime(val).to_pydatetime()
                    elif "Earnings Date" in cal.columns:
                        val = cal["Earnings Date"].iloc[0]
                        return pd.to_datetime(val).to_pydatetime()

            # Alternative: check earnings_dates dataframe
            ed = ticker.earnings_dates
            if ed is not None and not ed.empty:
                now = pd.Timestamp.now()
                future = ed[ed.index >= now]
                if not future.empty:
                    next_date = future.index[-1] # closest future date
                    return pd.to_datetime(next_date).to_pydatetime()
        except Exception:
            pass
        return None
