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

## Validation

Run frontend checks from `frontend`:

```powershell
npm ci
npx tsc --noEmit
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

For PostgreSQL integration tests, set `TEST_DATABASE_URL` to a disposable database before running `pytest`. Each test creates and removes its own isolated schema; do not use production or shared database credentials.
