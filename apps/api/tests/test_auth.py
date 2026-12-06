"""Password/session/CSRF/rate-limit unit tests."""

from __future__ import annotations

import time

import pytest
from app.auth import (
    RateLimiter,
    decode_session,
    encode_session,
    hash_password,
    new_session_payload,
    verify_password,
)
from app.errors import AppError


def test_argon2_hash_roundtrip() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "correct horse battery staple")
    assert not verify_password(hashed, "wrong")
    assert not verify_password("not-a-hash", "anything")


def test_signed_session_roundtrip_and_tamper() -> None:
    secret = "x" * 64
    payload = new_session_payload("user_1", "csrf-token", now=1_000_000)
    token = encode_session(payload, secret)
    decoded = decode_session(token, secret, now=1_000_000)
    assert decoded is not None
    assert decoded["uid"] == "user_1"
    assert decoded["csrf"] == "csrf-token"
    assert decode_session(token, "y" * 64, now=1_000_000) is None
    body, signature = token.split(".")
    assert decode_session(f"{body}x.{signature}", secret, now=1_000_000) is None


def test_session_idle_and_absolute_expiry() -> None:
    secret = "x" * 64
    payload = new_session_payload("user_1", "csrf", now=1_000_000)
    token = encode_session(payload, secret)
    seven_days = 7 * 24 * 3600
    assert decode_session(token, secret, now=1_000_000 + seven_days - 1) is not None
    assert decode_session(token, secret, now=1_000_000 + seven_days + 1) is None
    thirty_days = 30 * 24 * 3600
    refreshed = dict(payload)
    refreshed["last"] = 1_000_000 + thirty_days - 10
    token = encode_session(refreshed, secret)
    assert decode_session(token, secret, now=1_000_000 + thirty_days + 1) is None


def test_rate_limiter() -> None:
    limiter = RateLimiter(limit=2, window_seconds=60)
    limiter.check("a")
    limiter.check("a")
    with pytest.raises(AppError) as excinfo:
        limiter.check("a")
    assert excinfo.value.status_code == 429
    assert excinfo.value.retryable is True
    limiter.check("b")
    limiter.reset("a")
    limiter.check("a")


def test_session_payload_is_fresh_at_login() -> None:
    now = int(time.time())
    payload = new_session_payload("user_1", "csrf")
    assert abs(payload["created"] - now) <= 2
    assert payload["exp"] - payload["created"] == 30 * 24 * 3600
