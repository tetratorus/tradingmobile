FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/shared /app/backend/shared
COPY backend/services/auth-kyc /app/backend/services/auth-kyc

ENV PYTHONPATH=/app
EXPOSE 8001

CMD ["uvicorn", "main:app", "--app-dir", "/app/backend/services/auth-kyc", "--host", "0.0.0.0", "--port", "8001"]
