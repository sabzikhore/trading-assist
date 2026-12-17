"""Unit tests for DataFetcher and weekly resample logic."""

import pytest
import pandas as pd
import numpy as np
from data.data_fetcher import DataFetcher


def create_synthetic_daily_data(bars: int = 100) -> pd.DataFrame:
    """Generates synthetic daily OHLCV series."""
    dates = pd.date_range(start="2024-01-01", periods=bars, freq="B")
    base_price = 100.0
    records = []

    for i in range(bars):
        price = base_price + i * 0.5 + np.sin(i / 5.0) * 2.0
        records.append({
            "Open": price - 0.2,
            "High": price + 1.0,
            "Low": price - 1.0,
            "Close": price,
            "Volume": 1000000 + i * 1000
        })

    df = pd.DataFrame(records, index=dates)
    return df


def test_weekly_resample():
    fetcher = DataFetcher()
    daily_df = create_synthetic_daily_data(bars=30)
    weekly_df = fetcher.fetch_weekly("MOCK", daily_df=daily_df)

    assert not weekly_df.empty
    assert len(weekly_df) < len(daily_df)
    assert set(["Open", "High", "Low", "Close", "Volume"]).issubset(weekly_df.columns)
    # Check aggregation correctness
    first_week_daily = daily_df[daily_df.index <= weekly_df.index[0]]
    assert weekly_df["High"].iloc[0] == first_week_daily["High"].max()
    assert weekly_df["Low"].iloc[0] == first_week_daily["Low"].min()
    assert weekly_df["Volume"].iloc[0] == first_week_daily["Volume"].sum()


def test_cache_file_generation(tmp_path, monkeypatch):
    import config.settings as s
    monkeypatch.setattr(s, "CACHE_DIR", tmp_path)
    fetcher = DataFetcher(cache_ttl_hours=1.0)
    cache_path = fetcher._get_cache_path("TEST_SYM", "daily")
    assert "TEST_SYM_daily.csv" in cache_path
