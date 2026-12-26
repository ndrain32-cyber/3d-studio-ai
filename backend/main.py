import os
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

TRIPO_BASE = "https://openapi.tripo3d.ai/v3"
TRIPO_MODEL = os.getenv("TRIPO_MODEL", "v3.5-20261108")
TRIPO_API_KEY = os.getenv("TRIPO_API_KEY", "").strip()
APP_ACCESS_TOKEN = os.getenv("APP_ACCESS_TOKEN", "").strip()

app = FastAPI(title="3D Studio AI API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class TextGeneration(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    model: Optional[str] = None


class ImageGeneration(BaseModel):
    image_url: str = Field(min_length=8, max_length=4000)
    model: Optional[str] = None


def check_access(token: Optional[str]) -> None:
    if APP_ACCESS_TOKEN and token != APP_ACCESS_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid app access token")


def require_tripo_key() -> str:
    if not TRIPO_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Tripo is not configured. Add TRIPO_API_KEY in the server environment.",
        )
    return TRIPO_API_KEY


async def tripo_request(method: str, path: str, **kwargs):
    key = require_tripo_key()
    headers = kwargs.pop("headers", {})
    headers.update({"Authorization": f"Bearer {key}"})
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.request(method, f"{TRIPO_BASE}{path}", headers=headers, **kwargs)
    try:
        payload = response.json()
    except Exception:
        payload = {"message": response.text[:1000]}
    if response.is_error or payload.get("code", 0) != 0:
        message = payload.get("message") or payload.get("detail") or "Tripo API request failed"
        raise HTTPException(status_code=502, detail=message)
    return payload.get("data", payload)


@app.get("/")
@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "3d-studio-ai",
        "tripo_configured": bool(TRIPO_API_KEY),
        "model": TRIPO_MODEL,
    }


@app.post("/v1/generate/text")
@app.post("/api/generate/text")
async def generate_text(body: TextGeneration, x_app_token: Optional[str] = Header(default=None)):
    check_access(x_app_token)
    data = await tripo_request(
        "POST",
        "/generation/text-to-model",
        json={"prompt": body.prompt, "model": body.model or TRIPO_MODEL},
    )
    task_id = data.get("task_id")
    if not task_id:
        raise HTTPException(status_code=502, detail="Tripo did not return a task_id")
    return {"task_id": task_id, "status": "queued", "provider": "tripo"}


@app.post("/v1/generate/image")
@app.post("/api/generate/image")
async def generate_image(body: ImageGeneration, x_app_token: Optional[str] = Header(default=None)):
    check_access(x_app_token)
    data = await tripo_request(
        "POST",
        "/generation/image-to-model",
        json={"type": "image", "file": {"type": "url", "url": body.image_url}, "model": body.model or TRIPO_MODEL},
    )
    task_id = data.get("task_id")
    if not task_id:
        raise HTTPException(status_code=502, detail="Tripo did not return a task_id")
    return {"task_id": task_id, "status": "queued", "provider": "tripo"}


@app.get("/v1/tasks/{task_id}")
@app.get("/api/tasks/{task_id}")
async def task_status(task_id: str, x_app_token: Optional[str] = Header(default=None)):
    check_access(x_app_token)
    data = await tripo_request("GET", f"/tasks/{task_id}")
    return data


@app.get("/api/account/balance")
async def account_balance(x_app_token: Optional[str] = Header(default=None)):
    check_access(x_app_token)
    return await tripo_request("GET", "/account/balance")
