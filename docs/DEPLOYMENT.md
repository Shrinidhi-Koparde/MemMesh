# Deployment Guide (Vercel + Render + Render PostgreSQL)

## PostgreSQL Version Compatibility Note

- **Local Development**: PostgreSQL **19** (`postgresql-x64-19` on `localhost:5432`, database `memorymesh`, user `postgres`).
- **Hosted Render PostgreSQL**: Render currently supports PostgreSQL major versions **13 through 18** (with **PostgreSQL 18** as default). PostgreSQL 19 is **not** assumed on Render. `render.yaml` specifies `postgresMajorVersion: "18"`, and SQLAlchemy + Alembic (`0001_initial_schema.py`) are compatible with both PostgreSQL 18 and PostgreSQL 19.

## Backend Deployment (Render)

1. Connect the repository to Render using `render.yaml` (or create a Web Service with `rootDir: backend` and a Render PostgreSQL 18 database).
2. Configure environment variables on Render (never commit secrets):
   - `APP_ENV=production`
   - `DATABASE_URL` (linked from Render PostgreSQL `memorymesh-db`; `normalize_database_url()` converts `postgres://` to `postgresql+psycopg://` automatically)
   - `JWT_SECRET_KEY` (strong random >= 32-char secret)
   - `CORS_ORIGINS` (your Vercel production URL, e.g. `https://memorymesh.vercel.app`)
   - `LLM_PROVIDER=none` (or `openai` / `gemini` with respective API key)
3. Build command: `pip install -r requirements.txt`
4. Pre-deploy migration command: `alembic upgrade head`
5. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2`
6. Health check path: `/api/health`

## Frontend Deployment (Vercel)

1. Import the repository into Vercel with Root Directory set to `frontend`.
2. Vercel detects `frontend/vercel.json` (`npm run build`, output `dist`, SPA rewrites).
3. Set public environment variable in Vercel:
   - `VITE_API_BASE_URL=https://<your-render-backend>.onrender.com`
4. Never set private API keys or database credentials in Vercel environment variables.

## External Actions Requiring User Approval

- Creating/provisioning Render PostgreSQL and Web Service resources or Vercel projects.
- Supplying your local PostgreSQL 19 `postgres` password in `.env` and creating the `memorymesh` database locally.
- Supplying optional `OPENAI_API_KEY` or `GEMINI_API_KEY` if external LLM fallback is desired.
