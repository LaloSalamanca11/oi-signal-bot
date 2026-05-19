"""Inline keyboard menus."""

from __future__ import annotations

import json


def main_menu_keyboard() -> str:
    """Return reply_markup JSON for Telegram inline keyboard."""
    buttons = [
        [
            {"text": "🔍 Scan", "callback_data": "cmd:scan"},
            {"text": "🏆 Top", "callback_data": "cmd:top"},
        ],
        [
            {"text": "🔔 Live ON", "callback_data": "cmd:live"},
            {"text": "🔕 Live OFF", "callback_data": "cmd:stop"},
        ],
        [{"text": "❓ Help", "callback_data": "cmd:help"}],
    ]
    return json.dumps({"inline_keyboard": buttons})
