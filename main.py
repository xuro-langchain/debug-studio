from fastapi import FastAPI, Request, HTTPException, APIRouter
from starlette.middleware.base import BaseHTTPMiddleware
from authorizer.middleware import TokenAuthMiddleware
from fastapi.middleware.cors import CORSMiddleware
import os

base_path = ""
APPNAME = os.environ.get("APP_NAME", "debug-langgraph")

# Create main app without root_path - LangGraph will mount here
app = FastAPI(title=APPNAME, description="lang", root_path=base_path)

origins = [
    "http://localhost:443",
    "http://localhost:80",
    "http://localhost:8000",
    "http://localhost:5173",
    "http://localhost:3022",
    "https://smith.langchain.com",
]
if os.environ.get("STAGE", "local") != "local":
    app.add_middleware(TokenAuthMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,  # allow cookies and other credentials
    allow_methods=["*"],
    allow_headers=["*"],
)




@app.get("/health")
async def health():
    return {"status": "ok"}
