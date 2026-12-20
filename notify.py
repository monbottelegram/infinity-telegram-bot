"""Notifications Telegram vers les utilisateurs (Lot 2). Un échec d'envoi n'interrompt jamais le bot."""
import logging

log = logging.getLogger("infinity.notify")


async def notify(bot, telegram_id: int, text: str) -> bool:
    try:
        await bot.send_message(telegram_id, text)
        return True
    except Exception:
        log.info("Notification non remise à %s (bot bloqué ou inaccessible)", telegram_id)
        return False
