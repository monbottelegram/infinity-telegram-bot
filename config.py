"""Configuration centralisée, lue depuis les variables d'environnement."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    cryptopay_token: str
    cryptopay_testnet: bool
    cryptopay_webhook_path: str
    port: int
    pro_per_star: int
    pro_per_usd: int
    min_stars: int
    min_pro_crypto: int
    welcome_bonus_pro: int
    bot_username: str
    admin_ids: frozenset


def load_settings() -> Settings:
    settings = Settings(
        bot_token=os.getenv("BOT_TOKEN", ""),
        database_url=os.getenv("DATABASE_URL", ""),
        cryptopay_token=os.getenv("CRYPTOPAY_TOKEN", ""),
        cryptopay_testnet=os.getenv("CRYPTOPAY_TESTNET", "false").lower() == "true",
        cryptopay_webhook_path=os.getenv("CRYPTOPAY_WEBHOOK_PATH", "/cryptopay/webhook"),
        port=_int("PORT", 8080),
        pro_per_star=_int("PRO_PER_STAR", 5),
        pro_per_usd=_int("PRO_PER_USD", 400),
        min_stars=_int("MIN_STARS", 50),
        min_pro_crypto=_int("MIN_PRO_CRYPTO", 100),
        welcome_bonus_pro=_int("WELCOME_BONUS_PRO", 30),
        bot_username=os.getenv("BOT_USERNAME", "Infinity_Booste_bot"),
        admin_ids=frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()),
    )
    missing = [k for k, v in {"BOT_TOKEN": settings.bot_token,
                              "DATABASE_URL": settings.database_url}.items() if not v]
    if missing:
        raise RuntimeError(f"Variables manquantes : {', '.join(missing)}")
    return settings
