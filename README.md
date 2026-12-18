# Mixtape: playlist sharing

A playlist-sharing app with a static HTML/CSS/JavaScript frontend, a Django REST API, and Supabase-hosted PostgreSQL. Django owns account registration, password verification, JWT issuance/verification, and all database access. The frontend communicates only with the Django API. The frontend is deployed on Vercel and the API on Render.

## What works

- Django email/password registration and sign-in; Django issues signed, expiring JWT access tokens.
- Public playlists and the signed-in user's own private playlists; another user receives `404` for a private playlist.
- Playlist artwork, audio uploads and external track links, and account avatars stored in private Supabase Storage with access-checked signed URLs.
- Playlist and track create/read/update/delete API operations, zero-based track positions, and drag-to-reorder.
- Search playlists and tracks, follow/unfollow mixes, and browse a paginated most-followed list.
- Play uploaded and direct audio links in the app with seeking, shuffle, repeat, previous/next, pause/stop, and speed controls; signed-in users can like tracks; embed supported Audiomack tracks and rank in-app plays after 30 seconds of actual playback.
- Django role checks, ownership checks, request validation, and PostgreSQL row-level security.
- API tests cover registration, login, signed-token authentication, private visibility, role rejection, invalid input, and reorder behavior.

## Run locally

Requirements: Python 3.11+, Node.js 20.6+, and PostgreSQL 17+ (local PostgreSQL for development, Supabase PostgreSQL for deployment). SQLite can be used temporarily for API-only tests.

1. In PowerShell, from the project root:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

2. In pgAdmin, connect to your local PostgreSQL server, right-click **Databases → Create → Database**, create a database named `mixtape`, and use the login role for your local server as its owner. Set that role's password in your local `.env` `DATABASE_URL` (URL-encode any special characters in the password); do not paste it into chat or commit `.env`. Configure a long random `JWT_SECRET_KEY` in `.env` (separate from `DJANGO_SECRET_KEY`):

   ```powershell
   $env:DJANGO_SECRET_KEY = "use-a-long-random-value"
   $env:DJANGO_DEBUG = "true"
   $env:JWT_SECRET_KEY = "use-a-different-long-random-value"
   $env:DATABASE_URL = "postgresql://postgres:YOUR_LOCAL_PASSWORD@127.0.0.1:5432/mixtape"
   $env:FRONTEND_ORIGINS = "http://localhost:8001,http://127.0.0.1:8001"
   ```

   Keep both Django and JWT secrets, and the database URL, on the backend only. To temporarily run API-only tests on SQLite, set `DATABASE_URL=sqlite:///db.sqlite3`.
3. Run Django migrations, optionally load the ten sample database rows, and start the API:

   ```powershell
   python manage.py migrate
   python manage.py seed_playlists
   python manage.py runserver
   ```

   The seed command inserts two playlists and eight tracks. It is safe to run again.
4. Configure and build the frontend from the project root. The frontend needs only the public Django API base URL in `frontend\.env.local`:

   ```powershell
   Copy-Item frontend\.env.example frontend\.env.local
   # Edit frontend\.env.local and set API_BASE_URL to your Django API origin.
   node --env-file=frontend\.env.local frontend\build.mjs
   ```

   In a second terminal, serve the generated `dist` directory:

   ```powershell
   python -m http.server 8001 --directory frontend\dist
   ```

   Visit `http://127.0.0.1:8001`. `frontend\.env.local` is ignored by Git; it must contain only `API_BASE_URL`, never a database credential or JWT signing key.
5. Run the tests with `python manage.py test`.

The API is rooted at `/api/`. Open the interactive Swagger UI at `http://127.0.0.1:8000/api/docs/`; the OpenAPI schema is at `/api/schema/` and ReDoc at `/api/redoc/`. Register at `POST /api/auth/register/` or sign in at `POST /api/auth/login/`; both return a Django-signed access token. Use **Authorize** in Swagger or send `Authorization: Bearer <access_token>` from the frontend. Tokens expire after the configured `JWT_ACCESS_TOKEN_LIFETIME_MINUTES` (24 hours by default).

### Curl walkthrough (PowerShell)

Register or sign in through the app and copy the access token from the browser's request to `/api/auth/login/` or `/api/auth/register/`.

```powershell
$env:API = "http://127.0.0.1:8000"
$env:TOKEN = "PASTE_A_TEST_USER_ACCESS_TOKEN"
curl.exe -i "$env:API/api/playlists/" -H "Authorization: Bearer $env:TOKEN"
curl.exe -i -X POST "$env:API/api/playlists/" -H "Authorization: Bearer $env:TOKEN" -H "Content-Type: application/json" -d '{"name":"Road trip","is_public":true}'
```

Copy the returned playlist ID and track IDs to test adding and reordering tracks:

```powershell
$env:PLAYLIST_ID = "PASTE_PLAYLIST_UUID"
curl.exe -i -X POST "$env:API/api/playlists/$env:PLAYLIST_ID/tracks/" -H "Authorization: Bearer $env:TOKEN" -H "Content-Type: application/json" -d '{"title":"First song","url":"https://example.com/first-song"}'
curl.exe -i -X PATCH "$env:API/api/playlists/$env:PLAYLIST_ID/tracks/reorder/" -H "Authorization: Bearer $env:TOKEN" -H "Content-Type: application/json" -d '{"track_ids":["TRACK_UUID_1","TRACK_UUID_2"]}'
curl.exe -i "$env:API/api/analytics/most-followed/" -H "Authorization: Bearer $env:TOKEN"
curl.exe -i "$env:API/api/analytics/most-played/" -H "Authorization: Bearer $env:TOKEN"
```

The reorder request must include every track UUID in the playlist exactly once. `curl.exe -i` prints the status line so you can verify success (`200`), invalid input (`400`), missing/private (`404`), and wrong role (`403`).

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/docs/` | Interactive Swagger UI |
| GET | `/api/schema/` | OpenAPI schema |
| GET | `/api/redoc/` | ReDoc API documentation |
| POST | `/api/auth/register/` | Create an account and return a JWT |
| POST | `/api/auth/login/` | Verify credentials and return a JWT |
| GET | `/api/auth/me/` | Return the authenticated account |
| POST, DELETE | `/api/auth/me/avatar/` | Upload or remove the account avatar |
| GET, POST | `/api/playlists/` | List visible playlists (paginated) or create one |
| GET, PATCH, DELETE | `/api/playlists/{id}/` | Read, update, or delete an owned playlist |
| POST, DELETE | `/api/playlists/{id}/artwork/` | Upload or remove playlist artwork |
| GET, POST | `/api/playlists/{id}/tracks/` | List or add tracks |
| PATCH | `/api/playlists/{id}/tracks/reorder/` | Set order with `{"track_ids":["uuid", "..."]}` |
| PATCH, DELETE | `/api/tracks/{id}/` | Update or remove an owned track |
| POST | `/api/tracks/{id}/play/` | Record an authenticated play after 30 seconds of in-app audio playback |
| POST, DELETE | `/api/tracks/{id}/like/` | Like or unlike a visible track |
| POST, DELETE | `/api/playlists/{id}/follow/` | Follow or unfollow a public playlist |
| GET | `/api/analytics/most-followed/` | Paginated most-followed visible playlists |
| GET | `/api/analytics/most-played/` | Paginated most-played tracks in visible playlists |
| GET | `/api/health/` | Render health check |

List responses use the standard paginated shape (`count`, `next`, `previous`, `results`). Track positions start at `0`. Bad input returns `400`; missing or inaccessible records return `404`; an authenticated account with a non-`user` app role receives `403`.

Playlist artwork and account avatars accept image uploads up to 5 MB; track audio accepts MP3, M4A, AAC, OGG, WAV, or WebM up to 25 MB. Track uploads can coexist with external links. Playlist artwork/audio follow playlist visibility and ownership; signed-in users can see account avatars. Supabase Storage objects remain private and signed URLs expire after one hour. Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET` in the backend environment; never put the service-role key in the frontend.

Uploaded audio and direct links ending in a supported audio extension play with the app's audio player. Supported Audiomack song links use the provider's embed; Boomplay and other unsupported links open externally. Provider embeds cannot reliably report listening progress to this app, so only uploaded/direct audio is ranked, once per listening session after 30 seconds of advancing playback. Plays are stored without listener identities.

## PostgreSQL row-level security

`python manage.py migrate` enables and forces RLS on the playlist, track, follow, play, and like tables in PostgreSQL. Django sets the verified JWT user's subject with transaction-local Postgres settings before API queries. SQLite skips RLS and is intended only for local tests.

Use a dedicated PostgreSQL login for `DATABASE_URL` that does **not** have `BYPASSRLS`; keep it as the table owner so Django migrations can create/update tables. The migration forces RLS even for table owners. The API's ownership and visibility checks remain in place as a second boundary.

## Deploy in phases

### Phase 1 — Supabase PostgreSQL and Django API on Render

1. Create a Supabase project and use its PostgreSQL connection URI as Render's `DATABASE_URL`. Use the session pooler URI if your Render service cannot reach Supabase's direct IPv6 database endpoint. URL-encode special characters in the database password. Supabase Auth is not used by the app; Django owns accounts and JWTs.
2. In Supabase **Storage**, create a private bucket named `playlist-media`. Copy the project URL and the backend service-role key from the Supabase project settings; the key bypasses Storage RLS, so keep it only in Render/backend secrets. Django stores object paths in PostgreSQL and returns one-hour signed URLs only after its playlist/account access checks.
3. Push this project to a Git provider and create a Render **Blueprint** from `render.yaml`. The blueprint builds the root `Dockerfile`.
4. Configure the Render environment:

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | Supabase PostgreSQL connection URI (secret) |
   | `SUPABASE_URL` | Supabase project URL |
   | `SUPABASE_SERVICE_ROLE_KEY` | Supabase backend service-role key (secret) |
   | `SUPABASE_STORAGE_BUCKET` | `playlist-media` (private bucket) |
   | `DJANGO_SECRET_KEY` | Generated by the Blueprint; keep private |
   | `JWT_SECRET_KEY` | Separately generated by the Blueprint; keep private |
   | `DJANGO_DEBUG` | `false` |
   | `DJANGO_ALLOWED_HOSTS` | `xx.onrender.com` (hostname only) |
   | `JWT_ISSUER` | `mixtape-api` |
   | `JWT_AUDIENCE` | `mixtape-frontend` |
   | `JWT_ACCESS_TOKEN_LIFETIME_MINUTES` | `1440` |
   | `FRONTEND_ORIGINS` | Exact Vercel production origin, e.g. `https://your-project.vercel.app` |

   Add any custom Render API hostname to `DJANGO_ALLOWED_HOSTS` and any custom Vercel domain to `FRONTEND_ORIGINS`. For Vercel Preview deployments, add each preview origin you intend to use.

   For copy/paste, `render.env.example` contains the non-secret Render values. Replace `https://your-project.vercel.app` with your Vercel production origin. Set `DATABASE_URL` separately from Supabase and use the Blueprint-generated Django/JWT secrets; do not add those secret values to the example file.
5. Deploy. The container runs migrations before Gunicorn starts. Django application logs and Gunicorn startup/error/access logs are written to stdout, so view them in the Render service's **Logs** tab. Access entries include the method, path (without query parameters), status, and request duration. Verify `https://xx.onrender.com/api/health/` and `https://xx.onrender.com/api/docs/`.

### Phase 2 — HTML/CSS/JS on Vercel

1. Import the same repository into Vercel and set the project **Root Directory** to `frontend`. `frontend/vercel.json` runs `node build.mjs` and publishes `dist`; no frontend package installation is required.
2. Set `API_BASE_URL` for Vercel Production (and Preview if used) to `https://xx.onrender.com`, with no trailing slash or `/api` suffix. Copy the line from `frontend/.env.production.example`; this is the only frontend environment variable. No Supabase credentials, database URL, password, or JWT secret belongs in Vercel. The build has the same Render URL as a fallback if the variable is omitted.
3. After the first deploy, set Render's `FRONTEND_ORIGINS` to the exact Vercel origin and redeploy the API.
4. Register two test accounts. Create a private playlist as the first user and open its URL as the second; the API must return `404` with a clear private-playlist message. Reorder tracks and confirm the screen updates only after the API accepts the new order.

## Partner exercise

Use the API paths and bearer-token format above for the curl walkthrough. The reorder flow is: **browser drag event → `PATCH /tracks/reorder/` with ordered IDs → Django authenticates/authorizes and persists positions → `200` with reordered tracks → browser redraws the list**. On a rejected request, the screen shows the API message; missing/private playlists return `404`, invalid order data returns `400`, and wrong roles return `403`.
# playlist
# msplaylist
