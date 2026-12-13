FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/shared /app/backend/shared
COPY backend/services/gold /app/backend/services/gold

ENV PYTHONPATH=/app
EXPOSE 8006

CMD ["uvicorn", "backend.services.gold.main:app", "--host", "0.0.0.0", "--port", "8006"]
