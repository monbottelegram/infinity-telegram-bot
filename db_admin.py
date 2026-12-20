"""Requêtes de l'administration (bloc 6). Toute action est journalisée."""
import uuid

import ledger
from db_campaigns import InsufficientFunds


class AdminRepo:
    def __init__(self, db) -> None:
        self.db = db

    # --- Journal et réglages ---
    async def log(self, admin_id: int, action: str, target: str = "", details: str = "",
                  old: str | None = None, new: str | None = None) -> None:
        await self.db.pool.execute(
            """INSERT INTO infinity_admin_logs (admin_id, action, target, details, old_value, new_value)
               VALUES ($1, $2, $3, $4, $5, $6)""", admin_id, action, target, details, old, new)

    async def recent_logs(self, limit: int = 15) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT admin_id, action, target, details, old_value, new_value, created_at FROM infinity_admin_logs "
            "ORDER BY id DESC LIMIT $1", limit)
        return [dict(r) for r in rows]

    async def setting_int(self, key: str, default: int) -> int:
        value = await self.db.pool.fetchval("SELECT value FROM infinity_settings WHERE key = $1", key)
        return int(value) if value is not None and value.lstrip("-").isdigit() else default

    async def set_setting(self, admin_id: int, key: str, value: str) -> None:
        await self.db.pool.execute(
            """INSERT INTO infinity_settings (key, value) VALUES ($1, $2)
               ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()""", key, value)
        await self.log(admin_id, "setting", key, value)

    # --- Utilisateurs ---
    async def user_profile(self, telegram_id: int) -> dict | None:
        row = await self.db.pool.fetchrow(
            """SELECT u.telegram_id, u.suspended, u.created_at,
                      COALESCE(w.balance_pro, 0) AS balance,
                      (SELECT referrer_id FROM infinity_referrals r WHERE r.referee_id = u.telegram_id) AS referrer,
                      (SELECT COUNT(*) FROM infinity_referrals r WHERE r.referrer_id = u.telegram_id) AS referees
               FROM infinity_users u LEFT JOIN infinity_wallets w ON w.telegram_id = u.telegram_id
               WHERE u.telegram_id = $1""", telegram_id)
        return dict(row) if row else None

    async def set_suspended(self, admin_id: int, telegram_id: int, suspended: bool) -> bool:
        updated = await self.db.pool.fetchval(
            "UPDATE infinity_users SET suspended = $2 WHERE telegram_id = $1 RETURNING telegram_id",
            telegram_id, suspended)
        if updated is None:
            return False
        await self.log(admin_id, "suspend" if suspended else "reactivate", str(telegram_id),
                       old="actif" if suspended else "suspendu", new="suspendu" if suspended else "actif")
        return True

    async def adjust_balance(self, admin_id: int, telegram_id: int, amount: int, reason: str) -> str:
        """Correction traçable : une ligne de registre liée au journal. Jamais de modification directe du solde."""
        async with self.db.pool.acquire() as conn, conn.transaction():
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM infinity_users WHERE telegram_id = $1)", telegram_id)
            if not exists:
                return "not_user"
            await conn.execute(
                "INSERT INTO infinity_wallets (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", telegram_id)
            log_id = await conn.fetchval(
                """INSERT INTO infinity_admin_logs (admin_id, action, target, details)
                   VALUES ($1, 'adjust_balance', $2, $3) RETURNING id""",
                admin_id, str(telegram_id), f"{amount} PRO : {reason}")
            external = f"admin_adj:{log_id}"
            if amount >= 0:
                await ledger.credit(conn, telegram_id, amount, "admin_adjustment", external)
                return "ok"
            debited = await conn.fetchval(
                """UPDATE infinity_wallets SET balance_pro = balance_pro + $2, updated_at = now()
                   WHERE telegram_id = $1 AND balance_pro >= $3 RETURNING balance_pro""",
                telegram_id, amount, -amount)
            if debited is None:
                return "insufficient"
            await conn.execute(
                """INSERT INTO infinity_transactions (telegram_id, kind, amount_pro, external_id)
                   VALUES ($1, 'admin_adjustment', $2, $3)""", telegram_id, amount, external)
            return "ok"

    # --- Missions ---
    async def pending_completions(self, limit: int = 10) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT c.id, c.telegram_id, c.task_id, t.title, t.reward_pro
               FROM infinity_task_completions c JOIN infinity_tasks t ON t.id = c.task_id
               WHERE c.status = 'pending' ORDER BY c.id LIMIT $1""", limit)
        return [dict(r) for r in rows]

    async def reject_completion(self, admin_id: int, completion_id: int) -> bool:
        updated = await self.db.pool.fetchval(
            "UPDATE infinity_task_completions SET status = 'rejected' WHERE id = $1 AND status = 'pending' "
            "RETURNING id", completion_id)
        if updated is not None:
            await self.log(admin_id, "reject_completion", str(completion_id))
        return updated is not None

    async def create_task(self, admin_id: int, kind: str, title: str, url: str,
                          chat_ref: str | None, reward: int) -> int:
        task_id = await self.db.pool.fetchval(
            """INSERT INTO infinity_tasks (kind, title, target_url, chat_ref, reward_pro)
               VALUES ($1, $2, $3, $4, $5) RETURNING id""", kind, title, url, chat_ref, reward)
        await self.log(admin_id, "create_task", str(task_id), f"{kind} {reward} PRO : {title}")
        return task_id

    async def set_task_active(self, admin_id: int, task_id: int, active: bool) -> bool:
        updated = await self.db.pool.fetchval(
            "UPDATE infinity_tasks SET active = $2 WHERE id = $1 AND promotion_id IS NULL RETURNING id",
            task_id, active)
        if updated is not None:
            await self.log(admin_id, "task_active" if active else "task_suspend", str(task_id))
        return updated is not None

    async def list_tasks(self, limit: int = 15) -> list[dict]:
        rows = await self.db.pool.fetch(
            "SELECT id, kind, title, reward_pro, active FROM infinity_tasks ORDER BY id DESC LIMIT $1", limit)
        return [dict(r) for r in rows]

    # --- Campagnes ---
    async def list_campaigns(self, limit: int = 15) -> list[dict]:
        rows = await self.db.pool.fetch(
            """SELECT id, owner_id, kind, title, quantity, done, status, total_paid_pro
               FROM infinity_promotions ORDER BY id DESC LIMIT $1""", limit)
        return [dict(r) for r in rows]
