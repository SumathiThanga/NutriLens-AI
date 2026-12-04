
import os

import jwt
from jwt import PyJWKClient
from jwt.exceptions import (
    InvalidTokenError,
    ExpiredSignatureError,
    PyJWKClientError,
    PyJWKClientConnectionError,
)

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)

load_dotenv()

# Cognito configuration
REGION = os.getenv("COGNITO_REGION")
USER_POOL_ID = os.getenv("COGNITO_USER_POOL_ID")
CLIENT_ID = os.getenv("COGNITO_CLIENT_ID")

if not all([REGION, USER_POOL_ID, CLIENT_ID]):
    raise RuntimeError(
        "Missing Cognito environment configuration"
    )

ISSUER = (
    f"https://cognito-idp.{REGION}.amazonaws.com"
    f"/{USER_POOL_ID}"
)

JWKS_URL = f"{ISSUER}/.well-known/jwks.json"

# Retrieve and cache Cognito public keys
jwks_client = PyJWKClient(
    JWKS_URL,
    cache_jwk_set=True,
    lifespan=300,
    timeout=5,
)

# Extract Bearer token from Authorization header
security = HTTPBearer(auto_error=False)


def unauthorized(message: str):
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify_access_token(token: str) -> dict:
    try:
        # Find the public key matching the JWT key ID
        signing_key = (
            jwks_client.get_signing_key_from_jwt(token)
        )

        # Verify signature and standard claims
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=ISSUER,
            options={
                "verify_aud": False,
                "require": [
                    "exp",
                    "iss",
                    "sub",
                    "iat",
                    "token_use",
                    "client_id",
                ],
            },
        )

        # Accept access tokens only
        if payload.get("token_use") != "access":
            raise unauthorized("Invalid token type")

        # Verify that token belongs to our application
        if payload.get("client_id") != CLIENT_ID:
            raise unauthorized("Invalid client ID")

        return payload

    except ExpiredSignatureError:
        raise unauthorized("Access token expired")

    except PyJWKClientConnectionError:
        raise HTTPException(
            status_code=503,
            detail="Authentication service unavailable",
        )

    except (InvalidTokenError, PyJWKClientError):
        raise unauthorized("Invalid access token")


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        security
    ),
) -> dict:

    if credentials is None:
        raise unauthorized("Access token required")

    payload = verify_access_token(
        credentials.credentials
    )

    return {
        "user_id": payload["sub"],
        "username": payload.get("username"),
        "groups": payload.get("cognito:groups", []),
    }
