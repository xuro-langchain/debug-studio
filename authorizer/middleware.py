# app/auth_middleware.py
from collections.abc import Callable, Awaitable
from typing import Any, Dict
from fastapi import HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from authorizer.utils import md5hash
from hashlib import sha256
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


class TokenAuthMiddleware(BaseHTTPMiddleware):
    """
    - Expects auth-header: <token>
    - On success, attaches `request.state.auth = {display_name, user, permissions, role}`
      where `permissions` is the same encoded blob you produced. If you prefer,
      swap to decoded permissions by calling `decode_and_decompress`.
    """

    def _set_stage(self, request: Request):
        stage = os.getenv("STAGE", "local_dev")
        request.state.stage = stage

    def _set_app(self, request: Request):
        if "Application" in request.headers:
            application = request.headers.get("Application")
        elif "application" in request.headers:
            application = request.headers.get("application")
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing Application header",
            )

        request.state.app = application

    def _set_profile(self, request: Request):
        if "Profile" in request.headers:
            profile = request.headers.get("Profile")
        elif "profile" in request.headers:
            profile = request.headers.get("profile")
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Profile header"
            )
        request.state.profile = profile

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Allow open endpoints by convention if they set a flag on scope (optional pattern)
        if request.url.path in SKIP:
            return await call_next(request)

        if request.scope.get("allow_anon"):
            return await call_next(request)

        auth_header = request.headers.get("auth-header") or request.headers.get(
            "Auth-Header"
        )
        if not auth_header:
            return JSONResponse(
                {"detail": "Missing or invalid Authorization header"},
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={
                    "WWW-Authenticate": 'error_description="Missing or invalid Authorization header"'
                },
            )
        token = auth_header
        token_hash = hash_string(token)
        logger.info(f"Token hash: {token_hash}")
        try:
            display_name = await fetch_display_name(token)

            auth_context: Dict[str, Any] = {
                "display_name": display_name,
                "user": md5hash(display_name),
                "permissions": [],
                "role": "User",
                "token": token,
            }
            self._set_stage(request)
            self._set_app(request)
            self._set_profile(request)

            # Attach to request for downstream usage
            request.state.auth = auth_context
            return await call_next(request)
        except AssertionError as ex:
            trace = "".join(traceback.TracebackException.from_exception(ex).format())
            # Log with your logger if you have one
            logger.error("Auth error", error=str(ex), traceback=trace)
            return JSONResponse(
                {"detail": "Authorization failed with assertion error"},
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        except Exception as ex:
            # Mirror your Lambda error posture but respond 401/500 to client
            # NOTE: Avoid echoing tokens back to the client for security.
            trace = "".join(traceback.TracebackException.from_exception(ex).format())
            # Log with your logger if you have one
            logger.error("Auth error", error=str(ex), traceback=trace)
            return JSONResponse(
                {"detail": "Authorization failed"},
                status_code=status.HTTP_401_UNAUTHORIZED,
            )


async def fetch_display_name(token: str) -> str:
    """Dummy implementation: no external API; stable synthetic id per token."""
    return "test-user"
