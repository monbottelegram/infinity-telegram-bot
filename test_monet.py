from bot import monet


def test_payment_minimum_and_texts():
    assert monet.validate_payment(99, "T", "D") is not None
    assert monet.validate_payment(100, "T", "D") is None
    assert monet.validate_payment(100, "", "D") is not None
    assert monet.validate_payment(100, "T", "x" * 301) is not None


def test_views_rate_no_fraction():
    # 0,5 PRO par vue : 2 vues = 1 PRO, la vue restante reste en attente.
    assert monet.payable_pro(5) == (2, 4)
    assert monet.payable_pro(1) == (0, 0)
    assert monet.payable_pro(0) == (0, 0)


def test_payment_link_format():
    assert monet.payment_link("Infinity_Booste_bot", 12) == "https://t.me/Infinity_Booste_bot?start=pay_12"
