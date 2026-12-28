FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY dawon2mqtt ./dawon2mqtt
RUN pip install --no-cache-dir --disable-pip-version-check --prefix=/install .
FROM python:3.12-slim
COPY --from=build /install /usr/local
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:1000
ENTRYPOINT ["dawon2mqtt"]
CMD ["serve","-c","/config/config.json","--health","/tmp/health.json"]
