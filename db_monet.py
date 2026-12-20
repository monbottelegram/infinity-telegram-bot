"""Requêtes SQL des liens de paiement et des chaînes/publicités (bloc 5)."""
import ledger


class PaymentRejected(Exception):
    pass


class PaymentLinkRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def create(self, creator: int, amount: int, title: str, description: str) -> int:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", creator)
            return await conn.fetchval(
                """INSERT INTO infinity_payment_links (creator_id, amount_pro, title, description)
                   VALUES ($1, $2, $3, $4) RETURNING id""", creator, amount, title, description)

    async def get(self, link_id: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            "SELECT id, creator_id, amount_pro, title, description, status FROM infinity_payment_links WHERE id = $1",
            link_id)
        return dict(row) if row else None

    async def pay(self, link_id: int, payer: int) -> tuple[str, dict | None]:
        """Paie un lien. Retourne (statut, lien). Statuts : ok, not_found, own, already, insufficient."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            link = await conn.fetchrow(
                "SELECT id, creator_id, amount_pro, title, status FROM infinity_payment_links "
                "WHERE id = $1 FOR UPDATE", link_id)
            if link is None or link["status"] != "open":
                return "not_found", None
            if link["creator_id"] == payer:
                return "own", None
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM infinity_payment_records WHERE link_id = $1 AND payer_id = $2)",
                link_id, payer)
            if exists:
                return "already", None
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", payer)
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", payer)
            balance = await conn.fetchval(
                "SELECT balance_pro FROM infinity_wallets WHERE telegram_id = $1 FOR UPDATE", payer)
            amount = int(link["amount_pro"])
            if not ledger.is_unlimited(payer) and (balance is None or int(balance) < amount):
                return "insufficient", None
            await conn.execute(
                """INSERT INTO infinity_payment_records (link_id, payer_id, amount_pro) VALUES ($1, $2, $3)""",
                link_id, payer, amount)
            if not ledger.is_unlimited(payer):
                await conn.execute(
                    "UPDATE infinity_wallets SET balance_pro = balance_pro - $2, updated_at = now() "
                    "WHERE telegram_id = $1", payer, amount)
            await conn.execute(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, 'payment_sent', $2, $3)""", payer, -amount, f"pay_out:{link_id}:{payer}")
            await ledger.credit(conn, int(link["creator_id"]), amount, "payment_received",
                                f"pay_in:{link_id}:{payer}")
            return "ok", dict(link)

    async def list_for_creator(self, creator: int, limit: int = 10) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT l.id, l.title, l.amount_pro, l.status,
                      COUNT(r.payer_id) AS payments, COALESCE(SUM(r.amount_pro), 0) AS collected
               FROM infinity_payment_links l
               LEFT JOIN infinity_payment_records r ON r.link_id = l.id
               WHERE l.creator_id = $1 GROUP BY l.id ORDER BY l.id DESC LIMIT $2""", creator, limit)
        return [dict(r) for r in rows]


class ChannelRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def register(self, owner: int, chat_ref: str, title: str) -> int:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", owner)
            return await conn.fetchval(
                """INSERT INTO infinity_channels (owner_id, chat_ref, title) VALUES ($1, $2, $3)
                   ON CONFLICT (chat_ref) DO UPDATE SET owner_id = EXCLUDED.owner_id, active = TRUE
                   RETURNING id""", owner, chat_ref, title)

    async def list_for_owner(self, owner: int) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id, chat_ref, title, status, chat_telegram_id FROM infinity_channels "
            "WHERE owner_id = $1 AND active ORDER BY id",
            owner)
        return [dict(r) for r in rows]

    async def get(self, channel_id: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            "SELECT id, owner_id, chat_ref, title FROM infinity_channels WHERE id = $1 AND active", channel_id)
        return dict(row) if row else None
