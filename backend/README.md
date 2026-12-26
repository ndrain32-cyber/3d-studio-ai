# 3D Studio AI API

FastAPI backend that connects 3D Studio AI to the official Tripo Studio MCP server.

## Authentication and credits

- No Tripo developer API key is required.
- The user authorizes their personal Tripo Studio account through OAuth.
- Text-to-3D, image-to-3D, and other supported operations use the same Studio credit balance as the Tripo Studio website.
- Every submitted task can consume credits. Free web retries/trials do not apply to MCP tasks.
- Tokens are held server-side in memory. On a Render restart or sleep that clears process memory, reconnect Tripo.

## Required Render environment

- `APP_ACCESS_TOKEN`: required private token used by the 3D Studio AI app to protect its backend endpoints. Generate a long random value and configure the same value in the app.
- `PUBLIC_BASE_URL`: optional public HTTPS base URL for the service. If omitted, the callback URL is derived from the incoming request host.

Do not configure or embed a Tripo API key. The MCP connection is OAuth.

## Endpoints

- `GET /health` — backend status.
- `POST /api/tripo/connect` — requires `X-App-Token`; returns an OAuth authorization URL for the app to open in the browser.
- `GET /api/tripo/callback` — OAuth callback. Verify the Tripo authorization page and grant before continuing.
- `GET /api/tripo/status` — connection status; requires `X-App-Token`.
- `GET /api/tripo/tools` — list available Studio MCP tools; requires `X-App-Token`.
- `POST /api/tripo/call` — invoke an MCP tool; requires `X-App-Token`.

The app should call `/api/tripo/tools` after connection and build its generation UI from the tool schemas returned by Tripo. This avoids hardcoding tool names or arguments that may change.
