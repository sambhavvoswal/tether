FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --system --create-home tether \
    && mkdir -p /app/var/tmp-audio \
    && chown -R tether /app/var
USER tether

EXPOSE 8000

# Apply migrations, then serve. Proxy headers are trusted so that rate limiting
# sees the real client address when the API runs behind the bundled nginx.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
