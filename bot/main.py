"""Point d'entrée : bot Telegram (polling) + serveur HTTP (webhook Crypto Pay, santé)."""
import asyncio
import logging

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiohttp import web

from bot import missions, referrals, wallet
from bot.db import Database
from bot.db_tasks import TaskRepo
from bot.db_campaigns import CampaignRepo
from bot.db_bonus import BonusRepo
from bot.handlers_bonus import build_bonus_router, send_code_info
from bot.db_monet import ChannelRepo, PaymentLinkRepo
from bot.handlers_monet import build_monet_router, send_payment_info
from bot import ads_worker
from bot.db_ads import AdRepo
from bot.handlers_ads import build_ads_router
from bot.db_stats import StatsRepo
from bot.handlers_stats import build_stats_router
from bot.db_admin import AdminRepo
from bot.handlers_admin import build_admin_router
from bot.middlewares import SuspensionMiddleware
from bot.handlers_campaigns import build_campaign_router
from bot.payments import cryptopay, stars
from bot.payments.stars import router as stars_router
from bot.config import load_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("infinity")

main_router = Router(name="main")


def build_main_router(settings, db: Database, tasks: TaskRepo, bonus: BonusRepo,
                      links: PaymentLinkRepo) -> Router:
    @main_router.message(CommandStart())
    async def start(message: Message, command: CommandObject, bot: Bot) -> None:
        user_id = message.from_user.id
        welcome_amount = await AdminRepo(db).setting_int("welcome_bonus_pro", settings.welcome_bonus_pro)
        welcomed = await db.credit_once(user_id, welcome_amount, "welcome_bonus",
                                        f"welcome:{user_id}")
        if welcomed:
            referrer = referrals.parse_referrer_id(command.args)
            if referrer is not None:
                await tasks.register_referral(user_id, referrer, referrals.DIRECT_REFERRAL_PRO)
        if command.args and command.args.startswith("pay_") and command.args[4:].isdigit():
            await send_payment_info(message, links, int(command.args[4:]), settings.bot_username)
            return
        if command.args and command.args.startswith("c_"):
            await send_code_info(message, bonus, command.args[2:])
            return
        intro = (f"Bienvenue sur Infinity Booste. Tu reçois {welcome_amount} PRO de bienvenue.\n\n"
                 if welcomed else "Bienvenue sur Infinity Booste.\n\n")
        await message.answer(
            intro +
            "/portefeuille : solde et totaux\n"
            "/historique : dernières opérations\n"
            "/missions : gagner des PRO\n"
            "/acheter_abonnes : campagne d'abonnés\n"
            "/propulser_bot : promouvoir ton bot\n"
            "/mes_campagnes : suivre tes campagnes\n"
            "/bonus : espace Bonus (codes, transferts, coffre)\n"
            "/paiement_creer : demander un paiement en PRO\n"
            "/monetiser @canal : monétiser un canal\n"
            "/parrainage : ton lien d'invitation\n"
            "/acheter_stars <nombre> : recharger avec Telegram Stars\n"
            "/acheter_crypto <PRO> : recharger avec Crypto Pay (USDT)"
        )

    @main_router.message(Command("portefeuille"))
    async def portfolio(message: Message) -> None:
        balance, gained, spent = await db.wallet_summary(message.from_user.id)
        await message.answer(wallet.format_summary(balance, gained, spent))

    @main_router.message(Command("historique"))
    async def history(message: Message) -> None:
        await message.answer(wallet.format_history(await db.history(message.from_user.id)))

    @main_router.message(Command("parrainage"))
    async def referral(message: Message) -> None:
        link = referrals.referral_link(settings.bot_username, message.from_user.id)
        count = await tasks.referrals_count(message.from_user.id)
        await message.answer(
            f"Ton lien d'invitation :\n{link}\n\n"
            f"Filleuls : {count}\n"
            f"Tu reçois {referrals.DIRECT_REFERRAL_PRO} PRO par filleul, "
            f"plus {referrals.COMMISSION_PERCENT} % des récompenses de missions de tes filleuls pendant un an."
        )

    @main_router.message(Command("missions"))
    async def list_missions(message: Message) -> None:
        active = await tasks.get_active_tasks()
        if not active:
            await message.answer("Aucune mission disponible pour le moment.")
            return
        rows = [[InlineKeyboardButton(text=f"{t['title']} · {t['reward_pro']} PRO",
                                      callback_data=f"task:{t['id']}")] for t in active]
        await message.answer("Missions disponibles :", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    @main_router.callback_query(F.data.startswith("task:"))
    async def show_task(query: CallbackQuery) -> None:
        task = await tasks.get_task(int(query.data.split(":")[1]))
        if not task or not task["active"]:
            await query.answer("Mission indisponible.", show_alert=True)
            return
        status = await tasks.task_status(task["id"], query.from_user.id)
        if status == "approved":
            await query.answer("Mission déjà validée.", show_alert=True)
            return
        if status == "pending":
            await query.answer("Ta participation est en attente de validation.", show_alert=True)
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Ouvrir", url=task["target_url"])],
            [InlineKeyboardButton(text="Vérifier ma participation", callback_data=f"check:{task['id']}")],
        ])
        await query.message.answer(
            f"{task['title']}\nRécompense : {task['reward_pro']} PRO", reply_markup=keyboard)
        await query.answer()

    @main_router.callback_query(F.data.startswith("check:"))
    async def check_task(query: CallbackQuery, bot: Bot) -> None:
        task = await tasks.get_task(int(query.data.split(":")[1]))
        if not task or not task["active"]:
            await query.answer("Mission indisponible.", show_alert=True)
            return
        user_id = query.from_user.id
        if task["kind"] == "subscribe":
            if not task["chat_ref"] or not await missions.is_subscribed(bot, task["chat_ref"], user_id):
                await query.answer("Abonnement non détecté. Rejoins le canal puis réessaie.", show_alert=True)
                return
            credited = await tasks.approve_task(task, user_id)
            text = (f"Mission validée : +{task['reward_pro']} PRO." if credited
                    else "Mission non validable (campagne terminée, annulée ou déjà faite).")
        else:
            created = await tasks.record_pending(task["id"], user_id)
            text = ("Participation envoyée à la validation." if created
                    else "Participation déjà enregistrée.")
        await query.answer(text, show_alert=True)

    @main_router.message(Command("acheter_stars"))
    async def buy_stars(message: Message, bot: Bot) -> None:
        args = (message.text or "").split()
        if len(args) != 2 or not args[1].isdigit():
            await message.answer("Usage : /acheter_stars <nombre de Stars>")
            return
        amount = int(args[1])
        if amount < settings.min_stars:
            await message.answer(f"Minimum : {settings.min_stars} Stars.")
            return
        await stars.send_stars_invoice(bot, message.chat.id, message.from_user.id,
                                       amount, settings.pro_per_star)

    @main_router.message(Command("acheter_crypto"))
    async def buy_crypto(message: Message, session: aiohttp.ClientSession) -> None:
        args = (message.text or "").split()
        if len(args) != 2 or not args[1].isdigit():
            await message.answer("Usage : /acheter_crypto <nombre de PRO>")
            return
        pro = int(args[1])
        if pro < settings.min_pro_crypto:
            await message.answer(f"Minimum : {settings.min_pro_crypto} PRO.")
            return
        try:
            url = await cryptopay.create_invoice(
                session, settings.cryptopay_token, settings.cryptopay_testnet,
                message.from_user.id, pro, settings.pro_per_usd,
            )
        except RuntimeError as exc:
            log.error("Création de facture échouée : %s", exc)
            await message.answer("Paiement indisponible pour le moment. Réessaie plus tard.")
            return
        await message.answer(f"Paie ta facture de {pro} PRO ici : {url}\nLes PRO seront crédités automatiquement.")

    return main_router


async def run() -> None:
    settings = load_settings()
    db = Database(settings.database_url)
    await db.connect()
    await db.init_schema()
    tasks = TaskRepo(db)
    campaigns_repo = CampaignRepo(db)
    bonus_repo = BonusRepo(db)
    links_repo = PaymentLinkRepo(db)
    channels_repo = ChannelRepo(db)

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(build_main_router(settings, db, tasks, bonus_repo, links_repo))
    dp.include_router(build_campaign_router(campaigns_repo))
    dp.include_router(build_bonus_router(bonus_repo))
    dp.include_router(build_admin_router(AdminRepo(db), tasks, campaigns_repo, settings.admin_ids))
    suspension = SuspensionMiddleware(db, settings.admin_ids)
    dp.message.outer_middleware(suspension)
    dp.callback_query.outer_middleware(suspension)
    dp.include_router(build_ads_router(AdRepo(db), settings.admin_ids))
    dp.include_router(build_stats_router(StatsRepo(db), settings.admin_ids))
    dp.include_router(build_monet_router(links_repo, channels_repo, settings.admin_ids, settings.bot_username))
    dp.include_router(stars_router)
    stars.make_successful_payment_handler(db, settings.pro_per_star)

    worker = asyncio.create_task(ads_worker.run_forever(bot, db))
    session = aiohttp.ClientSession()
    dp.workflow_data.update({"session": session, "db": db})

    app = web.Application()
    app.router.add_post(settings.cryptopay_webhook_path,
                        cryptopay.make_webhook_handler(settings.cryptopay_token, db))
    app.router.add_get("/health", lambda _: web.Response(text="ok"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", settings.port).start()
    log.info("Serveur HTTP sur le port %s", settings.port)

    try:
        await dp.start_polling(bot)
    finally:
        worker.cancel()
        await session.close()
        await runner.cleanup()
        await db.close()


if __name__ == "__main__":
    asyncio.run(run())
