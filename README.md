# Scholar Lens

**AI-Powered Research Intelligence, Novelty Assessment, Governance & Collaboration Platform**

Scholar Lens is a full-stack academic research management and intelligence platform built with Django. It unifies literature discovery, PDF extraction, AI-assisted paper analysis, weighted multi-dimensional research evaluation, hybrid search, institutional researcher directories, shared facility booking, funding tracking, research openings, milestone monitoring, and academic-year analytics.

---

## Table of Contents

1. [Overview & Problem Statement](#overview--problem-statement)
2. [Project Objectives](#project-objectives)
3. [Main Features](#main-features)
4. [Technology Stack](#technology-stack)
5. [Architecture Overview](#architecture-overview)
6. [System Components](#system-components)
7. [Project Directory Structure](#project-directory-structure)
8. [Prerequisites](#prerequisites)
9. [Installation & Dependencies](#installation--dependencies)
10. [Environment Configuration](#environment-configuration)
11. [Database Setup](#database-setup)
12. [Local Execution](#local-execution)
13. [Testing Instructions](#testing-instructions)
14. [Build Instructions](#build-instructions)
15. [Deployment Instructions](#deployment-instructions)
16. [Troubleshooting](#troubleshooting)
17. [Contribution Guidelines](#contribution-guidelines)
18. [License](#license)

---

## Overview & Problem Statement

Academic departments and research teams frequently track papers, researcher expertise, lab equipment reservations, project milestones, grant deadlines, and student research openings across disconnected spreadsheets, drives, and ad-hoc tools. Meanwhile, evaluating literature quality and identifying high-impact research gaps remains manual and slow.

**Scholar Lens** solves this fragmentation by combining:
- Centralized institutional research records (researchers, papers, projects, facilities, funding calls, and openings),
- Automated metadata ingestion, deduplication, and author disambiguation,
- Multi-factor hybrid retrieval alongside AI-powered paper summarization, gap detection, and question answering,
- Role-aware governance workflows for Students, Faculty, Facility Custodians, Research Office staff, Deans, and Administrators.

---

## Project Objectives

- Provide an authenticated, role-aware academic workspace supporting both local credential login and optional Google OAuth2 Single Sign-On.
- Automate PDF text extraction, section detection, chunking, publication import (ORCID, Crossref, Scopus, Google Scholar), and duplicate detection.
- Deliver structured AI paper intelligence (summaries, gap analysis, paper Q&A) with resilient offline/analytical fallbacks when API keys are omitted.
- Implement a transparent 7-dimension weighted research evaluation and similarity comparison engine.
- Streamline operational research workflows including interactive facility slot booking, milestone risk alerts, funding deadlines, collaboration suggestions, and academic-year analytics.

---

## Main Features

### Authentication, Sessions & Access Control
- Role-based workflows across Student, Faculty, Admin, Facility Custodian, Research Office, and Dean permissions (`accounts`, `dashboard`).
- Sliding 30-day persistent sessions (`SESSION_SAVE_EVERY_REQUEST = True`), signed-cookie serverless session hydration (`ServerlessSessionHydrationMiddleware`), and deterministic bootstrap accounts via `init_admin` / `seed_demo_data`.
- Optional Google OAuth2 / OpenID Connect SSO (`accounts/google_auth.py`).

### Research Intelligence & AI (`ai_engine`, `evaluation`, `search`, `papers`)
- **Paper Management & PDF Processing**: Upload PDFs, extract full text and page-mapped sections with PyMuPDF, detect near-duplicates (`papers/dedup.py`), disambiguate authors (`papers/authors.py`), and import metadata via ORCID, Crossref, Scopus, or SerpApi (`papers/importers.py`, `papers/scholar_service.py`).
- **AI Paper Summarization, Gap Radar & Ask Your Paper**: Supports OpenAI (`OPENAI_API_KEY`) and Google Gemini via OpenAI-compatible endpoints (`GEMINI_API_KEY`) with structured JSON parsing and deterministic analytical fallback when unconfigured.
- **7-Dimension Research Evaluation**: Evaluates papers using canonical weights defined in `scholar_lens/settings.py`: Potential Novelty (20%), Research Gap (15%), Methodology (15%), Contribution (15%), Evidence Quality (15%), Technical Strength (10%), and Clarity (10%).
- **Hybrid Search & Expertise Discovery**: Multi-factor search (`search`) and indexed expertise matching across researcher profiles (`researchers/search_index.py`).

### Governance, Collaboration & Operations
- **Projects & Milestones (`projects`)**: Project lifecycle tracking, member roles, milestone progress, and at-risk milestone detection (`check_milestone_risk`).
- **Collaboration Network (`collaboration`)**: Graph visualization, collaboration requests, and computed researcher suggestions (`compute_collaboration_suggestions`).
- **Facilities & Slot Booking (`facilities`)**: Interactive calendar slot reservation, custodian management, approvals, and utilization reporting.
- **Funding & Openings (`funding`, `opportunities`)**: Funding call directory, applications, deadline alert command (`send_funding_alerts`), research openings board, and CV attachments.
- **Research Office & Academic Analytics (`analytics`, `dashboard`)**: Academic-year reports (with Dean-level per-researcher productivity), audit logging, and notification feeds.
- **Read-Only JSON API (`scholar_lens/api.py`)**: Authenticated endpoints under `/api/` for researchers, publications, expertise search, openings, projects, facilities, bookings, funding calls, and research analytics.

---

## Technology Stack

- **Backend**: Python 3.11+, Django 4.2 (`Django>=4.2,<5.0`), Gunicorn, WhiteNoise
- **Database**: PostgreSQL 15+ (`psycopg2-binary`, `dj-database-url`) or SQLite (local fallback & serverless `/tmp/db.sqlite3`)
- **AI & PDF/Data Processing**: `openai` SDK (OpenAI & Gemini OpenAI-compatible APIs), PyMuPDF (`fitz`), NumPy, `tiktoken`, RapidFuzz, Pillow
- **Auth & Storage**: `google-auth`, `django-storages[boto3]` + `boto3` (optional Cloudflare R2 / S3 media storage), `python-dotenv`
- **Frontend**: Django Templates, HTML5, Vanilla CSS (`institutional_tokens.css`, `style.css`, `ums.css`), Vanilla JavaScript, Chart.js
- **Testing & CI**: Django `TestCase` / `TransactionTestCase` suite (`tests/`), Cypress 13 + `cypress-axe` + `axe-core` E2E/accessibility suite (`cypress/`), GitHub Actions (`.github/workflows/ci.yml`)
- **Container & Deployment**: Docker (`Dockerfile`, `docker-compose.yml`), Render (`render.yaml`, `build.sh`), Vercel (`vercel.json`, `build_files.sh`), Procfile (`Procfile`)

---

## Architecture Overview

```text
Browser / HTTP Client
  │
  ▼
WSGI Application (scholar_lens/wsgi.py) / Gunicorn / Vercel Python Runtime
  │
  ▼
Middleware Pipeline (ExceptionCaptureMiddleware -> SecurityMiddleware ->
  WhiteNoiseMiddleware -> SessionMiddleware -> ServerlessSessionHydrationMiddleware ->
  CommonMiddleware -> CsrfViewMiddleware -> AuthenticationMiddleware -> Messages/XFrame)
  │
  ▼
URL Router (scholar_lens/urls.py -> App urls.py & /api/ endpoints in scholar_lens/api.py)
  │
  ├──▶ Django Views, Forms & Role/Permission Decorators
  ├──▶ Service Layer (ai_engine, evaluation, search, papers importers/dedup, analytics metrics)
  ├──▶ Django ORM ──▶ PostgreSQL (DATABASE_URL / USE_POSTGRES) or SQLite
  ├──▶ Static & Media ──▶ WhiteNoise + FileSystemStorage or Cloudflare R2 (django-storages)
  └──▶ External APIs ──▶ OpenAI / Gemini API, Google OAuth2, ORCID / Crossref / Scopus / SerpApi
```

---

## System Components

| Package / App | Responsibility |
|---|---|
| `scholar_lens` | Core settings, URLs, WSGI/ASGI entry points, middleware, context processors, storage backend, JSON API (`/api/`) |
| `accounts` | Authentication, registration, profile editing, password management, Google OAuth2 SSO, serverless session hydration helpers, `init_admin` |
| `researchers` | Researcher profiles, departments, verification workflows, expertise search indexing, `rebuild_expertise_index` |
| `papers` | Paper CRUD, PDF text/chunk handling, deduplication, author disambiguation, ORCID/Crossref/Scopus/Scholar import (`import_publications`) |
| `projects` | Research projects, team tracking, milestones, automated risk checks (`check_milestone_risk`) |
| `collaboration` | Collaboration requests, network graph, suggestion engine (`compute_collaboration_suggestions`) |
| `ai_engine` | Paper summarization, research gap radar, RAG Q&A chat history, dual OpenAI/Gemini client & fallbacks |
| `evaluation` | 7-dimension weighted research evaluation reports and pairwise similarity analysis |
| `search` | Hybrid keyword + semantic paper search and expertise search views |
| `dashboard` | Landing page, role dashboards, Research Office hub, audit log helpers, `seed_demo_data`, `sync_latest_research`, `e2e_reset` |
| `facilities` | Shared research facility catalog, interactive slot booking, approvals, custodian management, utilization metrics |
| `funding` | Grant/funding call directory, tracking applications, upcoming deadline alerts (`send_funding_alerts`) |
| `opportunities` | Research assistantship/opening board and applicant submissions |
| `analytics` | Academic-year performance reports and `/api/analytics/research/` aggregation |

---

## Project Directory Structure

```text
Scholar_Lens/
├── .github/workflows/ci.yml       # Automated Django, deployment-check, and Docker CI workflow
├── scholar_lens/                  # Core Django config (settings, urls, wsgi, asgi, middleware, api, storage)
├── accounts/                      # Auth, Google SSO, user profiles, session hydration utilities
├── researchers/                   # Researcher profiles, verification queue, expertise search index
├── papers/                        # Papers CRUD, dedup, authors, ORCID/Crossref/Scopus/Scholar importers
├── projects/                      # Projects, milestones, risk assessment
├── collaboration/                 # Collaboration requests, graph, recommendations
├── ai_engine/                     # AI summarization, gap analysis, ask-your-paper QA
├── evaluation/                    # Weighted 7-dimension evaluation & similarity engine
├── search/                        # Hybrid paper & expertise search
├── dashboard/                     # Dashboards, Research Office hub, audit logging, seed commands
├── facilities/                    # Lab/equipment directory, calendar booking, utilization
├── funding/                       # Funding calls, applications, deadline alerts
├── opportunities/                 # Research openings & CV submissions
├── analytics/                     # Academic-year research analytics
├── templates/                     # 62 Django HTML templates organized by app & errors/
├── static/                        # Institutional design tokens CSS, JS charts/API client, brand SVG/PNGs
├── media/                         # Media upload root (user uploads gitignored; .gitkeep tracked)
├── tests/                         # Django automated test suite + fixtures/
├── cypress/                       # Cypress E2E & axe-core accessibility specs, fixtures, support
├── deploy/                        # Production deployment guide (deploy_guide.md)
├── docs/                          # Technical, database, AI pipeline, architecture, audit & E2E docs
├── manage.py
├── requirements.txt
├── package.json & package-lock.json
├── cypress.config.js & cypress.env.example.json
├── Dockerfile & docker-compose.yml
├── render.yaml, vercel.json, Procfile, build.sh, build_files.sh
├── .env.example, .gitignore, .dockerignore, .vercelignore, .python-version, runtime.txt
└── README.md
```

---

## Prerequisites

- **Python**: 3.11+ (3.11.9 specified in `.python-version` / `runtime.txt`)
- **pip** and **Git**
- **Optional for production / E2E / containers**:
  - PostgreSQL 15+
  - Docker & Docker Compose
  - Node.js & npm (required only to run Cypress browser E2E tests)

---

## Installation & Dependencies

### 1. Clone the Repository
```bash
git clone <private-repository-url>
cd Scholar_Lens
```

### 2. Create and Activate Virtual Environment
```bash
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

### 3. Install Python Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Install Optional Node / Cypress Dependencies (E2E Testing Only)
```bash
npm ci
```

---

## Environment Configuration

Copy `.env.example` to `.env` for local runs (`.env` and `.env.*` files are excluded by `.gitignore` and must never be committed):

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Key environment variables (set real values only in local `.env` or host secret managers):

| Variable | Description | Default / Placeholder |
|---|---|---|
| `SECRET_KEY` | Django cryptographic secret key | Auto-managed locally via `.secret_key`; set via env in production |
| `DEBUG` | Enable debug mode | `True` (defaults to `False` when `RENDER` / production is set) |
| `ALLOWED_HOSTS` | Comma-separated hostnames | `localhost,127.0.0.1,.vercel.app,.onrender.com` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS/HTTP origins | Localhost, Render, and Vercel origins |
| `USE_POSTGRES` | Enable PostgreSQL via `DB_*` variables | `False` |
| `DATABASE_URL` | Connection URI (`postgres://user:pass@host:port/db`) | Placeholder in `.env.example` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Individual PostgreSQL settings when `USE_POSTGRES=True` | `scholar_lens` / `localhost` / `5432` |
| `SESSION_COOKIE_AGE` | Sliding session lifetime in seconds | `2592000` (30 days) |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `OPENAI_BASE_URL` | Primary OpenAI-compatible AI configuration | Empty / `gpt-4o-mini` / `text-embedding-3-small` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional Google Gemini fallback via OpenAI-compatible endpoint | Empty / `gemini-1.5-flash` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI` | Google OAuth2 SSO credentials | Placeholders in `.env.example` |
| `SERPAPI_API_KEY`, `SCOPUS_API_KEY`, `SCHOLAR_API_PROVIDER`, `SCHOLAR_API_TIMEOUT`, `SCHOLAR_MAX_RESULTS` | External scholar/publication metadata APIs | Empty / `serpapi` / `10` / `5` |
| `USE_R2_STORAGE`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_ENDPOINT_URL`, `R2_CUSTOM_DOMAIN` | Optional Cloudflare R2 / S3 storage | `False` / empty |
| `FUNDING_ALERT_DAYS`, `MILESTONE_AT_RISK_DAYS`, `MILESTONE_AT_RISK_PROGRESS` | P08 governance thresholds | `30,14,7,1` / `7` / `50` |
| `MAX_UPLOAD_SIZE_MB`, `SITE_NAME`, `SITE_URL` | Upload limits & site branding | `20` / `Scholar Lens` / `http://localhost:8000` |

See `.env.example` and `cypress.env.example.json` for complete annotated templates.

---

## Database Setup

For local SQLite development (`USE_POSTGRES=False` and unset `DATABASE_URL`), or against a configured PostgreSQL instance:

```bash
# Apply all database migrations
python manage.py migrate

# Provision initial admin/faculty/student bootstrap accounts (if configured)
python manage.py init_admin

# Load realistic demonstration data (optional)
python manage.py seed_demo_data
```

---

## Local Execution

### Option A: Django Development Server
```bash
python manage.py runserver 127.0.0.1:8000
```
Open `http://127.0.0.1:8000` in your browser.

### Option B: Docker Compose (Web + PostgreSQL 15)
```bash
docker compose up --build
```
Run one-time setup inside the container if needed:
```bash
docker compose exec web python manage.py migrate --noinput
docker compose exec web python manage.py seed_demo_data
```

---

## Testing Instructions

### System, Migration & Security Checks
```bash
python manage.py check
python manage.py makemigrations --check --dry-run
```

### Django Automated Test Suite
```bash
# Run full Django test suite
python manage.py test

# Run specific modules cleanly
python manage.py test tests.test_session_persistence tests.test_google_auth -v 2
```

### End-to-End & Accessibility Tests (Cypress)
Create `cypress.env.json` from `cypress.env.example.json` (gitignored), start the test server on port `8001` with `E2E=True`, and run:
```bash
npm run e2e
```

---

## Build Instructions

Collect static assets and verify build scripts cleanly:

```bash
# Collect static assets to staticfiles/
python manage.py collectstatic --noinput

# Or run platform build scripts
bash build.sh         # Render build
bash build_files.sh   # Vercel build

# Or build container image
docker build -t scholar-lens:local .
```

---

## Deployment Instructions

Scholar Lens includes platform-ready configurations for multiple hosts (detailed steps are in [`deploy/deploy_guide.md`](deploy/deploy_guide.md)):
- **Render**: Blueprint defined in `render.yaml` using `build.sh` and managed PostgreSQL (`scholar-lens-db`).
- **Vercel**: Serverless WSGI routing configured in `vercel.json` targeting `scholar_lens/wsgi.py` (with automated `.vercelignore` exclusions).
- **Docker / PaaS / Railway**: Uses `Dockerfile`, `docker-compose.yml`, and `Procfile` (`release` migration + `collectstatic`, `web` Gunicorn process).

For production deployments, always set `DEBUG=False`, a unique `SECRET_KEY` environment variable, explicit `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS`, and a persistent PostgreSQL `DATABASE_URL` plus R2/S3 storage when durable uploaded files are required.

---

## Troubleshooting

- **PostgreSQL Connection Refused on Local Dev**: Ensure PostgreSQL is running on `DB_HOST:DB_PORT` or temporarily set `USE_POSTGRES=False` and leave `DATABASE_URL` blank in `.env` to fall back to local SQLite (`db.sqlite3`).
- **AI Features Show Configuration Notice**: Set `OPENAI_API_KEY` or `GEMINI_API_KEY` in `.env` and restart the server. Without API keys, core Django workflows remain operational and analytical fallbacks apply where implemented.
- **Static Files Missing in Production Mode (`DEBUG=False`)**: Run `python manage.py collectstatic --noinput` or ensure `WHITENOISE_USE_FINDERS = True` is active.
- **Unexpected Session Loss Across Serverless Instances**: Ensure a consistent `SECRET_KEY` is configured across all containers (or rely on the deterministic `_derive_cloud_secret_key` fallback in `scholar_lens/settings.py` and keep `ServerlessSessionHydrationMiddleware` enabled).
- **Windows Git TLS Error (`SEC_E_UNTRUSTED_ROOT`)**: Push/fetch with `git -c http.sslBackend=openssl ...` without disabling certificate verification.

---

## Contribution Guidelines

1. Never commit `.env`, `.env.*`, `.secret_key`, `cypress.env.json`, `db.sqlite3`, uploaded personal files under `media/`, or private keys.
2. Validate environment templates (`.env.example`, `cypress.env.example.json`) whenever new settings are introduced.
3. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py test` before committing changes.
4. Keep documentation in `README.md` and `docs/` synchronized with the actual implementation.

---

## License

ALl RIGHT :- SHARIQUE

---

*Built with Django — See deeper into research.*
