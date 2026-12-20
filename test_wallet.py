from bot.wallet import format_history, format_summary, kind_label


def test_kind_label_known_and_unknown():
    assert kind_label("welcome_bonus") == "Bonus de bienvenue"
    assert kind_label("inconnu") == "inconnu"


def test_summary_format():
    text = format_summary(100, 130, 30)
    assert "Solde disponible : 100 PRO" in text
    assert "Total dépensé : 30 PRO" in text


def test_history_empty_and_signed():
    assert "Aucune transaction" in format_history([])
    text = format_history([("01/01/2027 10:00", 30, "welcome_bonus")])
    assert "+30 PRO" in text
