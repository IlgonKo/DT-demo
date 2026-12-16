FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYGAME_HIDE_SUPPORT_PROMPT=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libudev1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY orchestrator/ ./orchestrator/
COPY hmi/ ./hmi/
COPY config/ ./config/

# Share Recipe data with the HID process without granting DAC_OVERRIDE.
RUN install -d -m 2770 -o 10001 -g 10001 /app/auto-data
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "orchestrator.app:app", "--loop", "asyncio", "--host", "0.0.0.0", "--port", "8000"]
