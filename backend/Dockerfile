FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base
ENV PYTHONUNBUFFERED=1

FROM base AS packages
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/app/.venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

FROM base AS stockfish
ADD --checksum=sha256:9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-linux-x86-64-universal.tar.gz /stockfish.tar.gz
RUN tar --extract --gzip --no-same-owner --file /stockfish.tar.gz --directory /usr/local/bin --strip-components=1 stockfish/stockfish-linux-x86-64-universal \
 && mv /usr/local/bin/stockfish-linux-x86-64-universal /usr/local/bin/stockfish

FROM base
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=packages /app/.venv /app/.venv
COPY --from=stockfish /usr/local/bin/stockfish /usr/local/bin/stockfish
COPY app/ /app/app/
COPY certs/ /app/certs/
USER app
RUN test -s certs/supabase-ca.pem || { echo "Missing backend/certs/supabase-ca.pem: put Supabase's CA certificate there (see the README)" >&2; exit 1; } \
 && /app/.venv/bin/python -c "import ssl; ssl.create_default_context(cafile='certs/supabase-ca.pem')"
ENV PATH=/app/.venv/bin:$PATH STOCKFISH_PATH=/usr/local/bin/stockfish
CMD ["/bin/sh", "-c", "exec uvicorn app.main:app_from_env --factory --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --no-proxy-headers"]
