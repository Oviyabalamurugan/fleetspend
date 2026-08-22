# Simple Dockerfile for running the FastAPI app
FROM python:3.10-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir .[dev]
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8080"]
