FROM python:3.12-slim

RUN pip install --no-cache-dir logsynth==0.3.1 \
    && useradd --no-create-home --uid 10001 logsynth

COPY run.py /opt/logsynth/run.py
COPY templates/ /opt/logsynth/templates/

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001

ENTRYPOINT ["python", "/opt/logsynth/run.py"]
CMD ["/opt/logsynth/templates/nginx-error.yaml"]
