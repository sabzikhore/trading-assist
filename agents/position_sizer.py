"""Quantitative Position Sizing and Capital Allocation Module."""

from typing import Dict, Any, Optional
from config.settings import settings
from agents.dashboard_config import get_capital, get_risk_pct


class PositionSizer:
    """Calculates exact share sizes based on fixed fractional equity risk and portfolio caps.
    
    Formula:
        Max_Risk_Dollars = Account_Equity * Risk_Pct
        Per_Share_Risk = Entry_Price - Stop_Loss
        Raw_Shares = floor(Max_Risk_Dollars / Per_Share_Risk)
        Max_Position_Shares = floor((Account_Equity * Max_Alloc_Pct) / Entry_Price)
        Final_Shares = min(Raw_Shares, Max_Position_Shares)
    """

    def __init__(
        self,
        default_equity: Optional[float] = None,
        default_risk_pct: Optional[float] = None,
        max_alloc_pct: Optional[float] = None
    ):
        self.default_equity = default_equity if default_equity is not None else get_capital()
        self.default_risk_pct = default_risk_pct if default_risk_pct is not None else get_risk_pct()
        self.max_alloc_pct = max_alloc_pct if max_alloc_pct is not None else settings.max_portfolio_alloc_pct

    def calculate_size(
        self,
        entry_price: float,
        stop_loss: float,
        account_equity: Optional[float] = None,
        risk_pct: Optional[float] = None
    ) -> Dict[str, Any]:
        """Calculates share sizing and portfolio risk allocation."""
        equity = account_equity if account_equity is not None else self.default_equity
        risk_rate = risk_pct if risk_pct is not None else self.default_risk_pct

        import math
        if math.isnan(entry_price) or math.isnan(stop_loss) or entry_price <= 0 or stop_loss <= 0:
            return {
                "shares": 0,
                "capital_required": 0.0,
                "risk_dollars": 0.0,
                "risk_pct_effective": 0.0,
                "error": "قیمت ورود یا حد ضرر باید عددی معتبر و بزرگتر از صفر باشد."
            }

        per_share_risk = entry_price - stop_loss
        if per_share_risk <= 0:
            return {
                "shares": 0,
                "capital_required": 0.0,
                "risk_dollars": 0.0,
                "risk_pct_effective": 0.0,
                "error": "حد ضرر باید پایین‌تر از قیمت ورود برای پوزیشن خرید باشد."
            }

        # 1. Fixed Fractional Risk Model
        max_risk_dollars = equity * risk_rate
        raw_shares = int(max_risk_dollars // per_share_risk)

        # 2. Portfolio Concentration Cap (e.g. max 20% equity in one stock)
        max_position_capital = equity * self.max_alloc_pct
        max_position_shares = int(max_position_capital // entry_price)

        final_shares = min(raw_shares, max_position_shares)

        if final_shares < 1:
            return {
                "shares": 0,
                "capital_required": 0.0,
                "risk_dollars": 0.0,
                "risk_pct_effective": 0.0,
                "rationale_fa": f"سرمایه حساب ({equity:,.0f} دلار) برای تحمل حد ضرر این سهم با ریسک {risk_rate*100:.1f}٪ ناکافی است.",
                "rationale_en": f"Account equity ({equity:,.0f}) insufficient to size at least 1 share within {risk_rate*100:.1f}% risk."
            }

        capital_required = round(final_shares * entry_price, 2)
        actual_risk_dollars = round(final_shares * per_share_risk, 2)
        effective_risk_pct = round((actual_risk_dollars / equity) * 100.0, 2)
        portfolio_alloc_pct = round((capital_required / equity) * 100.0, 2)

        is_capped_by_allocation = final_shares < raw_shares

        dec = 4 if entry_price < 10.0 else 2
        return {
            "shares": final_shares,
            "entry_price": round(entry_price, dec),
            "stop_loss": round(stop_loss, dec),
            "per_share_risk": round(per_share_risk, dec),
            "capital_required": capital_required,
            "portfolio_alloc_pct": portfolio_alloc_pct,
            "risk_dollars": actual_risk_dollars,
            "risk_pct_effective": effective_risk_pct,
            "is_capped_by_allocation": is_capped_by_allocation,
            "target_risk_dollars": round(max_risk_dollars, 2),
            "account_equity": equity
        }
