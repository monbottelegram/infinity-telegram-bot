"""Parcours conversationnels du Lot 2 : preuve de mission, cadeau, achat de PRO, détail et annulation de campagne."""
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from asyncpg import UniqueViolationError

import bonus as rules
import cryptopay
import stars
from notify import notify
from proof import bot_username_from_url, verify_bot_proof

log = logging.getLogger("infinity.flows")


class ProofFlow(StatesGroup):
    waiting = State()


class GiftFlow(StatesGroup):
    recipient = State()
    amount = State()
    confirm = State()


class StarsBuyFlow(StatesGroup):
    amount = State()


class CryptoBuyFlow(StatesGroup):
    amount = State()


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def build_flows_router(bonus_repo, tasks, campaigns, db, settings) -> Router:
    router = Router(name="flows")

    # ---- Preuve de mission (promotion de bot) ----
    @router.message(ProofFlow.waiting)
    async def proof_received(message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        task = await tasks.get_task(int(data["task_id"]))
        if task is None or not task["active"] or task["kind"] != "promote":
            await state.clear()
            await message.answer("Cette mission n'est plus disponible.")
            return
        result = verify_bot_proof(message, bot_username_from_url(task["target_url"]))
        if not result.ok:
            await message.answer(f"Preuve refusée : {result.reason}\nTu peux réessayer ou envoyer /cancel.")
            return
        try:
            created = await tasks.record_pending(task["id"], message.from_user.id, result.ref)
        except UniqueViolationError:
            await state.clear()
            await message.answer("Cette preuve a déjà été utilisée. Une preuve ne peut servir qu'une fois.")
            return
        await state.clear()
        if created:
            await message.answer("Preuve reçue. Elle sera examinée par l'administrateur, tu seras notifié du résultat.")
        else:
            await message.answer("Tu as déjà soumis une preuve pour cette mission.")

    @router.callback_query(F.data.startswith("cmp:"))
    async def campaign_detail(query: CallbackQuery) -> None:
        await query.answer()
        promo = await campaigns.get_for_owner(int(query.data.split(":")[1]), query.from_user.id)
        if promo is None:
            await query.message.answer("Campagne introuvable.")
            return
        consumed = int(promo["done"]) * int(promo["unit_cost_pro"])
        remaining = max(0, int(promo["total_paid_pro"]) - consumed) if promo["status"] == "active" else 0
        text = (f"Campagne #{promo['id']}\n{promo['title']}\n"
                f"Type : {'abonnés' if promo['kind'] == 'followers' else 'promotion de bot'}\n"
                f"Destination : {promo['target_url']}\n"
                f"Progression : {promo['done']}/{promo['quantity']}\n"
                f"Montant engagé : {promo['total_paid_pro']} PRO\n"
                f"Montant consommé : {consumed} PRO\nMontant restant : {remaining} PRO\n"
                f"Statut : {promo['status']}\nCréée le : {promo['created_at']:%d/%m/%Y %H:%M}")
        rows = []
        if promo["status"] == "active":
            rows.append([_btn("❌ Annuler et rembourser", f"cmp_cancel:{promo['id']}")])
        rows.append([_btn("⬅️ Retour", "nav:campaigns"), _btn("🏠 Accueil", "nav:home")])
        await query.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    @router.callback_query(F.data.startswith("cmp_cancel:"))
    async def campaign_cancel_ask(query: CallbackQuery) -> None:
        await query.answer()
        promo_id = query.data.split(":")[1]
        await query.message.answer(
            "Annuler cette campagne ? La partie non réalisée sera remboursée une seule fois.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                _btn("Confirmer", f"cmp_ok:{promo_id}"), _btn("Garder", "nav:campaigns")]]))

    @router.callback_query(F.data.startswith("cmp_ok:"))
    async def campaign_cancel_do(query: CallbackQuery, bot: Bot) -> None:
        await query.answer()
        promo_id = int(query.data.split(":")[1])
        refund = await campaigns.cancel(promo_id, query.from_user.id)
        if refund is None:
            await query.message.answer("Campagne introuvable ou déjà terminée. Aucun remboursement effectué.")
            return
        await query.message.answer(f"Campagne #{promo_id} annulée. Remboursement : {refund} PRO.")
        await notify(bot, query.from_user.id, f"Campagne #{promo_id} annulée. {refund} PRO remboursés.")

    # ---- Cadeau : destinataire, montant, récapitulatif, confirmation ----
    @router.message(GiftFlow.recipient)
    async def gift_recipient(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit():
            await message.answer("Envoie l'identifiant numérique du destinataire (voir /mon_id chez lui).")
            return
        recipient = int(text)
        if recipient == message.from_user.id:
            await message.answer("Tu ne peux pas t'envoyer des PRO.")
            return
        exists = await db.pool.fetchval("SELECT EXISTS(SELECT 1 FROM infinity_users WHERE telegram_id = $1)", recipient)
        if not exists:
            await message.answer("Ce destinataire n'utilise pas encore le bot. Il doit d'abord ouvrir Infinity Booste.")
            return
        await state.update_data(recipient=recipient)
        await state.set_state(GiftFlow.amount)
        await message.answer(f"Montant en PRO (minimum {rules.GIFT_MIN_PRO}) :")

    @router.message(GiftFlow.amount)
    async def gift_amount(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or int(text) < rules.GIFT_MIN_PRO:
            await message.answer(f"Saisis un nombre d'au moins {rules.GIFT_MIN_PRO}.")
            return
        data = await state.get_data()
        amount = int(text)
        await state.update_data(amount=amount)
        await state.set_state(GiftFlow.confirm)
        await message.answer(
            f"Récapitulatif\nDestinataire : {data['recipient']}\nMontant : {amount} PRO\n"
            "Le montant est débité de ton solde immédiatement.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                _btn("Confirmer", "gift:yes"), _btn("Annuler", "gift:no")]]))

    @router.callback_query(F.data.in_({"gift:yes", "gift:no"}), GiftFlow.confirm)
    async def gift_confirm(query: CallbackQuery, state: FSMContext, bot: Bot) -> None:
        await query.answer()
        data = await state.get_data()
        await state.clear()
        if query.data == "gift:no":
            await query.message.answer("Transfert annulé. Rien n'a été débité.")
            return
        result = await bonus_repo.gift(query.from_user.id, int(data["recipient"]), int(data["amount"]))
        texts = {
            "ok": f"Transfert de {data['amount']} PRO effectué.",
            "self": "Tu ne peux pas t'envoyer des PRO.",
            "insufficient": "Solde insuffisant. Aucun transfert effectué.",
            "not_user": "Destinataire introuvable.",
        }
        await query.message.answer(texts[result])
        if result == "ok":
            await notify(bot, int(data["recipient"]), f"Tu as reçu {data['amount']} PRO de la part d'un autre utilisateur.")

    # ---- Achat de PRO depuis le menu paiements ----
    @router.message(StarsBuyFlow.amount)
    async def stars_amount(message: Message, state: FSMContext, bot: Bot) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or int(text) < settings.min_stars:
            await message.answer(f"Saisis un nombre de Stars d'au moins {settings.min_stars}.")
            return
        await state.clear()
        await stars.send_stars_invoice(bot, message.chat.id, message.from_user.id,
                                       int(text), settings.pro_per_star)

    @router.message(CryptoBuyFlow.amount)
    async def crypto_amount(message: Message, state: FSMContext, session=None) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or int(text) < settings.min_pro_crypto:
            await message.answer(f"Saisis un nombre de PRO d'au moins {settings.min_pro_crypto}.")
            return
        await state.clear()
        try:
            url = await cryptopay.create_invoice(session, settings.cryptopay_token, settings.cryptopay_testnet,
                                                 message.from_user.id, int(text), settings.pro_per_usd)
        except RuntimeError:
            await message.answer("Paiement indisponible pour le moment. Réessaie plus tard.")
            return
        await message.answer(f"Paie ta facture de {text} PRO ici : {url}\nLes PRO seront crédités automatiquement.")

    return router
