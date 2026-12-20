"""Missions (bloc 2). Vérification d'abonnement via l'API Telegram ; les promotions sont validées à la main."""
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

SUBSCRIBED_STATUSES = {"member", "administrator", "creator"}


async def is_subscribed(bot: Bot, chat_ref: str, user_id: int) -> bool:
    """Vrai si l'utilisateur est membre du canal. Le bot doit être administrateur du canal."""
    try:
        member = await bot.get_chat_member(chat_id=chat_ref, user_id=user_id)
    except TelegramAPIError:
        return False
    return member.status in SUBSCRIBED_STATUSES
