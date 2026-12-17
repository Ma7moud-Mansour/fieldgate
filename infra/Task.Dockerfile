FROM python:3.12-slim
RUN pip install --no-cache-dir boto3==1.35.49
WORKDIR /app
COPY backend/__init__.py backend/metrics.py backend/
COPY infra/__init__.py infra/worker.py infra/
USER 65534:65534
CMD ["python", "-m", "infra.worker"]
