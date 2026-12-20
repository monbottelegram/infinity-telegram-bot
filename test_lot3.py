from types import SimpleNamespace as NS

from channels_flow import add_channel_url, chat_ref_for, permission_summary, required_permissions_ok


def test_publish_right_is_required():
    assert required_permissions_ok(NS(can_post_messages=True))
    assert not required_permissions_ok(NS(can_post_messages=False))
    assert not required_permissions_ok(NS())


def test_permission_summary_lists_granted_rights_only():
    member = NS(can_post_messages=True, can_edit_messages=False, can_delete_messages=True)
    assert permission_summary(member) == "can_post_messages,can_delete_messages"


def test_add_channel_url_contains_bot_and_rights():
    url = add_channel_url("Infinity_Booste_bot")
    assert url.startswith("https://t.me/Infinity_Booste_bot?startchannel")
    assert "post_messages" in url


def test_chat_ref_uses_username_or_id():
    assert chat_ref_for(NS(id=-100, username="mon_canal")) == "@mon_canal"
    assert chat_ref_for(NS(id=-100, username=None)) == "id:-100"
