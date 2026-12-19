# Web dashboard image. Used locally and by Google Cloud Run (which sets $PORT).
#   docker build -t flightnoise .
# AWS Lambda variant: deploy/Dockerfile.lambda
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home app
WORKDIR /app
COPY flightnoise ./flightnoise
USER app
EXPOSE 8080
# Coordinates: mount config.toml (-v "$PWD/config.toml:/app/config.toml:ro") or pass HOME_LAT / HOME_LON.
# On a non-local address the server requires APP_PASSWORD (or FLIGHTNOISE_OPEN=1 for a private network).
CMD ["sh", "-c", "exec python -m flightnoise serve --host 0.0.0.0 --port ${PORT:-8080}"]
