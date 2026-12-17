"""Entry and Exit Agent for 5-10 business day swing trading."""

from typing import Dict, Any, Optional, Tuple, List
import numpy as np
import pandas as pd
from config.settings import settings


class EntryExitAgent:
    """Calculates swing trading entry zones, dynamic ATR stop losses, and take profit targets.
    
    Strictly enforces Risk:Reward >= 1.5 and outputs 'no_setup' whenever
    conditions lack a quantitative edge.
    """

    def __init__(
        self,
        rsi_period: int = 14,
        atr_period: int = 14,
        atr_multiplier: float = 1.25,
        min_rr_ratio: float = 1.5,
        pivot_lookback: int = 20
    ):
        self.rsi_period = rsi_period
        self.atr_period = atr_period
        self.atr_multiplier = atr_multiplier
        self.min_rr_ratio = min_rr_ratio
        self.pivot_lookback = pivot_lookback

    def calculate_rsi(self, series: pd.Series, period: int = 14) -> pd.Series:
        """Wilder's Smoothed RSI calculation."""
        delta = series.diff()
        gain = delta.clip(lower=0.0)
        loss = -delta.clip(upper=0.0)

        # Wilder's exponential smoothing
        avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

        # Handle zero-loss and zero-gain accurately
        rs = np.where(avg_loss == 0, np.where(avg_gain == 0, 1.0, 1e9), avg_gain / avg_loss)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        return pd.Series(rsi, index=series.index).fillna(50.0)

    def calculate_atr(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Wilder's Average True Range calculation."""
        high = df["High"]
        low = df["Low"]
        close_prev = df["Close"].shift(1)

        tr1 = high - low
        tr2 = (high - close_prev).abs()
        tr3 = (low - close_prev).abs()

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
        return atr.bfill()

    def calculate_fibonacci_levels(
        self,
        swing_low: float,
        swing_high: float
    ) -> Dict[str, float]:
        """Calculates standard Fibonacci retracement levels for a swing move."""
        diff = swing_high - swing_low
        dec = 4 if swing_high < 10.0 else 2
        return {
            "fib_236": round(swing_high - 0.236 * diff, dec),
            "fib_382": round(swing_high - 0.382 * diff, dec),
            "fib_500": round(swing_high - 0.500 * diff, dec),
            "fib_618": round(swing_high - 0.618 * diff, dec),
            "fib_786": round(swing_high - 0.786 * diff, dec)
        }

    def evaluate_setup(
        self,
        symbol: str,
        daily_df: pd.DataFrame,
        trend_info: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Evaluates daily OHLCV series for 5-10 day swing trade setups."""
        if daily_df is None or len(daily_df) < max(self.rsi_period, self.atr_period, self.pivot_lookback) + 5:
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "rationale_fa": "داده‌های کندلی برای محاسبه اندیکاتورها کافی نیست.",
                "rationale_en": "Insufficient candle data to calculate indicators."
            }

        # 1. Indicators calculation
        rsi_series = self.calculate_rsi(daily_df["Close"], period=self.rsi_period)
        atr_series = self.calculate_atr(daily_df, period=self.atr_period)

        curr_price = float(daily_df["Close"].iloc[-1])
        curr_rsi = float(rsi_series.iloc[-1])
        curr_atr = float(atr_series.iloc[-1])

        # 2. Support / Resistance Pivots (last N bars)
        recent_window = daily_df.tail(self.pivot_lookback)
        support_pivot = float(recent_window["Low"].min())
        resistance_pivot = float(recent_window["High"].max())

        # Fibonacci levels from recent range
        fib_levels = self.calculate_fibonacci_levels(support_pivot, resistance_pivot)

        trend_status = trend_info.get("trend", "range") if trend_info else "range"
        alignment = trend_info.get("alignment", "") if trend_info else ""

        # Filter 1: Trend alignment check
        weekly_trend = trend_info.get("weekly_trend", "") if trend_info else ""
        if trend_status == "downtrend" or weekly_trend == "downtrend" or alignment in ("aligned_bearish", "counter_trend_long"):
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, 2),
                    "support_pivot_20": round(support_pivot, 2),
                    "resistance_pivot_20": round(resistance_pivot, 2)
                },
                "rationale_fa": "نماد در روند هفتگی یا روزانه نزولی قرار دارد؛ ستاپ‌های خرید خلاف جهت (Counter-trend) غیرمجاز هستند.",
                "rationale_en": "Symbol is in a weekly or daily downtrend; counter-trend long setups are rejected."
            }

        # Filter 1b: Neutral double-range chop rejection
        if trend_status == "range" and weekly_trend != "uptrend":
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, 2),
                    "support_pivot_20": round(support_pivot, 2),
                    "resistance_pivot_20": round(resistance_pivot, 2)
                },
                "rationale_fa": "بازار در محدوده رِنج خنثی بدون روند هدایت‌کننده قرار دارد؛ سیگنال اجباری صادر نمی‌شود.",
                "rationale_en": "Market in neutral consolidation without directional trend; forced signals suppressed."
            }

        # Filter 2: RSI Overbought / Oversold in Swing
        if curr_rsi > 80.0:
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, 2)
                },
                "rationale_fa": f"شاخص RSI در عدد {curr_rsi:.1f} در محدوده اشباع خرید قرار دارد؛ ریسک اصلاح در ۵-۱۰ روز آینده بالاست.",
                "rationale_en": f"RSI is overbought at {curr_rsi:.1f}; high risk of mean-reversion pullback."
            }

        if curr_rsi < 30.0 and trend_status != "uptrend":
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, 2)
                },
                "rationale_fa": f"مومنتوم ضعیف (RSI={curr_rsi:.1f}) و نشان‌دهنده شکست احتمالی حمایت‌ها است.",
                "rationale_en": f"Weak momentum (RSI={curr_rsi:.1f}) indicates potential support breakdown."
            }

        # 3. Dynamic Volatility Stop Loss Calculation
        # Stop loss is placed at Support Pivot minus ATR buffer
        raw_stop_loss = support_pivot - (self.atr_multiplier * curr_atr)
        
        dec = 4 if curr_price < 10.0 else 2
        # If current price is too close to support (e.g. within 0.5 ATR), use a slightly deeper buffer
        if (curr_price - raw_stop_loss) < (0.8 * curr_atr):
            stop_loss = curr_price - (1.5 * curr_atr)
        else:
            stop_loss = raw_stop_loss

        stop_loss = round(stop_loss, dec)

        # Ensure Stop Loss is strictly below entry
        if stop_loss >= curr_price:
            stop_loss = round(curr_price - (1.5 * curr_atr), dec)

        per_share_risk = curr_price - stop_loss
        if per_share_risk <= 0:
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": None,
                "rationale_fa": "محاسبه حد ضرر نامعتبر است.",
                "rationale_en": "Invalid stop loss calculation."
            }

        # 4. Target Setting & Risk-Reward Evaluation
        # Take Profit 1 targets resistance pivot or at least 1.5x risk
        tp1_candidate = max(resistance_pivot, curr_price + (self.min_rr_ratio * per_share_risk))
        take_profit_1 = round(tp1_candidate, dec)
        take_profit_2 = round(curr_price + (2.2 * per_share_risk), dec)

        realized_rr = round((take_profit_1 - curr_price) / per_share_risk, 2)

        # Filter 3: Minimum R:R check
        if realized_rr < self.min_rr_ratio:
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": realized_rr,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, dec),
                    "support_pivot_20": round(support_pivot, dec),
                    "resistance_pivot_20": round(resistance_pivot, dec)
                },
                "rationale_fa": f"نسبت ریسک به ریوارد ({realized_rr:.2f}) کمتر از حداقل تعیین‌شده ({self.min_rr_ratio}) است.",
                "rationale_en": f"Risk-to-Reward ratio ({realized_rr:.2f}) below institutional threshold ({self.min_rr_ratio})."
            }

        # Filter 4: Extension filter (Price too far above support)
        if (curr_price - support_pivot) > (5.0 * curr_atr):
            return {
                "symbol": symbol.upper(),
                "setup": "no_setup",
                "entry_zone": None,
                "entry_price": None,
                "stop_loss": None,
                "take_profit_1": None,
                "take_profit_2": None,
                "risk_reward_ratio": realized_rr,
                "metrics": {
                    "rsi_14": round(curr_rsi, 2),
                    "atr_14": round(curr_atr, dec)
                },
                "rationale_fa": "قیمت بیش از حد نسبت به سطح حمایت کشیده شده و ریسک ورود در قیمت‌های بالا بالاست.",
                "rationale_en": "Price extended excessively from support pivot; waiting for healthy consolidation."
            }

        # Valid Setup Formed
        entry_spread = 0.002 if dec == 4 else 0.005
        entry_min = round(curr_price * (1.0 - entry_spread), dec)
        entry_max = round(curr_price * (1.0 + entry_spread), dec)

        rationale_fa = (
            f"ستاپ خرید سوئینگ معتبر (افق ۵-۱۰ روز): RSI در محدوده متعادل ({curr_rsi:.1f})، "
            f"حد ضرر پویای ATR در {stop_loss} زیر پیوت حمایتی ({support_pivot:.{dec}f})، "
            f"و هدف سود اول در {take_profit_1} با نسبت ریسک به ریوارد {realized_rr:.2f}."
        )
        rationale_en = (
            f"Valid 5-10 day swing long setup: RSI balanced at {curr_rsi:.1f}, "
            f"dynamic ATR stop loss at {stop_loss} below support pivot ({support_pivot:.{dec}f}), "
            f"and Take Profit 1 at {take_profit_1} providing a {realized_rr:.2f} R:R."
        )

        return {
            "symbol": symbol.upper(),
            "setup": "LONG",
            "entry_zone": [entry_min, entry_max],
            "entry_price": round(curr_price, 2),
            "stop_loss": stop_loss,
            "take_profit_1": take_profit_1,
            "take_profit_2": take_profit_2,
            "risk_reward_ratio": realized_rr,
            "metrics": {
                "rsi_14": round(curr_rsi, 2),
                "atr_14": round(curr_atr, 2),
                "support_pivot_20": round(support_pivot, 2),
                "resistance_pivot_20": round(resistance_pivot, 2),
                "fib_retracements": fib_levels
            },
            "rationale_fa": rationale_fa,
            "rationale_en": rationale_en
        }
