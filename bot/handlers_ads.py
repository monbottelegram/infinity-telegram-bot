"""Gestion des publicités par l'administrateur dans le bot (bloc 7)."""
from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from bot import ads_worker
from bot.db_ads import AdRepo

router = Router(name="ads")


DAY_PROMPT = "Jour du mois de diffusion automatique (1 à 28), ou « non » pour une publication manuelle seulement :"


class AdFlow(StatesGroup):
    title = State()
    body = State()
    image = State()
    button_text = State()
    button_url = State()
    day = State()


def build_ads_router(repo: AdRepo, admin_ids: frozenset[int]) -> Router:
    def admin_only(message: Message) -> bool:
        return message.from_user.id in admin_ids

    @router.message(Command("pub_creer"))
    async def create_start(message: Message, state: FSMContext) -> None:
        if not admin_only(message):
            return
        await state.set_state(AdFlow.title)
        await message.answer("Titre interne de la publicité :")

    @router.message(AdFlow.title)
    async def create_title(message: Message, state: FSMContext) -> None:
        await state.update_data(title=(message.text or "").strip()[:80])
        await state.set_state(AdFlow.body)
        await message.answer("Texte de la publicité (envoie « non » s'il n'y en a pas, si tu mets une image) :")

    @router.message(AdFlow.body)
    async def create_body(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        await state.update_data(body="" if text.lower() == "non" else text)
        await state.set_state(AdFlow.image)
        await message.answer("Envoie l'image de la publicité, ou « non » pour un message texte seul :")

    @router.message(AdFlow.image)
    async def create_image(message: Message, state: FSMContext) -> None:
        if message.photo:
            await state.update_data(image=message.photo[-1].file_id)
        elif (message.text or "").strip().lower() == "non":
            await state.update_data(image=None)
        else:
            await message.answer("Envoie une photo, ou « non ».")
            return
        await state.set_state(AdFlow.button_text)
        await message.answer("Texte du bouton en ligne, ou « non » pour aucun bouton :")

    @router.message(AdFlow.button_text)
    async def create_button_text(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if text.lower() == "non":
            await state.update_data(button_text=None, button_url=None)
            await state.set_state(AdFlow.day)
            await message.answer(DAY_PROMPT)
            return
        await state.update_data(button_text=text[:40])
        await state.set_state(AdFlow.button_url)
        await message.answer("Lien du bouton (https://...) :")

    @router.message(AdFlow.button_url)
    async def create_button_url(message: Message, state: FSMContext) -> None:
        url = (message.text or "").strip()
        if not url.startswith("https://"):
            await message.answer("Le lien doit commencer par https://")
            return
        await state.update_data(button_url=url)
        await state.set_state(AdFlow.day)
        await message.answer(DAY_PROMPT)

    @router.message(AdFlow.day)
    async def create_day(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if text.lower() == "non":
            day = None
        elif text.isdigit() and 1 <= int(text) <= 28:
            day = int(text)
        else:
            await message.answer("Saisis un jour entre 1 et 28, ou « non ».")
            return
        data = await state.get_data()
        await state.clear()
        if not data.get("body") and not data.get("image"):
            await message.answer("Une publicité doit avoir un texte ou une image. Recommence avec /pub_creer.")
            return
        ad_id = await repo.create(data["title"], data.get("body", ""), data.get("image"),
                                  data.get("button_text"), data.get("button_url"), day)
        planning = (f"Diffusion automatique le {day} de chaque mois." if day
                    else "Pas de diffusion automatique : publication manuelle uniquement.")
        await message.answer(f"Publicité #{ad_id} créée. {planning}\nPublier maintenant : /pub_publier {ad_id}")

    @router.message(Command("pub_liste"))
    async def list_ads(message: Message) -> None:
        if not admin_only(message):
            return
        rows = await repo.list()
        if not rows:
            await message.answer("Aucune publicité.")
            return
        await message.answer("Publicités :\n" + "\n".join(
            f"#{r['id']} · {r['title']} · jour {r['schedule_day'] or 'manuel'} · {r['status']}" for r in rows))

    @router.message(Command("pub_publier"))
    async def publish_now(message: Message, command: CommandObject, bot: Bot) -> None:
        if not admin_only(message) or not (command.args or "").strip().isdigit():
            return
        ad = await repo.get(int(command.args.strip()))
        if ad is None or ad["status"] != "active":
            await message.answer("Publicité introuvable ou inactive.")
            return
        count = await ads_worker.publish_ad(bot, repo, ad)
        await message.answer(f"Publicité diffusée dans {count} chaîne(s).")

    @router.message(Command("pub_modifier"))
    async def modify(message: Message, command: CommandObject, bot: Bot) -> None:
        if not admin_only(message):
            return
        parts = (command.args or "").split(maxsplit=2)
        usage = ("Usage : /pub_modifier <ID> titre|texte|jour <valeur>\n"
                 "ou /pub_modifier <ID> bouton <Texte>|<https://lien>  (ou « aucun »)")
        if len(parts) < 3 or not parts[0].isdigit():
            await message.answer(usage)
            return
        ad_id, field, value = int(parts[0]), parts[1].lower(), parts[2].strip()
        if field == "bouton":
            if value.lower() == "aucun":
                ok = await repo.update_button(ad_id, None, None)
            else:
                text, _, url = value.partition("|")
                if not url.startswith("https://") or not text.strip():
                    await message.answer(usage)
                    return
                ok = await repo.update_button(ad_id, text.strip()[:40], url.strip())
        elif field == "jour":
            if value.lower() == "non":
                ok = await repo.update(ad_id, "jour", None)
            elif value.isdigit() and 1 <= int(value) <= 28:
                ok = await repo.update(ad_id, "jour", int(value))
            else:
                await message.answer("Le jour doit être entre 1 et 28, ou « non ».")
                return
        elif field in {"titre", "texte"}:
            ok = await repo.update(ad_id, field, value)
        else:
            await message.answer(usage)
            return
        if not ok:
            await message.answer("Publicité introuvable.")
            return
        ad = await repo.get(ad_id)
        await ads_worker.refresh_ad(bot, repo, ad)
        await message.answer("Publicité modifiée. Les diffusions en cours ont été mises à jour.")

    @router.message(Command("pub_pause"))
    async def pause(message: Message, command: CommandObject) -> None:
        if admin_only(message) and (command.args or "").strip().isdigit():
            ok = await repo.set_status(int(command.args), "paused")
            await message.answer("Publicité suspendue pour les prochaines diffusions." if ok else "Introuvable.")

    @router.message(Command("pub_reprendre"))
    async def resume(message: Message, command: CommandObject) -> None:
        if admin_only(message) and (command.args or "").strip().isdigit():
            ok = await repo.set_status(int(command.args), "active")
            await message.answer("Publicité reprise." if ok else "Introuvable.")

    @router.message(Command("pub_supprimer"))
    async def delete(message: Message, command: CommandObject, bot: Bot) -> None:
        if not admin_only(message) or not (command.args or "").strip().isdigit():
            return
        count = await ads_worker.delete_ad(bot, repo, int(command.args))
        await message.answer(f"Publicité supprimée de {count} chaîne(s). Les vues déjà rémunérées restent acquises.")

    return router
