# Chess Coach

A free chess trainer that adapts to each player. It reviews your chess.com and Lichess games against your own rating goal, using Stockfish, a move-prediction model and plain-language explanations. The project is in Phase 0 (setup), so only setup code exists so far.

## Layout

- `web/`: Vite, React 19 and TypeScript frontend
- `backend/`: FastAPI service, managed with uv
- `supabase/`: Supabase CLI config for auth and the database

## Prerequisites

- Node.js 26 LTS (24 LTS also works) and npm
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you)
- [Stockfish](https://stockfishchess.org/) (`brew install stockfish` or `apt install stockfish`), for the backend engine tests. If it is not on your `PATH`, set `STOCKFISH_PATH` to the binary (see `.env.example`; nothing loads `.env` files by itself, so export the variable in your shell or run commands with `uv run --env-file ../.env`)
- Docker, only to run the local Supabase stack

## Web

```sh
cd web
cp .env.example .env   # then set VITE_SUPABASE_PUBLISHABLE_KEY from `npx supabase@3.5.0 status` in the repo root
npm ci
npm run dev            # dev server on http://localhost:5173
```

`web/.env` is git-ignored. It holds `VITE_SUPABASE_URL` (the local stack is `http://127.0.0.1:54321`) and `VITE_SUPABASE_PUBLISHABLE_KEY`, which the app checks when it starts. Both values end up in the browser, so never put a secret key there.

`npm run preview` serves the production build from `dist/` on http://localhost:4173 with the Content Security Policy and the other security headers from `web/security-headers.ts`. Run `npm run build` first.

Checks (the same ones CI runs):

```sh
npm run lint
npm run format:check   # npm run format fixes formatting
npm run typecheck
npm run test:coverage  # fails below 80% coverage; npm test skips coverage
npm run build
npm run test:e2e       # builds, serves it with `vite preview`, and fails on any Content Security Policy violation; needs Google Chrome and no Supabase stack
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
uv run pytest --cov            # fails below 80% coverage
uv audit --locked --preview-features audit-command
```

Fetch a small sample of a player's public chess.com games into `data/chesscom/` (ignored by git):

```sh
uv run python scripts/fetch_sample_games.py erik --max-games 20
```

## Supabase

Auth settings live in `supabase/config.jsonc` and the database schema in `supabase/migrations/`. To run the local stack (needs Docker), from the repo root:

```sh
npx supabase@3.5.0 start   # add --exclude studio,postgres-meta,logflare,vector,imgproxy,supavisor for a lighter stack, as CI does
npx supabase@3.5.0 db reset   # rebuilds the database from the migrations
npx supabase@3.5.0 db lint --fail-on warning
npx supabase@3.5.0 stop --no-backup   # stops it and deletes its data
```

Confirmation emails go to a local mail server at http://127.0.0.1:54324.

### The app_api login

The backend connects to the database as the `app_api` role, which the migrations create without a password. After the first `start` and after every `db reset`, give it a random password and write the connection string to the git-ignored `.env` in the repo root:

```sh
cd backend
uv run python -m scripts.set_app_api_password
```

The script refuses any database that is not on `127.0.0.1` or `localhost`, keeps the other lines in `.env`, and can be run again at any time: each run replaces the password. Nothing loads `.env` by itself, so run backend commands that need the database with `uv run --env-file ../.env`. `.env.example` shows the `DATABASE_URL` it writes.

### Stack tests

Tests that check the Supabase settings and the database against the running stack live in `backend/stack_tests/`. They are not part of `uv run pytest`, which needs no Docker. With the stack running and the `app_api` password set:

```sh
cd backend
uv run --env-file ../.env pytest stack_tests   # stops with an error if the stack or DATABASE_URL is missing
```

They read the URLs and keys from `supabase status`, so nothing is stored in the repo, and they create their own test users in the local database. The local email limits apply (60 seconds per address), so each run signs up one new `@example.com` address.

## CI

`.github/workflows/ci.yml` runs on every pull request: the web checks, the backend checks, the Supabase stack tests (with `supabase db lint` failing on warnings), and a Gitleaks scan of the full git history.
