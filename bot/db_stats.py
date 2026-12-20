"""Statistiques du bot pour l'administrateur (bloc 7). Lecture seule."""
from bot.wallet import kind_label

PURCHASE_KINDS = ("stars_purchase", "cryptopay_purchase")


class StatsRepo:
    def __init__(self, db) -> None:
        self.db = db

    async def _one(self, sql: str, *args):
        return await self.db.pool.fetchrow(sql, *args)

    async def users(self) -> str:
        r = await self._one("""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE created_at >= now() - interval '1 day') AS new_1d,
                   COUNT(*) FILTER (WHERE created_at >= now() - interval '7 days') AS new_7d,
                   COUNT(*) FILTER (WHERE created_at >= now() - interval '30 days') AS new_30d,
                   COUNT(*) FILTER (WHERE suspended) AS suspended
            FROM infinity_users""")
        active = await self.db.pool.fetchval(
            "SELECT COUNT(DISTINCT telegram_id) FROM infinity_transactions "
            "WHERE created_at >= now() - interval '7 days'")
        buyers = await self.db.pool.fetchval(
            "SELECT COUNT(DISTINCT telegram_id) FROM infinity_transactions WHERE kind = ANY($1::text[])",
            list(PURCHASE_KINDS))
        referrals = await self.db.pool.fetchval("SELECT COUNT(*) FROM infinity_referrals")
        total = int(r["total"]) or 1
        return "\n".join([
            "Utilisateurs",
            f"Total : {r['total']}",
            f"Nouveaux : {r['new_1d']} (24 h) · {r['new_7d']} (7 j) · {r['new_30d']} (30 j)",
            f"Actifs sur 7 jours : {active}",
            f"Acheteurs : {buyers} ({round(100 * int(buyers) / total)} %)",
            f"Comptes suspendus : {r['suspended']}",
            f"Parrainages : {referrals}",
        ])

    async def finance(self) -> str:
        circulating = await self.db.pool.fetchval("SELECT COALESCE(SUM(balance_pro), 0) FROM infinity_wallets")
        bought = await self._one(
            "SELECT COALESCE(SUM(amount_pro), 0) AS pro, COUNT(*) AS n FROM infinity_transactions "
            "WHERE kind = ANY($1::text[])", list(PURCHASE_KINDS))
        spent = await self.db.pool.fetchval(
            "SELECT COALESCE(-SUM(amount_pro), 0) FROM infinity_transactions WHERE amount_pro < 0")
        rows = await self.db.pool.fetch(
            "SELECT kind, COALESCE(SUM(amount_pro), 0) AS total, COUNT(*) AS n FROM infinity_transactions "
            "WHERE amount_pro > 0 GROUP BY kind ORDER BY total DESC")
        lines = [
            "Finance (PRO internes, pas de retrait)",
            f"PRO en circulation : {circulating}",
            f"PRO achetés : {bought['pro']} ({bought['n']} achats)",
            f"PRO dépensés : {spent}",
            "Crédits par type :",
        ]
        lines += [f"· {kind_label(r['kind'])} : {r['total']} PRO ({r['n']} op.)" for r in rows]
        return "\n".join(lines)

    async def campaigns(self) -> str:
        rows = await self.db.pool.fetch(
            """SELECT kind, status, COUNT(*) AS n, COALESCE(SUM(total_paid_pro), 0) AS paid,
                      COALESCE(SUM(done), 0) AS done, COALESCE(SUM(quantity), 0) AS qty
               FROM infinity_promotions GROUP BY kind, status ORDER BY kind, status""")
        refunds = await self.db.pool.fetchval(
            "SELECT COALESCE(SUM(amount_pro), 0) FROM infinity_transactions WHERE kind = 'campaign_refund'")
        lines = ["Campagnes"]
        if not rows:
            lines.append("Aucune campagne.")
        lines += [f"· {r['kind']} · {r['status']} : {r['n']} · réalisées {r['done']}/{r['qty']} · {r['paid']} PRO"
                  for r in rows]
        lines.append(f"Remboursements versés : {refunds} PRO")
        return "\n".join(lines)

    async def missions(self) -> str:
        active = await self.db.pool.fetchval("SELECT COUNT(*) FROM infinity_tasks WHERE active")
        statuses = await self.db.pool.fetch(
            "SELECT status, COUNT(*) AS n FROM infinity_task_completions GROUP BY status")
        week = await self.db.pool.fetchval(
            "SELECT COUNT(*) FROM infinity_task_completions WHERE status = 'approved' "
            "AND created_at >= now() - interval '7 days'")
        rewards = await self.db.pool.fetchval(
            "SELECT COALESCE(SUM(amount_pro), 0) FROM infinity_transactions WHERE kind = 'task_reward'")
        commissions = await self.db.pool.fetchval(
            "SELECT COALESCE(SUM(amount_pro), 0) FROM infinity_transactions WHERE kind = 'referral_commission'")
        lines = ["Missions", f"Missions actives : {active}"]
        lines += [f"Participations {r['status']} : {r['n']}" for r in statuses] or ["Aucune participation."]
        lines += [f"Validées sur 7 jours : {week}",
                  f"Récompenses versées : {rewards} PRO",
                  f"Commissions de parrainage : {commissions} PRO"]
        return "\n".join(lines)

    async def bonus(self) -> str:
        codes = await self._one("""
            SELECT COUNT(*) FILTER (WHERE status = 'active') AS active, COUNT(*) AS total,
                   COALESCE(SUM(claimed), 0) AS claims,
                   COALESCE(SUM(claimed * reward_pro), 0) AS distributed
            FROM infinity_codes""")
        mystery = await self._one("""
            SELECT COUNT(*) FILTER (WHERE opened) AS opened_total,
                   COUNT(*) FILTER (WHERE opened AND day = (now() AT TIME ZONE 'Africa/Douala')::date) AS opened_today,
                   COUNT(*) FILTER (WHERE day = (now() AT TIME ZONE 'Africa/Douala')::date) AS tracked_today
            FROM infinity_mystery_days""")
        first = await self.db.pool.fetchval("SELECT COUNT(*) FROM infinity_first_purchases")
        gifts = await self._one("SELECT COUNT(*) AS n, COALESCE(SUM(amount_pro), 0) AS total FROM infinity_gifts")
        return "\n".join([
            "Bonus",
            f"Premiers achats avec bonus : {first}",
            f"Codes actifs : {codes['active']} · créés au total : {codes['total']}",
            f"Réclamations : {codes['claims']} · PRO distribués : {codes['distributed']}",
            f"Coffres ouverts : {mystery['opened_total']} (aujourd'hui : {mystery['opened_today']})",
            f"Transferts : {gifts['n']} · {gifts['total']} PRO",
        ])

    async def payment_links_and_channels(self) -> str:
        links = await self._one("""
            SELECT (SELECT COUNT(*) FROM infinity_payment_links) AS links,
                   (SELECT COUNT(*) FROM infinity_payment_records) AS payments,
                   (SELECT COALESCE(SUM(amount_pro), 0) FROM infinity_payment_records) AS collected""")
        channels = await self._one("""
            SELECT COUNT(*) FILTER (WHERE active) AS active, COUNT(*) AS total FROM infinity_channels""")
        ads = await self._one("""
            SELECT (SELECT COUNT(*) FROM infinity_ads WHERE status = 'active') AS active_ads,
                   (SELECT COUNT(*) FROM infinity_ad_posts WHERE status = 'active') AS live_posts,
                   (SELECT COALESCE(SUM(credited_views), 0) FROM infinity_ad_posts) AS views,
                   (SELECT COALESCE(SUM(amount_pro), 0) FROM infinity_transactions WHERE kind = 'ad_revenue') AS revenue""")
        return "\n".join([
            "Liens de paiement et chaînes",
            f"Liens créés : {links['links']} · paiements : {links['payments']} · encaissé : {links['collected']} PRO",
            f"Chaînes monétisées : {channels['active']} actives sur {channels['total']}",
            f"Publicités actives : {ads['active_ads']} · diffusions en cours : {ads['live_posts']}",
            f"Vues rémunérées : {ads['views']} · revenus publicitaires : {ads['revenue']} PRO",
        ])

    async def last_days(self, days: int = 7) -> str:
        rows = await self.db.pool.fetch(
            """SELECT (created_at AT TIME ZONE 'Africa/Douala')::date AS d,
                      COUNT(DISTINCT telegram_id) AS active,
                      COUNT(*) FILTER (WHERE kind = ANY($2::text[])) AS purchases,
                      COALESCE(SUM(amount_pro) FILTER (WHERE kind = ANY($2::text[])), 0) AS pro_bought
               FROM infinity_transactions WHERE created_at >= now() - make_interval(days => $1)
               GROUP BY d ORDER BY d""", days, list(PURCHASE_KINDS))
        if not rows:
            return f"Aucune activité sur {days} jours."
        lines = [f"Activité sur {days} jours (heure du Cameroun)"]
        lines += [f"{r['d']:%d/%m} · actifs {r['active']} · achats {r['purchases']} · {r['pro_bought']} PRO"
                  for r in rows]
        return "\n".join(lines)
