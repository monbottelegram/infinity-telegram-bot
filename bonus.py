"""Règles de l'espace Bonus (bloc 4). Valeurs du cahier des charges v1.2."""
import secrets

FIRST_PURCHASE_PERCENT = 25
CODE_FEE_PERCENT = 2
CODE_MIN_LEN, CODE_MAX_LEN = 3, 15
CODE_MIN_REWARD = 10
GIFT_MIN_PRO = 10
MYSTERY_MIN_INVITES = 3
MYSTERY_MIN_TASKS = 10
MYSTERY_MIN_PRO, MYSTERY_MAX_PRO = 50, 100


def validate_code(raw: str) -> tuple[str | None, str | None]:
    code = raw.strip().upper()
    if not code or not all(c.isascii() and (c.isalpha() or c.isdigit()) for c in code):
        return None, "Caractère non autorisé. Lettres A à Z et chiffres uniquement."
    if len(code) < CODE_MIN_LEN:
        return None, f"Minimum {CODE_MIN_LEN} caractères."
    if len(code) > CODE_MAX_LEN:
        return None, f"Maximum {CODE_MAX_LEN} caractères."
    return code, None


def validate_days(days: int) -> str | None:
    return None if 1 <= days <= 30 else "La durée doit être entre 1 et 30 jours."


def validate_beneficiaries(count: int) -> str | None:
    return None if count >= 1 else "Il faut au moins 1 bénéficiaire."


def validate_reward(reward: int) -> str | None:
    return None if reward >= CODE_MIN_REWARD else f"Minimum {CODE_MIN_REWARD} PRO par bénéficiaire."


def bonus_cost(beneficiaries: int, reward: int) -> int:
    """C = N x R x 1,02, en PRO entiers (frais de 2 % arrondis au supérieur)."""
    base = beneficiaries * reward
    fee = -(-base * CODE_FEE_PERCENT // 100)
    return base + fee


def first_purchase_bonus(pro: int) -> int:
    return pro * FIRST_PURCHASE_PERCENT // 100


def random_mystery_reward() -> int:
    return secrets.randbelow(MYSTERY_MAX_PRO - MYSTERY_MIN_PRO + 1) + MYSTERY_MIN_PRO
