FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir uv==0.13.15 && uv pip install --system --no-cache -r requirements.txt && useradd --create-home runner
COPY backend backend
COPY deployment deployment
COPY frontend frontend
COPY data data
COPY experiments/results experiments/results
COPY experiments/context experiments/context
COPY evidence/receipt.json evidence/
COPY evidence/receipt.json receipt.json
RUN python -m deployment.bundle 370510ed5cc1 && python -c "import zipfile; zipfile.ZipFile('fieldgate.zip').extract('answers.json')" && chown -R runner:runner experiments
USER runner
EXPOSE 8489
CMD ["python","-m","uvicorn","backend.api:app","--host","0.0.0.0","--port","8489"]
