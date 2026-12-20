"""Diffusion (manuelle ou mensuelle) et rémunération des vues, vérifiée chaque heure (bloc 7).

Aucune suppression automatique : seule l'administrateur supprime une publicité.

IMPORTANT : fetch_views doit être branché sur une source de statistiques réellement disponible
dans Telegram. Tant qu'elle renvoie None, aucune vue n'est rémunérée.
"""
import asyncio
import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot import ledger
from bot.db_ads import AdRepo

log = logging.getLogger("infinity.ads")
INTERVAL_SECONDS = 3600


async def fetch_views(bot: Bot, chat_ref: str, message_id: int) -> int | None:
    """Nombre de vues d'une publication, ou None si la statistique n'est pas accessible."""
    return None


def _keyboard(ad: dict) -> InlineKeyboardMarkup | None:
    if ad.get("button_text") and ad.get("button_url"):
        return InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=ad["button_text"], url=ad["button_url"])]])
    return None


async def publish_ad(bot: Bot, repo: AdRepo, ad: dict) -> int:
    """Diffuse une publicité dans toutes les chaînes monétisées. Retourne le nombre de diffusions réussies."""
    markup = _keyboard(ad)
    posted = 0
    for channel in await repo.active_channels():
        try:
            if ad.get("image_file_id"):
                sent = await bot.send_photo(channel["chat_ref"], ad["image_file_id"],
                                            caption=ad["body"] or None, reply_markup=markup)
            else:
                sent = await bot.send_message(channel["chat_ref"], ad["body"], reply_markup=markup)
        except Exception:
            log.exception("Diffusion impossible dans %s", channel["chat_ref"])
            continue
        await repo.record_post(ad["id"], channel["id"], sent.message_id)
        posted += 1
    return posted


async def refresh_ad(bot: Bot, repo: AdRepo, ad: dict) -> None:
    """Met à jour les diffusions en cours après une modification de l'administrateur."""
    markup = _keyboard(ad)
    for post in await repo.live_posts(ad["id"]):
        try:
            if ad.get("image_file_id"):
                await bot.edit_message_caption(chat_id=post["chat_ref"], message_id=int(post["message_id"]),
                                               caption=ad["body"] or None, reply_markup=markup)
            else:
                await bot.edit_message_text(text=ad["body"], chat_id=post["chat_ref"],
                                            message_id=int(post["message_id"]), reply_markup=markup)
        except Exception:
            log.warning("Mise à jour impossible du message %s", post["message_id"])


async def delete_ad(bot: Bot, repo: AdRepo, ad_id: int) -> int:
    """Supprime toutes les diffusions en cours. Les vues déjà rémunérées restent acquises."""
    count = 0
    for post in await repo.live_posts(ad_id):
        try:
            await bot.delete_message(post["chat_ref"], int(post["message_id"]))
        except Exception:
            log.warning("Suppression impossible du message %s", post["message_id"])
        count += 1
    await repo.mark_posts_deleted(ad_id)
    await repo.set_status(ad_id, "deleted")
    return count


async def run_forever(bot: Bot, db) -> None:
    repo = AdRepo(db)
    while True:
        try:
            today = ledger.today_douala()
            month = today.strftime("%Y-%m")
            for due in await repo.due_ads(today.day):
                if await repo.claim_run(int(due["id"]), month):
                    ad = await repo.get(int(due["id"]))
                    await publish_ad(bot, repo, ad)
            for post in await repo.posts_to_credit():
                views = await fetch_views(bot, post["chat_ref"], int(post["message_id"]))
                if views is not None:
                    await repo.credit_post_views(int(post["id"]), views)
        except Exception:  # la tâche ne doit jamais s'arrêter
            log.exception("Erreur dans le cycle des publicités")
        await asyncio.sleep(INTERVAL_SECONDS)
