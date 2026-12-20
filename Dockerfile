# Everything for the shared link in one container: the site, the made-up store, the API and the voice worker.
FROM node:24-slim AS site
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
WORKDIR /demo/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY backend/app ./app
COPY extension /demo/extension
COPY mock-store /demo/mock-store
COPY --from=site /web/dist /demo/web/dist
COPY deploy/start.sh /demo/start.sh
RUN useradd --create-home demo
USER demo
ENV PATH="/demo/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PORT=8000 MAX_AGENT_NAME=max-concierge-shared
CMD ["bash", "/demo/start.sh"]
