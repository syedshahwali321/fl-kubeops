FROM python:3.12-slim-bookworm@sha256:1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d AS builder

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    UV_NO_CACHE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN python -m venv "$VIRTUAL_ENV" \
    && python -m pip install --no-cache-dir uv==0.13.7

COPY pyproject.toml uv.lock ./
COPY src ./src

RUN uv sync --locked --no-dev --no-editable --active \
    && test "$("$VIRTUAL_ENV/bin/python" -c 'import torch; print(torch.__version__)')" = "2.15.0+cpu"

FROM python:3.12-slim-bookworm@sha256:1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv

RUN addgroup --system --gid 10001 flclient \
    && adduser --system --uid 10001 --gid 10001 --no-create-home flclient \
    && chown -R flclient:flclient /opt/venv /app

USER 10001:10001
ENTRYPOINT ["python", "-m", "fl_client"]

# Synthetic negative control: Hadolint DL3007 (unpinned :latest tag).
FROM alpine:latest AS synthetic_hadolint_negative_control
