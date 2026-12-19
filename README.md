# chrainer.ai

A free chess trainer that adapts to each player. It reviews your chess.com and Lichess games against your own rating goal, using Stockfish, a move-prediction model and plain-language explanations. The project is in Phase 1 (game review) and isn't ready to use yet.

The product is named chrainer.ai. Names that are real identifiers keep the old name: the Worker `chess-coach`, the `chess-coach-api` Docker tags and the `chess-coach-ml` Drive folder.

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

The flows that need the local Supabase stack and its mail server are a separate command, `npm run test:e2e:stack` (CI runs it in the `supabase` job). They open the links in the sign-up and reset emails, and they onboard a new user, import games and manage the account in settings, open a review and practice a puzzle against the real API. So they also need what the API needs: Redis, `uv`, the backend's packages (`uv sync` in `backend/`), Stockfish 19 (`STOCKFISH_PATH`, from the environment) and the git-ignored `.env` in the repo root with `DATABASE_URL` (see "The app_api login") and `REDIS_URL`, which can also come from the environment. Start the stack and Redis (see "Run the API" and "Supabase"), then:

```sh
npm run test:e2e:stack   # starts the API on http://127.0.0.1:18398, a worker that reads saved answers of invented players instead of the chess sites, and an analysis worker on the real Stockfish, builds the web app with the stack's URL and key from `supabase status`, serves it on http://localhost:5173 (the Site URL the emails link to), and drives Google Chrome through sign-up, confirmation, reset, expired links, the onboarding import, the settings page, the game list, a reviewed game and a practice puzzle
```

Playwright starts the API, the two workers and the web server in that order and stops them when the run ends, also after a failure. The API and the worker take the Supabase URL, the publishable key and the web origin from `supabase status` and everything else from `.env` through `uv run --env-file ../.env`, so no secret is printed. A missing setting stops the run with the message that names it. Stop any other worker that listens to the same Redis first, or it takes the import jobs and calls the real chess sites. A finished import queues reviews for its newest 10 games, and one worker reviews them one at a time, so each flow's user is given only the reviews it needs: none for the flows that never open a review, and one for the flow that does.

When the run ends, it deletes every `rl:` and `rq:` key from its Redis, so use one that holds nothing else. It first empties the queues and waits up to a minute for a running job to end. RQ keeps a stopped worker's record for 60 seconds, so one `rq:worker:` key per worker can outlive the run. Each flow also fails on a Content Security Policy violation. They sign up new `@example.com` addresses and leave them in the stack, except the flow that deletes its account. They need ports 5173 and 18398 free, so stop `npm run dev` and any API on 18398 first. Three flows need `psql` on your PATH to change the stack's database: the one that signs the same address up twice moves the first email's sent time back, past Supabase's 60 second limit; the review flow clears one review's saved human moves; and the puzzle flow adds a reviewed game with a flagged move, instead of waiting for a review, and reads its best move.

## Backend

```sh
cd backend
uv sync
```

### Run the API

The API needs a running Supabase stack (see below), a Redis-compatible server, and the settings in `.env.example`. The project runs [Valkey](https://valkey.io), the BSD-licensed copy of Redis, locally, in CI and in production (D49). Start it on the loopback address only, with the same image CI uses:

```sh
docker run -d --name chess-coach-valkey -p 127.0.0.1:6379:6379 \
  valkey/valkey:9.2.2-alpine@sha256:ae04a5023e8dcdcf6aee74542ca38e1e55769bad888e7b2fb99c232b6a63b21a
docker stop chess-coach-valkey && docker rm chess-coach-valkey   # when you are done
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
- `--reload` is for development only. The rate limits live in Redis, so more than one process is safe, except for the puzzle engine slot below.

A puzzle guess that stored data cannot settle (`POST /puzzles/attempts`) starts one single-threaded Stockfish in the API process, with the same settings and 10 second cap as a review (about 330 MB while it runs; nothing runs at boot). The slot is held per process, so only one such engine runs at a time: any other check answers `not_checked` with `busy` and counts nothing. Each user has 100 searches a day (UTC), counted after the slot is taken. Run one API process until the slot moves to Redis or the check moves to a worker, with a global daily cap.

Settings are read from environment variables (`.env.example` lists them). `SUPABASE_PUBLISHABLE_KEY` is the project's publishable key, which the API sends when it asks the Auth server whether a session is still live (data export and account deletion). Locally it is the `PUBLISHABLE_KEY` that `supabase status` prints. The API refuses a value that is not a plain key, that starts with `sb_secret_`, or that is a JWT for any role but `anon` (the older `service_role` key), because it must never hold the secret key. The defaults are the production ones: `ENVIRONMENT=development` is what allows `http://` for Supabase and the web origin and `redis://` without TLS (all on localhost only), and it turns the API docs pages (`/docs`, `/redoc`, `/openapi.json`) on. In production the Redis URL must include a password and use `rediss://`, except on Railway's private network, where `redis://` is allowed for a plain host name that ends in `.railway.internal`. The Supabase URL and web origin must be `https://`, and `IMPORT_USER_AGENT` must be set to a value that names the app and its web address: the API and both workers refuse to start with the default. The Content Security Policy the API sends is `default-src 'none'`, so the Swagger page at `/docs` does not render under it. Use `/openapi.json` instead.

### Run the workers

Syncing games and reviewing them run as background jobs, so the API needs two worker processes next to it, one for each queue, with the same settings and the same Redis. Start each from `backend/`, in its own terminal:

```sh
cd backend
uv run --env-file ../.env python -m app.worker sync
uv run --env-file ../.env python -m app.worker analysis
```

The same commands work on macOS and Linux. Each checks the settings like the API does and stops with a message that names the setting, never its value. The analysis worker also starts Stockfish once and refuses to run unless it answers `Stockfish 19`. The sync worker listens to the `sync` queue first and the `sync-auto` queue second, so a user's own Sync press never waits behind a scheduled one. The analysis worker listens to `analysis` first and `play` second, so a review always goes before a bot game. Each reads the Redis address from `REDIS_URL` in the environment, never from the command line. The jobs use RQ's JSON serializer, never pickle.

Every imported game is labelled with its opening and with the half-move where it left the named lines, from the five files in `backend/app/openings_data/` (the Lichess `chess-openings` list, CC0, pinned at one commit, with a notice beside it). The sync worker builds the lookup when it starts and refuses to run if a file has the wrong header, an ECO code that is not `A00` to `E99`, a name that is not 1 to 120 printable characters, or a move that is not legal. A sync also labels any of that user's games that have no opening yet, before it asks the chess site, so games imported before the lookup existed are labelled by pressing Sync once.

After a sync finishes, the same job reads the account's current ratings from the site's public stats, in one call of at most 10 seconds and 256 KiB through the same pinned client (Lichess `GET /api/user/{name}`: bullet, blitz, rapid, classical and correspondence, with Lichess's provisional flag and skipping any with no games; chess.com `GET /pub/player/{name}/stats`: bullet, blitz, rapid and daily, which is correspondence). Each rating must be 100 to 3500 or it is dropped. The ratings go to `account_ratings`, written as the user, and set `current_rating` of the user's goals for the same site and time control. The refresh runs in its own transaction after the sync is marked done and never fails it: on any error the old ratings stay and one line is logged, `ratings refresh failed site=<site> error=<code>`. A `PUT /goals` for a time control with a synced rating stores that rating, whatever the request sends, and `GET /goals` says when each rating was synced (`rating_synced_at`, null when it never was). Unlinking an account removes its ratings and leaves the last value on the goal.

A review searches every position with 250,000 nodes, one thread and a 64 MB hash, in one Stockfish process that ends with the job. When Stockfish has exited, the same job asks Maia-2 (ONNX Runtime, one thread) what players of each of its 11 rating groups would play in the position before each of the user's moves that the strictest cutoffs flag, after the first 10 half-moves, which Maia-2 never trained on, and for at most 30 seconds, and stores the top three with the review. It loads only the model for the game's time control, from `backend/models/` (see `backend/maia_export/README.md`). A Maia failure or its time limit never fails the review, and a worker outside production without the files stores no lines. The production analysis worker refuses to start without both files. A position that takes more than 10 seconds, or a game that takes more than 15 minutes, fails the review and stores nothing. Each user can start 30 reviews a UTC day, counting the ones a sync queues for its newest 10 games.

- On macOS the worker starts each job in a new process (`rq.worker.SpawnWorker`), because RQ's default worker forks and a forked process crashes at its first request. Never use that class in production: it puts the Redis password on the job process's command line. Everywhere else the command uses RQ's default `Worker`. In production the worker refuses to start anywhere but Linux, and always uses the default `Worker`.
- Run one sync worker only. That single process is what keeps the app to one request at a time to each chess site.
- Run one analysis worker. It reviews one game at a time, with one single-threaded engine.
- A bot game is played by the analysis worker too, from a job on the `play` queue (120 seconds at most, one at a time). The job opens only the Maia-2 model for the game's time control, plays both sides at their rating groups from the legal moves with temperature 1 and the likeliest 95% of the chance, from a seed the API makes, replays the game before it stores it, and ends with the model gone. The first 10 half-moves are not the model's, because Maia-2 never saw them in training: the job walks the openings book instead (loaded inside the job, not at worker start), choosing each move by how many named lines of 10 or more half-moves pass through the position it makes, with the same 95% rule and seed, whatever the ratings. Each user can start 5 a day (UTC) and has one at a time; a game still waiting or running 15 minutes after its last change is shown failed and no longer blocks the next one. The page is `/bot-games`, built in the next pull request.
- Redis needs a password and no public access, because a job names the function to run and anyone who can write to Redis can run code in the worker. In production it also needs TLS, except on Railway's private network.
- `IMPORT_USER_AGENT` is the User-Agent sent to chess.com and Lichess (`.env.example`). It defaults to a generic value that is fine for local work. Lichess requires a value that names the app, its website or a contact email, so production refuses the default and stops at startup until you set it.
- `LLM_PROVIDER` is `none` or `gateway`. `none`, the default, never sends an explanation to a provider, and every answer is the template sentence. `gateway` sends each flagged move's prompt to the owner's LLM gateway, which answers with Claude Haiku. It needs `GATEWAY_URL` and `GATEWAY_TOKEN`, and each is checked whenever it is set, so setting only `LLM_PROVIDER` back to `none` turns explanations off with no other change. `GATEWAY_URL` is `http://<name>.railway.internal:<port>` in production (checked like the Redis host: a DNS name that ends `.railway.internal`, an explicit port, and no user, path, query or fragment) and `http://localhost:<port>` or `http://127.0.0.1:<port>` in development; a public host is refused even over https. `GATEWAY_TOKEN` is 43 to 256 letters, digits, `-` or `_`, and on Railway a reference to the gateway's own variable.
  - The call is one POST through the no-redirect, no-proxy client. The first ask has 12 seconds, a re-ask 8 and a verdict 1, each as a wall-clock limit on the whole exchange, at most 22 seconds together. Every body is capped at 64 KiB, the answer and the error alike, and read through a schema: a malformed body, a redirect or an unknown status is `provider_error`, a 429 `budget_exhausted` is `rate_limited` (and starts the one-minute busy window), a 503 `all_failed` or `store_unavailable`, a refused connection and a reset are `unavailable`, and a 504 `deadline` or a client timeout is `timeout`.
  - chrainer.ai's check stays the final gate. Each answer, including one the gateway cached, is sent back as a verdict (`ok` or the rule that refused it, best effort), so the gateway keeps accepted answers and drops refused ones. A refused answer is asked for once more with `exclude` set to the target that gave it (`cache` for a cached answer). Whatever the second ask gives, if it does not pass the reason is the first answer's rule, and the second outcome is logged beside it. Only the first ask's 429 starts the busy window. The token, the prompt, the answer and the gateway's own message are never logged, only a status and a known code.

### Scheduled sync

`python -m app.scheduler` runs one tick and exits: it asks `sched.due_auto_syncs` (the one thing the `app_api` login may call with no role set) for at most 25 accounts that opted in, were not synced in the last 23 hours and have not expired, then starts a sync for each as its own user, on the `sync-auto` queue with `scheduled` set. A scheduled sync fetches only what is new (Lichess `since` the last sync minus 3 days, chess.com's months from that day on; an account never synced gets the normal newest 100) and switches the account's auto-sync off when the site says the username is unknown or the account is no longer linked. It reads the same settings as the sync worker and refuses the same unsafe values. It logs one line of counts and nothing that names a user, exits non-zero when it cannot reach Postgres or Redis or any start failed, and stops itself with a non-zero code after 120 seconds. Nothing in the API or the workers imports it. A user with two due accounts gets one now and the other at a later tick, because one sync may be active per user.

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

## Deploy

The first version goes online privately: the three parts below have public addresses, but Supabase's built-in email only sends to members of the project's team, so only the project owner can finish a sign-up.

- **Web app:** Cloudflare Workers with static assets, on a free `*.workers.dev` address (`web/wrangler.jsonc`).
- **API, workers and Valkey:** one Railway project with four services: `api`, `sync-worker`, `analysis-worker` and `redis`. The first three run one image, built from `backend/Dockerfile`.
- **Sign-in and database:** the existing hosted Supabase project.

Run every command below in your own terminal. Nothing here prints a secret, and you never need `--yes`, `SUPABASE_YES` or `supabase projects api-keys`.

`railway` below is the pinned Railway CLI, `npx --yes @railway/cli@5.75.0`. Define it once in each terminal with `alias railway='npx --yes @railway/cli@5.75.0'`, then run `railway login`. That release was more than two weeks old when it was chosen, and its `--help` lists `variable set --stdin` and `up --path-as-root`. The password script runs the same pinned command by itself, so it needs Node.js and your sign-in, but not the alias.

### Your steps, in order

1. **Download the database certificate and copy the publishable key.**
   - In the Supabase dashboard, open the project's database settings and download the SSL certificate. Save it as `backend/certs/supabase-ca.pem`. The image build stops with a message that names this path if the file is missing or is not a PEM certificate. Put it in a small pull request of its own, and write its fingerprint in the description: `openssl x509 -noout -fingerprint -sha256 -in backend/certs/supabase-ca.pem`. CI makes a throwaway certificate only while the real one is not committed.
   - On the dashboard's API keys page, copy the **publishable** key. Never copy the secret key.
2. **Link the project and apply the migrations.** Without `--remote`, `db push` changes the local database. You type no database password: with none given, the CLI makes a temporary login through your signed-in account. Each command that changes anything lists what it will do and asks once. Answer there.

   ```sh
   npx supabase@3.5.0 link <project ref>
   npx supabase@3.5.0 db push --remote --dry-run
   npx supabase@3.5.0 db push --remote
   ```

3. **Push the auth settings.** This needs the address the web app will have, so deploy the web app first (see "Deploy the web app"). The hosted project gets its site URL and its one allowed return address from the `remotes` block in `supabase/config.jsonc`, which matches no project until you name yours. Set both values in the same terminal:

   ```sh
   export WEB_ORIGIN=https://chess-coach.<your subdomain>.workers.dev
   export SUPABASE_REMOTES_PRODUCTION_PROJECT_ID=<project ref>
   npx supabase@3.5.0 config validate --resolve-env   # local only: a syntax and value check, not proof that both values are right
   npx supabase@3.5.0 config diff                     # read-only: have the output reviewed before you push
   npx supabase@3.5.0 config push
   ```

   `config validate` passes without `SUPABASE_REMOTES_PRODUCTION_PROJECT_ID`, and if `WEB_ORIGIN` is not exported the CLI can take it from a `.env` file instead, which may hold `http://localhost:5173`. So before `config push`, read the `site_url` line of the `config diff` output: it must show your `*.workers.dev` address and not `http://localhost:5173`. Then `config push` must print `Loading config override: [remotes.production]` before it asks. If it doesn't, or if it prints a price, answer no. After the push, run `config diff` again. The push also turns off the hosted S3 protocol and vector storage, which the local config already has off. Any setting the hosted project refuses or leaves unchanged is set by hand in the dashboard.
4. **Make the passwords.** The `redis`, `api`, `sync-worker` and `analysis-worker` services must exist in the Railway project first (see "The Railway services"). Link the project from the repo root, not from `backend/`. The CLI finds a link only in the folder you run it in and the folders above it, so a link made in `backend/` is not seen by `railway up` at the root, and `railway up` in an unlinked folder creates a new project and uploads everything. The script run from `backend/` finds the link at the root.

   ```sh
   railway link                  # in the repo root: choose your project and its production environment
   railway status                # check that it names that project and environment
   cd backend
   uv run python -m scripts.set_production_passwords --project-ref <project ref> --host <session pooler host>
   ```

   The host is the session pooler's host name from the dashboard's connect page, not the direct database host: the pooler has IPv4. The script asks for the `postgres` password without showing it. Before it touches Railway it connects as `postgres` through the pooler, with the same verified TLS as the app, and tries the `app_api` password change inside a transaction it rolls back, so a missing `app_api` role (run `db push --remote` first) or a refused change stops it before anything is set. Then it sets `DATABASE_URL` on the three Python services and `REDIS_PASSWORD` on `redis`, changes the `app_api` password last, and checks that the new login works and cannot bypass row security. It sets variables from stdin, with `--skip-deploys`, hides the Railway CLI's own output, prints no password and no address, and writes nothing to disk. If a step fails after Railway was touched, it says which variables Railway now holds and whether the database has the new password: run the script again, and do not redeploy until it finishes. Each run makes new passwords for both. Afterwards redeploy `redis` first, then `api`, `sync-worker` and `analysis-worker`, with `railway redeploy --service <name>` or in the dashboard.
5. **Check the JWT signing keys.** In the dashboard's JWT signing keys page the project must sign with an ES256 key. A new project may still sign with the legacy secret: if so, rotate to the new signing keys first. `https://<project ref>.supabase.co/auth/v1/.well-known/jwks.json` must list an ES256 key, or the API refuses every request.
6. **Flip two dashboard switches:** turn **off** "Write audit logs to the database" and turn **on** "Enforce SSL on incoming connections".

### The Railway services

All four sit in one Railway project. Start commands are set per service in Railway, not in the repo. Railway runs a Dockerfile service's start command without a shell, so the API's command wraps `uvicorn` in `sh -c`, which also lets it read `$PORT`.

| Service | Source | Start command | Other settings |
| --- | --- | --- | --- |
| `api` | `railway up backend --path-as-root --service api` | `/bin/sh -c "exec uvicorn app.main:app_from_env --factory --host 0.0.0.0 --port $PORT --no-access-log --no-proxy-headers"` | Healthcheck path `/health`. Public domain on. |
| `sync-worker` | `railway up backend --path-as-root --service sync-worker` | `python -m app.worker sync` | One replica only, no overlap or draining time, no public domain. |
| `analysis-worker` | `railway up backend --path-as-root --service analysis-worker` | `python -m app.worker analysis` | One replica, no public domain. |
| `redis` | Docker image `valkey/valkey:9.2.2-alpine@sha256:ae04a5023e8dcdcf6aee74542ca38e1e55769bad888e7b2fb99c232b6a63b21a` | `/bin/sh -c "exec docker-entrypoint.sh valkey-server --requirepass $REDIS_PASSWORD --save 60 1"` | A small volume at `/data`. No public domain and no TCP proxy. |

Valkey keeps snapshots only (`--save 60 1`) and no append-only file: queued jobs survive a restart, and an expired rate-limit key, which holds a client address, is not kept in a file past its 60 seconds. The three Python services use Linux's default forking worker, as CI does, and never the spawning one. The `docker-entrypoint.sh` in the Valkey command makes Valkey fix the volume's owner and run as its own user.

Variables on `api`, `sync-worker` and `analysis-worker` (set non-secret ones with `railway variable set --service <name> --skip-deploys NAME=value`, or in the dashboard):

| Variable | Value |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | set by the password script |
| `DATABASE_CA_FILE` | `/app/certs/supabase-ca.pem` |
| `SUPABASE_URL` | `https://<project ref>.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | the publishable key from step 1 |
| `WEB_ORIGIN` | the `*.workers.dev` address, with no path |
| `REDIS_URL` | the Railway reference `${{redis.REDIS_URL}}`, never a copied value |
| `IMPORT_USER_AGENT` | the app's name and its web address, such as `chrainer.ai/1.0 (+https://chess-coach.<your subdomain>.workers.dev)` |
| `TRUSTED_PROXIES` | on `api` only, and only after the proxy check shows which address and header Railway's proxy really sends. Leave it unset until then |

The `STOCKFISH_PATH` is already set in the image. On the `redis` service, `REDIS_PASSWORD` comes from the password script, and `REDIS_URL` is `redis://default:${{REDIS_PASSWORD}}@${{RAILWAY_PRIVATE_DOMAIN}}:6379/0`. Plain `redis://` is allowed in production only for a plain host name (letters, digits, hyphens and dots, after any percent-decoding) that ends in `.railway.internal`, and only with a password.

### Build and check the image locally

```sh
docker build --platform linux/amd64 --tag chess-coach-api:local backend
```

The build needs a PEM certificate at `backend/certs/supabase-ca.pem`. For a check on your own machine any certificate will do, but never commit one that is not Supabase's. The image is `linux/amd64`, because the Stockfish file it holds is the x86-64 build. It runs as a non-root user and holds `app/`, the virtual environment, Stockfish 19, the two Maia-2 model files in `/app/models` with Maia-2's license, and the certificate, and nothing of `tests/`, `stack_tests/`, `scripts/`, `maia_export/`, `torch` or `.env`. The model files are made during the build in the `maia_export` stage, from weights pinned by commit and SHA-256 (see `backend/maia_export/README.md`), and a last build step runs them through the app's own encoder and stops unless they give the same three moves as the official PyTorch model on every position of `backend/tests/fixtures/maia2_reference.json`. Its default command is the API's start command. CI builds it, checks that it holds only what it should, prints the SHA-256 of the two model files, and checks that `/health` answers, and pushes it nowhere.

### Deploy the API and the workers

From a clean checkout of `main`, after a merge whose pull request's CI run was green, in the folder you linked (the repo root). Check `railway status` before every `railway up`: it must name your project and its production environment. In an unlinked folder `railway up` creates a new project and uploads the whole repo, without asking anything when `CLAUDECODE` or `AI_AGENT` is set. A deploy stops a running job and leaves its row dead, which the user can start again. Do not deploy the sync worker while a sync runs.

```sh
git switch main && git pull && git status   # nothing to commit
railway status                              # your project, the production environment
railway up backend --path-as-root --service api
railway up backend --path-as-root --service sync-worker
railway up backend --path-as-root --service analysis-worker
```

### Deploy the web app

The build stops unless `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `VITE_API_URL` are set, so it can't ship a blank page. It writes `dist/_headers` from `web/security-headers.ts`, plus HSTS, and `wrangler.jsonc` serves `dist/` with a single-page-app fallback and no preview addresses. The file also holds one exact-path rule per built file under `assets/`, each with `Cache-Control: public, max-age=31536000, immutable`, never a wildcard: with the fallback, a missing `/assets/…` address answers with `index.html`, and a wildcard would make browsers cache that page for a year. The build fails if an asset name has a character other than letters, digits, `.`, `_`, `-` or `/`, or if the file would need more than Cloudflare's 100 rules. Never roll back to the 12:45 UTC Dec 10, 2026 version, the only one with the wildcard.

```sh
cd web
npm ci
export VITE_SUPABASE_URL=https://<project ref>.supabase.co
export VITE_SUPABASE_PUBLISHABLE_KEY=<publishable key>
export VITE_API_URL=https://<the api's Railway domain>
npx wrangler@4.168.0 login
npm run build && npx wrangler@4.168.0 deploy
```

A failed build leaves the previous `dist/` in place, so always join the two commands with `&&`, as above. Wrangler is pinned through `npx`, at a release that was more than two weeks old when it was chosen.

Wrangler prints the `*.workers.dev` address. That is the `WEB_ORIGIN` of step 3 and of the Railway services. The Worker is named `chess-coach` in `web/wrangler.jsonc`: change the name there if you want another address.

## CI

`.github/workflows/ci.yml` runs on every pull request: the web checks (the build also needs placeholder values for the three `VITE_` settings and must write `dist/_headers`), the backend checks, a check that builds the backend image and that `/health` answers inside it (with placeholder production settings and a throwaway certificate until the real one is committed), `supabase config validate`, the Supabase stack tests and the browser flows for the email links and for onboarding with an import (with `supabase db lint` failing on warnings, and a Valkey service container pinned by digest), and a Gitleaks scan of the full git history.
