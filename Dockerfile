# Сервер Heimdall с собранным кабинетом преподавателя. Тот же образ запускает эмулятор UHP-20X.

FROM node:24-slim AS web
WORKDIR /src/teacher-web
COPY teacher-web/package.json teacher-web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY teacher-web/ ./
RUN npm run build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --locked --no-dev --no-group launcher --no-install-project
COPY backend/ ./
RUN uv sync --locked --no-dev --no-group launcher
COPY --from=web /src/teacher-web/dist /app/web

ENV PATH="/app/backend/.venv/bin:$PATH" \
    HEIMDALL_WEB_DIR=/app/web \
    HEIMDALL_DATA_DIR=/data
EXPOSE 8000 41333/udp
CMD ["heimdall-server", "run"]
