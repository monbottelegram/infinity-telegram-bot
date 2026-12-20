"""Vérification des preuves de mission de promotion de bot (Lot 2).

Une preuve est le message réel reçu du bot cible, transféré au bot Infinity.
Telegram ne fournit que ce que l'expéditeur autorise : une origine masquée est refusée.
"""
import hashlib
from dataclasses import dataclass


@dataclass
class ProofResult:
    ok: bool
    reason: str = ""
    ref: str | None = None


def bot_username_from_url(target_url: str) -> str:
    return target_url.rstrip("/").split("/")[-1].lstrip("@").lower()


def verify_bot_proof(message, expected_username: str) -> ProofResult:
    origin = getattr(message, "forward_origin", None)
    if origin is None:
        return ProofResult(False, "Transfère le message reçu du bot. Une capture d'écran ou un texte copié n'est pas accepté.")
    if origin.type != "user":
        return ProofResult(False, "L'origine de ce message est masquée : Telegram ne permet pas de la vérifier.")
    sender = origin.sender_user
    if sender is None or not sender.is_bot:
        return ProofResult(False, "Ce message ne vient pas d'un bot.")
    if (sender.username or "").lower() != expected_username.lower().lstrip("@"):
        return ProofResult(False, "Ce message ne vient pas du bot de cette mission.")
    text = (message.text or message.caption or "").strip()
    if not text:
        return ProofResult(False, "Le message transféré est vide.")
    # Référence déterministe : même message du bot = même preuve, donc impossible à réutiliser.
    raw = f"{sender.id}|{int(origin.date.timestamp())}|{text}"
    return ProofResult(True, "", hashlib.sha256(raw.encode("utf-8")).hexdigest())
