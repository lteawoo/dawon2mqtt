FROM node:24-slim AS ui
WORKDIR /ui
RUN npm install --global --ignore-scripts --no-audit --no-fund pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts
COPY frontend/ ./
RUN pnpm build

FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY --from=ui /ui/dist/index.html ./frontend/dist/
COPY frontend/SHADCN-LICENSE.md ./frontend/
COPY dawon2mqtt ./dawon2mqtt
RUN python -m pip wheel --no-cache-dir --disable-pip-version-check --wheel-dir=/wheels .
WORKDIR /install
RUN python -m pip install --no-index --no-cache-dir --no-deps --prefix=/install /wheels/*.whl && \
    test -s /install/lib/python*/site-packages/dawon2mqtt/web/dist/index.html
FROM python:3.12-slim
COPY --from=build /install /usr/local
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:1000
ENTRYPOINT ["dawon2mqtt"]
CMD ["serve","-c","/config/config.json","--health","/tmp/health.json"]
