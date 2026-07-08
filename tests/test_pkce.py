import base64
import hashlib
import re

from lightroom_cli.auth import pkce


def test_verifier_charset_and_length():
    v = pkce.generate_code_verifier()
    assert 43 <= len(v) <= 128
    assert re.fullmatch(r"[A-Za-z0-9\-_]+", v)


def test_challenge_matches_manual_s256():
    verifier = "test_verifier_1234567890_abcdefghijklmnopqrstuv"
    expected = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    assert pkce.code_challenge_s256(verifier) == expected


def test_challenge_has_no_padding():
    challenge = pkce.code_challenge_s256(pkce.generate_code_verifier())
    assert "=" not in challenge


def test_pair_is_consistent():
    pair = pkce.generate_pkce_pair()
    assert pkce.code_challenge_s256(pair.verifier) == pair.challenge
