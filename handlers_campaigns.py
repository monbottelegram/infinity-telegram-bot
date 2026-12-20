"""Parcours de création de campagnes dans le bot (bloc 3)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import campaigns
from bot.db_campaigns import CampaignRepo, InsufficientFunds

router = Router(name="campaigns")
CONFIRM_KB = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="Confirmer", callback_data="promo:yes"),
    InlineKeyboardButton(text="Annuler", callback_data="promo:no"),
]])


class FollowersFlow(StatesGroup):
    channel = State()
    quantity = State()
    confirm = State()


class BotFlow(StatesGroup):
    bot_ref = State()
    name = State()
    description = State()
    quantity = State()
    confirm = State()


def build_campaign_router(repo: CampaignRepo, min_stars_note: str = "") -> Router:
    @router.message(Command("acheter_abonnes"))
    async def followers_start(message: Message, state: FSMContext) -> None:
        await state.set_state(FollowersFlow.channel)
        await message.answer(
            "Envoie le lien ou le @ de ton canal. Le bot doit en être administrateur.\n"
            "Tu peux annuler à tout moment avec /cancel.")

    @router.message(FollowersFlow.channel)
    async def followers_channel(message: Message, state: FSMContext, bot: Bot) -> None:
        username = campaigns.normalize_username(message.text or "")
        if not campaigns.valid_channel(username):
            await message.answer("Identifiant de canal invalide. Exemple : @mon_canal")
            return
        try:
            member = await bot.get_chat_member(chat_id=username, user_id=bot.id)
        except Exception:
            await message.answer("Impossible de vérifier ce canal. Vérifie que le bot en est administrateur.")
            return
        if member.status not in {"administrator", "creator"}:
            await message.answer("Le bot doit être administrateur de ce canal.")
            return
        await state.update_data(channel=username)
        await state.set_state(FollowersFlow.quantity)
        await message.answer(f"Combien d'abonnés veux-tu ? Minimum {campaigns.MIN_QUANTITY}.")

    @router.message(FollowersFlow.quantity)
    async def followers_quantity(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit():
            await message.answer("Envoie un nombre entier.")
            return
        quantity = int(text)
        error = campaigns.validate_quantity("followers", quantity)
        if error:
            await message.answer(error)
            return
        data = await state.get_data()
        await state.update_data(quantity=quantity)
        await state.set_state(FollowersFlow.confirm)
        cost = campaigns.campaign_cost("followers", quantity)
        await message.answer(
            f"Campagne abonnés\nCanal : {data['channel']}\nAbonnés : {quantity}\n"
            f"Coût total : {cost} PRO (débités maintenant, remboursés en cas d'annulation pour la partie non réalisée).",
            reply_markup=CONFIRM_KB)

    @router.message(Command("propulser_bot"))
    async def bot_start(message: Message, state: FSMContext) -> None:
        await state.set_state(BotFlow.bot_ref)
        await message.answer("Envoie le @ de ton bot (il doit finir par « bot »).\n/cancel pour annuler.")

    @router.message(BotFlow.bot_ref)
    async def bot_ref(message: Message, state: FSMContext) -> None:
        username = campaigns.normalize_username(message.text or "")
        if not campaigns.valid_bot(username):
            await message.answer("Identifiant de bot invalide. Exemple : @mon_bot")
            return
        await state.update_data(bot_ref=username)
        await state.set_state(BotFlow.name)
        await message.answer("Nom affiché de ton bot :")

    @router.message(BotFlow.name)
    async def bot_name(message: Message, state: FSMContext) -> None:
        name = (message.text or "").strip()
        if not 2 <= len(name) <= 60:
            await message.answer("Le nom doit contenir entre 2 et 60 caractères.")
            return
        await state.update_data(name=name)
        await state.set_state(BotFlow.description)
        await message.answer("Description courte (ce que fait ton bot) :")

    @router.message(BotFlow.description)
    async def bot_description(message: Message, state: FSMContext) -> None:
        description = (message.text or "").strip()
        if not 5 <= len(description) <= 300:
            await message.answer("La description doit contenir entre 5 et 300 caractères.")
            return
        await state.update_data(description=description)
        await state.set_state(BotFlow.quantity)
        await message.answer(f"Combien de réalisations veux-tu ? Minimum {campaigns.MIN_QUANTITY}.")

    @router.message(BotFlow.quantity)
    async def bot_quantity(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit():
            await message.answer("Envoie un nombre entier.")
            return
        quantity = int(text)
        error = campaigns.validate_quantity("bot", quantity)
        if error:
            await message.answer(error)
            return
        data = await state.get_data()
        await state.update_data(quantity=quantity)
        await state.set_state(BotFlow.confirm)
        cost = campaigns.campaign_cost("bot", quantity)
        await message.answer(
            f"Campagne bot\nBot : {data['bot_ref']}\nNom : {data['name']}\n"
            f"Réalisations : {quantity}\nCoût total : {cost} PRO.\n"
            "Les réalisations sont validées avant d'être comptées.",
            reply_markup=CONFIRM_KB)

    @router.callback_query(F.data.in_({"promo:yes", "promo:no"}))
    async def promo_confirm(query: CallbackQuery, state: FSMContext) -> None:
        current = await state.get_state()
        data = await state.get_data()
        await state.clear()
        if query.data == "promo:no":
            await query.message.answer("Campagne annulée. Rien n'a été débité.")
            await query.answer()
            return
        try:
            if current == FollowersFlow.confirm.state:
                promo_id = await repo.create(query.from_user.id, "followers",
                                             f"https://t.me/{data['channel'][1:]}",
                                             f"Abonné à {data['channel']}", "", data["quantity"],
                                             data["channel"])
            elif current == BotFlow.confirm.state:
                promo_id = await repo.create(query.from_user.id, "bot",
                                             f"https://t.me/{data['bot_ref'][1:]}",
                                             data["name"], data["description"], data["quantity"], None)
            else:
                await query.answer("Session expirée, recommence.", show_alert=True)
                return
        except InsufficientFunds:
            await query.message.answer("Solde insuffisant. Recharge avec /acheter_crypto ou /acheter_stars.")
            await query.answer()
            return
        await query.message.answer(f"Campagne #{promo_id} créée.")
        await query.answer()

    @router.message(Command("cancel"))
    async def cancel_flow(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("Parcours annulé.")

    @router.message(Command("mes_campagnes"))
    async def my_campaigns(message: Message) -> None:
        rows = await repo.list_for_owner(message.from_user.id)
        if not rows:
            await message.answer("Tu n'as aucune campagne.")
            return
        lines = ["Tes campagnes :"]
        for r in rows:
            lines.append(f"#{r['id']} · {r['title']} · {r['done']}/{r['quantity']} · {r['status']} · {r['total_paid_pro']} PRO")
        lines.append("Annuler : /annuler_campagne <numéro>")
        await message.answer("\n".join(lines))

    @router.message(Command("annuler_campagne"))
    async def cancel_campaign(message: Message) -> None:
        args = (message.text or "").split()
        if len(args) != 2 or not args[1].isdigit():
            await message.answer("Usage : /annuler_campagne <numéro>")
            return
        refund = await repo.cancel(int(args[1]), message.from_user.id)
        if refund is None:
            await message.answer("Campagne introuvable ou déjà terminée.")
            return
        await message.answer(f"Campagne annulée. {refund} PRO remboursés (partie non exécutée).")

    return router
