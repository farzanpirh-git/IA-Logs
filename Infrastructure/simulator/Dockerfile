
FROM python:3.12-slim

# Git is needed only to install the simulator
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && pip install --no-cache-dir \
       git+https://github.com/expanso-io/log-simulators.git \
    && apt-get purge -y --auto-remove git \
    && rm -rf /var/lib/apt/lists/*

# Run without root privileges
RUN useradd -m -u 10001 logsim

USER logsim

ENTRYPOINT ["logsim-app"]
CMD ["--rate", "10", "--count", "1000", \
     "--scenario", "error-storm", "--output", "-"]

