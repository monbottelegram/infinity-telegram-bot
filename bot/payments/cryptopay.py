"""Crypto Pay (@CryptoBot) : création de facture USDT et webhook signé."""
import hashlib
import hmac
import json
import logging
from decimal import Decimal

import aiohttp
from aiohttp import web

from bot.db import Database
from bot.db_bonus import apply_first_purchase
from bot.pricing import pro_to_usdt

log = logging.getLogger(__name__)


def api_base(testnet: bool) -> str:
    return "https://testnet-pay.crypt.bot/api" if testnet else "https://pay.crypt.bot/api"


def verify_signature(token: str, raw_body: bytes, signature: str | None) -> bool:
    """Vérifie l'en-tête crypto-pay-api-signature (HMAC-SHA256, clé = SHA256(token))."""
    if not signature:
        return False
    secret = hashlib.sha256(token.encode()).digest()
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def build_payload(telegram_id: int, pro: int) -> str:
    return f"cp:{telegram_id}:{pro}"


def parse_payload(payload: str) -> tuple[int, int] | None:
    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != "cp":
        return None
    try:
        return int(parts[1]), int(parts[2])
    except ValueError:
        return None


async def create_invoice(session: aiohttp.ClientSession, token: str, testnet: bool,
                         telegram_id: int, pro: int, pro_per_usd: int) -> str:
    """Crée une facture USDT et retourne l'URL de paiement."""
    amount: Decimal = pro_to_usdt(pro, pro_per_usd)
    async with session.post(
        f"{api_base(testnet)}/createInvoice",
        headers={"Crypto-Pay-API-Token": token},
        json={
            "asset": "USDT",
            "amount": str(amount),
            "description": f"Recharge de {pro} PRO",
            "payload": build_payload(telegram_id, pro),
            "expires_in": 3600,
        },
    ) as resp:
        data = await resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Crypto Pay : {data.get('error')}")
    return data["result"]["bot_invoice_url"]


def make_webhook_handler(token: str, db: Database):
    async def handler(request: web.Request) -> web.Response:
        raw = await request.read()
        if not verify_signature(token, raw, request.headers.get("crypto-pay-api-signature")):
            return web.Response(status=401, text="signature invalide")
        update = json.loads(raw)
        if update.get("update_type") != "invoice_paid":
            return web.Response(text="ignoré")
        invoice = update["payload"]
        parsed = parse_payload(invoice.get("payload", ""))
        if parsed is None or invoice.get("status") != "paid":
            return web.Response(text="ignoré")
        telegram_id, pro = parsed
        credited = await db.credit_once(
            telegram_id, pro, kind="cryptopay_purchase",
            external_id=f"cryptopay:{invoice['invoice_id']}",
        )
        if credited:
            await apply_first_purchase(db, telegram_id, pro)
        log.info("Facture %s créditée=%s", invoice["invoice_id"], credited)
        return web.Response(text="ok")
    return handler
