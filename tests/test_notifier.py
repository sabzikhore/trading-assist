"""Unit tests for Notifier agent."""

import pytest
from agents.notifier import Notifier


def test_notifier_not_configured():
    notifier = Notifier(discord_webhook_url="", telegram_token="", telegram_chat_id="")
    assert notifier.is_configured() is False
    assert notifier.send_discord("Test", "Desc") is False
    assert notifier.send_telegram("Test") is False


def test_notifier_configured_status():
    notifier = Notifier(discord_webhook_url="https://discord.com/api/webhooks/test/test")
    assert notifier.is_configured() is True
