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

FROM base AS maia_export
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/export/.venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /export
COPY maia_export/pyproject.toml maia_export/uv.lock ./
RUN uv sync --locked
ADD --checksum=sha256:9c9d885ea7e5f035a5127faa948282127ef2bd233fd30082e2c3bb179495e96c https://huggingface.co/shermansiu/maia2-blitz/resolve/a23cec36f08807dbd022d08c55a4dda0019f260a/model.safetensors /weights/blitz.safetensors
ADD --checksum=sha256:88ef1bc05b27b6a2197d4d17b01c6f03a351fb103c49bb8b2376245b1f76c43f https://huggingface.co/shermansiu/maia2-rapid/resolve/76c5d88b6d3606b06a69a5b0896e9a45caca6b97/model.safetensors /weights/rapid.safetensors
COPY maia_export/export.py ./
RUN /export/.venv/bin/python export.py /weights /models

FROM base AS runtime
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=packages /app/.venv /app/.venv
COPY --from=stockfish /usr/local/bin/stockfish /usr/local/bin/stockfish
COPY --from=maia_export /models /app/models
COPY app/ /app/app/
COPY certs/ /app/certs/
USER app
RUN test -s certs/supabase-ca.pem || { echo "Missing backend/certs/supabase-ca.pem: put Supabase's CA certificate there (see the README)" >&2; exit 1; } \
 && /app/.venv/bin/python -c "import ssl; ssl.create_default_context(cafile='certs/supabase-ca.pem')"
ENV PATH=/app/.venv/bin:$PATH STOCKFISH_PATH=/usr/local/bin/stockfish OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ORT_DISABLE_TELEMETRY=1

FROM runtime AS maia_check
COPY tests/fixtures/maia2_reference.json /tmp/maia2_reference.json
RUN python -m app.maia_check /tmp/maia2_reference.json && touch /tmp/maia-checked

FROM runtime
COPY --from=maia_check /tmp/maia-checked /tmp/maia-checked
CMD ["/bin/sh", "-c", "exec uvicorn app.main:app_from_env --factory --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --no-proxy-headers"]
