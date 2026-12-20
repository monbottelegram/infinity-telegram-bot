"""Accès PostgreSQL (Supabase). Les crédits sont atomiques et idempotents."""
import asyncpg


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(self._dsn, min_size=1, max_size=5)

    async def close(self) -> None:
        if self.pool:
            await self.pool.close()

    async def init_schema(self, path: str = "schema.sql") -> None:
        with open(path, encoding="utf-8") as f:
            await self.pool.execute(f.read())

    async def credit_once(self, telegram_id: int, amount_pro: int,
                          kind: str, external_id: str) -> bool:
        """Crédite le portefeuille une seule fois pour un external_id donné.

        Retourne False si cette opération a déjà été comptabilisée.
        """
        async with self.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING",
                telegram_id,
            )
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING",
                telegram_id,
            )
            inserted = await conn.fetchval(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, $2, $3, $4) ON CONFLICT (external_id) DO NOTHING RETURNING id""",
                telegram_id, kind, amount_pro, external_id,
            )
            if inserted is None:
                return False
            await conn.execute(
                """UPDATE infinity_wallets SET balance_pro = balance_pro + $2, updated_at = now()
                   WHERE telegram_id = $1""",
                telegram_id, amount_pro,
            )
            return True

    async def balance(self, telegram_id: int) -> int:
        value = await self.pool.fetchval(
            "SELECT balance_pro FROM infinity_wallets WHERE telegram_id = $1", telegram_id)
        return int(value or 0)

    async def wallet_summary(self, telegram_id: int) -> tuple[int, int, int]:
        """Retourne (solde, total gagné, total dépensé)."""
        row = await self.pool.fetchrow(
            """SELECT
                 COALESCE((SELECT balance_pro FROM infinity_wallets WHERE telegram_id = $1), 0) AS balance,
                 COALESCE(SUM(amount_pro) FILTER (WHERE amount_pro > 0), 0) AS gained,
                 COALESCE(-SUM(amount_pro) FILTER (WHERE amount_pro < 0), 0) AS spent
               FROM infinity_transactions WHERE telegram_id = $1""",
            telegram_id,
        )
        return int(row["balance"]), int(row["gained"]), int(row["spent"])

    async def history(self, telegram_id: int, limit: int = 10, offset: int = 0) -> list[tuple[str, int, str]]:
        rows = await self.pool.fetch(
            """SELECT to_char(created_at AT TIME ZONE 'Africa/Douala', 'DD/MM/YYYY HH24:MI') AS created,
                      amount_pro, kind
               FROM infinity_transactions WHERE telegram_id = $1
               ORDER BY id DESC LIMIT $2 OFFSET $3""",
            telegram_id, limit, offset,
        )
        return [(r["created"], int(r["amount_pro"]), r["kind"]) for r in rows]
