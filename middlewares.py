"""Bloque l'accès des comptes suspendus à toutes les fonctions du bot (bloc 6)."""
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

SUSPENDED_TEXT = "Ton compte est suspendu. Contacte le support."


class SuspensionMiddleware(BaseMiddleware):
    def __init__(self, db, admin_ids: frozenset[int]) -> None:
        self.db = db
        self.admin_ids = admin_ids

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        user = getattr(event, "from_user", None)
        if user is not None and user.id not in self.admin_ids:
            suspended = await self.db.pool.fetchval(
                "SELECT COALESCE((SELECT suspended FROM infinity_users WHERE telegram_id = $1), FALSE)", user.id)
            if suspended:
                if isinstance(event, CallbackQuery):
                    await event.answer(SUSPENDED_TEXT, show_alert=True)
                elif isinstance(event, Message):
                    await event.answer(SUSPENDED_TEXT)
                return None
        return await handler(event, data)
