FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    DEMO_DATA_ENABLED=false \
    RAG_ONNX_DIRECTORY=/srv/minilm \
    TOKENIZERS_PARALLELISM=false \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1

WORKDIR /srv/backend

# OpenMP is required by the CPU builds of the numerical libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system talenttrend \
    && useradd --system --gid talenttrend --create-home talenttrend \
    && install -d -o talenttrend -g talenttrend /srv/backend/rag_data

COPY requirements-base.txt requirements-render.txt ./
RUN python -m pip install --no-cache-dir -r requirements-render.txt \
    && python -m pip check

COPY app/assistant/minilm.py ./app/assistant/minilm.py
RUN python app/assistant/minilm.py "$RAG_ONNX_DIRECTORY"

COPY app/ ./app/
COPY career_knowledge/ ./career_knowledge/
COPY alembic.ini ./
COPY migrations/ ./migrations/

USER talenttrend
# Persist the guide vectors in the image and verify an offline query before rollout.
RUN python -c "from app.main import app; from app.routers.v1.assistant import assistant_status; s = assistant_status(); assert s['retrieval'] == 'semantic' and s['guide_match'], s"

EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '10000') + '/api/health', timeout=3).close()"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-10000}\""]
