"""Publicités créées par l'administrateur (bloc 7) : requêtes SQL et rémunération des vues."""
from __future__ import annotations

from bot import ledger
from bot.monet import payable_pro

EDITABLE = {"titre": "title", "texte": "body", "jour": "schedule_day"}


class AdRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def create(self, title: str, body: str, image: str | None, button_text: str | None,
                     button_url: str | None, day: int | None) -> int:
        return await self.db.pool.fetchval(
            """INSERT INTO infinity_ads (title, body, image_file_id, button_text, button_url, schedule_day)
               VALUES ($1, $2, $3, $4, $5, $6) RETURNING id""",
            title, body, image, button_text, button_url, day)

    async def get(self, ad_id: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            """SELECT id, title, body, image_file_id, button_text, button_url, schedule_day, status
               FROM infinity_ads WHERE id = $1""", ad_id)
        return dict(row) if row else None

    async def list(self, limit: int = 15) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id, title, schedule_day, status FROM infinity_ads WHERE status <> 'deleted' "
            "ORDER BY id DESC LIMIT $1", limit)
        return [dict(r) for r in rows]

    async def update(self, ad_id: int, field: str, value) -> bool:
        column = EDITABLE[field]
        result = await self.db.pool.fetchval(
            f"UPDATE infinity_ads SET {column} = $2 WHERE id = $1 AND status <> 'deleted' RETURNING id",
            ad_id, value)
        return result is not None

    async def update_button(self, ad_id: int, text: str | None, url: str | None) -> bool:
        result = await self.db.pool.fetchval(
            "UPDATE infinity_ads SET button_text = $2, button_url = $3 WHERE id = $1 AND status <> 'deleted' "
            "RETURNING id", ad_id, text, url)
        return result is not None

    async def set_status(self, ad_id: int, status: str) -> bool:
        result = await self.db.pool.fetchval(
            "UPDATE infinity_ads SET status = $2 WHERE id = $1 AND status <> 'deleted' RETURNING id",
            ad_id, status)
        return result is not None

    async def claim_run(self, ad_id: int, month: str) -> bool:
        """Réserve la diffusion mensuelle : une seule fois par mois, même avec plusieurs instances."""
        claimed = await self.db.pool.fetchval(
            """UPDATE infinity_ads SET last_run_month = $2
               WHERE id = $1 AND status = 'active' AND last_run_month IS DISTINCT FROM $2
               RETURNING id""", ad_id, month)
        return claimed is not None

    async def due_ads(self, day: int) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id FROM infinity_ads WHERE status = 'active' AND schedule_day <= $1", day)
        return [dict(r) for r in rows]

    async def active_channels(self) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id, chat_ref, owner_id FROM infinity_channels WHERE active ORDER BY id")
        return [dict(r) for r in rows]

    async def record_post(self, ad_id: int, channel_id: int, message_id: int) -> None:
        await self.db.pool.execute(
            "INSERT INTO infinity_ad_posts (ad_id, channel_id, message_id) VALUES ($1, $2, $3)",
            ad_id, channel_id, message_id)

    async def live_posts(self, ad_id: int) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT p.id, p.message_id, c.chat_ref, c.owner_id FROM infinity_ad_posts p
               JOIN infinity_channels c ON c.id = p.channel_id
               WHERE p.ad_id = $1 AND p.status = 'active'""", ad_id)
        return [dict(r) for r in rows]

    async def mark_posts_deleted(self, ad_id: int) -> None:
        await self.db.pool.execute(
            "UPDATE infinity_ad_posts SET status = 'deleted', deleted_at = now() "
            "WHERE ad_id = $1 AND status = 'active'", ad_id)

    async def posts_to_credit(self) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT p.id, p.message_id, c.chat_ref FROM infinity_ad_posts p
               JOIN infinity_channels c ON c.id = p.channel_id
               JOIN infinity_ads a ON a.id = p.ad_id
               WHERE p.status = 'active' AND a.status <> 'deleted'
               ORDER BY p.id""")
        return [dict(r) for r in rows]

    async def credit_post_views(self, post_id: int, views: int) -> int:
        """Rémunère les nouvelles vues d'une diffusion : 0,5 PRO par vue, sans double crédit."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                """SELECT p.credited_views, p.status, c.owner_id FROM infinity_ad_posts p
                   JOIN infinity_channels c ON c.id = p.channel_id
                   WHERE p.id = $1 FOR UPDATE OF p""", post_id)
            if row is None or row["status"] != "active":
                return 0
            amount, consumed = payable_pro(views - int(row["credited_views"]))
            if amount <= 0:
                return 0
            new_total = int(row["credited_views"]) + consumed
            await conn.execute("UPDATE infinity_ad_posts SET credited_views = $2 WHERE id = $1", post_id, new_total)
            await ledger.credit(conn, int(row["owner_id"]), amount, "ad_revenue", f"adpost:{post_id}:{new_total}")
            return amount
