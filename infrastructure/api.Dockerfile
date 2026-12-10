FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app:/app/apps/api
WORKDIR /app
COPY apps/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini /app/alembic.ini
COPY apps/api /app/apps/api
COPY engines /app/engines
RUN useradd --system --create-home quantengine
USER quantengine
EXPOSE 8001
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn quantengine.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
