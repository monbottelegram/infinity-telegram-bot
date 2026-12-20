"""Menu administrateur dans Telegram (bloc 6). Les droits sont vérifiés à chaque action."""
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import campaigns
from db_admin import AdminRepo
from notify import notify
from referrals import commission_for
from db_campaigns import CampaignRepo
from db_tasks import TaskRepo

router = Router(name="admin")
SETTINGS_ALLOWED = {"welcome_bonus_pro"}


class TaskFlow(StatesGroup):
    kind = State()
    title = State()
    url = State()
    chat_ref = State()
    reward = State()


def _menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Missions en attente", callback_data="adm:pending")],
        [InlineKeyboardButton(text="Campagnes", callback_data="adm:campaigns")],
        [InlineKeyboardButton(text="Journal", callback_data="adm:journal")],
    ])


def build_admin_router(admin: AdminRepo, tasks: TaskRepo, campaigns_repo: CampaignRepo,
                       admin_ids: frozenset[int]) -> Router:
    def is_admin(user_id: int) -> bool:
        return user_id in admin_ids

    @router.message(Command("admin"))
    async def menu(message: Message) -> None:
        if not is_admin(message.from_user.id):
            return
        await message.answer(
            "Administration Infinity\n\n"
            "/admin_user <ID> : profil d'un utilisateur\n"
            "/admin_ajuster <ID> <+/-PRO> <motif> : correction traçable\n"
            "/admin_suspendre <ID> · /admin_reactiver <ID>\n"
            "/admin_nouvelle_mission : créer une mission\n"
            "/admin_mission_toggle <ID> on|off\n"
            "/admin_campagne_annuler <ID> : annuler et rembourser\n"
            "/admin_reglage <clé> <valeur>",
            reply_markup=_menu())

    @router.message(Command("admin_user"))
    async def user_profile(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        if not (command.args or "").strip().isdigit():
            await message.answer("Usage : /admin_user <ID>")
            return
        uid = int(command.args.strip())
        profile = await admin.user_profile(uid)
        if profile is None:
            await message.answer("Utilisateur introuvable.")
            return
        state = "suspendu" if profile["suspended"] else "actif"
        await message.answer(
            f"Utilisateur {uid} · {state}\nSolde : {profile['balance']} PRO\n"
            f"Parrain : {profile['referrer'] or 'aucun'}\nFilleuls : {profile['referees']}\n"
            f"Inscrit le : {profile['created_at']:%d/%m/%Y}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Réactiver" if profile["suspended"] else "Suspendre",
                                     callback_data=f"adm:{'react' if profile['suspended'] else 'susp'}:{uid}")]]))

    @router.callback_query(F.data.startswith("adm:susp:") | F.data.startswith("adm:react:"))
    async def suspend_toggle(query: CallbackQuery) -> None:
        if not is_admin(query.from_user.id):
            return
        _, action, uid = query.data.split(":")
        ok = await admin.set_suspended(query.from_user.id, int(uid), action == "susp")
        await query.answer("Compte mis à jour." if ok else "Utilisateur introuvable.", show_alert=True)

    @router.message(Command("admin_suspendre"))
    async def suspend(message: Message, command: CommandObject) -> None:
        if is_admin(message.from_user.id) and (command.args or "").strip().isdigit():
            ok = await admin.set_suspended(message.from_user.id, int(command.args), True)
            await message.answer("Compte suspendu." if ok else "Utilisateur introuvable.")

    @router.message(Command("admin_reactiver"))
    async def reactivate(message: Message, command: CommandObject) -> None:
        if is_admin(message.from_user.id) and (command.args or "").strip().isdigit():
            ok = await admin.set_suspended(message.from_user.id, int(command.args), False)
            await message.answer("Compte réactivé." if ok else "Utilisateur introuvable.")

    @router.message(Command("admin_ajuster"))
    async def adjust(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        parts = (command.args or "").split(maxsplit=2)
        if len(parts) < 3 or not parts[0].isdigit() or not parts[1].lstrip("+-").isdigit():
            await message.answer("Usage : /admin_ajuster <ID> <+/-PRO> <motif>")
            return
        result = await admin.adjust_balance(message.from_user.id, int(parts[0]), int(parts[1]), parts[2])
        texts = {"ok": "Correction enregistrée dans le registre.", "not_user": "Utilisateur introuvable.",
                 "insufficient": "Correction refusée : solde insuffisant."}
        await message.answer(texts[result])

    @router.message(Command("admin_missions"))
    @router.callback_query(F.data == "adm:pending")
    async def pending(event: Message | CallbackQuery) -> None:
        message = event if isinstance(event, Message) else event.message
        user_id = event.from_user.id
        if not is_admin(user_id):
            return
        rows = await admin.pending_completions()
        if not rows:
            await message.answer("Aucune participation en attente.")
        for r in rows:
            await message.answer(
                f"Participation #{r['id']} · {r['title']} · {r['reward_pro']} PRO · utilisateur {r['telegram_id']}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Valider", callback_data=f"adm:ok:{r['id']}"),
                    InlineKeyboardButton(text="Refuser", callback_data=f"adm:ko:{r['id']}")]]))
        if isinstance(event, CallbackQuery):
            await event.answer()

    @router.callback_query(F.data.startswith("adm:ok:") | F.data.startswith("adm:ko:"))
    async def decide(query: CallbackQuery, bot: Bot) -> None:
        if not is_admin(query.from_user.id):
            return
        _, action, cid = query.data.split(":")
        cid_int = int(cid)
        row = await admin.db.pool.fetchrow(
            """SELECT c.telegram_id, c.task_id, t.title, t.reward_pro
               FROM infinity_task_completions c JOIN infinity_tasks t ON t.id = c.task_id
               WHERE c.id = $1 AND c.status = 'pending'""", cid_int)
        if row is None:
            await query.answer("Déjà traitée.", show_alert=True)
            return
        uid = int(row["telegram_id"])
        if action == "ko":
            ok = await admin.reject_completion(query.from_user.id, cid_int)
            if ok:
                await notify(bot, uid, f"Ta preuve pour « {row['title']} » a été refusée.")
            await query.answer("Participation refusée." if ok else "Déjà traitée.", show_alert=True)
            return
        task = await tasks.get_task(int(row["task_id"]))
        credited = bool(task) and await tasks.approve_task(task, uid)
        if not credited:
            await query.answer("Impossible de valider (campagne terminée, annulée ou déjà validée).", show_alert=True)
            return
        await admin.log(query.from_user.id, "approve_completion", str(cid_int))
        await notify(bot, uid, f"Mission validée : +{row['reward_pro']} PRO pour « {row['title']} ».")
        referrer = await tasks.get_referrer(uid)
        commission = await admin.db.pool.fetchval(
            "SELECT amount_pro FROM infinity_transactions WHERE external_id = $1",
            f"commission:{row['task_id']}:{uid}")
        if referrer and commission:
            await notify(bot, int(referrer), f"Commission reçue : +{int(commission)} PRO (mission validée d'un filleul).")
        await query.answer("Participation validée, récompense versée.", show_alert=True)

    @router.message(Command("admin_nouvelle_mission"))
    async def task_start(message: Message, state: FSMContext) -> None:
        if not is_admin(message.from_user.id):
            return
        await state.set_state(TaskFlow.kind)
        await message.answer("Type de mission : envoie « abonnement » ou « promotion ».")

    @router.message(TaskFlow.kind)
    async def task_kind(message: Message, state: FSMContext) -> None:
        choice = (message.text or "").strip().lower()
        kinds = {"abonnement": "subscribe", "promotion": "promote"}
        if choice not in kinds:
            await message.answer("Réponds « abonnement » ou « promotion ».")
            return
        await state.update_data(kind=kinds[choice])
        await state.set_state(TaskFlow.title)
        await message.answer("Titre de la mission :")

    @router.message(TaskFlow.title)
    async def task_title(message: Message, state: FSMContext) -> None:
        title = (message.text or "").strip()
        if not 2 <= len(title) <= 80:
            await message.answer("Titre entre 2 et 80 caractères.")
            return
        await state.update_data(title=title)
        await state.set_state(TaskFlow.url)
        await message.answer("Lien de destination (https://t.me/...) :")

    @router.message(TaskFlow.url)
    async def task_url(message: Message, state: FSMContext) -> None:
        url = (message.text or "").strip()
        if not url.startswith("https://"):
            await message.answer("Le lien doit commencer par https://")
            return
        await state.update_data(url=url)
        data = await state.get_data()
        if data["kind"] == "subscribe":
            await state.set_state(TaskFlow.chat_ref)
            await message.answer("Identifiant du canal à vérifier (@mon_canal) :")
        else:
            await state.update_data(chat_ref=None)
            await state.set_state(TaskFlow.reward)
            await message.answer("Récompense en PRO :")

    @router.message(TaskFlow.chat_ref)
    async def task_chat(message: Message, state: FSMContext) -> None:
        username = campaigns.normalize_username(message.text or "")
        if not campaigns.valid_channel(username):
            await message.answer("Identifiant de canal invalide.")
            return
        await state.update_data(chat_ref=username)
        await state.set_state(TaskFlow.reward)
        await message.answer("Récompense en PRO :")

    @router.message(TaskFlow.reward)
    async def task_reward(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or int(text) <= 0:
            await message.answer("Saisis un nombre entier positif.")
            return
        data = await state.get_data()
        await state.clear()
        task_id = await admin.create_task(message.from_user.id, data["kind"], data["title"], data["url"],
                                          data["chat_ref"], int(text))
        await message.answer(f"Mission #{task_id} créée et active.")

    @router.message(Command("admin_mission_toggle"))
    async def task_toggle(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        parts = (command.args or "").split()
        if len(parts) != 2 or not parts[0].isdigit() or parts[1] not in {"on", "off"}:
            await message.answer("Usage : /admin_mission_toggle <ID> on|off")
            return
        ok = await admin.set_task_active(message.from_user.id, int(parts[0]), parts[1] == "on")
        await message.answer("Mission mise à jour." if ok else "Mission introuvable (ou liée à une campagne).")

    @router.callback_query(F.data == "adm:campaigns")
    @router.message(Command("admin_campagnes"))
    async def campaigns_list(event: Message | CallbackQuery) -> None:
        message = event if isinstance(event, Message) else event.message
        if not is_admin(event.from_user.id):
            return
        rows = await admin.list_campaigns()
        if not rows:
            await message.answer("Aucune campagne.")
        else:
            lines = ["Campagnes :"] + [
                f"#{r['id']} · {r['kind']} · {r['done']}/{r['quantity']} · {r['status']} · {r['total_paid_pro']} PRO"
                for r in rows]
            await message.answer("\n".join(lines) + "\nAnnuler : /admin_campagne_annuler <ID>")
        if isinstance(event, CallbackQuery):
            await event.answer()

    @router.message(Command("admin_campagne_annuler"))
    async def campaign_cancel(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id) or not (command.args or "").strip().isdigit():
            return
        refund = await campaigns_repo.cancel(int(command.args), None)
        if refund is None:
            await message.answer("Campagne introuvable ou déjà terminée.")
            return
        await admin.log(message.from_user.id, "cancel_campaign", command.args, f"{refund} PRO remboursés")
        await message.answer(f"Campagne annulée. {refund} PRO remboursés au propriétaire.")

    @router.callback_query(F.data == "adm:journal")
    @router.message(Command("admin_journal"))
    async def journal(event: Message | CallbackQuery) -> None:
        message = event if isinstance(event, Message) else event.message
        if not is_admin(event.from_user.id):
            return
        rows = await admin.recent_logs()
        lines = ["Journal des actions :"] + [
            f"{r['created_at']:%d/%m %H:%M} · {r['admin_id']} · {r['action']} {r['target']} {r['details']}".rstrip()
            for r in rows] if rows else ["Journal vide."]
        await message.answer("\n".join(lines))
        if isinstance(event, CallbackQuery):
            await event.answer()

    @router.message(Command("admin_reglage"))
    async def setting(message: Message, command: CommandObject) -> None:
        if not is_admin(message.from_user.id):
            return
        parts = (command.args or "").split()
        if len(parts) != 2 or parts[0] not in SETTINGS_ALLOWED or not parts[1].isdigit():
            await message.answer(f"Usage : /admin_reglage <{'|'.join(sorted(SETTINGS_ALLOWED))}> <valeur>")
            return
        await admin.set_setting(message.from_user.id, parts[0], parts[1])
        await message.answer(f"Réglage {parts[0]} = {parts[1]}.")

    return router
