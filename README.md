# Chess Coach

A free chess trainer that adapts to each player. It reviews your chess.com and Lichess games against your own rating goal, using Stockfish, a move-prediction model and plain-language explanations. The project is in Phase 1 (game review) and isn't ready to use yet.

## Layout

- `web/`: Vite, React 19 and TypeScript frontend
- `backend/`: FastAPI service, managed with uv
- `supabase/`: Supabase CLI config for auth and the database

## Prerequisites

- Node.js 26 LTS (24 LTS also works) and npm
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you)
- [Stockfish](https://stockfishchess.org/) 19, exactly: reviews and the engine tests refuse any other version. `brew install stockfish` gives 19 while Homebrew still ships it. After that, or on Linux, download the official release from the `sf_19` tag of the Stockfish repository on GitHub (`stockfish-macos-universal.tar.gz` or `stockfish-linux-x86-64-universal.tar.gz`) and check it against the SHA-256 that `.github/workflows/ci.yml` pins for the Linux file. If it is not on your `PATH`, set `STOCKFISH_PATH` to the binary (see `.env.example`; nothing loads `.env` files by itself, so export the variable in your shell or run commands with `uv run --env-file ../.env`)
- Docker, only to run the local Supabase stack

## Web

```sh
cd web
cp .env.example .env   # then set VITE_SUPABASE_PUBLISHABLE_KEY from `npx supabase@3.5.0 status` in the repo root
npm ci
npm run dev            # dev server on http://localhost:5173
```

`web/.env` is git-ignored. It holds `VITE_SUPABASE_URL` (the local stack is `http://127.0.0.1:54321`), `VITE_SUPABASE_PUBLISHABLE_KEY` and `VITE_API_URL` (the API's origin, `http://127.0.0.1:8000` locally), which the app checks when it starts. The Content Security Policy lets the page connect only to those two origins. All three values end up in the browser, so never put a secret key there.

`npm run preview` serves the production build from `dist/` on http://localhost:4173 with the Content Security Policy and the other security headers from `web/security-headers.ts`. Run `npm run build` first.

Checks (the same ones CI runs):

```sh
npm run lint
npm run format:check   # npm run format fixes formatting
npm run typecheck
npm run test:coverage  # fails below 80% coverage; npm test skips coverage
npm run build
npm run test:e2e       # builds, serves it with `vite preview`, and fails on any Content Security Policy violation; needs Google Chrome, no Supabase stack and no API: Playwright answers the API's requests itself
npm audit
```

The flows that need the local Supabase stack and its mail server are a separate command, `npm run test:e2e:stack` (CI runs it in the `supabase` job). They open the links in the sign-up and reset emails, and they onboard a new user, import games and manage the account in settings, and open a review against the real API. So they also need what the API needs: Redis, `uv`, the backend's packages (`uv sync` in `backend/`), Stockfish 19 (`STOCKFISH_PATH`, from the environment) and the git-ignored `.env` in the repo root with `DATABASE_URL` (see "The app_api login") and `REDIS_URL`, which can also come from the environment. Start the stack and Redis (see "Run the API" and "Supabase"), then:

```sh
npm run test:e2e:stack   # starts the API on http://127.0.0.1:54398, a worker that reads saved answers of invented players instead of the chess sites, and an analysis worker on the real Stockfish, builds the web app with the stack's URL and key from `supabase status`, serves it on http://localhost:5173 (the Site URL the emails link to), and drives Google Chrome through sign-up, confirmation, reset, expired links, the onboarding import, the settings page, the game list and a reviewed game
```

Playwright starts the API, the two workers and the web server in that order and stops them when the run ends, also after a failure. The API and the worker take the Supabase URL, the publishable key and the web origin from `supabase status` and everything else from `.env` through `uv run --env-file ../.env`, so no secret is printed. A missing setting stops the run with the message that names it. Stop any other worker that listens to the same Redis first, or it takes the import jobs and calls the real chess sites. A finished import queues reviews for its newest 10 games, and one worker reviews them one at a time, so each flow's user is given only the reviews it needs: none for the flows that never open a review, and one for the flow that does.

When the run ends, it deletes every `rl:` and `rq:` key from its Redis, so use one that holds nothing else. It first empties the queues and waits up to a minute for a running job to end. RQ keeps a stopped worker's record for 60 seconds, so one `rq:worker:` key per worker can outlive the run. Each flow also fails on a Content Security Policy violation. They sign up new `@example.com` addresses and leave them in the stack, except the flow that deletes its account. They need ports 5173 and 54398 free, so stop `npm run dev` and any API on 54398 first. One flow signs the same address up twice, so it needs `psql` on your PATH to move the first email's sent time back in the stack's database, past Supabase's 60 second limit.

## Backend

```sh
cd backend
uv sync
```

### Run the API

The API needs a running Supabase stack (see below), a Redis, and the settings in `.env.example`. Start Redis on the loopback address only, with the same image CI uses:

```sh
docker run -d --name chess-coach-redis -p 127.0.0.1:6379:6379 \
  redis:8.2.12-alpine@sha256:5e9ef054b1f251c142f0a53df4e3dba564aa7add60039bade65cf7e53cb8faa0
docker stop chess-coach-redis && docker rm chess-coach-redis   # when you are done
```

Then, with the values from `.env.example` in the git-ignored `.env` in the repo root, run the API:

```sh
cd backend
uv run --env-file ../.env uvicorn app.main:app_from_env --factory --host 127.0.0.1 --no-access-log --no-proxy-headers
```

It listens on http://127.0.0.1:8000 and answers `GET /health` without a token. Every flag matters:

- `--factory` makes Uvicorn call `app_from_env`, which reads and checks the settings. A missing or unsafe value stops the app with a message that names the setting and never prints its value.
- `--no-access-log` turns off Uvicorn's own request log, which records the client IP and the full path with its query string. The app logs one line per request itself: a request ID, the method, the route template, the status and the duration.
- `--no-proxy-headers` keeps Uvicorn from replacing the client address with `X-Forwarded-For` on its own. The app takes the address from that header only when the direct peer is in `TRUSTED_PROXIES`, which is empty by default.
- `--reload` is for development only. The rate limits live in Redis, so more than one process is safe.

Settings are read from environment variables (`.env.example` lists them). `SUPABASE_PUBLISHABLE_KEY` is the project's publishable key, which the API sends when it asks the Auth server whether a session is still live (data export and account deletion). Locally it is the `PUBLISHABLE_KEY` that `supabase status` prints. The API refuses a value that is not a plain key, that starts with `sb_secret_`, or that is a JWT for any role but `anon` (the older `service_role` key), because it must never hold the secret key. The defaults are the production ones: `ENVIRONMENT=development` is what allows `http://` for Supabase and the web origin and `redis://` without TLS (all on localhost only), and it turns the API docs pages (`/docs`, `/redoc`, `/openapi.json`) on. In production the Redis URL must use `rediss://` with a password, and the Supabase URL and web origin must be `https://`. The Content Security Policy the API sends is `default-src 'none'`, so the Swagger page at `/docs` does not render under it. Use `/openapi.json` instead.

### Run the workers

Syncing games and reviewing them run as background jobs, so the API needs two worker processes next to it, one for each queue, with the same settings and the same Redis. Start each from `backend/`, in its own terminal:

```sh
cd backend
uv run --env-file ../.env python -m app.worker sync
uv run --env-file ../.env python -m app.worker analysis
```

The same commands work on macOS and Linux. Each checks the settings like the API does and stops with a message that names the setting, never its value. The analysis worker also starts Stockfish once and refuses to run unless it answers `Stockfish 19`. Each listens on its own queue and reads the Redis address from `REDIS_URL` in the environment, never from the command line. The jobs use RQ's JSON serializer, never pickle.

A review searches every position with 250,000 nodes, one thread and a 64 MB hash, in one Stockfish process that ends with the job. A position that takes more than 10 seconds, or a game that takes more than 15 minutes, fails the review and stores nothing. Each user can start 30 reviews a UTC day, counting the ones a sync queues for its newest 10 games.

- On macOS the worker starts each job in a new process (`rq.worker.SpawnWorker`), because RQ's default worker forks and a forked process crashes at its first request. Never use that class in production: it puts the Redis password on the job process's command line. Everywhere else the command uses RQ's default `Worker`.
- Run one sync worker only. That single process is what keeps the app to one request at a time to each chess site.
- Run one analysis worker. It reviews one game at a time, with one single-threaded engine.
- Redis needs a password, TLS and no public access, because a job names the function to run and anyone who can write to Redis can run code in the worker.
- `IMPORT_USER_AGENT` is the User-Agent sent to chess.com and Lichess (`.env.example`). It defaults to a generic value that is fine for local work. Lichess requires a value that names the app, its website or a contact email, so set it before the deployed app imports from Lichess.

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
uv run python -m scripts.fetch_sample_games erik --max-games 20
```

## Supabase

Auth settings live in `supabase/config.jsonc` and the database schema in `supabase/migrations/`. To run the local stack (needs Docker), from the repo root:

```sh
npx supabase@3.5.0 start   # add --exclude studio,postgres-meta,logflare,vector,imgproxy,supavisor for a lighter stack, as CI does
npx supabase@3.5.0 db reset   # rebuilds the database from the migrations
npx supabase@3.5.0 db lint --fail-on warning
npx supabase@3.5.0 stop --no-backup   # stops it and deletes its data
```

Emails go to a local mail server at http://127.0.0.1:54324. The sign-up and reset emails come from the templates in `supabase/templates/`, which `supabase/config.jsonc` sets; the magic-link and email-change emails hold no link and no code. After changing a template or a setting, run `stop` and `start` again. Auth loads the templates from the stack's gateway, which can come up after Auth does, so for up to 10 seconds after `start` it may still send Supabase's default emails.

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

They read the URLs and keys from `supabase status`, so nothing is stored in the repo, and they create their own test users in the local database: one through sign-up, and the rest through the Auth admin API with the local secret key from `supabase status`, which sends no email. The local email limits apply (60 seconds per address and kind of email), so each run signs up one new `@example.com` address to test with and sends each kind of email to it once. Before the first test, the suite signs up one more address as a probe and waits until the stack sends the emails in `supabase/templates/`, and stops with a message if it never does. The account deletion tests sign up two more addresses with the PKCE requests the web app sends, and each gets one sign-up and one password reset email. A run also makes 41 password sign-in requests and 2 token refreshes, which Auth limits to 150 every 5 minutes per IP address, and 15 calls (7 sign-ups, 2 password reset requests, a magic-link request, a resend and 4 user updates) to endpoints that each have their own, lower limit of 30 every 5 minutes per IP address. These counts come from the Auth container's log of a full run. A few runs in a row stay inside both. If a sign-up is refused with 429, wait 5 minutes.

The API tests also need a running Redis and `REDIS_URL` in `.env` (see "Run the API"). They start the API themselves with the Uvicorn flags above, as a separate process on a free port, and only remove their own `rl:*` rate-limit keys from Redis.

The import tests also start a worker, `python -m stack_tests.saved_worker`, which reads saved answers from `backend/stack_tests/saved/` instead of calling chess.com and Lichess. The files hold invented players and games and nothing from the real sites. The deployed worker has no such option: its hosts are fixed in the code. The worker tests put jobs on the real `sync` queue, so run them against a Redis that no other worker is listening to. `stack_tests/test_sync_worker.py`, `test_analysis_worker.py` and `test_review_limit.py` need only Redis, not the Supabase stack.

The review tests start an analysis worker on the real `analysis` queue. `test_analysis_flow.py` runs it on the real Stockfish, so `STOCKFISH_PATH` must point at Stockfish 19. `test_analysis_interruptions.py` runs it on a stand-in engine (`tests/fake_engine.py`) that a test can hold in the middle of a search. Both put jobs on the real queue, so run them against a Redis that no other analysis worker is listening to.

## CI

`.github/workflows/ci.yml` runs on every pull request: the web checks, the backend checks, the Supabase stack tests and the browser flows for the email links and for onboarding with an import (with `supabase db lint` failing on warnings, and a Redis service container pinned by digest), and a Gitleaks scan of the full git history.
