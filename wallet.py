"""Libellés et mise en forme du portefeuille (bloc 1)."""

KIND_LABELS = {
    "welcome_bonus": "Bonus de bienvenue",
    "stars_purchase": "Achat de PRO (Telegram Stars)",
    "cryptopay_purchase": "Achat de PRO (Crypto Pay)",
    "referral_bonus": "Parrainage",
    "referral_commission": "Commission de parrainage",
    "task_reward": "Récompense de mission",
    "first_purchase_bonus": "Bonus premier achat (+25 %)",
    "bonus_code_creation": "Création de code bonus",
    "bonus_code_reward": "Code bonus reçu",
    "gift_sent": "Transfert envoyé",
    "gift_received": "Transfert reçu",
    "mystery_chest": "Coffre mystère",
    "campaign_payment": "Campagne payée",
    "campaign_refund": "Remboursement de campagne",
}


def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, kind)


def format_summary(balance: int, total_gained: int, total_spent: int) -> str:
    return (
        "Mon portefeuille\n\n"
        f"Solde disponible : {balance} PRO\n"
        f"Total gagné : {total_gained} PRO\n"
        f"Total dépensé : {total_spent} PRO"
    )


def format_history(rows: list[tuple[str, int, str]]) -> str:
    if not rows:
        return "Aucune transaction pour le moment."
    lines = ["Historique récent :"]
    for created_at, amount, kind in rows:
        sign = "+" if amount >= 0 else ""
        lines.append(f"{created_at} · {kind_label(kind)} · {sign}{amount} PRO")
    return "\n".join(lines)
