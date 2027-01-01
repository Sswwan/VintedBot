FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN --mount=type=secret,id=ca,mode=0444 set -eu; \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; \
    pip install --no-cache-dir -r requirements.txt; \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources; \
    if [ -f /run/secrets/ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/ca";' > /etc/apt/apt.conf.d/99buildca; fi; \
    apt-get update; apt-get install -y --no-install-recommends chromium libatomic1 fonts-liberation ca-certificates; \
    rm -f /etc/apt/apt.conf.d/99buildca; \
    useradd -m pwuser; mkdir /data; chown pwuser /data
COPY --chown=pwuser:pwuser contracts.py orchestrator.py watch.py ./
COPY --chown=pwuser:pwuser modules/ modules/
USER pwuser
ENTRYPOINT ["python", "watch.py"]
