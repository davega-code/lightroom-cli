import base64
import hashlib
import secrets
from dataclasses import dataclass


def _b64url_nopad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def generate_code_verifier() -> str:
    # 32 random bytes -> 43-char base64url string, within the 43-128 spec range.
    return _b64url_nopad(secrets.token_bytes(32))


def code_challenge_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return _b64url_nopad(digest)


@dataclass(frozen=True)
class PkcePair:
    verifier: str
    challenge: str


def generate_pkce_pair() -> PkcePair:
    verifier = generate_code_verifier()
    return PkcePair(verifier=verifier, challenge=code_challenge_s256(verifier))
