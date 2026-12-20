"""Requêtes SQL de l'espace Bonus (bloc 4). Tous les mouvements de PRO sont atomiques et anti-doublon."""
from asyncpg import UniqueViolationError

import ledger
from bonus import bonus_cost, first_purchase_bonus, random_mystery_reward, MYSTERY_MIN_INVITES, \
    MYSTERY_MIN_TASKS
from db_campaigns import InsufficientFunds


async def apply_first_purchase(db, telegram_id: int, pro: int) -> int:
    """À appeler après un achat crédité. Le bonus de 25 % n'est donné qu'une seule fois."""
    async with db.pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", telegram_id)
        first = await conn.fetchval(
            "INSERT INTO infinity_first_purchases (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING "
            "RETURNING telegram_id", telegram_id)
        if first is None:
            return 0
        bonus = first_purchase_bonus(pro)
        if bonus > 0:
            await ledger.credit(conn, telegram_id, bonus, "first_purchase_bonus",
                                f"first_bonus:{telegram_id}")
        return bonus


class BonusRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def has_purchased(self, telegram_id: int) -> bool:
        return bool(await self.db.pool.fetchval(
            "SELECT EXISTS(SELECT 1 FROM infinity_first_purchases WHERE telegram_id = $1)", telegram_id))

    async def _expire(self, conn) -> None:
        await conn.execute(
            "UPDATE infinity_codes SET status = 'expired' WHERE status = 'active' AND expires_at <= now()")

    async def code_available(self, code: str) -> bool:
        async with self.db.pool.acquire() as conn:
            await self._expire(conn)
            return await conn.fetchval(
                "SELECT NOT EXISTS(SELECT 1 FROM infinity_codes WHERE code = $1 AND status = 'active')",
                code)

    async def create_code(self, creator: int, code: str, days: int, beneficiaries: int, reward: int) -> int:
        cost = bonus_cost(beneficiaries, reward)
        async with self.db.pool.acquire() as conn, conn.transaction():
            await self._expire(conn)
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", creator)
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", creator)
            if not ledger.is_unlimited(creator):
                debited = await conn.fetchval(
                    """UPDATE infinity_wallets SET balance_pro = balance_pro - $2, updated_at = now()
                       WHERE telegram_id = $1 AND balance_pro >= $2 RETURNING balance_pro""", creator, cost)
                if debited is None:
                    raise InsufficientFunds(cost)
            # Une violation d'unicité (nom déjà pris) annule tout le débit.
            code_id = await conn.fetchval(
                """INSERT INTO infinity_codes (code, creator_id, validity_days, max_beneficiaries,
                       reward_pro, status, expires_at)
                   VALUES ($1, $2, $3, $4, $5, 'active', now() + make_interval(days => $3))
                   RETURNING id""", code, creator, days, beneficiaries, reward)
            await conn.execute(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, 'bonus_code_creation', $2, $3)""", creator, -cost, f"code_pay:{code_id}")
            return code_id

    async def code_info(self, code: str) -> dict | None:
        async with self.db.pool.acquire() as conn:
            await self._expire(conn)
            row = await conn.fetchrow(
                """SELECT code, creator_id, reward_pro, max_beneficiaries, claimed, expires_at
                   FROM infinity_codes WHERE code = $1 AND status = 'active'""", code)
            return dict(row) if row else None

    async def claim(self, code: str, telegram_id: int) -> tuple[str, int]:
        """Réclame un code. Retourne (statut, montant). Statuts : ok, not_found, own, already."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            await self._expire(conn)
            row = await conn.fetchrow(
                """SELECT id, creator_id, reward_pro, max_beneficiaries, claimed
                   FROM infinity_codes WHERE code = $1 AND status = 'active' FOR UPDATE""", code)
            if row is None:
                return "not_found", 0
            if row["creator_id"] == telegram_id:
                return "own", 0
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", telegram_id)
            claimed_now = await conn.fetchval(
                """INSERT INTO infinity_code_claims (code_id, telegram_id) VALUES ($1, $2)
                   ON CONFLICT DO NOTHING RETURNING code_id""", row["id"], telegram_id)
            if claimed_now is None:
                return "already", 0
            reward = int(row["reward_pro"])
            await ledger.credit(conn, telegram_id, reward, "bonus_code_reward",
                                f"bonus:{row['id']}:{telegram_id}")
            new_claimed = int(row["claimed"]) + 1
            status = "expired" if new_claimed >= int(row["max_beneficiaries"]) else "active"
            # Les PRO non distribués restent acquis à la plateforme : aucun remboursement au créateur.
            await conn.execute(
                "UPDATE infinity_codes SET claimed = $2, status = $3 WHERE id = $1",
                row["id"], new_claimed, status)
            return "ok", reward

    async def gift(self, sender: int, recipient: int, amount: int) -> str:
        """Transfert de PRO. Retourne ok, self, not_user ou insufficient."""
        if sender == recipient:
            return "self"
        async with self.db.pool.acquire() as conn, conn.transaction():
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM infinity_users WHERE telegram_id = $1)", recipient)
            if not exists:
                return "not_user"
            if not ledger.is_unlimited(sender):
                debited = await conn.fetchval(
                    """UPDATE infinity_wallets SET balance_pro = balance_pro - $2, updated_at = now()
                       WHERE telegram_id = $1 AND balance_pro >= $2 RETURNING balance_pro""", sender, amount)
                if debited is None:
                    return "insufficient"
            gift_id = await conn.fetchval(
                """INSERT INTO infinity_gifts (sender_id, recipient_id, amount_pro)
                   VALUES ($1, $2, $3) RETURNING id""", sender, recipient, amount)
            await conn.execute(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, 'gift_sent', $2, $3)""", sender, -amount, f"gift_out:{gift_id}")
            await ledger.credit(conn, recipient, amount, "gift_received", f"gift_in:{gift_id}")
            return "ok"

    async def mystery_status(self, telegram_id: int) -> tuple[int, int, bool]:
        row = await self.db.pool.fetchrow(
            "SELECT invites, tasks, opened FROM infinity_mystery_days WHERE telegram_id = $1 AND day = $2",
            telegram_id, ledger.today_douala())
        if row is None:
            return 0, 0, False
        return int(row["invites"]), int(row["tasks"]), bool(row["opened"])

    async def open_mystery(self, telegram_id: int) -> int | None:
        """Ouvre le coffre si les deux objectifs du jour sont atteints. Retourne le montant gagné."""
        day = ledger.today_douala()
        amount = random_mystery_reward()
        async with self.db.pool.acquire() as conn, conn.transaction():
            opened = await conn.fetchval(
                """UPDATE infinity_mystery_days SET opened = TRUE
                   WHERE telegram_id = $1 AND day = $2 AND opened = FALSE
                     AND invites >= $3 AND tasks >= $4 RETURNING telegram_id""",
                telegram_id, day, MYSTERY_MIN_INVITES, MYSTERY_MIN_TASKS)
            if opened is None:
                return None
            await ledger.credit(conn, telegram_id, amount, "mystery_chest", f"mystery:{telegram_id}:{day}")
            return amount
