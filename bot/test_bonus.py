from bot import bonus as rules


def test_code_validation_messages():
    assert rules.validate_code("hellobra237") == ("HELLOBRA237", None)
    assert rules.validate_code("AB")[1] == "Minimum 3 caractères."
    assert rules.validate_code("A" * 16)[1] == "Maximum 15 caractères."
    assert rules.validate_code("BRA-2")[1].startswith("Caractère non autorisé")


def test_bonus_cost_matches_spec_example():
    # Exemple du cahier des charges : 10 bénéficiaires x 1000 PRO => 10 200 PRO payés.
    assert rules.bonus_cost(10, 1000) == 10200


def test_first_purchase_25_percent():
    assert rules.first_purchase_bonus(1000) == 250
    assert rules.first_purchase_bonus(5000) == 1250


def test_mystery_reward_in_range():
    for _ in range(200):
        assert rules.MYSTERY_MIN_PRO <= rules.random_mystery_reward() <= rules.MYSTERY_MAX_PRO


def test_days_and_reward_limits():
    assert rules.validate_days(0) is not None
    assert rules.validate_days(30) is None
    assert rules.validate_reward(9) is not None
    assert rules.validate_reward(10) is None
