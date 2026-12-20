from datetime import datetime, timezone
from types import SimpleNamespace as NS

from proof import bot_username_from_url, verify_bot_proof


def _msg(origin, text="Bienvenue"):
    return NS(forward_origin=origin, text=text, caption=None)


def _user_origin(username="mon_bot", is_bot=True, uid=7):
    sender = NS(id=uid, is_bot=is_bot, username=username)
    return NS(type="user", sender_user=sender, date=datetime(2026, 12, 20, tzinfo=timezone.utc))


def test_username_from_url():
    assert bot_username_from_url("https://t.me/Mon_Bot") == "mon_bot"
    assert bot_username_from_url("https://t.me/@mon_bot/") == "mon_bot"


def test_valid_bot_proof_gives_reference():
    result = verify_bot_proof(_msg(_user_origin()), "@mon_bot")
    assert result.ok and result.ref


def test_screenshot_or_copied_text_refused():
    assert not verify_bot_proof(_msg(None), "mon_bot").ok


def test_hidden_origin_refused():
    origin = NS(type="hidden_user", sender_user=None, date=datetime.now(timezone.utc))
    assert not verify_bot_proof(_msg(origin), "mon_bot").ok


def test_wrong_bot_or_human_refused():
    assert not verify_bot_proof(_msg(_user_origin(username="autre_bot")), "mon_bot").ok
    assert not verify_bot_proof(_msg(_user_origin(is_bot=False)), "mon_bot").ok


def test_same_message_same_reference_so_reuse_is_blocked():
    a = verify_bot_proof(_msg(_user_origin()), "mon_bot").ref
    b = verify_bot_proof(_msg(_user_origin()), "mon_bot").ref
    assert a == b
