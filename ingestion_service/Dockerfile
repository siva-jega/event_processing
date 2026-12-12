FROM python:3.11-slim
WORKDIR /app
# Build context is the repository root (see docker/docker-compose.yml)
COPY ingestion_service/pyproject.toml ./pyproject.toml
COPY ingestion_service ./ingestion_service
RUN pip install --no-cache-dir .
WORKDIR /app/ingestion_service
EXPOSE 8004 8005
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8004"]
