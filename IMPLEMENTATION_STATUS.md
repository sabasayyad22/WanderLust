# Wanderlust — implementation status and engineering notes

## Preserved product constraints
- The unauthenticated landing page component and its styles were not edited.
- Existing visual palette, typography, navigation structure and established dashboard styling were retained.
- The existing React + TypeScript + Vite frontend and FastAPI + SQLAlchemy backend remain in place.
- Existing SQLite data file is retained unchanged in this delivery. The backend applies additive SQLite/PostgreSQL schema upgrades on startup and includes an Alembic revision for the added workspace schema; it does not drop tables or recreate user data.

## Architecture

```mermaid
flowchart LR
  U[Traveller] --> FE[React + TypeScript + Vite]
  FE --> API[FastAPI REST API]
  API --> AUTH[JWT authentication + ownership checks]
  API --> DB[(SQLAlchemy / SQLite or PostgreSQL)]
  API --> AI[Ollama local model adapter]
  API --> OSM[OpenStreetMap geocoding]
  API --> ROUTE[OSRM route alternatives]
  API --> WEATHER[Open-Meteo]
  API --> FX[Exchange-rate provider]
  API --> AM[Optional Amadeus test adapter]
  API --> FILES[Private local document storage]
```

## Work completed in this delivery

### Frontend
- Added a Travel Profile workspace after sign-in. It saves general travel defaults and communicates that trip-level settings remain independent.
- Added trip status selection (planning, upcoming, ongoing, completed) to My Trips.
- Added trip-scoped favourites and memories, with persisted records and a view of saved items.
- Added a Route Alternatives panel to Travel Tools. It requests real route geometries and displays selectable alternatives on an OpenStreetMap map.
- The landing page before signup was intentionally left unchanged.

### Backend
- Added additive fields for profile defaults, trip status/archive, trip-specific preferences and route metadata, plus an Alembic migration scaffold/revision.
- Added persistent trip collection records for favourites, memories and notes.
- Added trip review storage, restricted to completed trips and private by default.
- Added endpoints for trip status, trip preferences, trip duplication, trip collection, reviews, full travel profile and account data export.
- Added an OSRM/OpenStreetMap route-alternatives adapter. It reports measured distance/duration and route geometry returned by the provider; it does not claim scenic quality, road surface, tolls, traffic, closures or motorcycle suitability.
- Local AI connection failures now fall back to the existing clearly-labelled non-AI planning/discovery response instead of failing every request.
- Production startup now rejects the development JWT secret.
- Updated backend environment example to match the actual Ollama integration.

## API additions

- `GET/PUT /api/auth/travel-profile`
- `PUT /api/trips/{id}/status`
- `PUT /api/trips/{id}/preferences`
- `POST /api/trips/{id}/duplicate`
- `GET/POST /api/trips/{id}/collection`
- `DELETE /api/trips/{id}/collection/{item_id}`
- `GET/PUT /api/trips/{id}/review`
- `POST /api/routes/alternatives`
- `GET /api/account/export`

All new trip-owned endpoints first verify that the authenticated user owns the trip.

## Feature status and honest boundaries

| Capability | Status in this codebase | Remaining limitation |
|---|---|---|
| Landing page | Preserved | Not changed by this delivery |
| Registration/login | Existing implementation retained | No email verification, password reset or refresh-token rotation |
| Generic itinerary | Existing AI + fallback path | Fallback is a structured starter itinerary, not destination-verified advice |
| Local AI | Ollama adapter | Requires Ollama running and the configured model pulled locally |
| Travel profile | Added persistence + UI | Profile fields are optional defaults, not automatically applied to every prompt yet |
| Trip-specific mode | Existing feature retained | OSRM route service returns car/driving routes even when bike is selected; UI labels this limitation |
| Route alternatives | Added real provider alternatives + map | Public demo endpoint is not production infrastructure; no true scenic/better-road scoring |
| Trip status | Added | User changes status manually |
| Favourites/memories | Added trip-scoped persistence + UI | Photo uploads and share controls are not part of this increment |
| Reviews | Added backend persistence | Review form UI still needs a dedicated frontend surface |
| Expenses/packing | Existing implementation retained | No multi-currency accounting snapshots or group settlement |
| Social link import | Saves a source link for manual review | Instagram/YouTube extraction is not implemented; platform restrictions are respected |
| Flights/hotels | Existing Google search links and optional Amadeus test adapter | No live production inventory guarantee, booking, ticketing, payment or cancellation |
| Weather/FX | Existing public data adapters | External service uptime/rate limits apply |
| Visa/safety | Official reference links | No automated visa eligibility or live government advisory feed |
| Travel wallet | Private local file storage | Production needs malware scanning, encryption-at-rest/key management, cloud object storage and backup policy |
| Group planning | Owner-scoped idea voting | No invitations, roles, shared multi-user access or realtime collaboration |
| Offline mode | Not implemented | Requires service worker, sync conflict handling and licensed offline map data |

## Security and privacy notes
- JWT authentication and per-user filtering are present in existing routes; the new trip endpoints use `owned_trip`.
- Uploaded files are stored outside the public frontend and downloads require authentication.
- Keep `backend/.env` out of version control. Use a unique secret and explicit CORS origins in production.
- Before public launch, add rate limiting, account verification/password recovery, CSRF strategy appropriate to the chosen token storage, upload malware scanning, encryption/key management, audit logging, backups, monitoring, privacy/retention workflows and dependency vulnerability scanning.
- The included SQLite database contains existing project data and was preserved. Back it up before first launch of the updated backend.

## Verification performed in this workspace
- Python source syntax compilation: passed.
- TypeScript project check (`tsc -b`): passed after the frontend additions.
- Full Vite bundle build: not completed in this Linux workspace because the uploaded `node_modules` contains a macOS Rolldown optional native binding; run `npm install` on the target machine before `npm run build`.
- Backend import/integration tests: not completed because the execution workspace did not have the backend's `python-jose` dependency installed. Install `backend/requirements.txt` in a clean virtual environment, run `alembic upgrade head` from `backend/`, then run the smoke tests below.
- No claim is made that the app has passed a production deployment or live provider integration test.

## Local smoke test

Backend:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env  # Windows PowerShell
# macOS/Linux: cp .env.example .env
# Set SECRET_KEY in backend/.env before use
uvicorn app.main:app --reload --port 8000
```

Frontend (second terminal):

```bash
npm install
npm run build
npm run dev
```

Verify `/api/health`, register a test account, create a trip, update its status, add a favourite and memory, export account data, and calculate a route alternative. Confirm existing trips and saved places remain present.

## Production readiness
This is a substantially extended development build, not a fully certified production travel platform. Production use requires replacing public demo geocoding/routing endpoints with contracted or self-hosted services, completing the remaining items in the feature-status table, adding operational controls, and running end-to-end tests against the actual deployment environment.


## Extended feature increment (2026-12-03)

This increment adds working foundations and UI surfaces for several previously partial areas. It does **not** mean every external-service-dependent capability is production complete.

### Added in this increment
- Individual itinerary activity edit/add/remove APIs with trip ownership or accepted collaborator role checks; an itinerary editor surface is available in Travel Tools.
- Trip invitation links with expiry, viewer/editor roles, acceptance, revocation, shared-trip listing and a shared itinerary read endpoint. Invitation delivery is by link; SMTP invitation email and real-time presence are not configured.
- Private trip photo memories with JPEG/PNG/WebP content checks, 10 MB upload limit, authenticated retrieval/deletion and opt-in sharing with accepted trip members. Files remain on local private disk.
- Public HTTPS link preview for travel inspiration. It rejects local/private-network targets and does not bypass logins, redirects or platform controls. It extracts page metadata only; Instagram/YouTube destination extraction remains dependent on permitted platform metadata/captions/transcripts.
- Weather-threshold travel prompts from Open-Meteo forecast values and official visa/safety reference links. These are not government alert feeds or visa eligibility decisions.
- Password recovery endpoints with one-time 30-minute tokens. Production delivery requires SMTP environment configuration; development returns a token for local testing only.
- Basic per-IP/per-path in-memory rate limiting and a SQLite online backup script. The limiter is single-process only; use shared Redis or equivalent for multi-worker deployments.
- PWA shell caching and last-synced trip itinerary fallback from local storage. This does not cache maps, private documents, or allow offline edits/synchronization.
- Route alternatives now explicitly distinguish provider-derived shortest/fastest ranking from scenic/adventure/better-road dimensions that cannot be responsibly scored with the currently available route response.

### Updated feature status
| Priority | Feature | Current status after this increment | Remaining work
|---:|---|---|---|
| 1 | Intelligent route engine | Partial: OSRM alternatives; shortest/fastest comparison | Scenic/adventure/better-road scoring needs verified landscape, terrain, road-surface, elevation, toll and condition datasets plus a production routing provider.
| 2 | AI personalization | Partial: profile and trip preferences are included in local AI prompts | Preference learning from outcomes/reviews and stronger structured validation.
| 3 | Conversational AI | Partial: contextual chat plus separate itinerary editing controls | Chat must propose structured trip mutations and request confirmation before applying them.
| 4 | Voice assistant | Partial: browser speech-to-text input | Browser support varies; voice response and richer transcript correction remain.
| 5 | Social media imports | Partial: safe public page metadata preview | No guaranteed Instagram/YouTube content extraction; use permitted captions/transcripts or provider APIs.
| 6 | Complete itinerary editor | Partial: individual activity add/edit/remove | Drag-and-drop reordering, day-level editing and conflict-aware collaborative updates.
| 7 | Trip memories | Partial: text memories plus private photo gallery and opt-in trip sharing | Journal timeline, richer sharing controls and encrypted cloud image storage.
| 8 | Reviews | Partial: private review form and persistence | Feedback learning and public review moderation.
| 9 | Transport | Partial: flight/hotel search links and optional test provider | Real train/bus schedules, live inventory, booking, payment, cancellation and ticketing require commercial provider integrations.
| 10 | Group travel | Partial: expiring invite links, viewer/editor roles and shared itinerary endpoints | Email delivery, realtime presence, robust conflict resolution and full shared expense/planning workflows.
| 11 | Travel wallet | Partial: authenticated local document storage and photo storage | Encrypted cloud object storage, key management, malware scanning and offline secure access.
| 12 | Travel intelligence | Partial: forecast threshold prompts and official reference links | Government visa/safety feeds, destination-specific rules and scheduled alerts.
| 13 | Offline functionality | Partial: app shell and last-synced itinerary fallback | Offline map tiles/data licensing, edit queue, sync and conflict resolution.
| 14 | Production security | Partial: password recovery hooks, rate limiting, authenticated resource access and SQLite backup script | SMTP setup, distributed rate limiter, monitoring/alerting, encrypted backups, audit logs, full security review, automated tests and deployment hardening.

### Verification for this increment
- Python syntax compilation passed for the main API, extended API module and SQLite backup script.
- Backend runtime/import tests were blocked in this environment because `python-jose` is not installed.
- Frontend TypeScript/build verification was not run: `npm ci` did not finish in the available build environment. Run `npm ci` and `npm run build` on the target Mac.
- No claim is made that live routing, AI, SMTP, social-platform access, bookings, group multi-user flows or production deployment have been end-to-end tested.
