FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/gateway /app/backend/gateway

EXPOSE 8080

CMD ["uvicorn", "main:app", "--app-dir", "/app/backend/gateway", "--host", "0.0.0.0", "--port", "8080"]
