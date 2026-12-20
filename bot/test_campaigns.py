import pytest

from bot import campaigns


def test_followers_cost_and_minimums():
    assert campaigns.campaign_cost("followers", 10) == 20
    assert campaigns.validate_quantity("followers", 9) is not None
    assert campaigns.validate_quantity("followers", 10) is None


def test_bot_cost():
    assert campaigns.campaign_cost("bot", 10) == 30
    assert campaigns.validate_quantity("bot", 10) is None


def test_unit_costs_and_rewards():
    assert campaigns.unit_costs("followers") == (2, 3)
    assert campaigns.unit_costs("bot") == (3, 5)
    with pytest.raises(ValueError):
        campaigns.unit_costs("autre")


def test_refund_matches_spec_example():
    # Exemple du cahier des charges : 1000 PRO payés, 300 PRO de service exécuté, 700 remboursés.
    assert campaigns.refund_amount(1000, 150, 2) == 700
    assert campaigns.refund_amount(100, 100, 2) == 0


def test_normalize_and_validate_username():
    assert campaigns.normalize_username("https://t.me/mon_canal") == "@mon_canal"
    assert campaigns.normalize_username("mon_canal") == "@mon_canal"
    assert campaigns.valid_channel("@mon_canal")
    assert not campaigns.valid_channel("@ab")
    assert campaigns.valid_bot("@mon_outil_bot")
    assert not campaigns.valid_bot("@mon_outil")
