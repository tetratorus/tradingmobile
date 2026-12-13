FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/shared /app/backend/shared
COPY backend/services/equities-market /app/backend/services/equities-market

EXPOSE 8004

CMD ["uvicorn", "main:app", "--app-dir", "backend/services/equities-market", "--host", "0.0.0.0", "--port", "8004"]
