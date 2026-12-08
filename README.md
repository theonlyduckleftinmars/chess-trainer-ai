# Chess Coach

A free chess trainer that adapts to each player. It reviews your chess.com and Lichess games against your own rating goal, using Stockfish, a move-prediction model and plain-language explanations. The project is in Phase 0 (setup), so only setup code exists so far.

## Layout

- `web/`: Vite, React 19 and TypeScript frontend
- `backend/`: FastAPI service, managed with uv
- `supabase/`: Supabase CLI config for auth and the database

## Prerequisites

- Node.js 26 LTS (24 LTS also works) and npm
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you)
- [Stockfish](https://stockfishchess.org/) (`brew install stockfish` or `apt install stockfish`), for the backend engine tests. If it is not on your `PATH`, set `STOCKFISH_PATH` to the binary (see `.env.example`; nothing loads `.env` files, so export the variable in your shell)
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
npm run test:coverage  # fails below 80% coverage; npm test skips coverage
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
uv run pytest --cov            # fails below 80% coverage
uv audit --locked --preview-features audit-command
```

Fetch a small sample of a player's public chess.com games into `data/chesscom/` (ignored by git):

```sh
uv run python scripts/fetch_sample_games.py erik --max-games 20
```

## Supabase

Auth settings live in `supabase/config.jsonc`. To run the local stack (needs Docker), from the repo root:

```sh
npx supabase@3.5.0 start   # add --exclude studio,postgres-meta,logflare,vector,imgproxy,supavisor for a lighter stack, as CI does
npx supabase@3.5.0 stop --no-backup   # stops it and deletes its data
```

Confirmation emails go to a local mail server at http://127.0.0.1:54324.

Tests that check those settings against the running stack live in `backend/stack_tests/`. They are not part of `uv run pytest`, which needs no Docker. With the stack running:

```sh
cd backend
uv run pytest stack_tests   # stops with an error if the stack is not running
```

They read the URLs and keys from `supabase status`, so nothing is stored in the repo. The local email limits apply (60 seconds per address), so each run signs up one new `@example.com` address.

## CI

`.github/workflows/ci.yml` runs on every pull request: the web checks, the backend checks, the Supabase stack tests, and a Gitleaks scan of the full git history.
