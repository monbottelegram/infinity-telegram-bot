"""Requêtes SQL du bloc 2 : parrainage et missions. Toutes les écritures d'argent sont atomiques."""
from datetime import datetime, timezone

import ledger
from referrals import commission_for, within_commission_window


class TaskRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def register_referral(self, referee: int, referrer: int, reward_pro: int) -> bool:
        """Enregistre le parrain et crédite la récompense directe, une seule fois par filleul."""
        if referee == referrer:
            return False
        async with self.db.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1), ($2) ON CONFLICT DO NOTHING",
                referee, referrer)
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1), ($2) ON CONFLICT DO NOTHING",
                referee, referrer)
            inserted = await conn.fetchval(
                """INSERT INTO infinity_referrals (referee_id, referrer_id) VALUES ($1, $2)
                   ON CONFLICT (referee_id) DO NOTHING RETURNING referee_id""",
                referee, referrer)
            if inserted is None:
                return False
            await self._credit(conn, referrer, reward_pro, "referral_bonus", f"referral:{referee}")
            await ledger.bump_mystery(conn, referrer, "invites")
            return True

    async def get_active_tasks(self) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id, kind, title, target_url, chat_ref, reward_pro, promotion_id FROM infinity_tasks "
            "WHERE active ORDER BY id")
        return [dict(r) for r in rows]

    async def get_task(self, task_id: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            "SELECT id, kind, title, target_url, chat_ref, reward_pro, active, promotion_id "
            "FROM infinity_tasks WHERE id = $1", task_id)
        return dict(row) if row else None

    async def task_status(self, task_id: int, telegram_id: int) -> str | None:
        return await self.db.pool.fetchval(
            "SELECT status FROM infinity_task_completions WHERE task_id = $1 AND telegram_id = $2",
            task_id, telegram_id)

    async def approve_task(self, task: dict, telegram_id: int) -> bool:
        """Valide une participation, crédite la récompense et la commission du parrain (une seule fois)."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            if task.get("promotion_id"):
                promo = await conn.fetchrow(
                    "SELECT status, quantity, done, owner_id FROM infinity_promotions "
                    "WHERE id = $1 FOR UPDATE", task["promotion_id"])
                if (promo is None or promo["status"] != "active"
                        or promo["done"] >= promo["quantity"] or promo["owner_id"] == telegram_id):
                    return False
                new_done = int(promo["done"]) + 1
                finished = new_done >= int(promo["quantity"])
                await conn.execute(
                    "UPDATE infinity_promotions SET done = $2, status = $3 WHERE id = $1",
                    task["promotion_id"], new_done, "completed" if finished else "active")
                if finished:
                    await conn.execute("UPDATE infinity_tasks SET active = FALSE WHERE promotion_id = $1",
                                       task["promotion_id"])
            inserted = await conn.fetchval(
                """INSERT INTO infinity_task_completions (task_id, telegram_id, status)
                   VALUES ($1, $2, 'approved')
                   ON CONFLICT (task_id, telegram_id) DO UPDATE SET status = 'approved'
                   WHERE infinity_task_completions.status = 'pending'
                   RETURNING id""",
                task["id"], telegram_id)
            if inserted is None:
                return False
            reward = int(task["reward_pro"])
            await self._credit(conn, telegram_id, reward, "task_reward",
                               f"task:{task['id']}:{telegram_id}")
            await ledger.bump_mystery(conn, telegram_id, "tasks")
            referral = await conn.fetchrow(
                "SELECT referrer_id, created_at FROM infinity_referrals WHERE referee_id = $1",
                telegram_id)
            if referral and within_commission_window(referral["created_at"], datetime.now(timezone.utc)):
                await self._credit(conn, referral["referrer_id"], commission_for(reward),
                                   "referral_commission",
                                   f"commission:{task['id']}:{telegram_id}")
            return True

    async def record_pending(self, task_id: int, telegram_id: int, proof_ref: str | None = None) -> bool:
        """Enregistre une participation en attente de validation (preuve facultative).

        Lève asyncpg.UniqueViolationError si la preuve a déjà été utilisée.
        """
        inserted = await self.db.pool.fetchval(
            """INSERT INTO infinity_task_completions (task_id, telegram_id, status, proof_ref)
               VALUES ($1, $2, 'pending', $3) ON CONFLICT (task_id, telegram_id) DO NOTHING
               RETURNING id""", task_id, telegram_id, proof_ref)
        return inserted is not None

    async def get_referrer(self, telegram_id: int) -> int | None:
        return await self.db.pool.fetchval(
            "SELECT referrer_id FROM infinity_referrals WHERE referee_id = $1", telegram_id)

    async def referrals_count(self, referrer: int) -> int:
        return int(await self.db.pool.fetchval(
            "SELECT COUNT(*) FROM infinity_referrals WHERE referrer_id = $1", referrer) or 0)

    @staticmethod
    async def _credit(conn, telegram_id: int, amount: int, kind: str, external_id: str) -> bool:
        return await ledger.credit(conn, telegram_id, amount, kind, external_id)
