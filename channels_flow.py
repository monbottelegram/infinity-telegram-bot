"""Connexion automatique des chaînes (Lot 3) : my_chat_member, vérifications, gestion et notifications."""
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup

from notify import notify

log = logging.getLogger("infinity.channels")
ADMIN_STATUSES = {"administrator", "creator"}
ADD_RIGHTS = "post_messages+edit_messages+delete_messages"


def required_permissions_ok(member) -> bool:
    """La publication est indispensable à la monétisation."""
    return bool(getattr(member, "can_post_messages", False))


def permission_summary(member) -> str:
    names = ["can_post_messages", "can_edit_messages", "can_delete_messages"]
    return ",".join(n for n in names if getattr(member, n, False))


def add_channel_url(bot_username: str) -> str:
    """Lien officiel d'ajout du bot à une chaîne, droits pré-remplis.

    À vérifier sur un vrai compte : le paramètre startchannel/admin est documenté par Telegram.
    """
    return f"https://t.me/{bot_username}?startchannel&admin={ADD_RIGHTS}"


def chat_ref_for(chat) -> str:
    return f"@{chat.username}" if getattr(chat, "username", None) else f"id:{chat.id}"


def build_channels_router(db) -> Router:
    router = Router(name="channels")

    @router.my_chat_member()
    async def bot_status_changed(event: ChatMemberUpdated, bot: Bot) -> None:
        if event.chat.type != "channel" or event.new_chat_member.user.id != bot.id:
            return
        chat_id = event.chat.id
        title = event.chat.title or str(chat_id)
        new_status = event.new_chat_member.status

        if new_status in {"left", "kicked"}:
            owner = await db.pool.fetchval(
                """UPDATE infinity_channels SET status = 'disconnected', last_checked_at = now()
                   WHERE chat_telegram_id = $1 RETURNING owner_id""", chat_id)
            if owner:
                await notify(bot, int(owner), f"La chaîne « {title} » est déconnectée : le bot n'en est plus administrateur.")
            return
        if new_status not in ADMIN_STATUSES:
            return

        actor = event.from_user.id
        try:
            actor_member = await bot.get_chat_member(chat_id, actor)
        except TelegramAPIError:
            log.warning("Impossible de vérifier l'auteur de l'ajout dans %s", chat_id)
            return
        if actor_member.status not in ADMIN_STATUSES:
            await notify(bot, actor, f"Connexion refusée : tu n'es pas administrateur de « {title} ».")
            return

        status = "connected" if required_permissions_ok(event.new_chat_member) else "permissions_missing"
        perms = permission_summary(event.new_chat_member)
        ref = chat_ref_for(event.chat)
        existing = await db.pool.fetchrow(
            "SELECT id, owner_id FROM infinity_channels WHERE chat_telegram_id = $1 OR chat_ref = $2",
            chat_id, ref)
        if existing and int(existing["owner_id"]) != actor:
            await notify(bot, actor, f"« {title} » est déjà connectée à un autre compte.")
            return
        await db.pool.execute(
            "INSERT INTO infinity_users (telegram_id) VALUES ($1) ON CONFLICT DO NOTHING", actor)
        if existing:
            await db.pool.execute(
                """UPDATE infinity_channels SET chat_telegram_id = $2, chat_ref = $3, title = $4,
                       status = $5, permissions = $6, active = TRUE, last_checked_at = now()
                   WHERE id = $1""", existing["id"], chat_id, ref, title, status, perms)
        else:
            await db.pool.execute(
                """INSERT INTO infinity_channels (owner_id, chat_ref, title, chat_telegram_id, status,
                       permissions, last_checked_at) VALUES ($1, $2, $3, $4, $5, $6, now())""",
                actor, ref, title, chat_id, status, perms)

        if status == "connected":
            await notify(bot, actor, f"Chaîne « {title} » connectée. Tu seras rémunéré pour les publicités diffusées.")
        else:
            await notify(bot, actor, f"« {title} » est connectée mais le bot ne peut pas publier. Accorde-lui la permission de publier.")

    @router.callback_query(F.data.startswith("chn:"))
    async def channel_detail(query: CallbackQuery) -> None:
        await query.answer()
        cid = int(query.data.split(":")[1])
        row = await db.pool.fetchrow(
            """SELECT id, title, chat_ref, status, permissions, last_checked_at FROM infinity_channels
               WHERE id = $1 AND owner_id = $2 AND active""", cid, query.from_user.id)
        if row is None:
            await query.message.answer("Chaîne introuvable.")
            return
        checked = row["last_checked_at"].strftime("%d/%m/%Y %H:%M") if row["last_checked_at"] else "jamais"
        text = (f"Chaîne : {row['title'] or row['chat_ref']}\nStatut : {row['status']}\n"
                f"Permissions : {row['permissions'] or 'aucune'}\nDernière vérification : {checked}")
        await query.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Vérifier la connexion", callback_data=f"chn_check:{cid}")],
            [InlineKeyboardButton(text="🗑 Retirer de mon espace", callback_data=f"chn_remove:{cid}")],
            [InlineKeyboardButton(text="⬅️ Mes chaînes", callback_data="nav:channels"),
             InlineKeyboardButton(text="🏠 Accueil", callback_data="nav:home")],
        ]))

    @router.callback_query(F.data.startswith("chn_check:"))
    async def channel_check(query: CallbackQuery, bot: Bot) -> None:
        await query.answer()
        cid = int(query.data.split(":")[1])
        row = await db.pool.fetchrow(
            "SELECT chat_telegram_id FROM infinity_channels WHERE id = $1 AND owner_id = $2 AND active",
            cid, query.from_user.id)
        if row is None or row["chat_telegram_id"] is None:
            await query.message.answer("Chaîne introuvable ou non vérifiable.")
            return
        try:
            me = await bot.get_chat_member(int(row["chat_telegram_id"]), bot.id)
        except TelegramAPIError:
            await db.pool.execute(
                "UPDATE infinity_channels SET status = 'unreachable', last_checked_at = now() WHERE id = $1", cid)
            await query.message.answer("La chaîne est inaccessible. Vérifie que le bot en est toujours administrateur.")
            return
        if me.status not in ADMIN_STATUSES:
            await db.pool.execute(
                "UPDATE infinity_channels SET status = 'disconnected', last_checked_at = now() WHERE id = $1", cid)
            await query.message.answer("Le bot n'est plus administrateur de cette chaîne.")
            return
        status = "connected" if required_permissions_ok(me) else "permissions_missing"
        await db.pool.execute(
            """UPDATE infinity_channels SET status = $2, permissions = $3, last_checked_at = now()
               WHERE id = $1""", cid, status, permission_summary(me))
        await query.message.answer("Connexion vérifiée : " + ("chaîne opérationnelle." if status == "connected"
                                   else "permission de publier manquante."))

    @router.callback_query(F.data.startswith("chn_remove:"))
    async def channel_remove(query: CallbackQuery) -> None:
        await query.answer()
        cid = query.data.split(":")[1]
        await query.message.answer(
            "Retirer cette chaîne de ton espace ? L'historique financier est conservé.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Confirmer", callback_data=f"chn_remove_ok:{cid}"),
                InlineKeyboardButton(text="Garder", callback_data="nav:channels")]]))

    @router.callback_query(F.data.startswith("chn_remove_ok:"))
    async def channel_remove_do(query: CallbackQuery) -> None:
        await query.answer()
        cid = int(query.data.split(":")[1])
        # Suppression de l'association uniquement : la ligne et son historique restent en base.
        updated = await db.pool.fetchval(
            """UPDATE infinity_channels SET active = FALSE, status = 'removed'
               WHERE id = $1 AND owner_id = $2 RETURNING id""", cid, query.from_user.id)
        await query.message.answer("Chaîne retirée de ton espace." if updated else "Chaîne introuvable.")

    return router
