import os
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from tripo_mcp import router as tripo_mcp_router

APP_ACCESS_TOKEN = os.getenv("APP_ACCESS_TOKEN", "").strip()

app = FastAPI(title="3D Studio AI API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(tripo_mcp_router)


def check_access(token: Optional[str]) -> None:
    if APP_ACCESS_TOKEN and token != APP_ACCESS_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid app access token")


@app.get("/")
@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "3d-studio-ai",
        "provider": "Tripo Studio MCP",
        "api_key_required": False,
        "authentication": "OAuth",
    }


@app.get("/api/account/balance")
async def account_balance(x_app_token: Optional[str] = Header(default=None)):
    check_access(x_app_token)
    # Studio MCP deliberately does not expose a developer API balance.
    # Credit usage is visible in the user's Tripo Studio membership history.
    return {
        "provider": "Tripo Studio",
        "balance_endpoint": "not_available_via_mcp",
        "message": "Consultez votre solde dans Tripo Studio. Les tâches MCP utilisent les crédits Studio.",
    }
