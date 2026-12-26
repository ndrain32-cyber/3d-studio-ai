"""Single-user Tripo Studio MCP OAuth bridge. No developer API key."""
import asyncio, base64, hashlib, html, json, os, secrets, time
from typing import Any
from urllib.parse import urlencode
import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/tripo", tags=["Tripo Studio MCP"])
MCP_URL = "https://msapi.tripo3d.ai/mcp"
RESOURCE = MCP_URL
AUTH_METADATA = "https://oauth.tripo3d.ai/.well-known/oauth-authorization-server"
PROTECTED_METADATA = "https://msapi.tripo3d.ai/.well-known/oauth-protected-resource/mcp"
_pending: dict[str, dict[str, Any]] = {}
_tokens: dict[str, Any] | None = None
_client: dict[str, Any] | None = None
_protocol = "2025-03-26"

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _base(request: Request) -> str:
    return os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/")

def _check(token: str | None) -> None:
    expected = os.getenv("APP_ACCESS_TOKEN", "").strip()
    if not expected:
        raise HTTPException(503, "Configure APP_ACCESS_TOKEN on the server before enabling Tripo MCP.")
    if token != expected:
        raise HTTPException(401, "Invalid app access token")

async def _metadata():
    async with httpx.AsyncClient(timeout=20) as c:
        a, r = await asyncio.gather(c.get(AUTH_METADATA), c.get(PROTECTED_METADATA))
    a.raise_for_status(); r.raise_for_status()
    return a.json(), r.json()

async def _register(redirect_uri: str, meta: dict[str, Any]):
    global _client
    if _client:
        return _client
    endpoint = meta.get("registration_endpoint")
    if not endpoint:
        raise HTTPException(502, "Tripo OAuth registration endpoint missing")
    body = {"client_name":"3D Studio AI personal connector","redirect_uris":[redirect_uri],
            "grant_types":["authorization_code","refresh_token"],"response_types":["code"],
            "token_endpoint_auth_method":"none"}
    async with httpx.AsyncClient(timeout=25) as c:
        r = await c.post(endpoint, json=body)
    if r.is_error:
        raise HTTPException(502, "Tripo OAuth registration failed: "+r.text[:400])
    _client = r.json()
    return _client

@router.post("/connect")
async def connect(request: Request, x_app_token: str|None=Header(default=None)):
    _check(x_app_token)
    meta, _ = await _metadata()
    redirect_uri = _base(request)+"/api/tripo/callback"
    client = await _register(redirect_uri, meta)
    verifier = _b64(secrets.token_bytes(48))
    state = secrets.token_urlsafe(32)
    _pending[state] = {"verifier":verifier,"created":time.time()}
    for k in list(_pending):
        if time.time()-_pending[k]["created"] > 900: _pending.pop(k,None)
    params = {"response_type":"code","client_id":client["client_id"],"redirect_uri":redirect_uri,
              "code_challenge":_b64(hashlib.sha256(verifier.encode()).digest()),
              "code_challenge_method":"S256","state":state,"resource":RESOURCE}
    return {"authorization_url": meta["authorization_endpoint"]+"?"+urlencode(params)}

@router.get("/callback", response_class=HTMLResponse)
async def callback(request: Request, code: str|None=None, state: str|None=None, error: str|None=None):
    global _tokens
    if error: return HTMLResponse("<h2>Tripo authorization refused</h2><p>"+html.escape(error)+"</p>",status_code=400)
    pending = _pending.pop(state or "",None)
    if not pending or time.time()-pending["created"]>900:
        return HTMLResponse("<h2>Login expired. Return to 3D Studio AI and reconnect.</h2>",status_code=400)
    if not code or not _client: return HTMLResponse("<h2>Incomplete OAuth response</h2>",status_code=400)
    meta,_ = await _metadata()
    payload={"grant_type":"authorization_code","code":code,"redirect_uri":_base(request)+"/api/tripo/callback",
             "client_id":_client["client_id"],"code_verifier":pending["verifier"],"resource":RESOURCE}
    async with httpx.AsyncClient(timeout=25) as c:
        r=await c.post(meta["token_endpoint"],data=payload,headers={"Content-Type":"application/x-www-form-urlencoded"})
    if r.is_error: return HTMLResponse("<h2>OAuth token exchange failed</h2><pre>"+html.escape(r.text[:700])+"</pre>",status_code=502)
    _tokens=r.json()
    _tokens["_expires_at"]=time.time()+int(_tokens.get("expires_in",3600))
    return HTMLResponse("""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <main style="font:16px system-ui;max-width:560px;margin:12vh auto;padding:24px;text-align:center">
    <h2>✓ Tripo Studio connected</h2><p>Return to 3D Studio AI. You can close this page.</p></main>""")

async def _access_token():
    global _tokens
    if not _tokens: raise HTTPException(401,"Tripo Studio not connected. Open /api/tripo/connect.")
    if time.time()+60 >= _tokens.get("_expires_at",0):
        refresh=_tokens.get("refresh_token")
        if not refresh or not _client:
            _tokens=None; raise HTTPException(401,"Tripo session expired. Reconnect.")
        meta,_=await _metadata()
        async with httpx.AsyncClient(timeout=25) as c:
            r=await c.post(meta["token_endpoint"],data={"grant_type":"refresh_token","refresh_token":refresh,
                "client_id":_client["client_id"],"resource":RESOURCE},
                headers={"Content-Type":"application/x-www-form-urlencoded"})
        if r.is_error: _tokens=None; raise HTTPException(401,"OAuth refresh failed. Reconnect Tripo.")
        newer=r.json(); newer.setdefault("refresh_token",refresh)
        newer["_expires_at"]=time.time()+int(newer.get("expires_in",3600)); _tokens=newer
    return _tokens["access_token"]

async def _read_rpc(response: httpx.Response):
    if response.is_error: raise HTTPException(502,"Tripo MCP error: "+response.text[:800])
    body=response.text.strip()
    if "text/event-stream" in response.headers.get("content-type",""):
        events=[line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
        if not events: raise HTTPException(502,"Empty MCP event stream")
        body=events[-1]
    try: result=json.loads(body)
    except Exception: raise HTTPException(502,"Unparseable MCP response: "+body[:400])
    if "error" in result: raise HTTPException(502,str(result["error"])[:800])
    return result.get("result",result)

async def _rpc(method: str, params: dict[str,Any]|None=None):
    token=await _access_token()
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json",
             "Accept":"application/json, text/event-stream","MCP-Protocol-Version":_protocol}
    async with httpx.AsyncClient(timeout=90) as c:
        init=await c.post(MCP_URL,headers=headers,json={"jsonrpc":"2.0","id":1,"method":"initialize",
            "params":{"protocolVersion":_protocol,"capabilities":{},"clientInfo":{"name":"3d-studio-ai","version":"1.0.0"}}})
        await _read_rpc(init)
        sid=init.headers.get("mcp-session-id")
        if sid: headers["MCP-Session-Id"]=sid
        await c.post(MCP_URL,headers=headers,json={"jsonrpc":"2.0","method":"notifications/initialized"})
        response=await c.post(MCP_URL,headers=headers,json={"jsonrpc":"2.0","id":2,"method":method,"params":params or {}})
        result=await _read_rpc(response)
        if sid:
            try: await c.delete(MCP_URL,headers=headers)
            except Exception: pass
        return result

@router.get("/status")
async def status(x_app_token: str|None=Header(default=None)):
    _check(x_app_token)
    return {"connected":bool(_tokens),"provider":"Tripo Studio MCP","api_key_required":False,
            "note":"Studio credits are charged per task."}

@router.get("/tools")
async def tools(x_app_token: str|None=Header(default=None)):
    _check(x_app_token)
    return await _rpc("tools/list")

class ToolCall(BaseModel):
    name: str=Field(min_length=1,max_length=120)
    arguments: dict[str,Any]=Field(default_factory=dict)

@router.post("/call")
async def call_tool(body: ToolCall,x_app_token: str|None=Header(default=None)):
    _check(x_app_token)
    return await _rpc("tools/call",{"name":body.name,"arguments":body.arguments})
