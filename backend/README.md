# 3D Studio AI API

FastAPI backend for Tripo text-to-3D and image-URL-to-3D generation.

## Environment

- `TRIPO_API_KEY`: required Tripo API key. Keep it in Render environment variables; never put it in the Android app or Git.
- `TRIPO_MODEL`: optional model ID (default `v3.5-20261108`).
- `APP_ACCESS_TOKEN`: optional shared app token. If set, clients must send it as `X-App-Token`.

## Endpoints

- `GET /health` — service status.
- `POST /v1/generate/text` — JSON `{"prompt":"..." }`.
- `POST /v1/generate/image` — JSON `{"image_url":"https://..." }` (public direct image URL).
- `GET /v1/tasks/{task_id}` — task status and output.
- `GET /api/account/balance` — Tripo account balance.

Generation endpoints return a Tripo task ID. Poll the task endpoint until status is `success`; then use `output.model_url` to retrieve the GLB model.

## Deploy on Render

Use the repository Blueprint (`render.yaml`) or create a Python web service with root directory `backend`, build command `pip install -r requirements.txt`, start command `uvicorn main:app --host 0.0.0.0 --port $PORT`. Add the Tripo API key as the `TRIPO_API_KEY` secret environment variable in Render.
