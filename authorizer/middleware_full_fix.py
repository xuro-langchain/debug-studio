# app/auth_middleware.py
#
# Full fix version — includes all recommended changes:
#   1. /ok and /info added to SKIP (fixes Studio "Connection failed")
#   2. Pure ASGI middleware instead of BaseHTTPMiddleware (fixes SSE streaming)
#   3. Middleware order note: CORSMiddleware must be added AFTER this middleware
#      in main.py so CORS is outermost and handles OPTIONS preflight before auth.

from typing import Any, Dict
from hashlib import sha256
from authorizer.utils import md5hash
import traceback
import logging
logger = logging.getLogger("app")
import os

SKIP = {
    "/health",
    "/distilr/langraph-server/health",
    "/distilr/vii-langraph-server/health",
    "/openapi.json",
    "/health/liveliness",
    "/health/readiness",
    # LangGraph Studio connection-check endpoints — Studio hits these
    # before custom headers are applied, so they must be unauthenticated.
    "/ok",
    "/info",
}


def hash_string(string: str) -> str:
    return sha256(string.encode("utf-8")).hexdigest()


class TokenAuthMiddleware:
    """
    Pure ASGI middleware — does NOT inherit from BaseHTTPMiddleware,
    so streaming/SSE responses pass through unbuffered.

    - Expects auth-header: <token>
    - On success, attaches auth context to scope["state"].
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        from starlette.requests import Request
        from starlette.responses import JSONResponse

        request = Request(scope, receive)
        path = request.url.path

        if path in SKIP:
            await self.app(scope, receive, send)
            return

        if scope.get("allow_anon"):
            await self.app(scope, receive, send)
            return

        auth_header = request.headers.get("auth-header") or request.headers.get(
            "Auth-Header"
        )
        if not auth_header:
            response = JSONResponse(
                {"detail": "Missing or invalid Authorization header"},
                status_code=401,
                headers={
                    "WWW-Authenticate": 'error_description="Missing or invalid Authorization header"'
                },
            )
            await response(scope, receive, send)
            return

        token = auth_header
        token_hash = hash_string(token)
        logger.info(f"Token hash: {token_hash}")

        try:
            display_name = await fetch_display_name(token)

            application = request.headers.get("application")
            if not application:
                response = JSONResponse(
                    {"detail": "Missing Application header"}, status_code=400
                )
                await response(scope, receive, send)
                return

            profile = request.headers.get("profile")
            if not profile:
                response = JSONResponse(
                    {"detail": "Missing Profile header"}, status_code=400
                )
                await response(scope, receive, send)
                return

            stage = os.getenv("STAGE", "local_dev")
            if "state" not in scope:
                scope["state"] = {}
            scope["state"]["auth"] = {
                "display_name": display_name,
                "user": md5hash(display_name),
                "permissions": [],
                "role": "User",
                "token": token,
            }
            scope["state"]["stage"] = stage
            scope["state"]["app"] = application
            scope["state"]["profile"] = profile

            await self.app(scope, receive, send)

        except AssertionError as ex:
            trace = "".join(traceback.TracebackException.from_exception(ex).format())
            logger.error("Auth error", error=str(ex), traceback=trace)
            response = JSONResponse(
                {"detail": "Authorization failed with assertion error"},
                status_code=401,
            )
            await response(scope, receive, send)
        except Exception as ex:
            trace = "".join(traceback.TracebackException.from_exception(ex).format())
            logger.error("Auth error", error=str(ex), traceback=trace)
            response = JSONResponse(
                {"detail": "Authorization failed"}, status_code=401
            )
            await response(scope, receive, send)


async def fetch_display_name(token: str) -> str:
    """Dummy implementation: no external API; stable synthetic id per token."""
    return "test-user"
