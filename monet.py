"""Règles des liens de paiement et de la monétisation (bloc 5)."""

MIN_PAYMENT_PRO = 100
AD_RATE_VIEWS_PER_PRO = 2       # 0,5 PRO par vue éligible => 2 vues pour 1 PRO
AD_MIN_AGE_HOURS = 0            # vérification horaire : les vues sont comptées dès la diffusion
TITLE_MAX, DESCRIPTION_MAX = 60, 300


def validate_payment(amount: int, title: str, description: str) -> str | None:
    if amount < MIN_PAYMENT_PRO:
        return f"Minimum : {MIN_PAYMENT_PRO} PRO."
    if not 1 <= len(title.strip()) <= TITLE_MAX:
        return f"Le titre doit faire entre 1 et {TITLE_MAX} caractères."
    if not 1 <= len(description.strip()) <= DESCRIPTION_MAX:
        return f"La description doit faire entre 1 et {DESCRIPTION_MAX} caractères."
    return None


def payable_pro(views_pending: int) -> tuple[int, int]:
    """Retourne (PRO à créditer, vues consommées). Aucune fraction de PRO n'est versée."""
    units = views_pending // AD_RATE_VIEWS_PER_PRO
    return units, units * AD_RATE_VIEWS_PER_PRO


def payment_link(bot_username: str, link_id: int) -> str:
    return f"https://t.me/{bot_username}?start=pay_{link_id}"
