from bot import referrals
from bot.monet import payable_pro


def test_referral_bonus_is_20():
    assert referrals.DIRECT_REFERRAL_PRO == 20


def test_ad_view_rate_half_pro_per_view():
    # 1 vue = 0,5 PRO : 10 vues = 5 PRO, 1 vue en attente.
    assert payable_pro(10) == (5, 10)
    assert payable_pro(1) == (0, 0)
