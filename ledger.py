"""Écritures de base du registre : crédit anti-doublon et compteurs du coffre mystère."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Douala")
MYSTERY_FIELDS = {"invites", "tasks"}
# Comptes administrateurs : solde illimité. Rempli au démarrage depuis ADMIN_IDS.
UNLIMITED_IDS: set[int] = set()


def is_unlimited(telegram_id: int) -> bool:
    return telegram_id in UNLIMITED_IDS


def today_douala() -> date:
    return datetime.now(TZ).date()


async def credit(conn, telegram_id: int, amount: int, kind: str, external_id: str) -> bool:
    """Crédite le solde seulement si la transaction est nouvelle (anti-doublon)."""
    await conn.execute(
        "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", telegram_id)
    inserted = await conn.fetchval(
        """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
           VALUES ($1, $2, $3, $4) ON CONFLICT (external_id) DO NOTHING RETURNING id""",
        telegram_id, kind, amount, external_id)
    if inserted is None:
        return False
    await conn.execute(
        "UPDATE infinity_wallets SET balance_pro = balance_pro + $2, updated_at = now() "
        "WHERE telegram_id = $1", telegram_id, amount)
    return True


async def bump_mystery(conn, telegram_id: int, field: str) -> None:
    """Incrémente un compteur du coffre pour le jour courant (invites ou tasks)."""
    if field not in MYSTERY_FIELDS:
        raise ValueError(field)
    day = today_douala()
    await conn.execute(
        """INSERT INTO infinity_mystery_days (telegram_id, day) VALUES ($1, $2)
           ON CONFLICT DO NOTHING""", telegram_id, day)
    await conn.execute(
        f"UPDATE infinity_mystery_days SET {field} = {field} + 1 WHERE telegram_id = $1 AND day = $2",
        telegram_id, day)
