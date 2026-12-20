"""Liens de paiement, chaînes monétisées et publicités dans le bot (bloc 5)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import monet
from bot.campaigns import normalize_username, valid_channel
from bot.db_monet import ChannelRepo, PaymentLinkRepo

router = Router(name="monet")


class PayFlow(StatesGroup):
    amount = State()
    title = State()
    description = State()


async def send_payment_info(message: Message, repo: PaymentLinkRepo, link_id: int, bot_username: str) -> None:
    link = await repo.get(link_id)
    if link is None or link["status"] != "open":
        await message.answer("Ce lien de paiement n'est plus disponible.")
        return
    await message.answer(
        f"Demande de paiement\n\n{link['title']}\n{link['description']}\n\n"
        f"Montant : {link['amount_pro']} PRO",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Payer", callback_data=f"pay:{link_id}")]]))


def build_monet_router(links: PaymentLinkRepo, channels: ChannelRepo, admin_ids: frozenset[int],
                       bot_username: str) -> Router:
    # --- Liens de paiement ---
    @router.message(Command("paiement_creer"))
    async def pay_create(message: Message, state: FSMContext) -> None:
        await state.set_state(PayFlow.amount)
        await message.answer(f"Montant demandé en PRO (minimum {monet.MIN_PAYMENT_PRO}) :")

    @router.message(PayFlow.amount)
    async def pay_amount(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or int(text) < monet.MIN_PAYMENT_PRO:
            await message.answer(f"Saisis un nombre d'au moins {monet.MIN_PAYMENT_PRO}.")
            return
        await state.update_data(amount=int(text))
        await state.set_state(PayFlow.title)
        await message.answer(f"Titre (max {monet.TITLE_MAX} caractères) :")

    @router.message(PayFlow.title)
    async def pay_title(message: Message, state: FSMContext) -> None:
        title = (message.text or "").strip()
        if not 1 <= len(title) <= monet.TITLE_MAX:
            await message.answer(f"Titre entre 1 et {monet.TITLE_MAX} caractères.")
            return
        await state.update_data(title=title)
        await state.set_state(PayFlow.description)
        await message.answer(f"Description (max {monet.DESCRIPTION_MAX} caractères) :")

    @router.message(PayFlow.description)
    async def pay_description(message: Message, state: FSMContext) -> None:
        description = (message.text or "").strip()
        if not 1 <= len(description) <= monet.DESCRIPTION_MAX:
            await message.answer(f"Description entre 1 et {monet.DESCRIPTION_MAX} caractères.")
            return
        data = await state.get_data()
        await state.clear()
        error = monet.validate_payment(data["amount"], data["title"], description)
        if error:
            await message.answer(error)
            return
        link_id = await links.create(message.from_user.id, data["amount"], data["title"], description)
        await message.answer(
            f"Lien de paiement créé ({data['amount']} PRO) :\n"
            f"{monet.payment_link(bot_username, link_id)}")

    @router.message(Command("mes_paiements"))
    async def my_payments(message: Message) -> None:
        rows = await links.list_for_creator(message.from_user.id)
        if not rows:
            await message.answer("Tu n'as encore créé aucun lien de paiement.")
            return
        lines = ["Tes liens de paiement :"]
        for r in rows:
            lines.append(f"#{r['id']} · {r['title']} · {r['amount_pro']} PRO · "
                         f"{r['payments']} paiement(s) · {r['collected']} PRO encaissés · {r['status']}")
        await message.answer("\n".join(lines))

    @router.callback_query(F.data.startswith("pay:"))
    async def pay_link(query: CallbackQuery, bot: Bot) -> None:
        link_id = int(query.data.split(":")[1])
        status, link = await links.pay(link_id, query.from_user.id)
        texts = {
            "ok": f"Paiement effectué : {link and link['amount_pro']} PRO débités." if link else "Paiement effectué.",
            "not_found": "Ce lien n'est plus disponible.",
            "own": "Tu ne peux pas payer ton propre lien.",
            "already": "Tu as déjà payé ce lien.",
            "insufficient": "Solde insuffisant. Recharge avec /acheter_crypto ou /acheter_stars.",
        }
        await query.answer(texts[status], show_alert=True)
        if status == "ok" and link:
            try:
                await bot.send_message(link["creator_id"],
                                       f"Paiement reçu : +{link['amount_pro']} PRO pour « {link['title']} ».")
            except Exception:
                pass  # le créateur peut avoir bloqué le bot : le paiement reste valide

    # --- Chaînes monétisées ---
    @router.message(Command("monetiser"))
    async def monetise(message: Message, command: CommandObject, bot: Bot) -> None:
        if not command.args:
            await message.answer("Usage : /monetiser @mon_canal\nAjoute d'abord le bot comme administrateur du canal.")
            return
        username = normalize_username(command.args.strip())
        if not valid_channel(username):
            await message.answer("Identifiant de canal invalide.")
            return
        try:
            bot_member = await bot.get_chat_member(chat_id=username, user_id=bot.id)
            owner_member = await bot.get_chat_member(chat_id=username, user_id=message.from_user.id)
            chat = await bot.get_chat(username)
        except Exception:
            await message.answer("Impossible de vérifier ce canal. Vérifie que le bot en est administrateur.")
            return
        if bot_member.status not in {"administrator", "creator"} or not getattr(bot_member, "can_post_messages", False):
            await message.answer("Le bot doit être administrateur avec la permission de publier.")
            return
        if owner_member.status not in {"administrator", "creator"}:
            await message.answer("Tu dois être administrateur de ce canal.")
            return
        await channels.register(message.from_user.id, username, chat.title or username)
        await message.answer(f"Canal {username} enregistré. Tu seras rémunéré pour les publicités diffusées.")

    @router.message(Command("mes_chaines"))
    async def my_channels(message: Message) -> None:
        rows = await channels.list_for_owner(message.from_user.id)
        if not rows:
            await message.answer("Aucun canal monétisé. Utilise /monetiser @mon_canal.")
            return
        await message.answer("Tes canaux :\n" + "\n".join(f"#{r['id']} · {r['chat_ref']}" for r in rows))

    return router
