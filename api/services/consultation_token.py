import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Final, Optional

from django.conf import settings


@dataclass(frozen=True)
class ConsultationTokenPayload:
    card_id: str
    exp: int


_TOKEN_VERSION: Final[int] = 1
_DEFAULT_EXPIRATION_DAYS: Final[int] = 30


def _base64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _base64url_decode(raw: str) -> bytes:
    padded = raw + "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(padded.encode("utf-8"))


def _sign(message: bytes) -> str:
    secret = settings.SECRET_KEY.encode("utf-8")
    digest = hmac.new(secret, message, hashlib.sha256).digest()
    return _base64url_encode(digest)


def build_consultation_token(*, card_id: str, expires_in_days: int = _DEFAULT_EXPIRATION_DAYS) -> str:
    exp_dt = datetime.now(timezone.utc) + timedelta(days=expires_in_days)
    payload = {
        "v": _TOKEN_VERSION,
        "card_id": card_id,
        "exp": int(exp_dt.timestamp()),
    }
    payload_raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _base64url_encode(payload_raw)
    signature = _sign(payload_b64.encode("utf-8"))
    return f"{payload_b64}.{signature}"


def parse_consultation_token(token: str) -> Optional[ConsultationTokenPayload]:
    value = (token or "").strip()
    if not value or "." not in value:
        return None
    parts = value.split(".")
    if len(parts) != 2:
        return None
    payload_b64, signature = parts[0], parts[1]
    expected = _sign(payload_b64.encode("utf-8"))
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        payload_raw = _base64url_decode(payload_b64)
        data = json.loads(payload_raw.decode("utf-8"))
        if data.get("v") != _TOKEN_VERSION:
            return None
        card_id = str(data.get("card_id") or "").strip()
        exp = int(data.get("exp") or 0)
        if not card_id or exp <= 0:
            return None
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if exp < now_ts:
            return None
        return ConsultationTokenPayload(card_id=card_id, exp=exp)
    except Exception:
        return None
