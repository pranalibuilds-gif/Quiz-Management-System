# Quiz Management & Online Assessment Platform

A PostgreSQL-backed quiz platform with a FastAPI API and a React + TypeScript web app. The backend provides role-based access, immutable published quiz snapshots, timed attempts, grading and review, analytics, and UTC leaderboards.

## Run the full stack with Docker Compose

1. Copy `.env.example` to `.env`.
2. Replace `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `ADMIN_PASSWORD`, and `DEMO_STUDENT_PASSWORD` with local values. Passwords must meet the backend password rules.
3. Start all services:

   ```powershell
   docker compose up --build -d
   ```

4. Create the initial administrator and sample demo content:

   ```powershell
   docker compose exec backend python -m app.cli.create_admin
   docker compose exec backend python -m app.cli.seed_demo
   ```

5. Open the frontend at <http://localhost:5173>. The API is available at <http://localhost:8000/api/health>; the frontend container proxies `/api` to the backend.

Check service health and logs with `docker compose ps` and `docker compose logs -f backend frontend`. Stop the stack with `docker compose down`; add `-v` only when intentionally removing the local PostgreSQL data volume.

The demo seeder is explicit and safe to rerun. It creates categories, published and draft quizzes, students, and finalized attempts. Demo student credentials use `DEMO_STUDENT_PASSWORD`; sample accounts are `student1@demo-quiz.example.com` through `student3@demo-quiz.example.com`. Use demo credentials only for local development.

## Run services locally without containers

1. Copy `.env.example` to `.env` and set your PostgreSQL credentials.
2. Start PostgreSQL 16, then install backend dependencies:

   ```powershell
   Set-Location backend
   uv sync --extra dev
   uv run alembic upgrade head
   uv run python -m app.cli.create_admin
   uv run python -m app.cli.seed_demo
   uv run uvicorn app.main:app --reload
   ```

3. In another terminal, install and start the frontend:

   ```powershell
   Set-Location frontend
   Copy-Item .env.example .env
   npm install
   npm run dev
   ```

The Vite development server runs at <http://localhost:5173>. `VITE_API_BASE_URL` defaults to `http://localhost:8000/api`; set it in `frontend/.env` to override it.

## Authentication and API

- Register students at `POST /api/auth/register`; log in at `POST /api/auth/login`.
- The app hydrates the current session from `GET /api/auth/me`; sign out revokes the token.
- Password reset uses `POST /api/auth/forgot-password` and `POST /api/auth/reset-password`. In development, the reset link is written to the backend console.
- Admin routes include user management, categories, quiz authoring/lifecycle, dashboard analytics, and platform-wide attempt review.
- Student routes include quiz discovery, synchronized active attempts, answer review, history, dashboard analytics, and overall/category/monthly/weekly leaderboards.
- Published quiz edits are disabled until an Admin unpublishes the quiz. Attempts remain associated with the immutable quiz version they started with.
- Quiz scheduling inputs are shown in local time and sent as explicit UTC timestamps.

## v2 features

- **Negative marking:** Each quiz can configure a uniform penalty for incorrect answers. The penalty is frozen into the published quiz version; unanswered questions are not penalized, final scores cannot fall below `0.00`, and percentages are clamped to `0.00–100.00`.
- **Bulk question import:** Admins can import CSV or `.xlsx` files from the quiz editor. Imports enforce strict headers, upload/row limits, skip invalid rows with row-level error reports, and are unavailable while a quiz is published. Download the CSV template from the editor for the expected columns.
- **Certificates:** Passing finalized attempts receive a certificate. PDFs are rendered on demand in memory and are not persisted. Owners and Admins can download certificates; anyone can verify a code at `/verify/:code`. Admins can revoke a certificate.
- **Email notifications:** Password reset, quiz result, and certificate-earned notifications use the console adapter by default. Configure SMTP for delivery through a real provider.
- **Dark mode:** Admin, Student, authentication, and public certificate verification screens include a theme toggle. The selection is persisted in browser `localStorage`; first visit follows the operating system preference.

### v2 environment settings

The root `.env.example` contains safe local defaults for all v2 settings:

| Variable | Purpose | Default |
| --- | --- | --- |
| `IMPORT_MAX_FILE_BYTES` | Maximum bulk-import upload size | `2097152` |
| `IMPORT_MAX_ROWS` | Maximum non-blank import rows | `500` |
| `EMAIL_BACKEND` | `console` or `smtp` | `console` |
| `EMAIL_FROM` | Sender address | `noreply@example.com` |
| `SMTP_HOST` | SMTP server hostname | Unset |
| `SMTP_PORT` | SMTP server port | `587` |
| `SMTP_USERNAME` | Optional SMTP username | Unset |
| `SMTP_PASSWORD` | Optional SMTP password; keep production secrets out of source control | Unset |
| `SMTP_USE_TLS` | Start TLS for SMTP delivery | `true` |

Use `EMAIL_BACKEND=smtp` and set the SMTP values through deployment secrets/environment configuration for production; Docker Compose forwards these settings to the backend. The console backend is intended for local development and tests.

Question formats beyond single-correct multiple choice (multiple-correct, True/False, fill-in-the-blank, matching, image-based, and code-based questions) remain deferred.

## Validation

Run frontend checks from `frontend`:

```powershell
npm ci
npm run typecheck
npm run lint
npm run build
```

Run backend checks from `backend`:

```powershell
uv sync --extra dev
uv run ruff check app alembic tests
uv run ruff format --check app alembic tests
uv run alembic check
uv run pytest -q
```

For PostgreSQL integration tests, set `TEST_DATABASE_URL` to a disposable PostgreSQL database before running `pytest`. Each test creates and removes its own isolated schema; do not use production or shared database credentials. Before release, apply and verify the full Alembic chain on PostgreSQL and run the complete test suite with `TEST_DATABASE_URL` set.
