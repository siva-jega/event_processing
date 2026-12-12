FROM python:3.11-slim
WORKDIR /app
COPY event_consumer/pyproject.toml ./pyproject.toml
COPY event_consumer ./event_consumer
RUN pip install --no-cache-dir .
WORKDIR /app/event_consumer
CMD ["python", "main.py"]
