"""Navigation par boutons (Lot 1) : menu principal, sous-menus, Retour, Accueil, Actualiser.

Principe : chaque clic modifie le message existant (edit_text). Un nouveau message n'est envoyé
que si Telegram refuse la modification. Chaque action est reliée à une fonction réelle du bot.
"""
import logging
from dataclasses import dataclass
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import ledger
import referrals
import wallet
from handlers_bonus import CodeFlow
from handlers_campaigns import BotFlow, FollowersFlow
from handlers_monet import PayFlow
from flows import CryptoBuyFlow, GiftFlow, StarsBuyFlow

log = logging.getLogger("infinity.nav")

WELCOME = (
    "Bienvenue sur Infinity Booste 🚀\n\n"
    "Développez votre présence sur Telegram, participez aux missions, gérez vos campagnes "
    "et profitez des différentes possibilités offertes par la plateforme.\n\n"
    "Choisissez une rubrique pour commencer."
)


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def main_keyboard(is_admin: bool) -> InlineKeyboardMarkup:
    rows = [
        [_btn("💰 Mon portefeuille", "nav:wallet"), _btn("📊 Mes campagnes", "nav:campaigns")],
        [_btn("🎯 Missions disponibles", "nav:missions"), _btn("🎁 Bonus et récompenses", "nav:bonus")],
        [_btn("👥 Parrainage", "nav:referral"), _btn("📢 Mes chaînes", "nav:channels")],
        [_btn("💳 Paiements", "nav:payments"), _btn("⚙️ Mon compte", "nav:account")],
    ]
    if is_admin:
        rows.append([_btn("🛠 Administration", "nav:admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def nav_row(back: str | None, refresh: str | None) -> list[InlineKeyboardButton]:
    row: list[InlineKeyboardButton] = []
    if back:
        row.append(_btn("⬅️ Retour", f"nav:{back}"))
    row.append(_btn("🏠 Accueil", "nav:home"))
    if refresh:
        row.append(_btn("🔄 Actualiser", f"nav:{refresh}"))
    return row


async def show(query: CallbackQuery, text: str, keyboard: InlineKeyboardMarkup) -> None:
    """Modifie le message existant. Repli contrôlé si Telegram refuse la modification."""
    if query.message is None:
        return  # message inline : impossible à modifier, rien à afficher
    try:
        await query.message.edit_text(text, reply_markup=keyboard)
    except TelegramAPIError as exc:
        if "message is not modified" in str(exc):
            return  # clic répété : rien à changer
        log.warning("Modification impossible, nouveau message envoyé : %s", exc)
        await query.message.answer(text, reply_markup=keyboard)


@dataclass
class NavDeps:
    db: Any
    tasks: Any
    campaigns: Any
    links: Any
    channels: Any
    stats: Any
    settings: Any


def build_nav_router(deps: NavDeps) -> Router:
    router = Router(name="navigation")
    admin_ids = deps.settings.admin_ids

    def is_admin(user_id: int) -> bool:
        return user_id in admin_ids

    # ---- Sections -------------------------------------------------------------
    async def home(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        return WELCOME, main_keyboard(is_admin(uid))

    async def wallet_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        balance, gained, spent = await deps.db.wallet_summary(uid)
        text = wallet.format_summary(balance, gained, spent)
        if ledger.is_unlimited(uid):
            text += "\nSolde administrateur : illimité"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_btn("🧾 Historique", "nav:history")],
            nav_row(back="home", refresh="wallet"),
        ])
        return text, kb

    async def history_section(uid: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
        rows = await deps.db.history(uid, 10, page * 10)
        pager = []
        if page > 0:
            pager.append(_btn("⬅️ Plus récent", f"nav:history:{page - 1}"))
        if len(rows) == 10:
            pager.append(_btn("Plus ancien ➡️", f"nav:history:{page + 1}"))
        kb_rows = [pager] if pager else []
        kb_rows.append(nav_row(back="wallet", refresh=f"history:{page}"))
        return f"Historique · page {page + 1}\n\n" + wallet.format_history(rows), InlineKeyboardMarkup(inline_keyboard=kb_rows)

    async def campaigns_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        rows = await deps.campaigns.list_for_owner(uid)
        if rows:
            lines = ["Mes campagnes"] + [
                f"#{r['id']} · {r['title']} · {r['done']}/{r['quantity']} · {r['status']}" for r in rows]
            text = "\n".join(lines)
        else:
            text = "Mes campagnes\n\nTu n'as encore aucune campagne."
        kb_rows = [[_btn(f"#{r['id']} · {r['title'][:28]}", f"cmp:{r['id']}")] for r in rows]
        kb_rows += [
            [_btn("➕ Campagne d'abonnés", "nav:new_followers")],
            [_btn("➕ Promotion de bot", "nav:new_bot")],
            nav_row(back="home", refresh="campaigns"),
        ]
        kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
        return text, kb

    async def missions_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        active = await deps.tasks.get_active_tasks()
        buttons = [[_btn(f"{t['title']} · {t['reward_pro']} PRO", f"task:{t['id']}")] for t in active]
        text = "Missions disponibles" if active else "Missions disponibles\n\nAucune mission pour le moment."
        buttons.append(nav_row(back="home", refresh="missions"))
        return text, InlineKeyboardMarkup(inline_keyboard=buttons)

    async def bonus_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        rows = [
            [_btn("🚀 Créer un code bonus", "nav:new_code")],
            [_btn("🎁 Offrir des PRO", "nav:gift")],
            [_btn("🎁 Coffre mystère", "bonus:coffre")],
            [_btn("💎 Premier achat +25 %", "bonus:first")],
            nav_row(back="home", refresh="bonus"),
        ]
        text = ("Bonus et récompenses\n\n"
                "Vérifier un code : envoie /verifier_code CODE\n"
                "Offrir des PRO : envoie /offrir ID MONTANT")
        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    async def referral_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        link = referrals.referral_link(deps.settings.bot_username, uid)
        count = await deps.tasks.referrals_count(uid)
        text = (f"Parrainage\n\nTon lien : {link}\n"
                f"Filleuls : {count}\n"
                f"Tu reçois {referrals.DIRECT_REFERRAL_PRO} PRO par filleul, "
                f"plus {referrals.COMMISSION_PERCENT} % des missions validées de tes filleuls pendant un an.")
        return text, InlineKeyboardMarkup(inline_keyboard=[nav_row(back="home", refresh="referral")])

    async def channels_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        rows = await deps.channels.list_for_owner(uid)
        lines = ["Mes chaînes"]
        buttons = []
        for r in rows:
            lines.append(f"· {r['title'] or r['chat_ref']} — {r.get('status', 'connected')}")
            buttons.append([_btn(f"⚙️ {(r['title'] or r['chat_ref'])[:28]}", f"chn:{r['id']}")])
        if not rows:
            lines.append("Aucune chaîne connectée.")
        from channels_flow import add_channel_url
        buttons.append([InlineKeyboardButton(text="➕ Ajouter une chaîne",
                                             url=add_channel_url(deps.settings.bot_username))])
        buttons.append(nav_row(back="home", refresh="channels"))
        return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)

    async def payments_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        rows = await deps.links.list_for_creator(uid)
        lines = ["Paiements"]
        lines += [f"#{r['id']} · {r['title']} · {r['amount_pro']} PRO · {r['payments']} paiement(s)"
                  for r in rows] or ["Aucun lien de paiement."]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_btn("⭐ Acheter avec Telegram Stars", "nav:buy_stars")],
            [_btn("💎 Acheter avec Crypto Pay (USDT)", "nav:buy_crypto")],
            [_btn("➕ Créer un lien de paiement", "nav:new_pay")],
            nav_row(back="home", refresh="payments"),
        ])
        return "\n".join(lines), kb

    async def account_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        balance, _, _ = await deps.db.wallet_summary(uid)
        shown = "illimité" if ledger.is_unlimited(uid) else f"{balance} PRO"
        text = f"Mon compte\n\nIdentifiant Telegram : {uid}\nSolde : {shown}"
        return text, InlineKeyboardMarkup(inline_keyboard=[nav_row(back="home", refresh="account")])

    async def admin_section(uid: int) -> tuple[str, InlineKeyboardMarkup]:
        rows = [
            [_btn("🎯 Missions en attente", "adm:pending")],
            [_btn("📢 Campagnes", "adm:campaigns")],
            [_btn("📈 Statistiques", "nav:admin_stats")],
            [_btn("🧾 Journal", "adm:journal")],
            [_btn("👥 Utilisateurs", "adm2:users"), _btn("🎁 Codes bonus", "adm2:codes")],
            [_btn("💳 Paiements et chaînes", "adm2:pay"), _btn("📢 Campagnes par statut", "adm2:camp")],
            nav_row(back="home", refresh="admin"),
        ]
        return "Administration\n\nChoisis une rubrique.", InlineKeyboardMarkup(inline_keyboard=rows)

    sections = {
        "home": home,
        "wallet": wallet_section,
        "history": lambda uid: history_section(uid, 0),
        "campaigns": campaigns_section,
        "missions": missions_section,
        "bonus": bonus_section,
        "referral": referral_section,
        "channels": channels_section,
        "payments": payments_section,
        "account": account_section,
        "admin": admin_section,
    }

    # ---- Entrées -------------------------------------------------------------
    @router.message(Command("menu"))
    async def menu_command(message: Message) -> None:
        await message.answer(WELCOME, reply_markup=main_keyboard(is_admin(message.from_user.id)))

    @router.callback_query(F.data.startswith("nav:"))
    async def navigate(query: CallbackQuery, state: FSMContext) -> None:
        await query.answer()  # retire le chargement immédiatement : évite les doubles clics visibles
        action = query.data.split(":", 1)[1]
        uid = query.from_user.id
        try:
            if action == "admin_stats":
                if not is_admin(uid):
                    await query.answer("Accès refusé.", show_alert=True)
                    return
                text = "\n\n".join([await deps.stats.users(), await deps.stats.finance()])
                kb = InlineKeyboardMarkup(inline_keyboard=[nav_row(back="admin", refresh="admin_stats")])
                await show(query, text[:3900], kb)
                return
            if action == "admin" and not is_admin(uid):
                await query.answer("Accès refusé.", show_alert=True)
                return
            if action == "new_followers":
                await state.set_state(FollowersFlow.channel)
                await query.message.answer("Envoie le lien ou le @ de ton canal. Le bot doit en être administrateur.")
                return
            if action == "new_bot":
                await state.set_state(BotFlow.bot_ref)
                await query.message.answer("Envoie le @ de ton bot (il doit finir par « bot »).")
                return
            if action == "new_code":
                await state.set_state(CodeFlow.name)
                await query.message.answer("Choisis ton code bonus : 3 à 15 lettres majuscules ou chiffres.")
                return
            if action == "history" or action.startswith("history:"):
                page = int(action.split(":")[1]) if ":" in action else 0
                text, kb = await history_section(uid, page)
                await show(query, text, kb)
                return
            if action == "gift":
                await state.set_state(GiftFlow.recipient)
                await query.message.answer("Envoie l'identifiant du destinataire (il doit déjà utiliser le bot).")
                return
            if action == "buy_stars":
                await state.set_state(StarsBuyFlow.amount)
                await query.message.answer("Combien de Telegram Stars veux-tu utiliser ? (1 Star = 5 PRO)")
                return
            if action == "buy_crypto":
                await state.set_state(CryptoBuyFlow.amount)
                await query.message.answer("Combien de PRO veux-tu acheter ? (paiement en USDT)")
                return
            if action == "new_pay":
                await state.set_state(PayFlow.amount)
                await query.message.answer("Montant demandé en PRO (minimum 100) :")
                return
            section = sections.get(action)
            if section is None:
                await query.answer("Rubrique inconnue.", show_alert=True)
                return
            text, kb = await section(uid)
            await show(query, text, kb)
        except Exception:
            log.exception("Erreur de navigation (%s)", action)
            await query.answer("Action impossible pour le moment. Réessaie.", show_alert=True)

    return router
