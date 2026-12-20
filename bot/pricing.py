"""Conversions PRO. Valeurs de référence du cahier des charges, jamais de promesse de retrait."""
from decimal import ROUND_DOWN, Decimal


def stars_to_pro(stars: int, pro_per_star: int) -> int:
    return stars * pro_per_star


def pro_to_usdt(pro: int, pro_per_usd: int) -> Decimal:
    """Montant USDT à facturer pour un nombre de PRO, arrondi à 2 décimales (vers le bas)."""
    return (Decimal(pro) / Decimal(pro_per_usd)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
