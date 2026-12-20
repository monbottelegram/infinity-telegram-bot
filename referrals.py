"""Règles de parrainage (bloc 2). Valeurs du cahier des charges v1.2."""
from datetime import datetime, timedelta

DIRECT_REFERRAL_PRO = 20
COMMISSION_PERCENT = 10
COMMISSION_WINDOW = timedelta(days=365)


def parse_referrer_id(start_arg: str | None) -> int | None:
    """Lit l'identifiant du parrain dans /start <REF_CODE>. Le code est l'identifiant Telegram."""
    if not start_arg or not start_arg.isdigit():
        return None
    return int(start_arg)


def commission_for(reward_pro: int) -> int:
    """Commission du parrain sur une récompense de tâche du filleul (arrondi vers le bas)."""
    return reward_pro * COMMISSION_PERCENT // 100


def within_commission_window(referee_joined: datetime, now: datetime) -> bool:
    return now - referee_joined <= COMMISSION_WINDOW


def referral_link(bot_username: str, telegram_id: int) -> str:
    return f"https://t.me/{bot_username}?start={telegram_id}"
