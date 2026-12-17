"""Webhook dispatcher for Discord and Telegram real-time notifications."""

from typing import Dict, Any, List, Optional
import requests
from config.settings import settings


class Notifier:
    """Dispatches trade setups and position alerts to Discord and Telegram."""

    def __init__(
        self,
        discord_webhook_url: Optional[str] = None,
        telegram_token: Optional[str] = None,
        telegram_chat_id: Optional[str] = None
    ):
        self.discord_url = discord_webhook_url or settings.discord_webhook_url
        self.tg_token = telegram_token or settings.telegram_bot_token
        self.tg_chat_id = telegram_chat_id or settings.telegram_chat_id

    def is_configured(self) -> bool:
        return bool(self.discord_url or (self.tg_token and self.tg_chat_id))

    def send_discord(self, title: str, description: str, fields: Optional[List[Dict[str, Any]]] = None, color: int = 0x2E7D32) -> bool:
        """Send formatted Discord embed."""
        if not self.discord_url:
            return False

        embed = {
            "title": title,
            "description": description,
            "color": color,
            "footer": {"text": "Swing Trading Assistant • Advisory Only"}
        }
        if fields:
            embed["fields"] = fields

        payload = {
            "username": "Swing Trading Assistant",
            "embeds": [embed]
        }

        try:
            resp = requests.post(self.discord_url, json=payload, timeout=5)
            return resp.status_code in (200, 204)
        except Exception:
            return False

    def send_telegram(self, text: str) -> bool:
        """Send message via Telegram Bot API."""
        if not (self.tg_token and self.tg_chat_id):
            return False

        url = f"https://api.telegram.org/bot{self.tg_token}/sendMessage"
        payload = {
            "chat_id": self.tg_chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }

        try:
            resp = requests.post(url, json=payload, timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def notify_setup(self, setup_data: Dict[str, Any]) -> bool:
        """Notify on newly validated swing setup."""
        sym = setup_data.get("symbol", "UNKNOWN")
        entry = setup_data.get("entry_price", 0.0)
        sl = setup_data.get("stop_loss", 0.0)
        tp = setup_data.get("take_profit_1", 0.0)
        rr = setup_data.get("risk_reward_ratio", 0.0)
        shares = setup_data.get("position_size", {}).get("shares", 0)

        title = f"🚀 New Swing Setup: {sym} (LONG)"
        desc = (
            f"**Symbol**: {sym}\n"
            f"**Entry**: ${entry:.2f}\n"
            f"**Stop Loss**: ${sl:.2f}\n"
            f"**Target 1**: ${tp:.2f}\n"
            f"**R:R**: {rr:.2f}\n"
            f"**Recommended Shares**: {shares}"
        )

        discord_ok = self.send_discord(title=title, description=desc, color=0x00C853)
        tg_text = f"*{title}*\n\n{desc}\n\n_Advisory only. User assumes all trading risk._"
        tg_ok = self.send_telegram(tg_text)
        return discord_ok or tg_ok

    def notify_journal_alert(self, alert_type: str, position: Dict[str, Any], current_price: float) -> bool:
        """Notify on position lifecycle event (Stop Loss, Target, or Max Horizon)."""
        sym = position.get("symbol", "")
        entry = position.get("entry_price", 0.0)
        sl = position.get("stop_loss", 0.0)
        tp = position.get("take_profit", 0.0)
        days = position.get("holding_days", 0)

        color = 0xFFD600
        if "STOP_LOSS" in alert_type:
            color = 0xD50000
            prefix = "🛑 STOP LOSS TRIGGERED"
        elif "TAKE_PROFIT" in alert_type:
            color = 0x00C853
            prefix = "🎯 TARGET REACHED"
        else:
            prefix = "⏰ MAX HORIZON REACHED (10 Days)"

        title = f"{prefix}: {sym}"
        desc = (
            f"**Current Price**: ${current_price:.2f}\n"
            f"**Entry**: ${entry:.2f} | **SL**: ${sl:.2f} | **TP**: ${tp:.2f}\n"
            f"**Elapsed Days**: {days} business days\n"
            f"**Action**: Manual review recommended."
        )

        discord_ok = self.send_discord(title=title, description=desc, color=color)
        tg_text = f"*{title}*\n\n{desc}"
        tg_ok = self.send_telegram(tg_text)
        return discord_ok or tg_ok
