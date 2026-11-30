FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/opt/hf
WORKDIR /repo
COPY backend/requirements.txt backend/requirements.txt
# CPU-only torch first, so sentence-transformers does not pull the multi-GB CUDA build
ARG TORCH_VERSION=2.5.1
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==${TORCH_VERSION} \
 && pip install -r backend/requirements.txt
# Bake the e5 model into the image so the container works offline
COPY scripts/download_model.py scripts/download_model.py
RUN python scripts/download_model.py
COPY backend backend
COPY scripts scripts
COPY data data
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/openapi.json')"
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
