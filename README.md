# Media Downloader

A self-hostable media downloader starter with a static web interface and a FastAPI backend.

## Important limitations
- GitHub Pages hosts only the static frontend. It does **not** run Python, yt-dlp, or FFmpeg.
- Deploy the backend to a Python-capable VPS/container host. Configure `API_BASE_URL` in `frontend/config.js`.
- Use this only for media you own or have permission to download. This project does not bypass DRM, paywalls, login walls, or private-content controls.
- Platform support depends on the current yt-dlp extractor and each platform's terms. No universal downloader can guarantee every URL.
- Do not deploy this as an unrestricted public proxy. Add authentication, quotas, monitoring, and abuse controls before public launch.

## Features
- URL input and media metadata preview
- Video/audio format selection from formats exposed by yt-dlp
- Temporary download files with cleanup
- Domain allowlist, URL validation, rate limiting, request size limits
- Static responsive frontend suitable for GitHub Pages

## Local run
Requirements: Python 3.11+, FFmpeg (recommended).

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `frontend/index.html` using a local static server, e.g.:
```bash
python -m http.server 5500 --directory frontend
```
Set `frontend/config.js` `API_BASE_URL` to `http://127.0.0.1:8000`.

## Deploy
1. Push this repository to GitHub.
2. Deploy `backend/` as a Docker service or on a VPS. The included Dockerfile is in `backend/`.
3. Set environment variables from `.env.example`.
4. Set `frontend/config.js` to the deployed backend HTTPS URL.
5. Enable GitHub Pages from repository Settings → Pages → Deploy from a branch → `main` → `/frontend`.

## Environment variables
See `backend/.env.example`. Set `ALLOWED_ORIGINS` to the exact frontend origin(s), comma-separated.
Set `MAX_DOWNLOAD_MB` to a conservative value. For public deployment, set `API_KEY` and implement a proper user/authentication layer before allowing public downloads.

## Supported sources
The backend allows a configurable list of common public domains and uses yt-dlp extractors. Extractor availability changes over time. Some platforms may require login or restrict downloads; this app intentionally does not accept cookies or credentials and will fail rather than bypass access controls.

## Security notes
- Keep the backend private or protected until authentication and abuse prevention are configured.
- Never place secrets in `frontend/config.js` or commit `.env`.
- Review platform terms and local copyright law.
