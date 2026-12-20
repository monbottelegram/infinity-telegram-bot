from decimal import Decimal

from bot.pricing import pro_to_usdt, stars_to_pro


def test_stars_to_pro():
    assert stars_to_pro(50, 5) == 250


def test_pro_to_usdt_rounds_down():
    assert pro_to_usdt(400, 400) == Decimal("1.00")
    assert pro_to_usdt(1000, 400) == Decimal("2.50")
    assert pro_to_usdt(101, 400) == Decimal("0.25")
