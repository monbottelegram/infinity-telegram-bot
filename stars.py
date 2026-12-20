"""Paiement en Telegram Stars (XTR). Aucun fournisseur externe requis."""
from aiogram import Bot, Router
from aiogram.types import LabeledPrice, Message, PreCheckoutQuery

from bot.db import Database
from bot.db_bonus import apply_first_purchase
from bot.pricing import stars_to_pro

router = Router(name="stars")
PAYLOAD_PREFIX = "stars"


def build_payload(telegram_id: int, stars: int, pro: int) -> str:
    return f"{PAYLOAD_PREFIX}:{telegram_id}:{stars}:{pro}"


def parse_payload(payload: str) -> tuple[int, int, int] | None:
    parts = payload.split(":")
    if len(parts) != 4 or parts[0] != PAYLOAD_PREFIX:
        return None
    try:
        return int(parts[1]), int(parts[2]), int(parts[3])
    except ValueError:
        return None


async def send_stars_invoice(bot: Bot, chat_id: int, telegram_id: int,
                             stars: int, pro_per_star: int) -> None:
    pro = stars_to_pro(stars, pro_per_star)
    await bot.send_invoice(
        chat_id=chat_id,
        title=f"{pro} PRO",
        description=f"Recharge de {pro} PRO pour {stars} Telegram Stars.",
        payload=build_payload(telegram_id, stars, pro),
        provider_token="",  # vide pour Telegram Stars
        currency="XTR",
        prices=[LabeledPrice(label=f"{pro} PRO", amount=stars)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery) -> None:
    # Valide la facture avant débit : payload reconnu et utilisateur cohérent.
    parsed = parse_payload(query.invoice_payload)
    ok = parsed is not None and parsed[0] == query.from_user.id
    await query.answer(ok=ok, error_message=None if ok else "Facture invalide, réessaie.")


def make_successful_payment_handler(db: Database, pro_per_star: int):
    @router.message(lambda m: m.successful_payment is not None)
    async def on_successful_payment(message: Message) -> None:
        payment = message.successful_payment
        parsed = parse_payload(payment.invoice_payload)
        if parsed is None:
            return
        telegram_id, stars, pro = parsed
        # L'identifiant Stars est unique : un doublon de notification ne recrédite rien.
        credited = await db.credit_once(
            telegram_id, pro, kind="stars_purchase",
            external_id=f"stars:{payment.telegram_payment_charge_id}",
        )
        if credited:
            bonus = await apply_first_purchase(db, telegram_id, pro)
            extra = f" Bonus premier achat : +{bonus} PRO." if bonus else ""
            await message.answer(f"Paiement confirmé : +{pro} PRO crédités ({stars} Stars).{extra}")
    return on_successful_payment
