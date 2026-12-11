FROM python:3.12-slim AS application
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY specs/schema.sql specs/schema.sql
COPY backend backend
COPY evals evals

FROM application AS eks
ENV KEV_MODEL_DIR=/opt/ia-logs/models/kev HF_HUB_OFFLINE=1
RUN HF_HUB_OFFLINE=0 python -m backend.adapters.scoring_assets /opt/ia-logs/models/kev \
    && useradd --no-create-home --uid 10001 app \
    && chmod -R a+rX /opt/ia-logs/models
USER 10001:10001

# Default Compose builds keep using the existing external model-cache volume.
FROM application AS local
