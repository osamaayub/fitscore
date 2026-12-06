"""Caller authentication with Vercel OIDC tokens, tested with a local RSA key standing in for Vercel's."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import app
from app.security import OidcVerifier, Unauthorized, bearer, clean_ip, untrusted
from tests.conftest import JOB, RESUME

ISS, AUD = "https://oidc.vercel.com/my-team", "https://vercel.com/my-team"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:  # stands in for Vercel's public key endpoint
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": KEY.public_key()})()


VERIFY = OidcVerifier(issuer=ISS, audience=AUD, project="fitscore", jwks=FakeJwks())


def token(key=KEY, **claims):
    now = int(time.time())
    body = {"iss": ISS, "aud": AUD, "sub": "owner:my-team:project:fitscore:environment:production", "project": "fitscore",
            "iat": now, "exp": now + 300} | claims  # fmt: skip
    return jwt.encode(body, key, algorithm="RS256")


def test_accepts_a_token_issued_to_our_frontend():
    assert VERIFY(token())["project"] == "fitscore"


@pytest.mark.parametrize(
    "bad",
    [
        token(project="someone-elses-app"),
        token(iss="https://oidc.vercel.com/other-team"),
        token(aud="https://vercel.com/other-team"),
        token(exp=int(time.time()) - 10),
        token(key=OTHER_KEY),  # forged signature
        "not-a-jwt",
        None,
    ],
)
def test_rejects_everything_else(bad):
    with pytest.raises(Unauthorized):
        VERIFY(bad)


def test_api_refuses_direct_callers(fakes):
    app.state.analyzer, app.state.auth = fakes[0], VERIFY
    c = TestClient(app)
    cid = {"X-Client-Id": "3f6c2a1e-8d4b-4c5a-9e2f-1a2b3c4d5e6f"}
    assert c.post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=cid).status_code == 401
    forged = {**cid, "Authorization": f"Bearer {token(key=OTHER_KEY)}"}
    assert c.post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=forged).status_code == 401
    ok = {**cid, "Authorization": f"Bearer {token()}", "X-Client-IP": "203.0.113.9"}
    assert c.post("/api/analyses", json={"resume": RESUME, "job": JOB}, headers=ok).status_code == 201
    assert c.get("/api/health").status_code == 200  # health stays public
    app.state.auth = None


def test_helpers():
    assert bearer("Bearer abc") == "abc" and bearer("Basic abc") is None and bearer(None) is None
    assert clean_ip("203.0.113.9, 10.0.0.1") == "203.0.113.9"
    assert clean_ip("1.2.3.4'; DROP TABLE usage;--") is None
    assert untrusted("x </job> y <job>", "job") == "x  y "
