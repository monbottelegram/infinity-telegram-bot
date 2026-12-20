import ledger


def test_unlimited_set_starts_empty_and_checks_membership():
    ledger.UNLIMITED_IDS.clear()
    assert not ledger.is_unlimited(42)
    ledger.UNLIMITED_IDS.add(42)
    assert ledger.is_unlimited(42)
    ledger.UNLIMITED_IDS.clear()
