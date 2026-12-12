# Job Matcher: web app + job collector in one image.
# Build:  docker build -t prkarn/job-matcher .
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    HOST=0.0.0.0 \
    PORT=5000 \
    JOBMATCHER_DB=/app/data/jobs.db

WORKDIR /app

# 1) PyTorch, CPU-only version (the default Linux download is several GB bigger)
RUN pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu \
    || pip install torch --index-url https://download.pytorch.org/whl/cpu

# 2) the other libraries (torch is already installed, so it is left out of this list)
COPY requirements.txt .
RUN grep -v -i '^torch==' requirements.txt > requirements-docker.txt \
    && pip install -r requirements-docker.txt

# 3) download the AI model now, so the container never needs the internet to start
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
ENV HF_HUB_OFFLINE=1

# 4) the project code (see .dockerignore for what is left out)
COPY . .
RUN chmod +x docker/entrypoint.sh \
    && useradd --create-home app \
    && mkdir -p /app/data \
    && chown -R app:app /app /opt/hf
USER app

EXPOSE 5000
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["web"]
