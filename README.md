# Atelier — Virtual Fashion Assistant

A full-stack virtual fashion studio. Upload a portrait, get a quick read on
skin tone & face shape, pick a context (gender, city + live weather, occasion,
event, style), browse a curated catalog, and try a garment on virtually.

> User-facing copy intentionally never mentions the underlying models or
> service names — they're hidden behind friendly product language.

## Stack

- **Frontend**: React 18 + Vite + Tailwind CSS (SPA)
- **Backend**: FastAPI (Python 3.10+) with async AI orchestration
- **Database**: PostgreSQL (SQLAlchemy 2.x)
- **Auth**: JWT + bcrypt
- **Vision analysis**: OpenRouter (multimodal LLM, configurable)
- **Outfit recommend**: OpenRouter vision (with rule-based fallback)
- **Weather**: OpenWeather
- **Virtual try-on**: `yisol/IDM-VTON` HF Space via `gradio_client`
- **Deployment**: Heroku monorepo (single dyno serves API + built frontend)

## Project structure

```
fypv2/
├── .env                    # API keys & secrets (not committed)
├── Procfile                # Heroku web process
├── package.json            # Heroku postbuild → compiles frontend
├── runtime.txt             # Python version for Heroku
├── docs/                   # Project documentation
├── backend/
│   ├── app/                # FastAPI application
│   │   ├── routes/         # API routers (auth, analysis, context, catalog, tryon, sessions)
│   │   ├── services/       # OpenRouter, VTON, weather, catalog helpers
│   │   └── models.py       # SQLAlchemy models
│   └── requirements.txt
└── frontend/               # Vite + React + Tailwind
    └── src/                # React components & API client
```

## 1. Configure secrets

Create a `.env` file in the project root (or `backend/.env`):

```env
# Database — use your own credentials; never commit real values
DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/DATABASE_NAME

# OpenRouter (portrait analysis + catalog recommend)
OPEN_ROUTER_API_KEY=your_openrouter_key
OPENROUTER_MODEL=google/gemma-4-26b-a4b-it:free
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_HTTP_REFERER=http://localhost:5173
OPENROUTER_APP_TITLE=Atelier

# Hugging Face (IDM-VTON Space)
HF_TOKEN=your_hf_token
VTON_SPACE=yisol/IDM-VTON

# Weather
OPENWEATHER_API_KEY=your_openweather_key

# Auth — change in production
JWT_SECRET=change-me-in-production-use-openssl-rand-hex-32

# CORS (comma-separated origins)
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# Optional: after each uvicorn restart, the SPA clears the stored JWT (single API instance only)
BOOT_TOKEN_INVALIDATION=false

# Optional: max garments sent to the recommend model (default 12)
CATALOG_RECOMMEND_MAX_ITEMS=12
```

On Heroku, set `DATABASE_URL` via the Postgres add-on (injected automatically).
Do not hard-code production credentials in the repo.

## 2. Postgres

Create a local database and role, then point `DATABASE_URL` at it:

```bash
sudo -u postgres psql <<'SQL'
CREATE USER your_db_user WITH PASSWORD 'your_db_password';
CREATE DATABASE atelier OWNER your_db_user;
GRANT ALL PRIVILEGES ON DATABASE atelier TO your_db_user;
SQL
```

The schema is created automatically on backend boot via SQLAlchemy
`create_all`. It does not alter or drop existing columns on already-migrated
databases; for a clean schema match during development, drop and recreate the
database (or use a new database name) before starting the API.

## 3. Backend (local)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# seed brands & garments
python -m app.seed

# run the API
uvicorn app.main:app --reload --port 8000
```

API docs at http://localhost:8000/docs.

> The first virtual try-on call may need to warm up the HF Space (30–60s).
> No local background-removal models are loaded — raw portrait and garment
> images are sent directly to the Hugging Face IDM-VTON space.

## 4. Frontend (local)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to the
backend on port 8000.

## 5. Heroku deployment

The repo is a **monorepo**: one dyno runs Uvicorn and serves the compiled React
app from `frontend/dist/`.
**Live URL:** https://virtual-fashion-4915590b870b.herokuapp.com/
```bash
# From repo root — Heroku uses:
#   Procfile      → uvicorn backend.app.main:app
#   package.json  → heroku-postbuild compiles frontend
#   runtime.txt   → Python 3.10
```

Set config vars on Heroku for all keys in the `.env` example above (except
`DATABASE_URL`, which Heroku Postgres provides). Add `CORS_ORIGINS` with your
Heroku app URL.

## API surface (all under `/api`)

Most routes require a `Authorization: Bearer <JWT>` header (register/login first).

| Method | Path | Purpose |
| ------ | ---- | ------- |
| GET | `/health` | Liveness probe (optional `boot_id` when token invalidation is on) |
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Issue JWT access token |
| GET | `/auth/me` | Current user profile |
| POST | `/analyze` | Multipart portrait upload → skin tone + face shape |
| GET | `/cities` | Major Pakistan cities |
| GET | `/weather?city=` | Current weather for the given city |
| POST | `/context` | Persist gender / city / occasion / event / style on the session |
| GET | `/brands` | List brands |
| GET | `/garments` | Filter by `gender`, `event`, `style`, optional `feels_like_c` |
| POST | `/garments/recommend` | AI-ranked outfit pick for the current session |
| GET | `/garments/{id}` | Single garment metadata |
| GET | `/garments/{id}/image` | Proxied catalog product image |
| POST | `/tryon` | Virtual try-on (raw portrait + garment → HF IDM-VTON) |
| GET | `/sessions` | Recent session history for the logged-in user |
| GET | `/sessions/{id}` | Single session metadata |
| GET | `/sessions/{id}/portrait` | Portrait bytes (owner only) |
| GET | `/sessions/{id}/tryon` | Try-on result bytes (owner only) |

Portraits and try-on results are stored in PostgreSQL (`BYTEA` / `LargeBinary`)
and served only through authenticated, owner-scoped image routes.

## Schema

- **users** — `id, email, password_hash, full_name, birth_date, created_at`
- **brands** — `id, name, slug, description, logo_url, website`
- **garments** — `id, brand_id, title, gender, event, style, image_url, product_url, product_type, tags, price, color`
- **user_sessions** — `id, user_id, created_at, portrait_data, portrait_mime, skin_tone, face_shape, analysis_raw, gender, city, weather, occasion, event, style, selected_garment_id, tryon_data, tryon_mime`

Catalog garment images are external URLs (proxied by the API). User portraits
and try-on outputs are private binary blobs on the session row.

## Workflow

1. **Auth** — User registers and signs in; the SPA stores a JWT for protected calls.
2. **Upload** — Portrait bytes are stored on the session row and sent to
   OpenRouter. The model returns `{ skin_tone, face_shape }`.
3. **Context** — Gender, city (Pakistan dropdown), occasion, event, and style.
   The city triggers a live OpenWeather lookup persisted on the session.
4. **Catalog** — Garments filtered by `gender × event × style`, with optional
   warm-weather filtering from `feels_like_c`. OpenRouter (or rule-based fallback)
   highlights one recommended look.
5. **Try-On** — Raw portrait and catalog garment image are passed to the
   IDM-VTON Hugging Face space via `gradio_client`. No local image processing
   on the server.
6. **Result** — Final try-on image stored on the session and shown in the SPA.
   History is available under **My Looks** (`GET /api/sessions`).

## Privacy notes

- User portraits and try-on images: **PostgreSQL BYTEA**, not S3 or third-party buckets.
- Sensitive image routes require JWT + session ownership check.
- Passwords: **bcrypt-hashed**; never stored in plain text.
