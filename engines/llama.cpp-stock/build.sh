#!/usr/bin/env bash
# Build da engine Docker do llama.cpp STOCK VANILLA (ggml-org master, SEM
# patch) — ver o cabeçalho do Dockerfile para o porquê de ela existir.
#
# Para a engine com prompt disk cache (regra 9), use
# ../llama.cpp-pdcache/build.sh.
#
# Uso: ./engines/llama.cpp-stock/build.sh
set -euo pipefail
cd "$(dirname "$0")"

# Deve espelhar o ARG STOCK_COMMIT do Dockerfile (commit pinado, nunca HEAD).
STOCK_COMMIT="59b716523f1ba73be12a9f0f51eb4c072b7fa523"
STOCK_COMMIT_SHORT="59b716523"
IMAGE="llama.cpp-stock"

docker build \
  --build-arg STOCK_COMMIT="${STOCK_COMMIT}" \
  -t "${IMAGE}:latest" \
  -t "${IMAGE}:${STOCK_COMMIT_SHORT}" \
  .

echo
echo "=== Imagens geradas ==="
docker images "${IMAGE}" --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}'

echo
echo "=== Sanity check (sem GPU necessária para --version) ==="
docker run --rm --entrypoint /bin/bash "${IMAGE}:latest" -c "/usr/local/bin/llama-server --version 2>&1 | tail -1"
