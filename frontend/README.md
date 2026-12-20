# AI VASA Studio — corrected frontend

This package replaces the three frontend files using the supplied frontend archive as its starting point.

## Files
- `index.html`
- `styles.css`
- `app.js`

## Run
From the project root, start FastAPI in one terminal:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
python -m http.server 5500
```

Open `http://127.0.0.1:5500`.

## Important
- The frontend expects the existing API routes: `/health`, `POST /api/v1/videos`, `POST /api/v1/videos/upload`, `GET /api/v1/videos/{video_id}`, `GET /api/v1/videos/{video_id}/transcript`, and `POST /api/v1/videos/{video_id}/ask`.
- The frontend uses `http://127.0.0.1:8000` as the API base.
- If CORS blocks requests, add both `http://localhost:5500` and `http://127.0.0.1:5500` to your existing `CORS_ORIGINS` setting, preserving other configured origins, then restart FastAPI.
- This version persists the active job ID in localStorage and restores polling after a browser reload.
- Progress is intentionally indeterminate while backend status is `queued` or `processing`; the backend does not expose reliable stage-level progress.
- This does not add an analysis-history endpoint or change the backend.
- Browser console messages are prefixed with `[AI VASA]` to help diagnose request and polling behavior.

## Replacement
Back up your existing `frontend` folder, then copy these three files into it, replacing the existing files. Hard-refresh the browser after replacement.
