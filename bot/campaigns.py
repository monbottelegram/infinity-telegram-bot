"""Règles des campagnes (bloc 3). Valeurs du cahier des charges v1.2."""
import re

FOLLOWER_UNIT_COST = 2     # PRO payés par l'annonceur par abonné
FOLLOWER_REWARD = 3        # PRO reçus par le participant
BOT_UNIT_COST = 3          # PRO payés par l'annonceur par réalisation
BOT_REWARD = 5             # PRO reçus par le participant
MIN_QUANTITY = 10
MIN_FOLLOWERS_COST = 20

_CHANNEL_RE = re.compile(r"^@[A-Za-z][A-Za-z0-9_]{4,}$")
_BOT_RE = re.compile(r"^@[A-Za-z][A-Za-z0-9_]{3,}bot$", re.IGNORECASE)


def normalize_username(raw: str) -> str:
    """Accepte @nom, nom, t.me/nom ou https://t.me/nom et retourne @nom."""
    value = raw.strip()
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):].split("/")[0].split("?")[0]
    if not value.startswith("@"):
        value = "@" + value
    return value


def valid_channel(username: str) -> bool:
    return bool(_CHANNEL_RE.match(username))


def valid_bot(username: str) -> bool:
    return bool(_BOT_RE.match(username))


def unit_costs(kind: str) -> tuple[int, int]:
    """Retourne (coût annonceur, récompense participant) pour un type de campagne."""
    if kind == "followers":
        return FOLLOWER_UNIT_COST, FOLLOWER_REWARD
    if kind == "bot":
        return BOT_UNIT_COST, BOT_REWARD
    raise ValueError(f"Type de campagne inconnu : {kind}")


def campaign_cost(kind: str, quantity: int) -> int:
    return quantity * unit_costs(kind)[0]


def validate_quantity(kind: str, quantity: int) -> str | None:
    if quantity < MIN_QUANTITY:
        return f"Minimum : {MIN_QUANTITY} réalisations."
    if kind == "followers" and campaign_cost(kind, quantity) < MIN_FOLLOWERS_COST:
        return f"Coût minimum : {MIN_FOLLOWERS_COST} PRO."
    return None


def refund_amount(total_paid: int, done: int, unit_cost: int) -> int:
    """Remboursement de la partie non exécutée, selon la formule du cahier des charges."""
    return max(0, total_paid - done * unit_cost)
