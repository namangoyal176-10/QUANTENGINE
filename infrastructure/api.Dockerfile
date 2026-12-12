FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app:/app/apps/api
# Avoid native math thread oversubscription on small API containers.
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
WORKDIR /app
COPY apps/api/requirements.txt /app/requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt
COPY alembic.ini /app/alembic.ini
COPY apps/api /app/apps/api
COPY engines /app/engines
RUN useradd --system --create-home quantengine
USER quantengine
EXPOSE 8001
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn quantengine.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
