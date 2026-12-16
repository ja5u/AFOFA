FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    EMBEDDING_CACHE_DIR=/app/.model-cache
WORKDIR /app
RUN groupadd --gid 10001 afofa && useradd --uid 10001 --gid afofa --create-home afofa \
    && install -d -o afofa -g afofa /app/.model-cache
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt
COPY manage.py ./
COPY apps/ apps/
COPY common/ common/
COPY config/ config/
USER afofa
EXPOSE 8000
CMD ["sh", "-ec", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind=0.0.0.0:8000 --workers=2 --threads=2 --timeout=120 --access-logfile=- --error-logfile=-"]

