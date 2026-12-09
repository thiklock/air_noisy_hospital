# Two targets from one file:
#   docker build -t flightnoise .                          -> local dashboard (default, last stage)
#   docker build --target lambda -t flightnoise-lambda .   -> AWS Lambda container image

FROM public.ecr.aws/lambda/python:3.12 AS lambda
COPY flightnoise ${LAMBDA_TASK_ROOT}/flightnoise
COPY deploy/lambda_function.py ${LAMBDA_TASK_ROOT}/
CMD ["lambda_function.handler"]

FROM python:3.12-slim AS app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home app
WORKDIR /app
COPY flightnoise ./flightnoise
USER app
EXPOSE 8765
# Coordinates: mount config.toml (-v "$PWD/config.toml:/app/config.toml:ro") or pass HOME_LAT / HOME_LON.
CMD ["python", "-m", "flightnoise", "serve", "--host", "0.0.0.0", "--port", "8765"]
