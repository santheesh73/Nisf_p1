"""Password strength rules (NIST 800-63B style: length + blocklist, no composition rules)."""

import hashlib
import logging
from itertools import pairwise

import httpx

from app.core.config import get_settings
from app.core.exceptions import NISFError

logger = logging.getLogger(__name__)

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range/{prefix}"
HIBP_TIMEOUT_SECONDS = 2.0
MIN_DISTINCT_CHARACTERS = 4

# Most common leaked passwords that still satisfy an 8-character minimum (case-insensitive).
COMMON_PASSWORDS = frozenset(
    [
        "password",
        "password1",
        "password12",
        "password123",
        "password1234",
        "passw0rd",
        "p@ssword",
        "p@ssw0rd",
        "12345678",
        "123456789",
        "1234567890",
        "0123456789",
        "87654321",
        "11111111",
        "00000000",
        "12341234",
        "11223344",
        "qwerty123",
        "qwertyuiop",
        "qwerty12",
        "1q2w3e4r",
        "1q2w3e4r5t",
        "q1w2e3r4",
        "qazwsxedc",
        "zaq12wsx",
        "asdfghjkl",
        "asdfasdf",
        "iloveyou",
        "iloveyou1",
        "sunshine",
        "princess",
        "football",
        "baseball",
        "welcome1",
        "welcome123",
        "letmein1",
        "letmein123",
        "trustno1",
        "superman",
        "batman123",
        "dragon123",
        "monkey123",
        "shadow123",
        "master123",
        "abc12345",
        "abcd1234",
        "abcdefgh",
        "administrator",
        "admin123",
        "admin1234",
        "changeme",
        "changeme1",
        "default1",
        "secret123",
        "starwars",
        "computer",
        "whatever",
        "freedom1",
        "michael1",
        "jennifer",
        "football1",
        "baseball1",
        "charlie1",
        "jordan23",
        "liverpool",
        "chelsea1",
        "mustang1",
        "access14",
        "internet",
        "samsung1",
        "nicole12",
        "jessica1",
        "pokemon1",
        "matrix123",
        "hello123",
        "hello1234",
    ]
)


class WeakPasswordError(NISFError):
    status_code = 422
    code = "weak_password"


def _is_sequence(value: str) -> bool:
    if len(value) < 4:
        return False
    steps = {ord(b) - ord(a) for a, b in pairwise(value)}
    return steps in ({1}, {-1}, {0})


def check_password_strength(password: str, email: str = "", name: str = "") -> None:
    """Raise WeakPasswordError with a user-facing reason when the password is easy to guess."""
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        raise WeakPasswordError("This password is too common. Choose a less predictable one.")
    if len(set(password)) < MIN_DISTINCT_CHARACTERS or _is_sequence(lowered):
        raise WeakPasswordError("This password is too simple (repeated or sequential characters).")
    local_part = email.split("@", 1)[0].lower()
    personal = [local_part, *name.lower().split()]
    if any(len(token) >= 4 and token in lowered for token in personal):
        raise WeakPasswordError("The password must not contain your name or email address.")
    if get_settings().password_breach_check and is_breached(password):
        raise WeakPasswordError("This password appeared in a known data breach. Choose a different one.")


def is_breached(password: str, client: httpx.Client | None = None) -> bool:
    """k-anonymity lookup: only the first 5 hex chars of the SHA-1 leave the server. Fails open."""
    digest = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    http = client or httpx.Client(timeout=HIBP_TIMEOUT_SECONDS)
    try:
        response = http.get(HIBP_RANGE_URL.format(prefix=prefix), headers={"Add-Padding": "true"})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("password_breach_check_unavailable", extra={"error": type(exc).__name__})
        return False
    finally:
        if client is None:
            http.close()
    for line in response.text.splitlines():
        candidate, _, count = line.partition(":")
        if candidate.strip() == suffix and count.strip() not in {"", "0"}:
            return True
    return False
