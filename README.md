# LangSmith Studio Connection Debug

Minimal reproduction of a customer issue where LangSmith Studio shows
"Connection failed. Ensure your server is running at this endpoint."
when connecting to a LangGraph server deployed on AWS ECS behind an ALB
with custom auth middleware.

## Customer Setup

- LangGraph server with a custom FastAPI app (`main.py`) and `middleware_order: "middleware_first"` in `langgraph.json`
- `TokenAuthMiddleware` requires three custom headers: `auth-header`, `application`, `profile`
- Middleware is conditionally enabled when `STAGE != "local"` (i.e., in deployed environments)
- LangGraph native auth is also configured via `auth.py`
- Studio custom headers are configured with all three required values

## Root Cause

LangSmith Studio auto-connects when opened — it hits `/ok` and `/info` to verify
the server before custom headers are applied. The `TokenAuthMiddleware` was blocking
these initial requests with 401, so Studio could never establish a connection.

## Fixes

### Minimal Fix (what's currently in `authorizer/middleware.py`)

Add `/ok` and `/info` to the middleware's `SKIP` set so Studio's connection-check
requests pass through without auth:

```python
SKIP = {
    "/health",
    # ... existing skip paths ...
    "/ok",    # <-- add
    "/info",  # <-- add
}
```

This is the only change from the customer's original code. Two lines.

### Full Fix (in `authorizer/middleware_full_fix.py`)

Includes three improvements:

1. **`/ok` and `/info` in SKIP** — fixes Studio "Connection failed"
2. **Pure ASGI middleware instead of `BaseHTTPMiddleware`** — `BaseHTTPMiddleware`
   buffers the entire response body before sending, which breaks LangGraph's SSE
   streaming. The rewrite passes responses through unbuffered. This won't cause
   "Connection failed" but will cause hangs/timeouts during graph execution.
3. **Middleware order documentation** — `CORSMiddleware` must be added *after*
   `TokenAuthMiddleware` in `main.py`. FastAPI middleware is LIFO (last added =
   outermost). CORS must be outermost to handle OPTIONS preflight requests, which
   don't carry custom headers. If auth is outermost, it blocks preflight with 401
   and the browser blocks the actual request entirely.

## Reproducing Locally

```bash
# Install dependencies
uv sync

# Run with middleware enabled (simulates deployed environment)
STAGE=dev uv run langgraph dev --no-browser

# Open Studio
# https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024
```

To test the minimal fix, configure these custom headers in Studio before connecting:
- `auth-header`: any token value
- `application`: any value
- `profile`: any value

## Files

| File | Description |
|------|-------------|
| `main.py` | Customer's FastAPI app (only change: `APP_NAME` default for local testing) |
| `langgraph.json` | Customer's LangGraph config (unchanged) |
| `auth.py` | LangGraph native auth handler (stub) |
| `graph.py` | Minimal graph (stub — single passthrough node) |
| `authorizer/middleware.py` | Customer's middleware with **minimal fix** applied |
| `authorizer/middleware_full_fix.py` | All recommended fixes (ASGI rewrite + SKIP + ordering) |
| `authorizer/utils.py` | `md5hash` utility (stub) |
