https://wander-lust-two-mu.vercel.app/

# WanderLust — AI Travel Planner

AI-powered personalized travel planning application.

Wanderlust is a full-stack travel-planning MVP. It includes a React/TypeScript web app and a FastAPI backend with persistent accounts, trips, expenses, saved places, packing lists, group ideas/voting and private document uploads. It also includes provider adapters for AI itinerary/chat, Google Places, Amadeus test flight/hotel search, Open-Meteo weather and exchange rates.

**Important:** “End-to-end” here means the core application workflows run through the frontend, API and database. It is not yet a production travel agency or booking engine. Real flight/hotel booking, visa eligibility, official safety feeds, automatic social-media extraction, live group invitations/realtime collaboration, cloud document storage, offline sync and payments require separate provider contracts, credentials, infrastructure and testing. The app intentionally does not invent live inventory or visa decisions.

## Stack

- Frontend: React 19, TypeScript, Vite, Tailwind CSS v4, Framer Motion, Lucide
- Backend: FastAPI, SQLAlchemy, JWT auth, Pydantic
- Local database: SQLite
- Production-compose database: PostgreSQL
- Private development uploads: local backend volume

## Run on macOS (zsh)

Open two terminals in the project root.

### Terminal 1 — backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python3 -m pip install -r requirements.txt
alembic upgrade head
python3 -m uvicorn app.main:app --reload --port 8000
```

The backend loads `backend/.env`. API docs: http://localhost:8000/docs.

### Terminal 2 — frontend

```bash
cd /path/to/wanderlust
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173.

For Windows PowerShell, activate the backend environment with `.venv\Scripts\Activate.ps1`. Use `python` if it is installed, otherwise `py -3`.

## First use

1. Create an account on the registration screen (password minimum 8 characters).
2. Open **AI planner**, choose destination, dates, duration, budget, travel vibe and interests.
3. Generate the itinerary and save it to **My trips**.
4. Add expenses and packing items in **Travel wallet**; upload a PDF or image document.
5. Use **Travel tools** for weather, exchange rates, maps/places, flight/hotel search and official travel-resource links.
6. Use **Group planner** for trip idea voting and **AI assistant** for trip-aware help.

## Environment variables

Frontend `.env`:

- `VITE_API_URL=http://localhost:8000/api`

Backend `backend/.env` (copy from `backend/.env.example`):

- `DATABASE_URL`: SQLite by default; use a PostgreSQL URL for deployment.
- `SECRET_KEY`: set a unique random secret of at least 32 characters before any public deployment.
- `CORS_ORIGINS`: comma-separated allowed frontend origins.
- `UPLOAD_DIR`: private document storage directory.
- `OLLAMA_URL` and `OLLAMA_MODEL`: connect the backend to a local Ollama server/model (default `http://localhost:11434/api/chat` and `qwen3:8b`). Without Ollama, itinerary/discovery use clearly labelled fallbacks and chat uses a guided response.
- `GOOGLE_MAPS_API_KEY`: enables Google Places text search. Without it, the app offers Google Maps search links.
- `AMADEUS_CLIENT_ID` and `AMADEUS_CLIENT_SECRET`: enable Amadeus test-environment flight/hotel search. Test results are not bookable production inventory.

Never put secret provider keys in the frontend `.env`, source code, or a public Git repository.

## Implemented workflows and current boundaries

| Feature | Current implementation | Boundary / next integration |
|---|---|---|
| 1. AI itinerary | Generate day-wise morning/afternoon/evening plans; save to DB | Ollama local model for personalized generation; verify venues/routes and opening hours |
| 2. Destination discovery | AI-backed or curated fallback recommendations | Ollama local model and verified seasonal destination data |
| 3. Budget planner | Persistent expenses, categories, totals and budget field | Live flight/stay cost estimation needs supplier inventory |
| 4. Interactive map | Google Maps links; optional Google Places search | Embedded map, geocoding, directions and route optimization need Maps configuration |
| 5. Vibe planning | Vibe/interests passed to itinerary generator | Ollama local model improves personalization |
| 6. Social import | Save an Instagram/TikTok/blog URL for review | Automatic extraction depends on platform APIs, permissions and content availability |
| 7. Dynamic assistant | Trip-aware assistant endpoint | Ollama local model; live alerts need weather/airline feeds and background jobs |
| 8. Group planner | Persisted idea creation and voting | Current votes are owner-scoped; invitations, member roles and realtime collaboration are future work |
| 9. Travel wallet | Private local file uploads/downloads and packing checklist | Cloud object storage, malware scanning and offline sync needed for production |
| 10. Local insider | Places search through Google Places or maps links | Provider key and verification of opening hours/ratings |
| 11. Flight/hotel | Amadeus test API adapters | Production supplier approval, booking, ticketing, payment and cancellation integrations not included |
| 12. Safety | Official travel-advice links | Licensed/current advisory feed and localized emergency data needed; do not treat links as emergency service |
| 13. Visa | Official IATA/government source links | No automated visa eligibility determination; use official embassy/immigration sources |
| 14. Multi-currency | Live exchange-rate conversion and expense currency labels | Group settlement and rate snapshots need more accounting logic |
| 15. Voice assistant | Browser speech-to-text input where supported | Browser support varies; spoken response and robust voice workflow are future work |

## API overview

- `GET /api/health`
- `POST /api/auth/register`, `POST /api/auth/login` (JSON), `POST /api/auth/token` (OAuth2 form), `GET/PATCH /api/auth/me`
- `GET/POST /api/trips`, `GET/PATCH/DELETE /api/trips/{id}`
- `POST /api/ai/itinerary`, `/api/ai/destinations`, `/api/ai/assistant`
- `GET/POST/DELETE /api/expenses`, `GET /api/expenses/summary`
- `GET/POST/DELETE /api/places/saved`, `POST /api/import/social`
- `GET/POST/PATCH/DELETE /api/packing`
- `GET/POST /api/groups/ideas`, `POST /api/groups/ideas/{id}/vote`
- `GET/POST/DELETE /api/wallet/documents`, `GET /api/wallet/documents/{id}`
- `GET /api/weather`, `GET /api/currency/convert`, `GET /api/places/search`
- `GET /api/flights/search`, `GET /api/hotels/search`, `GET /api/travel/requirements`
- `GET/PUT /api/auth/travel-profile`
- `PUT /api/trips/{id}/status`, `PUT /api/trips/{id}/preferences`, `POST /api/trips/{id}/duplicate`
- `GET/POST /api/trips/{id}/collection`, `DELETE /api/trips/{id}/collection/{item_id}`
- `GET/PUT /api/trips/{id}/review`, `POST /api/routes/alternatives`, `GET /api/account/export`
- `GET /api/features`, `GET /api/integrations/status`

## Docker Compose (local deployment smoke environment)

Docker Compose starts PostgreSQL, the API and the static frontend. Create a root `.env` file (not committed) with:

```dotenv
POSTGRES_PASSWORD=replace-with-a-strong-database-password
SECRET_KEY=replace-with-a-random-secret-at-least-32-characters
OLLAMA_URL=http://host.docker.internal:11434/api/chat
OLLAMA_MODEL=qwen3:8b
GOOGLE_MAPS_API_KEY=
AMADEUS_CLIENT_ID=
AMADEUS_CLIENT_SECRET=
```

Then run:

```bash
docker compose up --build
```

Open http://localhost:8080; API docs are at http://localhost:8000/docs.

This compose file is a local deployment baseline, not a hardened public production deployment. For production add HTTPS/reverse proxy, secure secrets management, rate limiting, account/email verification, password reset, database migrations/backups, monitoring, malware scanning, cloud object storage, privacy/terms/consent, data export/deletion and provider-specific compliance. Configure the frontend API URL for your actual public API hostname when building.

## Verification note

The source files have been syntax-checked for Python. A full frontend production build and live API integration test still need to be run on the developer machine after `npm install` and `pip install -r requirements.txt`, because this build workspace had no package-registry network access. Do not assume the application has passed those runtime tests until `npm run build` and the documented smoke tests pass locally.

See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for the updated architecture, newly implemented trip/profile/route capabilities, security notes, known limitations and verification results. The route alternatives endpoint uses public OSRM demo infrastructure for development only; it is not a production SLA service.

## Extended feature APIs (December 2026)

This build includes additional APIs for itinerary activity editing, invitation-based trip collaboration, private photo memories, public-link metadata preview, forecast-based travel prompts and password recovery. See `IMPLEMENTATION_STATUS.md` for the exact working/partial/missing status and provider limitations.

### Database migration

From `backend/` with the virtual environment active:

```bash
python -m alembic upgrade head
```

The backend also performs additive table creation at startup for local development. Back up your database before upgrading:

```bash
python scripts/backup_sqlite.py
```

### Password recovery email

For production, configure `APP_ENV=production`, a strong unique `SECRET_KEY`, `APP_PUBLIC_URL`, and the `SMTP_*` settings in `backend/.env`. In development only, the forgot-password API returns a one-time reset token for local testing. Never expose that development mode publicly.

### Offline support

The PWA caches the application shell and the browser stores the last-synced trip list for read-only fallback. It does not cache map tiles, private wallet documents or support offline edits/sync. Do not treat it as a full offline navigation system.
