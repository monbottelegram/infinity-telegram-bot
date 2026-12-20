from datetime import datetime, timedelta, timezone

from bot.referrals import commission_for, parse_referrer_id, referral_link, within_commission_window


def test_parse_referrer():
    assert parse_referrer_id("6885161109") == 6885161109
    assert parse_referrer_id(None) is None
    assert parse_referrer_id("abc") is None


def test_commission_10_percent_floor():
    assert commission_for(100) == 10
    assert commission_for(3) == 0
    assert commission_for(5) == 0


def test_commission_window_one_year():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert within_commission_window(start, start + timedelta(days=364))
    assert not within_commission_window(start, start + timedelta(days=366))


def test_referral_link_format():
    assert referral_link("Infinity_Booste_bot", 42) == "https://t.me/Infinity_Booste_bot?start=42"
