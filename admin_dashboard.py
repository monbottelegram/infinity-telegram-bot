"""Tableau de bord administrateur à boutons (Lot 3). Vérification des droits à chaque action."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import wallet


class AdminSearch(StatesGroup):
    user_id = State()


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def build_admin_dashboard(db, admin, stats, admin_ids: frozenset[int]) -> Router:
    router = Router(name="admin_dashboard")

    def allowed(user_id: int) -> bool:
        return user_id in admin_ids  # contrôle serveur à chaque action, pas seulement un bouton masqué

    @router.callback_query(F.data == "adm2:users")
    async def users_ask(query: CallbackQuery, state: FSMContext) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        await state.set_state(AdminSearch.user_id)
        await query.message.answer("Envoie l'identifiant Telegram de l'utilisateur à rechercher.")

    @router.message(AdminSearch.user_id)
    async def users_show(message: Message, state: FSMContext) -> None:
        if not allowed(message.from_user.id):
            await state.clear()
            return
        text = (message.text or "").strip()
        if not text.isdigit():
            await message.answer("Identifiant numérique attendu.")
            return
        await state.clear()
        uid = int(text)
        profile = await admin.user_profile(uid)
        if profile is None:
            await message.answer("Utilisateur introuvable.")
            return
        history = await db.history(uid, 5)
        lines = [f"Utilisateur {uid} · {'suspendu' if profile['suspended'] else 'actif'}",
                 f"Solde : {profile['balance']} PRO", f"Parrain : {profile['referrer'] or 'aucun'}",
                 f"Filleuls : {profile['referees']}", "", "Dernières opérations :"]
        lines += [wallet.format_history([h]).replace("Historique récent :\n", "") for h in history] or ["Aucune."]
        action = "react" if profile["suspended"] else "susp"
        await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            _btn("Réactiver" if profile["suspended"] else "Suspendre", f"adm:{action}:{uid}")]]))

    @router.callback_query(F.data == "adm2:codes")
    async def codes_list(query: CallbackQuery) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        rows = await db.pool.fetch(
            """SELECT id, code, status, claimed, max_beneficiaries, reward_pro, expires_at
               FROM infinity_codes ORDER BY id DESC LIMIT 10""")
        if not rows:
            await query.message.answer("Aucun code bonus.")
            return
        for r in rows:
            text = (f"{r['code']} · {r['status']} · {r['claimed']}/{r['max_beneficiaries']} utilisations · "
                    f"{r['reward_pro']} PRO · expire {r['expires_at']:%d/%m/%Y}")
            buttons = [[_btn("⛔ Désactiver", f"adm2:codeoff:{r['id']}")]] if r["status"] == "active" else []
            await query.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None)

    @router.callback_query(F.data.startswith("adm2:codeoff:"))
    async def code_disable(query: CallbackQuery) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        cid = int(query.data.split(":")[2])
        code = await db.pool.fetchval(
            "UPDATE infinity_codes SET status = 'expired' WHERE id = $1 AND status = 'active' RETURNING code", cid)
        if code is None:
            await query.message.answer("Code déjà inactif ou introuvable.")
            return
        await admin.log(query.from_user.id, "disable_code", str(cid), code, old="actif", new="désactivé")
        await query.message.answer(f"Code {code} désactivé. Les PRO déjà réclamés restent acquis.")

    @router.callback_query(F.data == "adm2:pay")
    async def payments_summary(query: CallbackQuery) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        await query.message.answer(await stats.payment_links_and_channels())

    @router.callback_query(F.data == "adm2:camp")
    async def campaigns_filter(query: CallbackQuery) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        await query.message.answer("Filtrer les campagnes par statut :", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            _btn("En cours", "adm2:camp:active"), _btn("Terminées", "adm2:camp:completed"),
            _btn("Annulées", "adm2:camp:cancelled")]]))

    @router.callback_query(F.data.startswith("adm2:camp:"))
    async def campaigns_list(query: CallbackQuery) -> None:
        await query.answer()
        if not allowed(query.from_user.id):
            return
        status = query.data.split(":")[2]
        rows = await db.pool.fetch(
            """SELECT id, title, kind, done, quantity, total_paid_pro FROM infinity_promotions
               WHERE status = $1 ORDER BY id DESC LIMIT 15""", status)
        lines = [f"Campagnes ({status})"] + [
            f"#{r['id']} · {r['title']} · {r['done']}/{r['quantity']} · {r['total_paid_pro']} PRO"
            for r in rows] if rows else [f"Aucune campagne ({status})."]
        await query.message.answer("\n".join(lines))

    return router
