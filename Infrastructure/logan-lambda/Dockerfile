FROM rust:1.91-slim-bookworm AS drain-builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates git python3-dev python3-venv \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /build-venv \
    && /build-venv/bin/pip wheel --no-cache-dir --no-deps --wheel-dir /wheels \
    'git+https://github.com/Log-Analyzer/Drain3-rs.git@70e76b8a8a87663092a55b41d1a185bcb4d12f88'

FROM python:3.11-slim-bookworm AS logan-source

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git \
    && rm -rf /var/lib/apt/lists/* \
    && git clone https://github.com/Log-Analyzer/LogAn.git /src \
    && git -C /src checkout --detach 70d49757b3994050521cc6a4045c14ceee869848

FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends file \
    && rm -rf /var/lib/apt/lists/*

COPY --from=drain-builder /wheels/ /wheels/
COPY requirements.txt /opt/requirements.txt
RUN pip install --no-cache-dir 'torch==2.6.0+cpu' --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r /opt/requirements.txt /wheels/*.whl \
    && rm -rf /wheels

COPY --from=logan-source /src/logan/ /opt/app/logan/
COPY --from=logan-source /src/LICENSE /opt/app/LOGAN-LICENSE
WORKDIR /opt/app
COPY handler.py .

ENV PYTHONPATH=/opt/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LOGAN_DISABLE_PANDARALLEL=1 \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2 \
    TZ=UTC \
    LC_ALL=C.UTF-8

# Bundle the classifier and report assets so invocation can run offline.
RUN python -c "from huggingface_hub import snapshot_download; snapshot_download('cross-encoder/nli-MiniLM2-L6-H768', revision='b95119ce93d3e065de6214e38cd4a97b0f2f2c6d', local_dir='/opt/model', allow_patterns=['config.json','model.safetensors','tokenizer*.json','special_tokens_map.json','merges.txt','vocab.json'])" \
    && python -c "from logan.store.duckdb_assets import ensure_duckdb_assets; import shutil; shutil.copytree(ensure_duckdb_assets(verbose=False), '/opt/duckdb-cache')" \
    && rm -rf /root/.cache /opt/model/.cache \
    && chmod -R a+rX /opt/app /opt/model /opt/duckdb-cache \
    && python -m logan.cli --help

ENV HOME=/tmp HF_HOME=/tmp/huggingface HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
ENTRYPOINT ["/usr/local/bin/python", "-m", "awslambdaric"]
CMD ["handler.lambda_handler"]
