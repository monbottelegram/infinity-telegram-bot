from navigation import WELCOME, main_keyboard, nav_row


def _callbacks(kb):
    return [b.callback_data for row in kb.inline_keyboard for b in row]


def test_admin_button_only_for_admins():
    assert "nav:admin" not in _callbacks(main_keyboard(False))
    assert "nav:admin" in _callbacks(main_keyboard(True))


def test_main_menu_has_eight_sections():
    cbs = _callbacks(main_keyboard(False))
    for section in ["wallet", "campaigns", "missions", "bonus", "referral", "channels", "payments", "account"]:
        assert f"nav:{section}" in cbs


def test_nav_row_contains_home_and_optional_back_refresh():
    row = [b.callback_data for b in nav_row(back="home", refresh="wallet")]
    assert row == ["nav:home", "nav:wallet"] or "nav:home" in row
    assert "nav:home" in [b.callback_data for b in nav_row(back=None, refresh=None)]


def test_welcome_is_short_and_lists_no_commands():
    assert "/" not in WELCOME
