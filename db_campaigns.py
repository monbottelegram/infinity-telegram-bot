import ledger
"""Requêtes SQL des campagnes (bloc 3). Débit, remboursement et exécution sont atomiques."""
from campaigns import campaign_cost, refund_amount, unit_costs
from db_tasks import TaskRepo


class InsufficientFunds(Exception):
    pass


class CampaignRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def create(self, owner: int, kind: str, target_url: str, title: str,
                     description: str, quantity: int, chat_ref: str | None) -> int:
        unit_cost, unit_reward = unit_costs(kind)
        total = campaign_cost(kind, quantity)
        async with self.db.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", owner)
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", owner)
            if not ledger.is_unlimited(owner):
                debited = await conn.fetchval(
                    """UPDATE infinity_wallets SET balance_pro = balance_pro - $2, updated_at = now()
                       WHERE telegram_id = $1 AND balance_pro >= $2 RETURNING balance_pro""",
                    owner, total)
                if debited is None:
                    raise InsufficientFunds(total)
            promo_id = await conn.fetchval(
                """INSERT INTO infinity_promotions (owner_id, kind, title, description, target_url,
                       chat_ref, quantity, unit_cost_pro, unit_reward_pro, total_paid_pro, status)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'active') RETURNING id""",
                owner, kind, title, description, target_url, chat_ref,
                quantity, unit_cost, unit_reward, total)
            await conn.execute(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, 'campaign_payment', $2, $3)""",
                owner, -total, f"promo_pay:{promo_id}")
            task_kind = "subscribe" if kind == "followers" else "promote"
            await conn.execute(
                """INSERT INTO infinity_tasks (kind, title, target_url, chat_ref, reward_pro, promotion_id)
                   VALUES ($1, $2, $3, $4, $5, $6)""",
                task_kind, title, target_url, chat_ref, unit_reward, promo_id)
            return promo_id

    async def cancel(self, promo_id: int, owner: int | None) -> int | None:
        """Annule une campagne active et rembourse la partie non exécutée. Retourne le montant remboursé."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                """SELECT owner_id, status, total_paid_pro, done, unit_cost_pro FROM infinity_promotions
                   WHERE id = $1 AND ($2::bigint IS NULL OR owner_id = $2) FOR UPDATE""", promo_id, owner)
            if row is None or row["status"] != "active":
                return None
            refund = refund_amount(int(row["total_paid_pro"]), int(row["done"]), int(row["unit_cost_pro"]))
            await conn.execute("UPDATE infinity_promotions SET status = 'cancelled' WHERE id = $1", promo_id)
            await conn.execute("UPDATE infinity_tasks SET active = FALSE WHERE promotion_id = $1", promo_id)
            if refund > 0:
                await TaskRepo._credit(conn, int(row["owner_id"]), refund, "campaign_refund", f"promo_refund:{promo_id}")
            return refund

    async def list_for_owner(self, owner: int, limit: int = 10) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT id, kind, title, quantity, done, status, total_paid_pro
               FROM infinity_promotions WHERE owner_id = $1 ORDER BY id DESC LIMIT $2""",
            owner, limit)
        return [dict(r) for r in rows]

    async def get_for_owner(self, promo_id: int, owner: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            """SELECT id, owner_id, kind, title, target_url, quantity, done, status,
                      total_paid_pro, unit_cost_pro, created_at
               FROM infinity_promotions WHERE id = $1 AND owner_id = $2""", promo_id, owner)
        return dict(row) if row else None
