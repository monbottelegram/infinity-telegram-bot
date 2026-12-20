"""Espace Bonus dans le bot (bloc 4) : premier achat, codes, transferts, coffre mystère."""
import secrets
import string

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from asyncpg import UniqueViolationError

from bot import bonus as rules
from bot.db_bonus import BonusRepo
from bot.db_campaigns import InsufficientFunds

router = Router(name="bonus")
CONFIRM_KB = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="Confirmer", callback_data="code:yes"),
    InlineKeyboardButton(text="Annuler", callback_data="code:no"),
]])


class CodeFlow(StatesGroup):
    name = State()
    days = State()
    beneficiaries = State()
    reward = State()
    confirm = State()


def _random_code(length: int = 8) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def send_code_info(message: Message, repo: BonusRepo, code: str) -> None:
    code_clean, error = rules.validate_code(code)
    if error:
        await message.answer(error)
        return
    info = await repo.code_info(code_clean)
    if info is None:
        await message.answer("Ce code n'existe pas ou n'est plus valide.")
        return
    remaining = int(info["max_beneficiaries"]) - int(info["claimed"])
    await message.answer(
        f"Code {code_clean}\nRécompense : {info['reward_pro']} PRO\n"
        f"Places restantes : {remaining}\n"
        f"Expire le : {info['expires_at']:%d/%m/%Y %H:%M} UTC",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Réclamer", callback_data=f"code:claim:{code_clean}")]]))


def build_bonus_router(repo: BonusRepo) -> Router:
    @router.message(Command("bonus"))
    async def bonus_menu(message: Message) -> None:
        rows = []
        if not await repo.has_purchased(message.from_user.id):
            rows.append([InlineKeyboardButton(text="Premier achat : +25 %", callback_data="bonus:first")])
        rows.append([InlineKeyboardButton(text="Coffre mystère", callback_data="bonus:coffre")])
        await message.answer(
            "Espace Bonus\n\n"
            "/creer_code : créer un code bonus\n"
            "/verifier_code <CODE> : réclamer un code\n"
            "/offrir <ID> <PRO> : envoyer des PRO (minimum 10)\n"
            "/mon_id : afficher ton identifiant",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    @router.callback_query(F.data == "bonus:first")
    async def first_purchase(query: CallbackQuery) -> None:
        if await repo.has_purchased(query.from_user.id):
            await query.answer("Ce bonus n'est plus disponible.", show_alert=True)
            return
        await query.message.answer(
            "Achète ton premier pack : 25 % de PRO supplémentaires sont ajoutés automatiquement.\n"
            "/acheter_stars <nombre> ou /acheter_crypto <PRO>")
        await query.answer()

    @router.message(Command("mon_id"))
    async def my_id(message: Message) -> None:
        await message.answer(f"Ton identifiant : {message.from_user.id}")

    @router.message(Command("verifier_code"))
    async def verify_code(message: Message, command: CommandObject) -> None:
        if not command.args:
            await message.answer("Usage : /verifier_code <CODE>")
            return
        await send_code_info(message, repo, command.args.strip())

    @router.callback_query(F.data.startswith("code:claim:"))
    async def claim(query: CallbackQuery) -> None:
        code = query.data.split(":", 2)[2]
        status, amount = await repo.claim(code, query.from_user.id)
        messages = {
            "ok": f"Code réclamé : +{amount} PRO crédités.",
            "not_found": "Ce code n'est plus disponible.",
            "own": "Tu ne peux pas réclamer ton propre code.",
            "already": "Tu as déjà réclamé ce code.",
        }
        await query.answer(messages[status], show_alert=True)

    @router.message(Command("creer_code"))
    async def create_start(message: Message, state: FSMContext) -> None:
        await state.set_state(CodeFlow.name)
        await message.answer(
            "Choisis ton code bonus : lettres majuscules et chiffres, de 3 à 15 caractères.\n"
            "Tu peux aussi le générer automatiquement.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Générer un code automatiquement", callback_data="code:gen")]]))

    @router.callback_query(F.data == "code:gen", CodeFlow.name)
    async def create_generate(query: CallbackQuery, state: FSMContext) -> None:
        for _ in range(10):
            candidate = _random_code()
            if await repo.code_available(candidate):
                await state.update_data(code=candidate)
                await state.set_state(CodeFlow.days)
                await query.message.answer(f"Code généré : {candidate}\nDurée de validité en jours (1 à 30) :")
                await query.answer()
                return
        await query.answer("Génération impossible, saisis ton code.", show_alert=True)

    @router.message(CodeFlow.name)
    async def create_name(message: Message, state: FSMContext) -> None:
        code, error = rules.validate_code(message.text or "")
        if error:
            await message.answer(error)
            return
        if not await repo.code_available(code):
            await message.answer("Ce code est déjà utilisé. Choisis-en un autre.")
            return
        await state.update_data(code=code)
        await state.set_state(CodeFlow.days)
        await message.answer("Durée de validité en jours (1 à 30) :")

    @router.message(CodeFlow.days)
    async def create_days(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or rules.validate_days(int(text)):
            await message.answer(rules.validate_days(int(text)) if text.isdigit() else "Saisis un nombre.")
            return
        await state.update_data(days=int(text))
        await state.set_state(CodeFlow.beneficiaries)
        await message.answer("Nombre maximal de bénéficiaires :")

    @router.message(CodeFlow.beneficiaries)
    async def create_beneficiaries(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or rules.validate_beneficiaries(int(text)):
            await message.answer("Saisis un nombre d'au moins 1.")
            return
        await state.update_data(beneficiaries=int(text))
        await state.set_state(CodeFlow.reward)
        await message.answer(f"Récompense par bénéficiaire en PRO (minimum {rules.CODE_MIN_REWARD}) :")

    @router.message(CodeFlow.reward)
    async def create_reward(message: Message, state: FSMContext) -> None:
        text = (message.text or "").strip()
        if not text.isdigit() or rules.validate_reward(int(text)):
            await message.answer(f"Saisis un nombre d'au moins {rules.CODE_MIN_REWARD}.")
            return
        data = await state.get_data()
        reward = int(text)
        await state.update_data(reward=reward)
        await state.set_state(CodeFlow.confirm)
        base = data["beneficiaries"] * reward
        total = rules.bonus_cost(data["beneficiaries"], reward)
        await message.answer(
            f"Code : {data['code']}\nValidité : {data['days']} jours\n"
            f"Bénéficiaires : {data['beneficiaries']}\nRécompense : {reward} PRO\n"
            f"Sous-total : {base} PRO\nFrais (2 %) : {total - base} PRO\n"
            f"Paiement : {total} PRO. Confirmation avant débit.",
            reply_markup=CONFIRM_KB)

    @router.callback_query(F.data.in_({"code:yes", "code:no"}), CodeFlow.confirm)
    async def create_confirm(query: CallbackQuery, state: FSMContext) -> None:
        data = await state.get_data()
        await state.clear()
        if query.data == "code:no":
            await query.message.answer("Création annulée. Rien n'a été débité.")
            await query.answer()
            return
        try:
            await repo.create_code(query.from_user.id, data["code"], data["days"],
                                   data["beneficiaries"], data["reward"])
        except InsufficientFunds:
            await query.message.answer("Solde insuffisant. Recharge avec /acheter_crypto ou /acheter_stars.")
        except UniqueViolationError:
            await query.message.answer("Ce code vient d'être pris. Recommence avec un autre nom.")
        else:
            await query.message.answer(f"Code {data['code']} créé et activé.")
        await query.answer()

    @router.message(Command("cancel_code"))
    async def create_cancel(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("Création annulée.")

    @router.message(Command("offrir"))
    async def gift(message: Message, command: CommandObject) -> None:
        parts = (command.args or "").split()
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            await message.answer("Usage : /offrir <ID du destinataire> <nombre de PRO>")
            return
        recipient, amount = int(parts[0]), int(parts[1])
        if amount < rules.GIFT_MIN_PRO:
            await message.answer(f"Minimum : {rules.GIFT_MIN_PRO} PRO.")
            return
        result = await repo.gift(message.from_user.id, recipient, amount)
        texts = {
            "ok": f"Transfert de {amount} PRO effectué.",
            "self": "Tu ne peux pas t'envoyer des PRO.",
            "insufficient": "Solde insuffisant.",
            "not_user": "Ce destinataire n'utilise pas encore le bot. Invite-le avec /parrainage.",
        }
        await message.answer(texts[result])

    @router.message(Command("coffre"))
    async def mystery(message: Message) -> None:
        invites, tasks, opened = await repo.mystery_status(message.from_user.id)
        if opened:
            await message.answer("Coffre déjà ouvert aujourd'hui. Il se réinitialise demain.")
            return
        text = (f"Coffre mystère du jour\nInvitations : {invites}/{rules.MYSTERY_MIN_INVITES}\n"
                f"Missions validées : {tasks}/{rules.MYSTERY_MIN_TASKS}")
        ready = invites >= rules.MYSTERY_MIN_INVITES and tasks >= rules.MYSTERY_MIN_TASKS
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Ouvrir le coffre", callback_data="mystery:open")]]) if ready else None
        await message.answer(text, reply_markup=keyboard)

    @router.callback_query(F.data.in_({"bonus:coffre", "mystery:open"}))
    async def mystery_callback(query: CallbackQuery) -> None:
        if query.data == "bonus:coffre":
            invites, tasks, opened = await repo.mystery_status(query.from_user.id)
            if opened:
                await query.message.answer("Coffre déjà ouvert aujourd'hui. Il se réinitialise demain.")
            else:
                ready = invites >= rules.MYSTERY_MIN_INVITES and tasks >= rules.MYSTERY_MIN_TASKS
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Ouvrir le coffre", callback_data="mystery:open")]]) if ready else None
                await query.message.answer(
                    f"Coffre mystère du jour\nInvitations : {invites}/{rules.MYSTERY_MIN_INVITES}\n"
                    f"Missions validées : {tasks}/{rules.MYSTERY_MIN_TASKS}", reply_markup=keyboard)
            await query.answer()
            return
        amount = await repo.open_mystery(query.from_user.id)
        if amount is None:
            await query.answer("Coffre indisponible : objectifs non atteints ou déjà ouvert.", show_alert=True)
            return
        await query.message.answer(f"Coffre ouvert : +{amount} PRO.")
        await query.answer()

    return router
