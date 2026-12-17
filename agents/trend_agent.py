"""Multi-Timeframe Trend Agent (Weekly Context + Daily Structure)."""

from typing import Dict, Any, List, Optional, Tuple
import numpy as np
import pandas as pd


class TrendAgent:
    """Analyzes trend across Weekly (HTF) and Daily (LTF) timeframes.
    
    100% deterministic calculation using moving averages, slopes,
    swing pivots (Higher Highs / Higher Lows), and volume confirmation.
    """

    def __init__(self):
        pass

    def _calculate_sma(self, series: pd.Series, period: int) -> pd.Series:
        return series.rolling(window=period).mean()

    def _calculate_slope(self, series: pd.Series, lookback: int = 5) -> float:
        """Percentage rate of change over lookback periods."""
        if len(series) < lookback + 1 or pd.isna(series.iloc[-1]) or pd.isna(series.iloc[-1 - lookback]):
            return 0.0
        val_curr = series.iloc[-1]
        val_prev = series.iloc[-1 - lookback]
        if val_prev == 0:
            return 0.0
        return float(((val_curr - val_prev) / val_prev) * 100.0)

    def _detect_pivots(self, df: pd.DataFrame, window: int = 5) -> Tuple[List[float], List[float]]:
        """Identify local swing high and swing low pivot levels."""
        highs = df["High"].values
        lows = df["Low"].values
        pivot_highs: List[float] = []
        pivot_lows: List[float] = []

        # Find rolling extrema
        for i in range(window, len(df) - window):
            curr_high = highs[i]
            curr_low = lows[i]

            is_pivot_high = all(curr_high >= highs[i - j] for j in range(1, window + 1)) and \
                            all(curr_high >= highs[i + j] for j in range(1, window + 1))
            is_pivot_low = all(curr_low <= lows[i - j] for j in range(1, window + 1)) and \
                           all(curr_low <= lows[i + j] for j in range(1, window + 1))

            if is_pivot_high:
                pivot_highs.append(float(curr_high))
            if is_pivot_low:
                pivot_lows.append(float(curr_low))

        return pivot_highs, pivot_lows

    def _classify_structure(self, pivot_highs: List[float], pivot_lows: List[float]) -> str:
        """Determines price structure (HH/HL, LH/LL, or Range)."""
        if len(pivot_highs) < 2 or len(pivot_lows) < 2:
            return "Indeterminate (کافی نیست)"

        h2, h1 = pivot_highs[-2], pivot_highs[-1]
        l2, l1 = pivot_lows[-2], pivot_lows[-1]

        if h1 > h2 and l1 > l2:
            return "Higher Highs & Higher Lows (سقف‌ها و کف‌های بالاتر)"
        elif h1 < h2 and l1 < l2:
            return "Lower Highs & Lower Lows (سقف‌ها و کف‌های پایین‌تر)"
        else:
            return "Consolidation / Range (رِنج / بدون روند واضح)"

    def analyze(
        self,
        symbol: str,
        daily_df: pd.DataFrame,
        weekly_df: Optional[pd.DataFrame] = None
    ) -> Dict[str, Any]:
        """Perform multi-timeframe trend analysis."""
        if daily_df is None or len(daily_df) < 50:
            return {
                "symbol": symbol,
                "error": "Insufficient daily data (minimum 50 bars required)",
                "trend": "unknown",
                "confidence": 0
            }

        # 1. Weekly Analysis (Higher Timeframe)
        weekly_trend = "range"
        weekly_slope = 0.0
        weekly_close = float(daily_df["Close"].iloc[-1])
        weekly_sma20 = None
        weekly_sma50 = None

        if weekly_df is not None and len(weekly_df) >= 20:
            w_close = weekly_df["Close"]
            w_sma20 = self._calculate_sma(w_close, 20)
            w_sma50 = self._calculate_sma(w_close, 50) if len(weekly_df) >= 50 else pd.Series(dtype=float)

            weekly_close = float(w_close.iloc[-1])
            weekly_sma20 = float(w_sma20.iloc[-1]) if not pd.isna(w_sma20.iloc[-1]) else None
            weekly_sma50 = float(w_sma50.iloc[-1]) if not w_sma50.empty and not pd.isna(w_sma50.iloc[-1]) else None
            weekly_slope = self._calculate_slope(w_sma20, lookback=4)

            if weekly_sma20 is not None:
                if weekly_close > weekly_sma20 and weekly_slope >= 0.0:
                    if weekly_sma50 is not None and weekly_sma20 > weekly_sma50:
                        weekly_trend = "uptrend"
                    else:
                        weekly_trend = "uptrend"
                elif weekly_close < weekly_sma20 and weekly_slope <= 0.0:
                    if weekly_sma50 is not None and weekly_sma20 < weekly_sma50:
                        weekly_trend = "downtrend"
                    else:
                        weekly_trend = "downtrend"
                else:
                    weekly_trend = "range"

        # 2. Daily Analysis
        d_close = daily_df["Close"]
        d_volume = daily_df["Volume"]
        curr_price = float(d_close.iloc[-1])

        sma50 = self._calculate_sma(d_close, 50)
        sma200 = self._calculate_sma(d_close, 200) if len(daily_df) >= 200 else pd.Series(dtype=float)
        vol_sma20 = self._calculate_sma(d_volume, 20)

        sma50_val = float(sma50.iloc[-1]) if not pd.isna(sma50.iloc[-1]) else curr_price
        sma200_val = float(sma200.iloc[-1]) if not sma200.empty and not pd.isna(sma200.iloc[-1]) else None
        vol_ratio = float(d_volume.iloc[-1] / vol_sma20.iloc[-1]) if not pd.isna(vol_sma20.iloc[-1]) and vol_sma20.iloc[-1] > 0 else 1.0

        sma50_slope = self._calculate_slope(sma50, lookback=10)
        sma200_slope = self._calculate_slope(sma200, lookback=20) if sma200_val else 0.0

        pivot_highs, pivot_lows = self._detect_pivots(daily_df, window=5)
        structure_desc = self._classify_structure(pivot_highs, pivot_lows)

        # Daily Trend classification
        daily_trend = "range"
        bullish_score = 0
        bearish_score = 0

        # Moving average checks
        if curr_price > sma50_val:
            bullish_score += 25
        else:
            bearish_score += 25

        if sma200_val is not None:
            if curr_price > sma200_val and sma50_val > sma200_val:
                bullish_score += 25
            elif curr_price < sma200_val and sma50_val < sma200_val:
                bearish_score += 25

        # Slope checks
        if sma50_slope > 0.2:
            bullish_score += 20
        elif sma50_slope < -0.2:
            bearish_score += 20

        # Structure checks
        if "Higher Highs" in structure_desc:
            bullish_score += 30
        elif "Lower Highs" in structure_desc:
            bearish_score += 30
        elif "Indeterminate" in structure_desc:
            if sma50_slope > 0.5:
                bullish_score += 25
            elif sma50_slope < -0.5:
                bearish_score += 25

        if bullish_score >= 50 and bullish_score > bearish_score:
            daily_trend = "uptrend"
        elif bearish_score >= 50 and bearish_score > bullish_score:
            daily_trend = "downtrend"
        else:
            daily_trend = "range"

        # 3. Multi-Timeframe Alignment & Confidence
        if weekly_trend == "uptrend" and daily_trend == "uptrend":
            alignment = "aligned_bullish"
            confidence = min(95, 70 + int(bullish_score * 0.25) + (5 if vol_ratio > 1.1 else 0))
            overall_trend = "uptrend"
            rationale_fa = (
                f"روند هفتگی و روزانه کاملاً هم‌راستا و صعودی است. قیمت ({curr_price:.2f}) بالاتر از میانگین ۵۰ روزه "
                f"({sma50_val:.2f}) و ساختار بازار با سقف و کف بالاتر تایید شده است."
            )
            rationale_en = (
                f"Strong multi-timeframe bullish alignment. Price ({curr_price:.2f}) above 50-day SMA "
                f"({sma50_val:.2f}) with confirmed higher-high/higher-low structure."
            )
        elif weekly_trend == "downtrend" and daily_trend == "downtrend":
            alignment = "aligned_bearish"
            confidence = min(95, 70 + int(bearish_score * 0.25))
            overall_trend = "downtrend"
            rationale_fa = (
                f"روند هفتگی و روزانه هر دو نزولی هستند. قیمت زیر میانگین ۵۰ روزه با ساختار سقف و کف پایین‌تر قرار دارد."
            )
            rationale_en = (
                f"Multi-timeframe bearish alignment. Price below 50-day SMA with lower-high/lower-low structure."
            )
        elif daily_trend == "uptrend" and weekly_trend == "downtrend":
            alignment = "counter_trend_long"
            confidence = 35  # Strict downgrade for counter-trend
            overall_trend = "range"
            rationale_fa = (
                f"هشدار: جهش صعودی روزانه در خلاف جهت روند نزولی هفتگی (Counter-trend) است. ریسک ورود بالا ارزیابی می‌شود."
            )
            rationale_en = (
                f"Warning: Daily bullish rally is counter-trend against bearish weekly structure. High risk."
            )
        elif daily_trend == "downtrend" and weekly_trend == "uptrend":
            alignment = "pullback_in_bull_trend"
            confidence = 55
            overall_trend = "uptrend"  # Potential swing pullback opportunity
            rationale_fa = (
                f"اصلاح موقت روزانه درون روند کلی صعودی هفتگی. این افت می‌تواند زمینه ستاپ پولبک سوئینگ باشد."
            )
            rationale_en = (
                f"Daily pullback within broader weekly bull trend. Potential swing dip opportunity."
            )
        else:
            alignment = "neutral_range"
            confidence = 50
            overall_trend = "range"
            rationale_fa = f"بازار در محدوده رِنج و فاقد روند پرقدرت جهت‌دار قرار دارد."
            rationale_en = f"Price is consolidating in a neutral range without decisive directional trend."

        return {
            "symbol": symbol.upper(),
            "trend": overall_trend,
            "weekly_trend": weekly_trend,
            "daily_trend": daily_trend,
            "alignment": alignment,
            "confidence": confidence,
            "metrics": {
                "current_price": round(curr_price, 2),
                "weekly_close": round(weekly_close, 2) if weekly_close else None,
                "weekly_sma20": round(weekly_sma20, 2) if weekly_sma20 else None,
                "weekly_sma50": round(weekly_sma50, 2) if weekly_sma50 else None,
                "weekly_slope_pct": round(weekly_slope, 2),
                "daily_sma50": round(sma50_val, 2),
                "daily_sma200": round(sma200_val, 2) if sma200_val else None,
                "daily_sma50_slope_pct": round(sma50_slope, 2),
                "daily_sma200_slope_pct": round(sma200_slope, 2),
                "volume_ratio": round(vol_ratio, 2),
                "price_structure": structure_desc
            },
            "rationale_fa": rationale_fa,
            "rationale_en": rationale_en
        }
