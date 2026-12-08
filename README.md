# Chess Coach

A free chess trainer that adapts to each player. It reviews your chess.com and Lichess games against your own rating goal, using Stockfish, a move-prediction model and plain-language explanations. The project is in Phase 0 (setup), so only the scaffolding exists so far.

## Layout

- `web/`: Vite, React 19 and TypeScript frontend
- `backend/`: FastAPI service, managed with uv
- `supabase/`: Supabase CLI config for auth and the database

## Prerequisites

- Node.js 26 LTS (24 LTS also works) and npm
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you)
- Docker, only to run the local Supabase stack

## Web

```sh
cd web
npm ci
npm run dev            # dev server on http://localhost:5173
```

Checks (the same ones CI runs):

```sh
npm run lint
npm run format:check   # npm run format fixes formatting
npm run typecheck
npm test
npm run build
npm audit
```

## Backend

```sh
cd backend
uv sync
uv run uvicorn app.main:app --reload   # http://127.0.0.1:8000/health
```

Checks (the same ones CI runs):

```sh
uv run ruff check .
uv run ruff format --check .   # uv run ruff format . fixes formatting
uv run mypy .
uv run pytest
uv audit --locked --preview-features audit-command
```

## Supabase

Auth settings live in `supabase/config.jsonc`. To start the local stack (needs Docker):

```sh
npx supabase@3.5.0 start
```

## CI

`.github/workflows/ci.yml` runs on every pull request: the web checks, the backend checks, and a Gitleaks scan of the full git history.
