from bot.middlewares import SUSPENDED_TEXT
from bot.handlers_admin import SETTINGS_ALLOWED


def test_suspension_text_is_set():
    assert "suspendu" in SUSPENDED_TEXT


def test_only_known_settings_can_change():
    assert "welcome_bonus_pro" in SETTINGS_ALLOWED
    assert "pro_per_usd" not in SETTINGS_ALLOWED
