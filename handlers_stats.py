"""Commandes de statistiques réservées à l'administrateur (bloc 7)."""
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.db_stats import StatsRepo

router = Router(name="stats")


def build_stats_router(stats: StatsRepo, admin_ids: frozenset[int]) -> Router:
    sections = {
        "stats": None,
        "stats_utilisateurs": "users",
        "stats_finance": "finance",
        "stats_campagnes": "campaigns",
        "stats_missions": "missions",
        "stats_bonus": "bonus",
        "stats_chaines": "payment_links_and_channels",
    }

    async def render(name: str) -> str:
        if name == "stats":
            return "\n\n".join([
                await stats.users(),
                await stats.finance(),
                await stats.payment_links_and_channels(),
            ])
        return await getattr(stats, sections[name])()

    for command in sections:
        @router.message(Command(command))
        async def handler(message: Message, _cmd=command) -> None:
            if message.from_user.id not in admin_ids:
                return
            text = await render(_cmd)
            for start in range(0, len(text), 3900):  # limite Telegram : 4096 caractères
                await message.answer(text[start:start + 3900])

    @router.message(Command("stats_7j"))
    async def days(message: Message) -> None:
        if message.from_user.id in admin_ids:
            await message.answer(await stats.last_days(7))

    return router
