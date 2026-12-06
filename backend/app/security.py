"""Who may call the API, and from where.

Caller authentication: only our own Next.js frontend may call the API. Vercel gives every function a
short-lived OIDC token (a JWT signed by Vercel). The frontend sends it as a Bearer token; we check the
signature against Vercel's public keys and that it was issued to *our* frontend project. There is no
shared secret to store, paste, rotate or leak.

Client IP: the frontend forwards the visitor's IP. We only trust it because the request itself is
authenticated, and we parse it strictly so a crafted header can't become a database key."""

import ipaddress
from dataclasses import dataclass
from functools import lru_cache

import jwt


class Unauthorized(Exception):
    pass


@lru_cache
def _jwks(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer}/.well-known/jwks", cache_keys=True, lifespan=3600)


@dataclass(frozen=True)
class OidcVerifier:
    issuer: str  # https://oidc.vercel.com/<team-slug>
    audience: str  # https://vercel.com/<team-slug>
    project: str  # the frontend's Vercel project name
    jwks: object | None = None  # injectable for tests (anything with get_signing_key_from_jwt)

    def __call__(self, token: str | None) -> dict:
        if not token:
            raise Unauthorized("missing token")
        try:
            client = self.jwks or _jwks(self.issuer)
            key = client.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as e:
            raise Unauthorized(str(e)) from e
        if claims.get("project") != self.project:
            raise Unauthorized("token was issued to another project")
        return claims


def bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return None


def clean_ip(value: str | None) -> str | None:
    """First address of an X-Forwarded-For style header, or None if it isn't a valid IP."""
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value.split(",")[0].strip()))
    except ValueError:
        return None


def untrusted(text: str, tag: str) -> str:
    """User text goes inside <tag>...</tag> in prompts. Remove any copy of the tag so the text can't close it early."""
    return text.replace(f"<{tag}>", "").replace(f"</{tag}>", "")
