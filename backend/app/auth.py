import logging
from uuid import UUID

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

PROBLEMS = logging.getLogger("app.problems")

ALGORITHMS = ["ES256"]
AUDIENCE = "authenticated"
REQUIRED_CLAIMS = ["exp", "iss", "aud", "sub"]
JWKS_TIMEOUT_SECONDS = 5
JWKS_LIFESPAN_SECONDS = 600
LEEWAY_SECONDS = 10


class InvalidToken(Exception):
    pass


class KeysUnavailable(Exception):
    pass


def bearer_token(header: str | None) -> str:
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise InvalidToken
    return token.strip()


class TokenVerifier:
    def __init__(self, supabase_url: str) -> None:
        self._issuer = f"{supabase_url}/auth/v1"
        self._keys = PyJWKClient(
            f"{self._issuer}/.well-known/jwks.json",
            lifespan=JWKS_LIFESPAN_SECONDS,
            timeout=JWKS_TIMEOUT_SECONDS,
        )

    def user_id(self, token: str) -> UUID:
        try:
            key = self._keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=ALGORITHMS,
                audience=AUDIENCE,
                issuer=self._issuer,
                leeway=LEEWAY_SECONDS,
                options={"require": REQUIRED_CLAIMS},
            )
            if claims.get("role") != AUDIENCE:
                raise InvalidToken
            if claims.get("is_anonymous") not in (None, False):
                raise InvalidToken
            return UUID(claims["sub"])
        except PyJWKClientConnectionError:
            raise KeysUnavailable from None
        except InvalidToken:
            raise
        except Exception as error:
            if not isinstance(error, PyJWTError | ValueError | KeyError | TypeError):
                PROBLEMS.warning("token check failed error=%s", type(error).__name__)
            raise InvalidToken from None
