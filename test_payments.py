import hashlib
import hmac

from bot.payments import cryptopay, stars


def test_stars_payload_roundtrip():
    payload = stars.build_payload(42, 50, 250)
    assert stars.parse_payload(payload) == (42, 50, 250)


def test_stars_payload_rejects_garbage():
    assert stars.parse_payload("autre:1:2:3") is None
    assert stars.parse_payload("stars:x:1:2") is None


def test_cryptopay_signature_valid():
    token, body = "123:ABC", b'{"update_type":"invoice_paid"}'
    secret = hashlib.sha256(token.encode()).digest()
    sig = hmac.new(secret, body, hashlib.sha256).hexdigest()
    assert cryptopay.verify_signature(token, body, sig)


def test_cryptopay_signature_rejected():
    assert not cryptopay.verify_signature("123:ABC", b"{}", "mauvaise")
    assert not cryptopay.verify_signature("123:ABC", b"{}", None)


def test_cryptopay_payload_roundtrip():
    assert cryptopay.parse_payload(cryptopay.build_payload(7, 1000)) == (7, 1000)
