# wa-ia-bridge — ponte WhatsApp (!ia / !resume) <-> Open WebUI
# Python puro (stdlib), sem dependências externas.
FROM python:3.14-alpine

WORKDIR /app
COPY bridge.py .

# Config e log vêm de bind mount (montado em /data pelo compose)
ENV WIA_CONFIG=/data/config.json \
    WIA_LOG=/data/bridge.log \
    PYTHONUNBUFFERED=1

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/health', timeout=4)"

CMD ["python3", "-u", "bridge.py"]
